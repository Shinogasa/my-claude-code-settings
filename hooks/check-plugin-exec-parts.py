#!/usr/bin/env python3
"""cursor-plugins のプラグインに、コードを動かす部品が増えていないかを見張る Claude Code フック（SessionStart の startup）。

pstack などの cursor-plugins のプラグインは、自動更新で上流の変更が審査なしに入る。
skills と agents の文面の変化は受け入れるが、このマシンでコードを動かす部品（フック・モニタ・MCP サーバー・
LSP サーバー・bin/・mod・workflow・Markdown に埋め込まれたコマンド）が足されたときは気づきたい。そこで、キャッシュの今入っている版の部品を、
確かめ済みの記録（STATE_FILE）と比べ、記録に無い部品があれば警告する。
警告は、--accept で印を付けるまで、セッションを始めるたびに出る。

このフックは見張るだけで、プラグインの動きは変えない。警告してもセッションは止めない（終了コードは常に0）。
確かめられなかったとき（置き場所が無い、見る版が無い、plugin.json や記録が読めない）は、問題なしに含めず警告する。
cursor-plugins が入っていないと見分けられたときだけ、何も出さない。

使い方:
  check-plugin-exec-parts.py            見張る（入力は SessionStart の JSON）
  check-plugin-exec-parts.py --accept   今の部品で確かめ済みの記録を置き換える（中身を確かめてから打つ）

設計: docs/superpowers/specs/2026-12-11-pstack-update-watch-design.md
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

MARKETPLACE = "cursor-plugins"
PLUGINS_DIR = Path.home() / ".claude" / "plugins"
STATE_FILE = Path.home() / ".claude" / "state" / "plugin-exec-parts" / "accepted.json"
# 更新で置き換えられた古い版に Claude Code が書く印。14日後に版ごと消える
ORPHANED_MARK = ".orphaned_at"
ACCEPT_COMMAND = "python3 ~/.claude/hooks/check-plugin-exec-parts.py --accept"

# 版のディレクトリの標準の置き場所と、部品の種類。mod は hooks/hooks.json の modules が入口なので hooks で拾う
PATH_KINDS = (
    ("hooks", "hooks"),
    (".mcp.json", "mcpServers"),
    (".lsp.json", "lspServers"),
    ("monitors", "monitors"),
    ("bin", "bin"),
    ("workflows", "workflows"),
)
# plugin.json の欄と、部品の種類。experimental の下の monitors は別に見る。
# workflows の欄は既定の workflows/ の代わりに別の置き場所を指す
MANIFEST_KINDS = (
    ("hooks", "hooks"),
    ("mcpServers", "mcpServers"),
    ("lspServers", "lspServers"),
    ("monitors", "monitors"),
    ("workflows", "workflows"),
)
MANIFESTS = ("plugin.json", ".claude-plugin/plugin.json")

# skill や command の本文に埋め込まれたコマンド。読み込んだ時点で、許可の確認も PreToolUse フックも通らずに動く。
# `!` が行頭か空白の後にあるときだけ動く: https://code.claude.com/docs/en/skills#inject-dynamic-context
# 本体がどこまでを動く形とみなすかは一部しか書かれていないので、数え落とさないよう、広めに拾う
EMBEDDED_COMMAND_RE = re.compile(r"(?:^|(?<=\s))!`([^`]+)`|```!(.*?)(?:```|\Z)", re.MULTILINE | re.DOTALL)

Found = Dict[str, Dict[str, Set[str]]]


def embedded_commands(version_dir: Path) -> Tuple[Set[str], List[str]]:
    """Markdown に埋め込まれたコマンドの種類の名前と、確かめられなかった理由の一覧。

    コマンドごとに別の名前にして、確かめ済みのファイルに別のコマンドが足されても気づけるようにする。
    警告は会話にも入るので、上流が書いたコマンドの文字列は出さず、ハッシュで表す。
    skill の置き場所は plugin.json で変えられるので、場所を絞らずにすべての .md を見る。
    """
    kinds: Set[str] = set()
    problems: List[str] = []
    walk_errors: List[OSError] = []
    for folder, _, names in os.walk(version_dir, onerror=walk_errors.append):
        for name in names:
            if not name.lower().endswith(".md"):
                continue
            path = Path(folder) / name
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as error:
                problems.append(f"{path} を読めない（{error}）")
                continue
            for match in EMBEDDED_COMMAND_RE.finditer(text):
                digest = hashlib.sha256((match.group(1) or match.group(2)).encode("utf-8")).hexdigest()[:12]
                kinds.add(f"埋め込みコマンド {path.relative_to(version_dir)} [{digest}]")
    problems.extend(f"{error.filename} を読めない（{error}）" for error in walk_errors)
    return kinds, problems


def parts_in(version_dir: Path) -> Tuple[Set[str], List[str]]:
    """版のディレクトリが持つ部品の種類と、確かめられなかった理由の一覧。

    Path.exists() は権限のエラーを False にして飲み込むので、名前は os.scandir で一覧して見る。
    """
    try:
        with os.scandir(version_dir) as entries:
            names = {entry.name for entry in entries}
    except OSError as error:
        return set(), [f"{version_dir} を読めない（{error}）"]
    kinds = {kind for name, kind in PATH_KINDS if name in names}
    problems: List[str] = []
    for relative in MANIFESTS:
        path = version_dir / relative
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            problems.append(f"{path} を読めない（{error}）")
            continue
        if not isinstance(manifest, dict):
            problems.append(f"{path} の形が想定と違う")
            continue
        kinds |= {kind for key, kind in MANIFEST_KINDS if key in manifest}
        experimental = manifest.get("experimental")
        if isinstance(experimental, dict) and "monitors" in experimental:
            kinds.add("monitors")
    embedded, unread = embedded_commands(version_dir)
    return kinds | embedded, problems + unread


def scan(plugins_dir: Path) -> Tuple[Found, List[str]]:
    """{プラグイン: {版のディレクトリのパス: 部品の種類}} と、確かめられなかった理由の一覧を返す。"""
    cache_root = plugins_dir / "cache"
    market = cache_root / MARKETPLACE
    if not cache_root.is_dir():
        return {}, [f"プラグインのキャッシュの置き場所 {cache_root} が無い"]
    if not market.is_dir():
        if (plugins_dir / "marketplaces" / MARKETPLACE).is_dir():
            return {}, [f"{MARKETPLACE} の clone はあるのに、キャッシュ {market} が無い"]
        return {}, []  # キャッシュも clone も無いので、入っていない
    found: Found = {}
    reasons: List[str] = []
    seen = 0
    try:
        plugin_dirs = sorted(path for path in market.iterdir() if path.is_dir())
        for plugin_dir in plugin_dirs:
            versions: Dict[str, Set[str]] = {}
            for version_dir in sorted(path for path in plugin_dir.iterdir() if path.is_dir()):
                if (version_dir / ORPHANED_MARK).exists():
                    continue
                seen += 1
                kinds, problems = parts_in(version_dir)
                versions[str(version_dir)] = kinds
                reasons.extend(f"{plugin_dir.name}: {problem}" for problem in problems)
            if versions:
                found[plugin_dir.name] = versions
    except OSError as error:
        return found, reasons + [f"{market} を読めない（{error}）"]
    if seen == 0:
        reasons.append(f"{market} に、今入っている版が1つも無い")
    return found, reasons


def load_accepted(state: Path) -> Tuple[Dict[str, Set[str]], str]:
    """確かめ済みの記録と、読めなかった理由（読めたら ""）。ファイルが無ければ空の記録。"""
    if not state.exists():
        return {}, ""
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return {}, f"確かめ済みの記録 {state} を読めない（{error}）"
    accepted = data.get("accepted") if isinstance(data, dict) else None
    if not isinstance(accepted, dict) or not all(
            isinstance(kinds, list) and all(isinstance(kind, str) for kind in kinds)
            for kinds in accepted.values()):
        return {}, f"確かめ済みの記録 {state} の形が想定と違う"
    return {plugin: set(kinds) for plugin, kinds in accepted.items()}, ""


def warning_for(new_parts: List[Tuple[str, str, str]], reasons: List[str]) -> str:
    lines = []
    if new_parts:
        lines.append(f"プラグインの見張り: {MARKETPLACE} のプラグインに、確かめ済みの記録に無い、コードを動かす部品がある。")
        for plugin, version_dir, kind in new_parts:
            lines.append(f"- {plugin} {Path(version_dir).name} の {kind}（{version_dir}）")
        lines.append(f"中身を確かめ、受け入れるなら `{ACCEPT_COMMAND}` で印を付ける（付けるまで毎回出る）。"
                     "受け入れないなら、プラグインを外す。自動更新を止めるだけでは、今入っている版に部品が残るので、この警告は続く。"
                     "外した後に「確かめられなかった」が出続けるなら、このフックも外す。")
    if reasons:
        lines.append(f"プラグインの見張り: {MARKETPLACE} のプラグインの部品を確かめられなかった。問題なしとは扱わない。")
        lines.extend(f"- 確かめられなかった: {reason}" for reason in reasons)
    return "\n".join(lines)


def emit(message: str) -> None:
    print(json.dumps({
        "systemMessage": message,
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message},
    }, ensure_ascii=False))


def accept() -> int:
    """今入っている版の部品で、確かめ済みの記録を置き換える。確かめられなければ記録を書かずに1を返す。"""
    found, reasons = scan(PLUGINS_DIR)
    if reasons:
        for reason in reasons:
            print(f"確かめられなかった: {reason}", file=sys.stderr)
        print("記録は書いていない。", file=sys.stderr)
        return 1
    if not found:
        print(f"{MARKETPLACE} のプラグインが入っていない。記録は書いていない。", file=sys.stderr)
        return 1
    previous, _ = load_accepted(STATE_FILE)
    accepted: Dict[str, Set[str]] = {}
    for plugin, versions in found.items():
        for kinds in versions.values():
            accepted.setdefault(plugin, set()).update(kinds)
    record = {plugin: sorted(kinds) for plugin, kinds in sorted(accepted.items()) if kinds}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"accepted": record}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    for plugin, kinds in record.items():
        print(f"{plugin}: {', '.join(kinds)}")
    for plugin, kinds in record.items():
        for kind in kinds:
            if kind not in previous.get(plugin, set()):
                print(f"新しく受け入れた: {plugin} の {kind}")
    print(f"確かめ済みの記録を {STATE_FILE} に書いた。")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if args == ["--accept"]:
        return accept()
    if args:
        print(f"知らない引数: {' '.join(args)}\n使い方: check-plugin-exec-parts.py [--accept]", file=sys.stderr)
        return 2
    try:
        payload = json.loads(sys.stdin.read())
    except (OSError, ValueError):
        payload = {}  # 確かめる中身は入力に依らないので、読めなくても（読み取りが OSError でも）確かめる
    if isinstance(payload, dict) and payload.get("source", "startup") != "startup":
        return 0
    found, reasons = scan(PLUGINS_DIR)
    accepted, state_reason = load_accepted(STATE_FILE)
    if state_reason:
        reasons.append(state_reason)
    new_parts = [(plugin, version_dir, kind)
                 for plugin, versions in found.items()
                 for version_dir, kinds in versions.items()
                 for kind in sorted(kinds - accepted.get(plugin, set()))]
    if new_parts or reasons:
        emit(warning_for(new_parts, reasons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
