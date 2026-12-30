#!/bin/bash
# テストを実行する。既定はsetup.shを実際に実行する遅いテストを除き、並列で流す。
# 並列化にはuvの一時環境でpytest-xdistを使い、システムやdotfilesへは何も入れない（ADR 0029）。

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# 1件ごとにsetup.shを実行し、全体の実行時間の大半を占めるテスト
SLOW_FILES=(tests/test_setup_cli.py tests/test_setup_preflight.py)
PYTEST_DEPS=(--with "pytest==9.1.1" --with "pytest-xdist==3.8.0")
INCLUDE_SLOW=false
DRY_RUN=false

usage() {
  echo "Usage: bash tests/run.sh [--all] [--dry-run]" >&2
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --all) INCLUDE_SLOW=true ;;
    --dry-run) DRY_RUN=true ;;
    *) usage; exit 2 ;;
  esac
  shift
done

is_slow() {
  local file="$1" slow
  for slow in "${SLOW_FILES[@]}"; do
    [ "$file" = "$slow" ] && return 0
  done
  return 1
}

cd "$ROOT"

# pytestはサブディレクトリのfixtureまで集めるので、unittest discoverと同じく直下のtest_*.pyだけを渡す
FILES=()
for file in tests/test_*.py; do
  if [ "$INCLUDE_SLOW" = false ] && is_slow "$file"; then
    continue
  fi
  FILES+=("$file")
done

if command -v uv >/dev/null 2>&1; then
  COMMAND=(uv run --no-project --python python3 "${PYTEST_DEPS[@]}"
    python3 -m pytest -n auto -p no:cacheprovider -q -W error::ResourceWarning "${FILES[@]}")
else
  echo "注意: uv が見つからないため、並列化せずに unittest で順に実行します。" >&2
  MODULES=()
  for file in "${FILES[@]}"; do
    module="${file%.py}"
    MODULES+=("${module//\//.}")
  done
  COMMAND=(python3 -W error::ResourceWarning -m unittest "${MODULES[@]}")
fi

if [ "$DRY_RUN" = true ]; then
  echo "${COMMAND[*]}"
  exit 0
fi

# 失敗したときの出力を残す数。古いものから消す
KEPT_FAILURE_LOGS=20

# 引数のコマンドを流し、失敗したら出力をファイルに残す。たまにしか落ちないテストの原因を、後から調べるため。
# worktreeを消しても残るように、本体と共有する .git の下に置く。
# ログを残せなくても、テストの終了コードは変えない
run_keeping_failure_log() {
  local dir running log codes
  dir="$(git rev-parse --git-common-dir)/test-failures"
  # 実行中は別の拡張子にする。.log だと、ほかの実行の整理で消えうる
  running="$dir/$(date +%Y%m%d-%H%M%S)-$$.running"
  if ! { mkdir -p "$dir" && touch "$running"; } 2>/dev/null; then
    echo "注意: $dir に書けないため、失敗してもログを残せない。" >&2
    "$@" 2>&1
    return
  fi
  "$@" 2>&1 | tee "$running"
  codes=("${PIPESTATUS[@]}")
  if [ "${codes[1]}" -ne 0 ]; then
    echo "注意: ログを最後まで書けなかった。" >&2
  fi
  if [ "${codes[0]}" -eq 0 ]; then
    rm -f "$running"
    return 0
  fi
  log="${running%.running}.log"
  if mv "$running" "$log"; then
    echo "失敗したテストの出力を残した: $log" >&2
  fi
  # shellcheck disable=SC2012 # 名前は上の行で作った形だけなので、ls の出力を行で扱える
  ls -t "$dir"/*.log | tail -n "+$((KEPT_FAILURE_LOGS + 1))" | while IFS= read -r old; do
    rm -f "$old"
  done
  # 中断した実行が残した .running を消す。1日を超えて動く実行は無いとみなす
  find "$dir" -name '*.running' -mtime +1 -exec rm -f {} +
  return "${codes[0]}"
}

if [ "$INCLUDE_SLOW" = false ]; then
  STATUS=0
  run_keeping_failure_log "${COMMAND[@]}" || STATUS=$?
  exit "$STATUS"
fi

# PR作成時のhook（hooks/require-full-tests-before-pr.py）が、このファイル名と目印を見る
TESTS_ALL_PASSED_STAMP="tests-all-passed"

# 追跡中のファイルに未コミットの変更が無ければHEADを返す。あれば何も返さない
clean_head() {
  git diff --quiet HEAD -- 2>/dev/null || return 0
  git rev-parse HEAD 2>/dev/null || true
}

# 失敗か中断で終わったら、前の記録も使わせない。残すと、文書だけの変更で失敗しても、フックが前の記録を認めてしまう
rm -f "$(git rev-parse --git-path "$TESTS_ALL_PASSED_STAMP")"

# 文書だけの変更では流し直しを求めないので、テストがどの文書を読むかを見張る（ADR 0081）
SCOPE_FILE="tests/full-run-scope.json"
WATCH_LOG=""
if [ -f "$SCOPE_FILE" ]; then
  WATCH_DIRS="$(python3 tests/read_watch/report.py dirs "$ROOT")"
  WATCH_LOG="$(mktemp)"
  trap 'rm -f "$WATCH_LOG"' EXIT
  COMMAND=(env "PYTHONPATH=$ROOT/tests/read_watch${PYTHONPATH:+:$PYTHONPATH}"
    "DOC_READ_WATCH_DIRS=$WATCH_DIRS" "DOC_READ_WATCH_LOG=$WATCH_LOG" "${COMMAND[@]}")
fi

STARTED_AT="$(clean_head)"
STATUS=0
run_keeping_failure_log "${COMMAND[@]}" || STATUS=$?
if [ "$STATUS" -ne 0 ]; then
  exit "$STATUS"
fi
if [ -n "$WATCH_LOG" ]; then
  python3 tests/read_watch/report.py check "$ROOT" "$WATCH_LOG"
fi

if [ -n "$STARTED_AT" ] && [ "$(clean_head)" = "$STARTED_AT" ]; then
  echo "$STARTED_AT" > "$(git rev-parse --git-path "$TESTS_ALL_PASSED_STAMP")"
  echo "全件の通過を記録した: $STARTED_AT" >&2
else
  echo "注意: 未コミットの変更があったか、実行中にHEADが変わったため、全件の通過は記録しない。" >&2
fi
