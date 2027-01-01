#!/bin/bash
# Claude Code / Codex CLI の個人設定を、明示選択・衝突検査付きで配布する。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# worktreeで実行するとリンク先がworktreeへ移り、消した時点で全リンクが切れる（ADR 0031）。
# .git が無ければGitの作業ツリーではない（tarballなど）ので、判定せずに進める。
# .git があるのに判定できないときは、通さずに止める（判定できないことを「問題なし」に畳まない）。
refuse_worktree() {
  local dirs git_dir common_dir
  [ -e "$SCRIPT_DIR/.git" ] || return 0
  # 呼び出し元の GIT_DIR などに判定を左右させない
  dirs="$(env -u GIT_DIR -u GIT_COMMON_DIR -u GIT_WORK_TREE \
    git -C "$SCRIPT_DIR" rev-parse --path-format=absolute --git-dir --git-common-dir 2>/dev/null)" || dirs=""
  git_dir="$(printf '%s\n' "$dirs" | sed -n 1p)"
  common_dir="$(printf '%s\n' "$dirs" | sed -n 2p)"
  if [ -z "$git_dir" ] || [ -z "$common_dir" ]; then
    echo "エラー: worktree で実行されたかどうかを判定できません。何も変更していません。" >&2
    echo "  git rev-parse --git-common-dir が失敗しました。Git 2.31以降か、safe.directory の設定を確かめてください。" >&2
    exit 1
  fi
  [ "$git_dir" = "$common_dir" ] && return 0
  echo "エラー: setup.sh を worktree で実行しようとしました。何も変更していません。" >&2
  echo "  本体の作業ツリー（$(dirname "$common_dir")）で実行し直してください。" >&2
  exit 1
}

CLAUDE_DIR="$HOME/.claude"
CODEX_DIR="$HOME/.codex"
# 個人用の CODEX_HOME（ADR 0026）。無ければ個人用への配布だけを飛ばす
CODEX_PERSONAL_DIR="$HOME/.codex-personal"
AGENTS_DIR="$HOME/.agents"
MANIFEST="$SCRIPT_DIR/manifests/skills.json"
STATE_TOOL="$SCRIPT_DIR/bin/setup-state.py"
SELECTOR=""
REPLACE_CONFLICTS=false
DRY_RUN=false
FAILURES=()
POLICY_VIOLATIONS=()
# 事前検査の時点で旧形式と判定した skills 親リンク。移行は競合の判定後まで遅らせる。
PENDING_SKILL_PARENTS=()
BACKUP_TIMESTAMP=""
CLAUDE_SETTINGS_STAGED=""
CLAUDE_PERSONAL_STAGED=""
# plugin の CLI に settings.json を書かせるコマンド（marketplace add・install）を走らせたか
CLAUDE_PLUGIN_CLI_WROTE=false
SETUP_ENV_JSON='{}'
# 呼び出し元から引き継いだ export 属性を外す
export -n SETUP_ENV_JSON

usage() {
  cat >&2 <<'EOF'
Usage: bash setup.sh (--claude | --codex | --all) [--replace-conflicts] [--dry-run]

  --dry-run  配布先の分類（missing / linked / managed-update / migrate / conflict）と
             plugin の導入予定を表示し、何も変更せずに終わる
EOF
}

fail_usage() {
  usage
  exit 2
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --claude|--codex|--all)
      [ -z "$SELECTOR" ] || fail_usage
      SELECTOR="$1"
      ;;
    --replace-conflicts)
      [ "$REPLACE_CONFLICTS" = false ] || fail_usage
      REPLACE_CONFLICTS=true
      ;;
    --dry-run)
      [ "$DRY_RUN" = false ] || fail_usage
      DRY_RUN=true
      ;;
    *) fail_usage ;;
  esac
  shift
done

[ -n "$SELECTOR" ] || fail_usage

# 使い方の表示は何も変更しないので、worktreeでも出す。ここより前に、ファイルやコマンドを触る処理を置かない
refuse_worktree

red() { printf 'エラー: %s\n' "$1" >&2; }
yellow() { printf '注意: %s\n' "$1" >&2; }
green() { printf '✓ %s\n' "$1"; }

cleanup_staged_files() {
  local path
  for path in "$CLAUDE_SETTINGS_STAGED" "$CLAUDE_PERSONAL_STAGED"; do
    [ -z "$path" ] || rm -f "$path"
  done
}
trap cleanup_staged_files EXIT

declare -a TARGET_HOSTS TARGET_SOURCES TARGET_DESTINATIONS TARGET_GENERATED
declare -a TARGET_SNAPSHOTS TARGET_CLASSIFICATIONS CURRENT_SNAPSHOTS
declare -a CONFLICT_HOSTS CONFLICT_SOURCES CONFLICT_DESTINATIONS
declare -a CONFLICT_TARGET_INDICES

add_link_target() {
  TARGET_HOSTS+=("$1")
  TARGET_SOURCES+=("$2")
  TARGET_DESTINATIONS+=("$3")
  TARGET_GENERATED+=("false")
}

# 4つ目の引数 merged は、既存の中身にテンプレートを重ねて作る生成物を表す。
# Claude Code も書き込むファイルなので、前回の記録があれば中身が変わっていても衝突にしない
add_generated_target() {
  TARGET_HOSTS+=("$1")
  TARGET_SOURCES+=("$2")
  TARGET_DESTINATIONS+=("$3")
  TARGET_GENERATED+=("${4:-true}")
}

selected_claude() { [ "$SELECTOR" = "--claude" ] || [ "$SELECTOR" = "--all" ]; }
selected_codex() { [ "$SELECTOR" = "--codex" ] || [ "$SELECTOR" = "--all" ]; }
selected_codex_personal() { selected_codex && [ -d "$CODEX_PERSONAL_DIR" ]; }
host_root() {
  case "$1" in
    claude) printf '%s' "$CLAUDE_DIR" ;;
    codex) printf '%s' "$CODEX_DIR" ;;
    codex-personal) printf '%s' "$CODEX_PERSONAL_DIR" ;;
  esac
}
state_path() { printf '%s/.my-claude-code-settings/ownership.json' "$(host_root "$1")"; }

# 対象ごとに呼ぶ関数では、プロセスを起動しないよう、結果を変数で返す（ADR 0030）。
# 親のディレクトリを PARENT_DIR に入れる。末尾に / の無いパスでは dirname と同じ場所を指す。
set_parent_dir() {
  case "$1" in
    */*) PARENT_DIR="${1%/*}"; PARENT_DIR="${PARENT_DIR:-/}" ;;
    *) PARENT_DIR=. ;;
  esac
}

# 相対パスの . と .. を、実体を見ずに字句だけでまとめて NORMALIZED_PATH に入れる（os.path.normpath と同じ結果）。
set_normalized_path() {
  local rest="$1/" part result=""
  while [ -n "$rest" ]; do
    part="${rest%%/*}"
    rest="${rest#*/}"
    case "$part" in
      ''|.) ;;
      ..)
        case "$result" in
          ''|..|*/..) result="${result:+$result/}.." ;;
          */*) result="${result%/*}" ;;
          *) result="" ;;
        esac ;;
      *) result="${result:+$result/}$part" ;;
    esac
  done
  NORMALIZED_PATH="${result:-.}"
}

# 移行は配置を書き換えるため、判定だけを先に行い、競合で止まるなら何も変えない。
detect_legacy_skill_parents() {
  local parent result
  local -a parents=()
  PENDING_SKILL_PARENTS=()
  if selected_claude; then parents+=("$CLAUDE_DIR/skills"); fi
  if selected_codex; then parents+=("$AGENTS_DIR/skills"); fi
  for parent in "${parents[@]}"; do
    result="$(python3 "$STATE_TOOL" detect-legacy-skills-parent \
      "$parent" "$SCRIPT_DIR/skills" "$SCRIPT_DIR")" || return 1
    [ "$result" != legacy ] || PENDING_SKILL_PARENTS+=("$parent")
  done
}

# 移行予定の親の配下は、移行後に「まだ存在しない」状態になる。事前検査ではそう扱う。
is_pending_skill_child() {
  local parent candidate
  # 移行予定が無い通常の実行では、対象ごとに dirname を起動しない（ADR 0030）
  [ "${#PENDING_SKILL_PARENTS[@]}" -gt 0 ] || return 1
  parent="$(dirname "$1")"
  for candidate in ${PENDING_SKILL_PARENTS[@]+"${PENDING_SKILL_PARENTS[@]}"}; do
    [ "$candidate" != "$parent" ] || return 0
  done
  return 1
}

migrate_legacy_skill_parents() {
  local parent report
  for parent in ${PENDING_SKILL_PARENTS[@]+"${PENDING_SKILL_PARENTS[@]}"}; do
    report="$(python3 "$STATE_TOOL" migrate-legacy-skills-parent \
      "$parent" "$SCRIPT_DIR/skills" "$SCRIPT_DIR")" || return 1
    [ -z "$report" ] || yellow "$report"
  done
  PENDING_SKILL_PARENTS=()
}

validate_host_directories() {
  local failed=false
  if selected_claude && [ ! -d "$CLAUDE_DIR" ]; then
    red "$CLAUDE_DIR が存在しません。Claude Code を一度起動してください。"
    failed=true
  fi
  if selected_codex && [ ! -d "$CODEX_DIR" ]; then
    red "$CODEX_DIR が存在しません。Codex を一度起動してください。"
    failed=true
  fi
  [ "$failed" = false ]
}

is_declared_submodule_source() {
  local source="$1" relative target line declared
  relative="${source#"$SCRIPT_DIR"/}"
  [ -f "$SCRIPT_DIR/.gitmodules" ] || return 1
  if [ ! -L "$source" ]; then
    grep -F "path = $relative" "$SCRIPT_DIR/.gitmodules" >/dev/null 2>&1
    return
  fi
  # symlinkは、リンク先がリポジトリ内の宣言済みsubmoduleの配下にあるときだけ許す
  target="$(readlink "$source")" || return 1
  case "$target" in /*) return 1 ;; esac
  set_parent_dir "$relative"
  set_normalized_path "$PARENT_DIR/$target"
  relative="$NORMALIZED_PATH"
  case "$relative" in ..|../*) return 1 ;; esac
  while IFS= read -r line || [ -n "$line" ]; do
    [[ "$line" =~ ^[[:space:]]*path[[:space:]]*=[[:space:]]*(.*)$ ]] || continue
    declared="${BASH_REMATCH[1]}"
    [ -n "$declared" ] || continue
    case "$relative" in "$declared"|"$declared"/*) return 0 ;; esac
  done < "$SCRIPT_DIR/.gitmodules"
  return 1
}

read_manifest_skills() {
  local host="$1"
  python3 - "$MANIFEST" "$host" <<'PY'
import json
import re
import sys

path, host = sys.argv[1:]
with open(path, encoding="utf-8") as manifest_file:
    manifest = json.load(manifest_file)
if manifest.get("schemaVersion") != 1:
    raise SystemExit("skills manifest schemaVersion must be 1")
keys = ["shared", host]
for key in keys:
    values = manifest.get(key)
    if not isinstance(values, list) or not all(isinstance(value, str) and value for value in values):
        raise SystemExit(f"skills manifest {key} must be a string list")
skills = manifest["shared"] + manifest[host]
for skill in skills:
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", skill) is None or skill in {".", ".."}:
        raise SystemExit(f"skills manifest contains invalid skill name: {skill}")
duplicates = sorted({skill for skill in skills if skills.count(skill) > 1})
if duplicates:
    raise SystemExit(f"skills manifest {host} contains duplicate skills: {', '.join(duplicates)}")
for skill in skills:
    print(skill)
PY
}

# 会社用と個人用の CODEX_HOME に同じ一覧を張る。一覧はここだけで持つ
add_codex_home_links() {
  local host="$1" root="$2"
  add_link_target "$host" "$SCRIPT_DIR/rules" "$root/rules"
  add_link_target "$host" "$SCRIPT_DIR/codex/AGENTS.md" "$root/AGENTS.md"
  add_link_target "$host" "$SCRIPT_DIR/codex/RTK.md" "$root/RTK.md"
  add_link_target "$host" "$SCRIPT_DIR/codex/MODEL_ROUTING.md" "$root/MODEL_ROUTING.md"
  add_link_target "$host" "$SCRIPT_DIR/hooks" "$root/hooks"
  add_link_target "$host" "$SCRIPT_DIR/codex/hooks.json" "$root/hooks.json"
  add_link_target "$host" "$SCRIPT_DIR/codex/agents" "$root/agents"
  add_link_target "$host" "$SCRIPT_DIR/bin" "$root/bin"
  add_link_target "$host" "$SCRIPT_DIR/codex-cli-best-practice" "$root/codex-cli-best-practice"
}

build_targets() {
  local skill
  if selected_claude; then
    add_link_target claude "$SCRIPT_DIR/CLAUDE.md" "$CLAUDE_DIR/CLAUDE.md"
    for source in commands rules statusline.js agents hooks bin; do
      add_link_target claude "$SCRIPT_DIR/$source" "$CLAUDE_DIR/$source"
    done
    while IFS= read -r skill; do
      add_link_target claude "$SCRIPT_DIR/skills/$skill" "$CLAUDE_DIR/skills/$skill"
    done < <(read_manifest_skills claude)
    add_generated_target claude "$SCRIPT_DIR/settings.json.template" "$CLAUDE_DIR/settings.json" merged
    add_generated_target claude "$SCRIPT_DIR/env.json.template" "$CLAUDE_DIR/settings.personal.json"
  fi
  if selected_codex; then
    add_codex_home_links codex "$CODEX_DIR"
    if selected_codex_personal; then
      add_codex_home_links codex-personal "$CODEX_PERSONAL_DIR"
    fi
    while IFS= read -r skill; do
      add_link_target codex "$SCRIPT_DIR/skills/$skill" "$AGENTS_DIR/skills/$skill"
    done < <(read_manifest_skills codex)
  fi
}

validate_claude_generation_inputs() {
  local env_file="$SCRIPT_DIR/.env"
  if ! python3 - "$SCRIPT_DIR/settings.json.template" "$SCRIPT_DIR/env.json.template" <<'PY'
import json
import sys

settings_path, env_path = sys.argv[1:]
with open(settings_path, encoding="utf-8") as template_file:
    settings = json.load(template_file)
with open(env_path, encoding="utf-8") as template_file:
    env = json.load(template_file)
if not isinstance(settings, dict):
    raise ValueError(f"{settings_path} must be a JSON object")
if not isinstance(env, dict):
    raise ValueError(f"{env_path} must be a JSON object")
plugins = settings.get("enabledPlugins", {})
if not isinstance(plugins, dict) or not all(
    isinstance(plugin_id, str) and isinstance(enabled, bool)
    for plugin_id, enabled in plugins.items()
):
    raise ValueError("settings.json.template enabledPlugins must be a boolean object")
# setup はここから claude plugin marketplace add の引数を作る。作れない形は、ホームを変える前に止める
marketplaces = settings.get("extraKnownMarketplaces", {})
if not isinstance(marketplaces, dict) or not all(
    isinstance(name, str) and isinstance(entry, dict) and isinstance(entry.get("source"), dict)
    and (
        (entry["source"].get("source") == "github" and isinstance(entry["source"].get("repo"), str))
        or (entry["source"].get("source") == "git" and isinstance(entry["source"].get("url"), str))
    )
    for name, entry in marketplaces.items()
):
    raise ValueError("settings.json.template extraKnownMarketplaces must use github (repo) or git (url) sources")
if not isinstance(settings.get("env", {}), dict):
    raise ValueError("settings.json.template env must be an object")
permissions = settings.get("permissions", {})
if not isinstance(permissions, dict) or not all(
    isinstance(rules, list) and all(isinstance(rule, str) for rule in rules)
    for key, rules in permissions.items() if key in ("allow", "ask", "deny")
):
    raise ValueError("settings.json.template permissions must hold lists of strings")
if not isinstance(env.get("env"), dict):
    raise ValueError("env.json.template env must be an object")
PY
  then
    return 1
  fi
  if [ -f "$env_file" ]; then
    SETUP_ENV_JSON="$(python3 - "$env_file" "$SCRIPT_DIR/env.json.template" <<'PY'
import json
import re
import shlex
import sys

env_path, template_path = sys.argv[1:]
with open(template_path, encoding="utf-8") as template_file:
    allowed = set(json.load(template_file)["env"])
values = {}
with open(env_path, encoding="utf-8") as env_file:
    for line_number, source_line in enumerate(env_file, 1):
        line = source_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
        if match is None:
            raise SystemExit(f"{env_path}:{line_number}: invalid .env assignment")
        key, source_value = match.groups()
        if key not in allowed:
            raise SystemExit(f"{env_path}:{line_number}: unsupported .env key: {key}")
        if key in values:
            raise SystemExit(f"{env_path}:{line_number}: duplicate .env key: {key}")
        try:
            parsed = shlex.split(source_value, comments=False, posix=True)
        except ValueError as error:
            raise SystemExit(f"{env_path}:{line_number}: {error}") from error
        if len(parsed) > 1:
            raise SystemExit(f"{env_path}:{line_number}: quote values containing spaces")
        values[key] = parsed[0] if parsed else ""
token = values.get("ANTHROPIC_AUTH_TOKEN", "")
if not token:
    raise SystemExit("ANTHROPIC_AUTH_TOKEN が設定されていません。")
if token == "your-token-here":
    raise SystemExit("ANTHROPIC_AUTH_TOKEN が .env.example のプレースホルダのままです。")
print(json.dumps(values))
PY
)" || return 1
    # トークンを含むので export しない。使う Python にだけ、起動行で渡す（prepare_claude_files）
    export SETUP_MERGE_ENV=true
  else
    export SETUP_MERGE_ENV=false
  fi
}

validate_git_hook_inputs() {
  local hooks_dir="$SCRIPT_DIR/.githooks"
  local patterns_local="$hooks_dir/patterns-local.txt"
  local patterns_example="$hooks_dir/patterns-local.txt.example"
  if [ ! -d "$hooks_dir" ]; then
    red "git hooks directory が存在しません: $hooks_dir"
    return 1
  fi
  if [ ! -f "$patterns_local" ] && [ ! -f "$patterns_example" ]; then
    red "git hook template が存在しません: $patterns_example"
    return 1
  fi
}

validate_sources() {
  local index allow_declared="${1:-false}"
  [ -f "$MANIFEST" ] && [ -f "$STATE_TOOL" ] || {
    red "manifest または state helper がありません"
    return 1
  }
  validate_git_hook_inputs || return 1
  read_manifest_skills claude >/dev/null || return 1
  read_manifest_skills codex >/dev/null || return 1
  if selected_claude; then
    validate_claude_generation_inputs || return 1
  fi
  for index in "${!TARGET_SOURCES[@]}"; do
    if [ ! -e "${TARGET_SOURCES[$index]}" ]; then
      if [ "$allow_declared" = true ] && is_declared_submodule_source "${TARGET_SOURCES[$index]}"; then
        continue
      fi
      red "source が存在しません: ${TARGET_SOURCES[$index]}"
      return 1
    fi
  done
  if selected_codex && [ ! -f "$SCRIPT_DIR/bin/audit-codex-plugins.py" ]; then
    red "Codex plugin auditor が存在しません"
    return 1
  fi
  if selected_codex && [ ! -f "$SCRIPT_DIR/bin/configure_codex_signing.py" ]; then
    red "Codex SSH署名設定スクリプトが存在しません"
    return 1
  fi
  if selected_codex && [ ! -f "$SCRIPT_DIR/bin/configure_codex_agent_defaults.py" ]; then
    red "Codex agent既定値設定スクリプトが存在しません: configure_codex_agent_defaults.py"
    return 1
  fi
  if selected_codex && [ ! -f "$SCRIPT_DIR/bin/codex_config_io.py" ]; then
    red "Codex config安全更新モジュールが存在しません: codex_config_io.py"
    return 1
  fi
  if selected_codex && [ ! -f "$SCRIPT_DIR/bin/validate-codex-handoff.py" ]; then
    red "Codex handoff検証スクリプトが存在しません: validate-codex-handoff.py"
    return 1
  fi
  if selected_codex; then
    local switch_file
    for switch_file in \
      bin/codex-model-switch.py \
      bin/codex_model_switch.py \
      hooks/codex-model-switch-hook.py; do
      if [ ! -f "$SCRIPT_DIR/$switch_file" ]; then
        red "Codex model switchファイルが存在しません: $switch_file"
        return 1
      fi
    done
  fi
}

is_legacy_codex_agents_link() {
  python3 - "$1" "$SCRIPT_DIR/CLAUDE.md" <<'PY'
import os
import sys

try:
    matches = os.readlink(sys.argv[1]) == sys.argv[2]
except OSError:
    matches = False
raise SystemExit(0 if matches else 1)
PY
}

# 全対象をPythonで一括分類し、TARGET_CLASSIFICATIONS に添字をそろえて入れる（ADR 0030）。
# 移行予定の親の配下は、移行後に「まだ存在しない」状態になるので missing とする。
classify_targets() {
  local index position output classification destination state=""
  local -a arguments=() indices=()
  TARGET_CLASSIFICATIONS=()
  for index in "${!TARGET_SOURCES[@]}"; do
    if is_pending_skill_child "${TARGET_DESTINATIONS[$index]}"; then
      TARGET_CLASSIFICATIONS[index]=missing
      continue
    fi
    state=""
    if [ "${TARGET_GENERATED[$index]}" != false ]; then
      state="$(state_path "${TARGET_HOSTS[$index]}")"
    fi
    indices+=("$index")
    arguments+=("${TARGET_GENERATED[$index]}" "$state" \
      "${TARGET_SOURCES[$index]}" "${TARGET_DESTINATIONS[$index]}")
  done
  [ "${#indices[@]}" -gt 0 ] || return 0
  output="$(python3 "$STATE_TOOL" classify-targets -- "${arguments[@]}")" || return 1
  position=0
  while IFS= read -r classification; do
    [ "$position" -lt "${#indices[@]}" ] || return 1
    # 知らない値を「conflict ではない」として通さない。
    case "$classification" in
      missing|linked|managed-update|conflict) ;;
      *) return 1 ;;
    esac
    index="${indices[$position]}"
    destination="${TARGET_DESTINATIONS[$index]}"
    if [ "$classification" = conflict ] \
      && [ "${TARGET_SOURCES[$index]}" = "$SCRIPT_DIR/codex/AGENTS.md" ] \
      && is_legacy_codex_agents_link "$destination"; then
      classification=migrate
    fi
    TARGET_CLASSIFICATIONS[$index]="$classification"
    position=$((position + 1))
  done <<< "$output"
  # 件数が合わなければ、分類できなかった対象があるとして失敗させる。
  [ "$position" -eq "${#indices[@]}" ]
}

current_kind() {
  if [ -L "$1" ]; then printf 'symlink';
  elif [ -f "$1" ]; then printf 'file';
  elif [ -d "$1" ]; then printf 'directory';
  else printf 'other'; fi
}

snapshot_target() {
  local index="$1"
  python3 "$STATE_TOOL" snapshot-paths -- "${TARGET_DESTINATIONS[$index]}"
}

# 全対象の現在のsnapshotを1回のPython起動で取り、CURRENT_SNAPSHOTS に添字をそろえて入れる。
read_current_snapshots() {
  local output snapshot
  CURRENT_SNAPSHOTS=()
  [ "${#TARGET_DESTINATIONS[@]}" -gt 0 ] || return 0
  output="$(python3 "$STATE_TOOL" snapshot-paths -- "${TARGET_DESTINATIONS[@]}")" || return 1
  while IFS= read -r snapshot; do
    # 空の出力も1行として数えられてしまうので、空のsnapshotは検査できなかったものとして扱う。
    [ -n "$snapshot" ] || return 1
    CURRENT_SNAPSHOTS+=("$snapshot")
  done <<< "$output"
  # 件数が合わなければ、検査できなかった対象があるとして失敗させる。
  [ "${#CURRENT_SNAPSHOTS[@]}" -eq "${#TARGET_DESTINATIONS[@]}" ]
}

snapshot_targets() {
  TARGET_SNAPSHOTS=()
  read_current_snapshots || return 1
  [ "${#CURRENT_SNAPSHOTS[@]}" -gt 0 ] || return 0
  TARGET_SNAPSHOTS=("${CURRENT_SNAPSHOTS[@]}")
}

validate_target_snapshot() {
  local index="$1" current
  current="$(snapshot_target "$index")" || return 1
  if [ "$current" != "${TARGET_SNAPSHOTS[$index]}" ]; then
    red "target changed after preflight: ${TARGET_DESTINATIONS[$index]}"
    return 1
  fi
}

validate_target_snapshots() {
  local index
  read_current_snapshots || return 1
  for index in "${!TARGET_DESTINATIONS[@]}"; do
    if [ "${CURRENT_SNAPSHOTS[$index]}" != "${TARGET_SNAPSHOTS[$index]}" ]; then
      red "target changed after preflight: ${TARGET_DESTINATIONS[$index]}"
      return 1
    fi
  done
}

validate_directory_path() {
  local current="$1"
  while [ "$current" != / ]; do
    if [ -e "$current" ] || [ -L "$current" ]; then
      if [ ! -d "$current" ]; then
        red "directory path is blocked by a non-directory: $current"
        return 1
      fi
      if [ ! -w "$current" ] || [ ! -x "$current" ]; then
        red "directory path is not writable or searchable: $current"
        return 1
      fi
      return 0
    fi
    set_parent_dir "$current"
    current="$PARENT_DIR"
  done
}

# 判定の中身は setup-state.py の link_topology_error にある。全リンク対象を1回で検査する。
validate_link_target_topology() {
  local index
  local -a arguments=()
  for index in "${!TARGET_SOURCES[@]}"; do
    [ "${TARGET_GENERATED[$index]}" = false ] || continue
    # 移行予定の配下は移行後の再検査で実物を検査する。今は旧親リンク経由でrepoへ解決される。
    ! is_pending_skill_child "${TARGET_DESTINATIONS[$index]}" || continue
    arguments+=("${TARGET_SOURCES[$index]}" "${TARGET_DESTINATIONS[$index]}")
  done
  [ "${#arguments[@]}" -gt 0 ] || return 0
  python3 "$STATE_TOOL" check-link-topology -- "${arguments[@]}" || return 1
}

validate_state_path() {
  local path
  path="$(state_path "$1")"
  validate_directory_path "$(dirname "$path")" || return 1
  if [ -e "$path" ] || [ -L "$path" ]; then
    if [ -L "$path" ] || [ ! -f "$path" ]; then
      red "ownership state path is not a regular file: $path"
      return 1
    fi
  fi
}

# 配布先の親がsymlinkでrepo内へ解決されると、退避のrenameがrepoのファイルを動かし、
# ln -s がrepo内へリンクを作る。backup_path は字句的にしか検査しないため、ここで実体を見る。
validate_destinations_outside_repository() {
  local destination
  local -a destinations=()
  for destination in "${TARGET_DESTINATIONS[@]}"; do
    # 移行予定の配下は今は旧親リンク経由でrepoへ解決される。移行後の再検査で実体を見る。
    ! is_pending_skill_child "$destination" || continue
    destinations+=("$destination")
  done
  python3 - "$SCRIPT_DIR" ${destinations[@]+"${destinations[@]}"} <<'PY'
import sys
from pathlib import Path

repository = Path(sys.argv[1]).resolve()
for value in sys.argv[2:]:
    destination = Path(value)
    try:
        resolved_parent = destination.parent.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        print(f"エラー: 配布先の親を解決できません: {destination}: {error}", file=sys.stderr)
        raise SystemExit(1)
    if resolved_parent == repository or resolved_parent.is_relative_to(repository):
        print(
            f"エラー: 配布先の実体がリポジトリ内にあります: {destination} -> "
            f"{resolved_parent / destination.name}（リポジトリ内: {repository}）",
            file=sys.stderr,
        )
        raise SystemExit(1)
PY
}

validate_apply_paths() {
  local index
  for index in "${!TARGET_DESTINATIONS[@]}"; do
    set_parent_dir "${TARGET_DESTINATIONS[$index]}"
    validate_directory_path "$PARENT_DIR" || return 1
  done
  validate_destinations_outside_repository || return 1
  validate_link_target_topology || return 1
  if selected_claude; then
    validate_state_path claude || return 1
  fi
  if selected_codex; then
    validate_state_path codex || return 1
  fi
}

preflight() {
  CONFLICT_HOSTS=()
  CONFLICT_SOURCES=()
  CONFLICT_DESTINATIONS=()
  CONFLICT_TARGET_INDICES=()
  local index
  classify_targets || return 2
  for index in "${!TARGET_SOURCES[@]}"; do
    if [ "${TARGET_CLASSIFICATIONS[$index]}" = conflict ]; then
      CONFLICT_HOSTS+=("${TARGET_HOSTS[$index]}")
      CONFLICT_SOURCES+=("${TARGET_SOURCES[$index]}")
      CONFLICT_DESTINATIONS+=("${TARGET_DESTINATIONS[$index]}")
      CONFLICT_TARGET_INDICES+=("$index")
    fi
  done
  validate_apply_paths || return 2
  return 0
}

report_conflicts() {
  local index destination
  for index in "${!CONFLICT_DESTINATIONS[@]}"; do
    destination="${CONFLICT_DESTINATIONS[$index]}"
    printf 'conflict: host=%s destination=%s current kind: %s expected source=%s\n' \
      "${CONFLICT_HOSTS[$index]}" "$destination" "$(current_kind "$destination")" \
      "${CONFLICT_SOURCES[$index]}" >&2
  done
}

backup_destination() {
  local host="$1" destination="$2" timestamp="$3"
  python3 - "$STATE_TOOL" "$(host_root "$host")" "$destination" "$timestamp" "$HOME" <<'PY'
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("setup_state", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.backup_path(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]))
PY
}

validate_backup_paths() {
  local timestamp="$1" index backup
  for index in "${!CONFLICT_DESTINATIONS[@]}"; do
    backup="$(backup_destination \
      "${CONFLICT_HOSTS[$index]}" \
      "${CONFLICT_DESTINATIONS[$index]}" \
      "$timestamp")" || return 1
    validate_directory_path "$(dirname "$backup")" || return 1
    if [ -e "$backup" ] || [ -L "$backup" ]; then
      red "backup destination already exists: $backup"
      return 1
    fi
  done
}

backup_conflicts() {
  local timestamp="$1" index target_index host destination backup
  for index in "${!CONFLICT_DESTINATIONS[@]}"; do
    target_index="${CONFLICT_TARGET_INDICES[$index]}"
    validate_target_snapshot "$target_index" || return 1
    host="${CONFLICT_HOSTS[$index]}"
    destination="${CONFLICT_DESTINATIONS[$index]}"
    backup="$(backup_destination "$host" "$destination" "$timestamp")" || return 1
    mkdir -p "$(dirname "$backup")" || return 1
    python3 - "$STATE_TOOL" "$destination" "$backup" \
      "${TARGET_SNAPSHOTS[$target_index]}" <<'PY' || return 1
import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("setup_state", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.backup_conflict(sys.argv[2], sys.argv[3], json.loads(sys.argv[4]))
PY
    if [ -e "$destination" ] || [ -L "$destination" ]; then
      red "target appeared while backing up conflict: $destination"
      return 1
    fi
    TARGET_SNAPSHOTS[target_index]='{"kind":"missing"}'
    green "backup: $destination -> $backup"
  done
}

# settings.personal.json の CODEX_HOME が指す先を、cxp と同じ条件で検査する（ADR 0036）。
# 無い・権限が違うときは値を書いたままにし、子の codex のエラーか警告で気づく。
# 会社用と同じ実体のときは、prepare_claude_files が番兵を書いて止める
check_personal_codex_home() {
  if [ ! -d "$CODEX_PERSONAL_DIR" ]; then
    yellow "個人用の CODEX_HOME（${CODEX_PERSONAL_DIR}）が見つかりません。ccp のセッションから起動する codex はエラーで止まります。"
    return 0
  fi
  if [ -d "$CODEX_DIR" ] \
    && [ "$(cd "$CODEX_PERSONAL_DIR" && pwd -P)" = "$(cd "$CODEX_DIR" && pwd -P)" ]; then
    yellow "個人用の CODEX_HOME（${CODEX_PERSONAL_DIR}）の実体が会社用の $CODEX_DIR と同じです。会社用で動かないよう、ccp のセッションから起動する codex はエラーで止めます。別のディレクトリにしてください。"
    return 0
  fi
  local mode
  mode="$(stat -f '%Lp' "$CODEX_PERSONAL_DIR" 2>/dev/null || stat -c '%a' "$CODEX_PERSONAL_DIR")"
  if [ "$mode" != 700 ]; then
    yellow "個人用の CODEX_HOME（${CODEX_PERSONAL_DIR}）の権限が $mode です。個人の認証情報を置くので 700 にしてください（chmod 700 ${CODEX_PERSONAL_DIR}）。"
  fi
}

# 引数に reconcile を渡すと、プラグイン操作の後の再適用として動く。通常の適用と違う点は2つ。
# - 既存の settings.json を辞書として読めないとき、作り直さずに失敗する（通常の適用は conflict 判定と退避を通る）
# - settings.personal.json を作らない。CLI はこのファイルを書かないので当て直す理由が無く、
#   作り直すと利用者の編集が退避なしで消える。CLAUDE_PERSONAL_STAGED は空のままにする
prepare_claude_files() {
  local mode="${1:-}"
  CLAUDE_SETTINGS_STAGED="$(mktemp "$CLAUDE_DIR/.settings.json.setup.XXXXXX")" || return 1
  chmod 600 "$CLAUDE_SETTINGS_STAGED" || return 1
  CLAUDE_PERSONAL_STAGED=""
  if [ "$mode" != reconcile ]; then
    CLAUDE_PERSONAL_STAGED="$(mktemp "$CLAUDE_DIR/.settings.personal.json.setup.XXXXXX")" || return 1
    chmod 600 "$CLAUDE_PERSONAL_STAGED" || return 1
  fi
  SETUP_ENV_JSON="$SETUP_ENV_JSON" python3 - "$SCRIPT_DIR/settings.json.template" "$CLAUDE_DIR/settings.json" \
    "$SCRIPT_DIR/env.json.template" "$CLAUDE_SETTINGS_STAGED" \
    "$CLAUDE_PERSONAL_STAGED" "$SETUP_MERGE_ENV" "$CODEX_DIR" "$CODEX_PERSONAL_DIR" \
    "$STATE_TOOL" "$(state_path claude)" "$mode" "$SCRIPT_DIR" <<'PY'
import importlib.util
import json
import os
import sys
from pathlib import Path

(
    settings_template, settings_destination, env_template, settings_staged, personal_staged, merge_env,
    codex_home, codex_personal_home, state_tool, state_file, mode, repository,
) = sys.argv[1:]
spec = importlib.util.spec_from_file_location("setup_state", state_tool)
state_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state_module)
existing_path = Path(settings_destination)
settings = {}
loaded_existing = False
try:
    if (
        existing_path.is_file()
        and not existing_path.is_symlink()
        and existing_path.stat().st_nlink == 1
    ):
        candidate = json.loads(existing_path.read_text(encoding="utf-8"))
        if isinstance(candidate, dict):
            settings = candidate
            loaded_existing = True
except (OSError, UnicodeError, json.JSONDecodeError):
    pass
if mode == "reconcile" and not loaded_existing:
    # 空の設定から作り直すと、利用者の設定が退避なしで消える。置き換えずに止め、次回の conflict 判定に任せる
    print(f"{settings_destination} を辞書として読めないので、テンプレートを当て直しませんでした。", file=sys.stderr)
    raise SystemExit(1)
template = json.loads(Path(settings_template).read_text(encoding="utf-8"))
# テンプレートから消したキーは、前回テンプレートが書いた値のままなら消す（3-way）。
# 適用後に誰かが書き換えた値は残し、消さなかったことを知らせる
previous_template = state_module.load_state(state_file).get("templates", {}).get(settings_destination)
settings, kept_keys, removed_keys = state_module.drop_removed_template_keys(
    settings, previous_template, template
)
for key in removed_keys:
    print(f"注意: {settings_destination} の {key} は、テンプレートから消えたので消しました。", file=sys.stderr)
for key in kept_keys:
    print(
        f"注意: {settings_destination} の {key} はテンプレートから消えましたが、"
        "値が変わっているか、消すと守りが緩む設定なので残しました。不要なら手で消してください。",
        file=sys.stderr,
    )
existing_permissions = settings.get("permissions")
settings.update(template)
# permissions は丸ごと上書きしない。利用者や Claude Code が書いた defaultMode・allow などを残し、
# テンプレートの規則（機密ファイルの Read の拒否など）は足すだけにする
if isinstance(existing_permissions, dict) and "permissions" in template:
    permissions = dict(existing_permissions)
    for key, value in template["permissions"].items():
        current = permissions.get(key)
        if isinstance(value, list) and isinstance(current, list):
            permissions[key] = current + [rule for rule in value if rule not in current]
        else:
            permissions[key] = value
    settings["permissions"] = permissions
# 起動時に読み込まない rule を Claude が読めるように、rules の読み取りだけを許可する（ADR 0085）。
# 実体のパスはマシンごとに違うのでテンプレートには書けず、ここで足す
permissions = settings.setdefault("permissions", {})
allow = permissions.setdefault("allow", [])
allow.extend(rule for rule in state_module.rule_read_permissions(repository) if rule not in allow)
# mod のマーケットプレイスは、このリポジトリのフォルダそのもの（ADR 0059）。
# パスはマシンごとに違うのでテンプレートには書けず、ここで足す（ADR 0082）
local_name, local_entry = state_module.local_marketplace_entry(repository)
settings["extraKnownMarketplaces"] = {**settings.get("extraKnownMarketplaces", {}), local_name: local_entry}
env_template_document = json.loads(Path(env_template).read_text(encoding="utf-8"))
env_template_values = env_template_document["env"]
if merge_env == "true":
    configured_env = json.loads(os.environ["SETUP_ENV_JSON"])
    env_block = {
        key: configured_env.get(key, "")
        for key in env_template_values
    }
    settings.setdefault("env", {}).update(env_block)
# 子の codex が使う CODEX_HOME。個人プロファイル側と対にして、紛れ込んだ個人用の値を会社用へ戻す（ADR 0036）
settings.setdefault("env", {})["CODEX_HOME"] = codex_home
Path(settings_staged).write_text(
    json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
# reconcile では個人用を作らない（呼び出し元が一時ファイルを渡さない）
if not personal_staged:
    raise SystemExit(0)
# 個人用が会社用と同じ実体なら、存在しない番兵を書いて子の codex を止める（fail-closed、ADR 0036）
personal_codex_home = codex_personal_home
if (
    os.path.isdir(codex_personal_home)
    and os.path.isdir(codex_home)
    and os.path.realpath(codex_personal_home) == os.path.realpath(codex_home)
):
    personal_codex_home = codex_personal_home + ".SAME-AS-COMPANY-HOME"
Path(personal_staged).write_text(
    json.dumps(
        # CLAUDE_PROFILE は、このプロファイルで起動したセッションの子の claude -p が
        # 同じプロファイルで動くための目印（bin/claude-headless が読む）。会社の settings.json には入れない
        # CODEX_HOME は、同じセッションから素の codex を起動しても個人用で動かすため（ADR 0036）
        # env 以外のキー（modelPicker など個人プロファイルだけの設定）は、テンプレートの値をそのまま通す。
        # コンテナ側の生成（cw-workspace-local の claude_snapshot.py）も同じ扱いにしている（ADR 0056）
        {
            **{key: value for key, value in env_template_document.items() if key != "env"},
            "env": {
                **{key: "" for key in env_template_values},
                "CLAUDE_PROFILE": "personal",
                "CODEX_HOME": personal_codex_home,
            },
        },
        ensure_ascii=False,
        indent=2,
    ) + "\n",
    encoding="utf-8",
)
PY
}

commit_claude_files() {
  local state_file="$1" settings_snapshot="$2" personal_snapshot="$3"
  python3 - "$CLAUDE_SETTINGS_STAGED" "$CLAUDE_DIR/settings.json" \
    "$CLAUDE_PERSONAL_STAGED" "$CLAUDE_DIR/settings.personal.json" \
    "$STATE_TOOL" "$state_file" "$settings_snapshot" "$personal_snapshot" \
    "$SCRIPT_DIR/settings.json.template" "$CLAUDE_DIR" "$HOME" <<'PY'
import importlib.util
import json
import sys
from pathlib import Path

settings_staged, settings_destination, personal_staged, personal_destination, tool, state_path, settings_snapshot, personal_snapshot, settings_template, host_root, home = sys.argv[1:]
spec = importlib.util.spec_from_file_location("setup_state", tool)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
# settings.json は記録から変わっていても置き換える（ADR 0082）。テンプレートのキー（hooks など）に
# 足された中身や壊れた JSON は置き換えで消えるので、写しを残す。reconcile は setup 自身の CLI が書いた分なので残さない
if personal_staged:
    backup = module.backup_changed_generated_file(
        settings_destination, module.load_state(state_path)["generated"].get(settings_destination),
        host_root, home,
    )
    if backup:
        print(f"注意: {settings_destination} が前回の setup から変わっていたので、{backup} に写しを残しました。", file=sys.stderr)
module.install_generated_file(
    settings_staged,
    settings_destination,
    json.loads(settings_snapshot),
)
# 個人用の一時ファイルが無い（reconcile）ときは、配置もハッシュの記録もしない。
# 前回記録した状態を残し、その後の編集は次回の conflict 判定に任せる
if personal_staged:
    module.install_generated_file(
        personal_staged,
        personal_destination,
        json.loads(personal_snapshot),
    )
state = module.load_state(state_path)
state["generated"][settings_destination] = module.sha256_file(settings_destination)
if personal_staged:
    state["generated"][personal_destination] = module.sha256_file(personal_destination)
# 次回、テンプレートから消したキーを判定する基準（base）として残す
state.setdefault("templates", {})[settings_destination] = json.loads(
    Path(settings_template).read_text(encoding="utf-8")
)
module.save_state(state_path, state)
PY
  # `||` の左辺から呼ばれると set -e が効かないので、失敗は自分で返す。
  # 失敗したときは STAGED を空にせず、EXIT の trap に残った一時ファイルを消させる
  local status=$?
  [ "$status" -eq 0 ] || return "$status"
  CLAUDE_SETTINGS_STAGED=""
  CLAUDE_PERSONAL_STAGED=""
}

target_snapshot_for_destination() {
  local destination="$1" index
  for index in "${!TARGET_DESTINATIONS[@]}"; do
    if [ "${TARGET_DESTINATIONS[$index]}" = "$destination" ]; then
      printf '%s' "${TARGET_SNAPSHOTS[$index]}"
      return
    fi
  done
  red "target snapshot が見つかりません: $destination"
  return 1
}

initialize_submodules() {
  [ -f "$SCRIPT_DIR/.gitmodules" ] || return
  git -C "$SCRIPT_DIR" submodule update --init --recursive || return 1
}

setup_git_hooks() {
  local hooks_dir='.githooks'
  local patterns_local="$SCRIPT_DIR/$hooks_dir/patterns-local.txt"
  local patterns_example="$SCRIPT_DIR/$hooks_dir/patterns-local.txt.example"
  git -C "$SCRIPT_DIR" config core.hooksPath "$hooks_dir" || return 1
  if [ ! -f "$patterns_local" ]; then
    cp "$patterns_example" "$patterns_local" || return 1
  fi
}

# rules/persona.md は追跡しない生成物。新しくcloneした環境でもペルソナが抜けないよう、無ければ既定の版を作る
setup_persona() {
  "$SCRIPT_DIR/bin/persona" --ensure || return 1
}

# エイリアスの値は alias の一覧とシェルの写しに残るので、秘密らしい値を直接書いたものを知らせる。
# エラーの出力は、値を含みうるので捨てる
warn_alias_secrets() {
  local report line
  if ! report="$(python3 "$SCRIPT_DIR/bin/find-alias-secrets.py" 2>/dev/null)"; then
    yellow '秘密らしい値を書いたエイリアスがあるかを調べられませんでした。'
    return 0
  fi
  while IFS= read -r line; do
    [ -z "$line" ] || yellow "$line"
  done <<<"$report"
}

print_claude_path_guidance() {
  case ":$PATH:" in
    *":$CLAUDE_DIR/bin:"*) green "$CLAUDE_DIR/bin は PATH に含まれています" ;;
    *) yellow "$CLAUDE_DIR/bin が PATH にありません。~/.zshrc に export PATH=\"\\$HOME/.claude/bin:\\$PATH\" を追加してください。" ;;
  esac
}

migrate_codex_agents_link() {
  local index="$1"
  python3 - "$STATE_TOOL" "$SCRIPT_DIR/CLAUDE.md" "${TARGET_SOURCES[$index]}" \
    "${TARGET_DESTINATIONS[$index]}" "${TARGET_SNAPSHOTS[$index]}" <<'PY'
import ctypes
import importlib.util
import json
import os
import sys
import tempfile
from contextlib import suppress
from pathlib import Path


def exchange_paths(staged, destination):
    """同じファイルシステムの2つの名前を、どちらのエントリも消さずに交換する。"""
    libc = ctypes.CDLL(None, use_errno=True)
    staged_bytes, destination_bytes = os.fsencode(staged), os.fsencode(destination)
    if sys.platform == "darwin":
        rename_swap = 0x00000002
        result = libc.renamex_np(staged_bytes, destination_bytes, rename_swap)
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        at_fdcwd, rename_exchange = -100, 2
        result = libc.renameat2(at_fdcwd, staged_bytes, at_fdcwd, destination_bytes, rename_exchange)
    else:
        raise OSError("この実行環境ではファイル名をアトミックに交換できません")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


state_tool, old_source, source, destination, expected = sys.argv[1:]
destination = Path(destination)
expected = json.loads(expected)
spec = importlib.util.spec_from_file_location("setup_state", state_tool)
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)

try:
    temporary = Path(tempfile.mkdtemp(prefix=".AGENTS.md.setup-", dir=destination.parent))
    staged = temporary / destination.name
    try:
        staged.symlink_to(source)
        current = state.snapshot_path(destination)
        if current != expected or current.get("target") != old_source:
            raise OSError(f"target changed after preflight: {destination}")
        exchange_paths(staged, destination)
    except OSError:
        # 交換の前、またはファイルシステムが交換を拒否した場合は、新リンクだけを片付ける。
        with suppress(OSError):
            staged.unlink(missing_ok=True)
            temporary.rmdir()
        raise
    # 交換の直前に別のプロセスが保存したファイルを消さない。
    # 交換以降に中断しても、交換前のエントリは一時ディレクトリに残る。
    if state.snapshot_path(staged) != expected:
        raise OSError(f"移行の直前に {destination} が変更されました。変更したファイルの保存先: {staged}")
    staged.unlink()
    temporary.rmdir()
except OSError as error:
    print(f"エラー: 旧 AGENTS.md の移行に失敗しました: {error}", file=sys.stderr)
    raise SystemExit(1) from None
print(f"migrated: {destination} -> {source}")
PY
}

# 旧 AGENTS.md を移行した後、通常のリンクを apply_links で適用する（ADR 0030）。
apply_targets() {
  local index
  local -a arguments=()
  for index in "${!TARGET_SOURCES[@]}"; do
    [ "${TARGET_GENERATED[$index]}" = false ] || continue
    if [ "${TARGET_CLASSIFICATIONS[$index]}" = migrate ]; then
      migrate_codex_agents_link "$index" || return 1
      continue
    fi
    arguments+=("${TARGET_SOURCES[$index]}" "${TARGET_DESTINATIONS[$index]}" \
      "${TARGET_SNAPSHOTS[$index]}")
  done
  if [ "${#arguments[@]}" -gt 0 ]; then
    python3 "$STATE_TOOL" apply-links -- "${arguments[@]}" || return 1
  fi
  if selected_claude; then
    commit_claude_files \
      "$(state_path claude)" \
      "$(target_snapshot_for_destination "$CLAUDE_DIR/settings.json")" \
      "$(target_snapshot_for_destination "$CLAUDE_DIR/settings.personal.json")"
  fi
}

record_failure() { FAILURES+=("$1"); }

# 有効にする plugin ごとに「install<TAB>id」か「installed<TAB>id」を出す。一覧を取れなければ 1 を返す。
# 照会（claude plugin list）だけで、導入はしない。dry-run と本番で同じ判定を使う
claude_plugin_plan() {
  command -v claude >/dev/null 2>&1 || return 1
  local installed
  installed="$(claude plugin list --json)" || return 1
  python3 -c '
import json
import sys

try:
    plugins = json.load(sys.stdin)
except ValueError:
    raise SystemExit(1)
if not isinstance(plugins, list) or not all(
    isinstance(plugin, dict) and isinstance(plugin.get("id"), str)
    for plugin in plugins
):
    raise SystemExit(1)
installed = {plugin["id"] for plugin in plugins}
with open(sys.argv[1], encoding="utf-8") as template_file:
    wanted = json.load(template_file).get("enabledPlugins", {})
for plugin_id, enabled in wanted.items():
    if plugin_id and enabled:
        action = "installed" if plugin_id in installed else "install"
        print(f"{action}\t{plugin_id}")
' "$SCRIPT_DIR/settings.json.template" <<< "$installed" || return 1
}

# 導入予定（claude_plugin_plan の出力）を標準入力で受け、導入するプラグインがある
# extraKnownMarketplaces のマーケットプレイスごとに「名前<TAB>source」を出す。
# 宣言はセッション開始後にしか取得されないので、非対話の install の前に足す必要がある
claude_marketplace_plan() {
  # dry-run でも呼ぶので、読み込んだ setup-state.py のバイトコードをリポジトリに書かない（-B）
  python3 -B -c '
import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("setup_state", sys.argv[2])
state_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state_module)
with open(sys.argv[1], encoding="utf-8") as template_file:
    marketplaces = json.load(template_file).get("extraKnownMarketplaces", {})
# mod のマーケットプレイス（このリポジトリのフォルダ）も、テンプレートの宣言と同じく導入の前に足す
local_name, local_entry = state_module.local_marketplace_entry(sys.argv[3])
marketplaces = {**marketplaces, local_name: local_entry}
needed = set()
for line in sys.stdin:
    action, _, plugin_id = line.rstrip("\n").partition("\t")
    if action == "install":
        needed.add(plugin_id.rpartition("@")[2])
for name, entry in marketplaces.items():
    if name not in needed:
        continue
    source = entry["source"]
    location = {"github": "repo", "git": "url", "directory": "path"}[source["source"]]
    print(f"{name}\t{source[location]}")
' "$SCRIPT_DIR/settings.json.template" "$STATE_TOOL" "$SCRIPT_DIR"
}

setup_claude_plugins() {
  local plan marketplaces action plugin_id name source failed_marketplaces=" "
  plan="$(claude_plugin_plan)" || {
    record_failure 'host=claude plugin=all operation=list retry: claude plugin list --json'
    return
  }
  marketplaces="$(claude_marketplace_plan <<< "$plan")" || {
    record_failure 'host=claude marketplace=all operation=plan retry: bash setup.sh --claude'
    return
  }
  while IFS=$'\t' read -r name source; do
    [ -n "$name" ] || continue
    CLAUDE_PLUGIN_CLI_WROTE=true
    if ! claude plugin marketplace add "$source" >/dev/null 2>&1; then
      record_failure "host=claude marketplace=$name operation=add retry: claude plugin marketplace add $source"
      failed_marketplaces="$failed_marketplaces$name "
    fi
  done <<< "$marketplaces"
  while IFS=$'\t' read -r action plugin_id; do
    [ "$action" = install ] || continue
    # マーケットプレイスを足せなかったプラグインは、同じ原因の失敗を重ねて報告しない
    case "$failed_marketplaces" in *" ${plugin_id##*@} "*) continue ;; esac
    CLAUDE_PLUGIN_CLI_WROTE=true
    if ! claude plugin install "$plugin_id" >/dev/null 2>&1; then
      record_failure "host=claude plugin=$plugin_id operation=install retry: claude plugin install $plugin_id"
    fi
  done <<< "$plan"
}

# preflight までの読み取りだけで分かることを表示する。plugin一覧の照会のほかは、何も実行しない
report_dry_run() {
  local index parent plan marketplaces action plugin_id name source
  for index in "${!TARGET_DESTINATIONS[@]}"; do
    printf '%s: host=%s destination=%s source=%s\n' "${TARGET_CLASSIFICATIONS[$index]}" \
      "${TARGET_HOSTS[$index]}" "${TARGET_DESTINATIONS[$index]}" "${TARGET_SOURCES[$index]}"
  done
  for parent in ${PENDING_SKILL_PARENTS[@]+"${PENDING_SKILL_PARENTS[@]}"}; do
    printf 'migrate: skills parent=%s\n' "$parent"
  done
  if [ "${#CONFLICT_DESTINATIONS[@]}" -gt 0 ] && [ "$REPLACE_CONFLICTS" = false ]; then
    yellow 'conflict があるので、--replace-conflicts なしの実行は何も変えずに止まります。'
  fi
  if selected_claude; then
    # 導入予定が分からないことを「導入するものは無い」に畳まない
    plan="$(claude_plugin_plan)" || {
      red 'plugin の導入予定を確かめられませんでした。retry: claude plugin list --json'
      return 1
    }
    marketplaces="$(claude_marketplace_plan <<< "$plan")" || {
      red 'マーケットプレイスの追加予定を確かめられませんでした。'
      return 1
    }
    while IFS=$'\t' read -r name source; do
      [ -n "$name" ] || continue
      printf 'marketplace add: host=claude marketplace=%s source=%s\n' "$name" "$source"
    done <<< "$marketplaces"
    while IFS=$'\t' read -r action plugin_id; do
      [ -n "$plugin_id" ] || continue
      printf 'plugin %s: host=claude plugin=%s\n' "$action" "$plugin_id"
    done <<< "$plan"
  fi
  if selected_codex; then
    printf 'codex config: %s のSSH署名とサブエージェント既定値を更新しうる\n' "$CODEX_DIR/config.toml"
  fi
  printf 'git: submodule の初期化と core.hooksPath の設定を行う\n'
  [ -e "$SCRIPT_DIR/rules/persona.md" ] || printf 'persona: rules/persona.md が無いので既定の版を作る\n'
}

# 監査ツールは exit 1 で違反、exit 2 で監査自体の失敗を返す。
# 違反は setup の失敗ではないので、FAILURES とは別に報告する。
audit_codex_plugins() {
  local output status=0
  output="$(python3 "$SCRIPT_DIR/bin/audit-codex-plugins.py")" || status=$?
  case "$status" in
    0) [ -n "$output" ] && printf '%s\n' "$output" ;;
    1) while IFS= read -r plugin_id; do
         [ -n "$plugin_id" ] && POLICY_VIOLATIONS+=("$plugin_id")
       done <<< "$output" ;;
    *) record_failure "host=codex plugin=all operation=audit retry: python3 $SCRIPT_DIR/bin/audit-codex-plugins.py" ;;
  esac
}

setup_codex_signing() {
  local signing_status
  if python3 "$SCRIPT_DIR/bin/configure_codex_signing.py" "$CODEX_DIR/config.toml"; then
    yellow 'Codexの新しいセッションへBitwarden SSH署名設定を反映するため、既存セッションを再起動してください。'
    return
  else
    signing_status=$?
  fi
  if [ "$signing_status" -eq 10 ]; then
    return
  fi
  record_failure 'host=codex signing operation=configure retry: python3 bin/configure_codex_signing.py'
}

setup_codex_agent_defaults() {
  if python3 "$SCRIPT_DIR/bin/configure_codex_agent_defaults.py" "$CODEX_DIR/config.toml"; then
    yellow 'Codexのサブエージェント既定値を新しいセッションへ反映するため、既存セッションを再起動してください。'
    return
  fi
  record_failure 'host=codex agents operation=configure-defaults retry: python3 bin/configure_codex_agent_defaults.py ~/.codex/config.toml'
}

# manifest から外した skill のリンクを片付ける。消すのは、このリポジトリの skills/ を指していて
# manifest に無いリンクだけ。利用者が別の場所から張ったリンクや、実体のディレクトリには触れない。
remove_stale_skill_links() {
  local host="$1" skills_dir="$2" wanted link target
  [ -d "$skills_dir" ] || return 0
  wanted="$(read_manifest_skills "$host")" || return 1
  for link in "$skills_dir"/*; do
    [ -L "$link" ] || continue
    case $'\n'"$wanted"$'\n' in *$'\n'"${link##*/}"$'\n'*) continue ;; esac
    target="$(readlink "$link")"
    case "$target" in
      "$SCRIPT_DIR/skills/"*) ;;
      *) continue ;;
    esac
    rm "$link" || return 1
    yellow "manifest から外した skill のリンクを消しました: $link"
  done
}

validate_host_directories || exit 1
build_targets
validate_sources true || exit 1
detect_legacy_skill_parents || exit 1

preflight || exit $?
if [ "$DRY_RUN" = true ]; then
  report_dry_run || exit 1
  exit 0
fi
if [ "${#CONFLICT_DESTINATIONS[@]}" -gt 0 ]; then
  report_conflicts
  if [ "$REPLACE_CONFLICTS" = false ]; then
    exit 1
  fi
fi
if [ "$REPLACE_CONFLICTS" = true ]; then
  BACKUP_TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
  validate_backup_paths "$BACKUP_TIMESTAMP" || exit 1
fi

initialize_submodules || exit 1
validate_sources false || exit 1
setup_git_hooks || exit 1
setup_persona || exit 1

# 競合の判定を通った後で移行する。以降の再検査は、移行後の実際の配置を見る。
migrate_legacy_skill_parents || exit 1

# homeへの適用直前に再検査し、最初の検査後に生じた競合も部分適用前に止める。
preflight || { red 'apply直前の再preflightに失敗しました'; exit 1; }
if [ "${#CONFLICT_DESTINATIONS[@]}" -gt 0 ]; then
  if [ "$REPLACE_CONFLICTS" = false ]; then
    report_conflicts
    exit 1
  fi
  validate_backup_paths "$BACKUP_TIMESTAMP" || exit 1
fi
snapshot_targets || exit 1
if selected_claude; then
  prepare_claude_files || exit 1
fi
validate_target_snapshots || exit 1
if [ "${#CONFLICT_DESTINATIONS[@]}" -gt 0 ]; then
  backup_conflicts "$BACKUP_TIMESTAMP" || exit 1
fi
apply_targets
if selected_claude; then
  remove_stale_skill_links claude "$CLAUDE_DIR/skills" \
    || record_failure "host=claude skills operation=remove-stale-links retry: bash setup.sh --claude"
fi
if selected_codex; then
  remove_stale_skill_links codex "$AGENTS_DIR/skills" \
    || record_failure "host=codex skills operation=remove-stale-links retry: bash setup.sh --codex"
fi

if selected_claude; then
  setup_claude_plugins
  # plugin の CLI は user の settings.json を自分の形で書き直す（marketplace add は autoUpdate を落とす）。
  # 記録した後の書き換えが次回の conflict にならないよう、settings.json だけ、今の中身にテンプレートを当て直して記録し直す。
  # settings.personal.json は CLI が書かないので触らない（その間の利用者の編集は、次回の conflict 判定に残す）
  if [ "$CLAUDE_PLUGIN_CLI_WROTE" = true ]; then
    { snapshot_targets && prepare_claude_files reconcile && validate_target_snapshots \
      && commit_claude_files \
        "$(state_path claude)" \
        "$(target_snapshot_for_destination "$CLAUDE_DIR/settings.json")" \
        "$(target_snapshot_for_destination "$CLAUDE_DIR/settings.personal.json")"; } \
      || record_failure 'host=claude settings operation=reconcile-after-plugins retry: bash setup.sh --claude'
  fi
fi
if selected_codex; then
  setup_codex_signing
  setup_codex_agent_defaults
  audit_codex_plugins
  yellow 'Codex hooks を配置しました。trust state は変更していません。/hooks で review して承認してください。'
  if selected_codex_personal; then
    yellow "個人用の $CODEX_PERSONAL_DIR でも、cxp で起動して /hooks の承認が要ります。未承認だと危険コマンドのガードも黙ってスキップされます。"
  fi
  if [ -e "$CODEX_DIR/personal.config.toml" ]; then
    yellow "$CODEX_DIR/personal.config.toml は使わなくなりました（ADR 0026）。個人用の設定は $CODEX_PERSONAL_DIR に移し、このファイルは退避してください。"
  fi
  if ! selected_codex_personal; then
    yellow "個人用の $CODEX_PERSONAL_DIR が無いため、個人用への配布を飛ばしました（ADR 0026）。"
  fi
fi
if selected_claude; then
  check_personal_codex_home
  warn_alias_secrets
  print_claude_path_guidance
fi

if [ "${#POLICY_VIOLATIONS[@]}" -gt 0 ]; then
  red 'Codex plugin policy violations:'
  printf '  %s\n' "${POLICY_VIOLATIONS[@]}" >&2
  printf '  %s\n' "~/.codex/config.toml で該当 plugin を enabled = false にしてください。" >&2
fi
if [ "${#FAILURES[@]}" -gt 0 ]; then
  red 'setup completed with failures:'
  printf '  %s\n' "${FAILURES[@]}" >&2
  exit 1
fi
if [ "${#POLICY_VIOLATIONS[@]}" -gt 0 ]; then
  exit 1
fi

green 'setup completed'
