"""設計書を会話の外の読み手に読ませるための、設計書の検出と安全な git 実行。

フックの入口ではなく、他のフックから import されるモジュール。
設計書: docs/superpowers/specs/2026-12-10-spec-outside-reader-design.md
ADR: docs/adr/0071-*.md
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Iterable, List, NamedTuple, Optional, Set, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import TranscriptError, completed_tool_use_ids, read_entries, tool_use_ids  # noqa: E402

READER_AGENT = "outside-reader"
AGENT_TOOL_NAMES = frozenset({"Agent", "Task"})
STATE_RETENTION_DAYS = 7
UNSAFE_ID_CHARS = re.compile(r"[^A-Za-z0-9_-]")
# 依頼文の中でパスの前後に来る区切り（空白・引用符・括弧・日本語の句読点）
PATH_DELIMITERS = r"\s`'\"<>()\[\]「」、。"
# .md の直後にパスの続きが無いこと。a.md.backup.md の「.b」も続きとみなし、文末の「.」だけは区切りとみなす
PATH_END = r"(?!\.?[A-Za-z0-9_\-/])"
# 依頼文の中の絶対パスらしい語。.md までで切り、助詞や句読点が空白なしで続いても取れるようにする
PATH_TOKEN = re.compile(rf"/[^{PATH_DELIMITERS}]+?\.md{PATH_END}")
CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f]")
GIT_TIMEOUT_SECONDS = 10
# jp-doc-review.py と同じ値。リポジトリの設定から起動されうるコマンドを止める
SAFE_GIT_CONFIG = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.attributesFile=/dev/null",
                   "-c", "protocol.allow=never", "-c", "core.sshCommand=false", "-c", "core.askPass=",
                   "-c", "credential.helper=")
# 差分の中身を作るサブコマンド。textconv と外部 diff を使わせない
DIFF_SUBCOMMANDS = {"diff", "log", "diff-tree"}
SPEC_DIRS = (("docs", "specs"), ("docs", "superpowers", "specs"))
# PR 作成前のセルフレビューの5項目。設計書の 11-3 の文言をそのまま使う
SELF_REVIEW_ITEMS: Tuple[str, ...] = (
    "背景・利用ケース・成功の条件だけを読んで、何のための変更かを1文で言えるか",
    "会話でしか通じない語・日付・「合意した」が残っていないか",
    "「AI の提案（未確認）」が残っていないか。理由・比べた案・失敗するケースは、実際に誰かが決めたものか",
    "判断表や手順を、実装と1回照らしたか",
    "経緯でまとめた節（「〜で合意」「見送った指摘」）が残っていないか",
)
CONFIRMED_NOTE = "（確認済みの記録と内容が同じなので、手順1の起動は不要）"

Git = Callable[..., str]


class GitError(Exception):
    """設計書を見つけるための git の操作に失敗した。"""


class SpecScan(NamedTuple):
    paths: List[str]  # realpath の絶対パス（並べ替え済み）
    unsafe: int  # 制御文字を含むため外した件数
    missing: int  # 作業ツリーに無いため外した件数


class Stage(NamedTuple):
    """PR 作成時の読み手確認の段の結果。"""
    action: str  # "deny"（止める）・"pass"（同じ呼び出しの重複なので通す）・"continue"（日本語レビューの段へ進む）
    reason: str  # deny のときの止める理由。ほかは空
    messages: List[str]  # systemMessage に出す文


def _git_env() -> dict:
    """利用者の GIT_* 環境変数を引き継がない環境。partial clone の遅延取得も止める。"""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**env, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"}


def safe_git(root: Path, *args: str, deadline: Optional[float] = None) -> str:
    """利用者が承認する前に走るので、リポジトリの設定のコマンドを起動させない。

    deadline は time.monotonic() の値。1回の timeout は min(10, 残り)。失敗・時間切れは GitError。
    """
    timeout = GIT_TIMEOUT_SECONDS
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise GitError(f"git {args[0]}: 時間切れ")
        timeout = min(timeout, remaining)
    if args[0] in DIFF_SUBCOMMANDS:
        args = (args[0], "--no-ext-diff", "--no-textconv", *args[1:])
    try:
        result = subprocess.run(["git", "-C", str(root), *SAFE_GIT_CONFIG, *args], capture_output=True, text=True,
                                timeout=timeout, env=_git_env(), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        raise GitError(f"git {' '.join(args)}: {type(error).__name__}") from error
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip() or result.returncode}")
    return result.stdout


def is_spec(relative: str) -> bool:
    """docs/specs/ か docs/superpowers/specs/ を区切りで含む .md か（README.md は除く）。"""
    parts = relative.split("/")
    name = parts[-1]
    if not name.endswith(".md") or name == "README.md":
        return False
    directories = tuple(parts[:-1])
    for spec_dir in SPEC_DIRS:
        size = len(spec_dir)
        if any(directories[i:i + size] == spec_dir for i in range(len(directories) - size + 1)):
            return True
    return False


def resolve_base(git: Git, root: Path) -> str:
    """比べる相手のref。origin/HEAD の指す先、origin/main、origin/master、main、master の順で最初にあるもの。"""
    try:
        candidates = [git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()]
    except GitError:
        candidates = []
    candidates += ["origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        try:
            git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            return ref
        except GitError:
            continue
    raise GitError(f"比べる相手のブランチを決められない（候補: {', '.join(candidates)}）")


def _split_nul(output: str) -> List[str]:
    return [item for item in output.split("\0") if item]


def _committed_additions(git: Git, root: Path, base_ref: str) -> List[str]:
    merge_base = git(root, "merge-base", base_ref, "HEAD").strip()
    return _split_nul(git(root, "diff", "--name-only", "--diff-filter=A", "--no-renames", "-z", merge_base, "HEAD"))


def _filter(root: Path, candidates: set) -> SpecScan:
    """制御文字、設計書か、作業ツリーに現存するか、の順に絞る。"""
    paths = set()
    unsafe = missing = 0
    for relative in candidates:
        if CONTROL_CHAR.search(relative):
            unsafe += 1
        elif not is_spec(relative):
            continue
        elif not (root / relative).is_file():
            missing += 1
        else:
            paths.add(os.path.realpath(root / relative))
    return SpecScan(sorted(paths), unsafe, missing)


def new_specs_at_design(git: Git, root: Path, base_ref: str) -> SpecScan:
    """設計完了時: 未追跡・ステージした追加・分岐点から HEAD までの追加の和集合。"""
    found = set(_split_nul(git(root, "ls-files", "--others", "--exclude-standard", "-z")))
    found |= set(_split_nul(git(root, "diff", "--cached", "--name-only", "--diff-filter=A", "--no-renames", "-z")))
    found |= set(_committed_additions(git, root, base_ref))
    return _filter(root, found)


def new_specs_at_pr(git: Git, root: Path, base_ref: str) -> SpecScan:
    """PR 作成時: 分岐点から HEAD までの追加だけ。"""
    return _filter(root, set(_committed_additions(git, root, base_ref)))


def state_dir() -> Path:
    override = os.environ.get("SPEC_READER_STATE_DIR")
    return Path(override) if override else Path.home() / ".claude" / "state" / "spec-reader"


def agent_definition() -> Path:
    override = os.environ.get("SPEC_READER_AGENT_DEF")
    return Path(override) if override else Path.home() / ".claude" / "agents" / f"{READER_AGENT}.md"


def session_key(payload: dict) -> str:
    """状態ファイルの名前に使うセッションIDを返す。使えない文字を含むときはハッシュにする。"""
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("入力にsession_idが無い")
    if UNSAFE_ID_CHARS.search(session_id):
        return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:32]
    return session_id


def _ensure_private_dir(path: Path) -> None:
    """設計書の情報を含みうるので、ディレクトリを0700にする。"""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def _write_private(path: Path, text: str) -> None:
    """一意な名前の一時ファイル（0600）に書いてから置き換える。"""
    _ensure_private_dir(path.parent)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else {}


def write_json(path: Path, value: dict) -> None:
    _write_private(path, json.dumps(value, ensure_ascii=False))


def content_digest(path: str) -> str:
    """ファイルの中身の SHA-256（16進）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _confirmed_dir() -> Path:
    return state_dir() / "confirmed"


def record_confirmed(paths: Iterable[str]) -> None:
    """読み手役の確認を受けた設計書の中身を、空ファイルで記録する。"""
    directory = _confirmed_dir()
    _ensure_private_dir(state_dir())
    _ensure_private_dir(directory)
    for path in paths:
        _write_private(directory / content_digest(path), "")


def is_confirmed(path: str) -> bool:
    """今の中身が記録されていて、7日を過ぎていなければ真。設計書が無い・読めないときは偽。"""
    try:
        record = _confirmed_dir() / content_digest(path)
        return record.stat().st_mtime >= time.time() - STATE_RETENTION_DAYS * 86400
    except OSError:
        return False


def _prompt_mentions(prompt: object, spec_path: str) -> bool:
    if not isinstance(prompt, str):
        return False
    # 空白を含むパスは PATH_TOKEN が途中で切るので、文字列のままでも探す。より長い別のパスの一部は数えない
    if re.search(rf"(?:^|(?<=[{PATH_DELIMITERS}])){re.escape(spec_path)}{PATH_END}", prompt):
        return True
    target = os.path.realpath(spec_path)
    return any(os.path.realpath(token) == target for token in PATH_TOKEN.findall(prompt))


def reader_completed(transcript_path: object, spec_path: str, start_offset: int = 0) -> bool:
    """会話記録の start_offset より後に、この設計書を渡して読み手役を起動し、それが最後まで終わったか。

    完了は、同期なら結果の toolUseResult.status、非同期なら終わったときの通知の status が completed のとき。
    利用上限・権限の拒否・中断で終わらなかった起動（killed・failed、通知の無い非同期の起動）は数えない。
    起動と完了は同じ start_offset から読む。読めなければ TranscriptError。
    """
    entries = read_entries(transcript_path if isinstance(transcript_path, str) else None, start_offset)
    launched = {tool_use_id for tool_use_id, name, tool_input in tool_use_ids(entries)
                if name in AGENT_TOOL_NAMES and tool_input.get("subagent_type") == READER_AGENT
                and _prompt_mentions(tool_input.get("prompt"), spec_path)}
    return bool(launched & completed_tool_use_ids(entries))


def _design_stops_file(key: str) -> Path:
    return state_dir() / f"{key}.design-stops.json"


def design_stopped(key: str, path: str) -> bool:
    paths = read_json(_design_stops_file(key)).get("paths")
    return isinstance(paths, list) and path in paths


def mark_design_stopped(key: str, paths: Iterable[str]) -> None:
    """設計完了時に止めた設計書を、セッションごとに記録する。同じ組の2回目は通すため。"""
    file = _design_stops_file(key)
    current = read_json(file).get("paths")
    stopped = list(current) if isinstance(current, list) else []
    stopped += [path for path in paths if path not in stopped]
    write_json(file, {"paths": stopped})


def _remove_older_files(directory: Path, limit: float) -> None:
    if not directory.is_dir():
        return
    for entry in directory.iterdir():
        try:
            if entry.is_file() and entry.stat().st_mtime < limit:
                entry.unlink()
        except FileNotFoundError:
            continue  # 並行して動いた別のフックが先に消した


def cleanup_old_state() -> None:
    """状態ディレクトリと確認済みの記録から、7日を過ぎたファイルを消す。"""
    limit = time.time() - STATE_RETENTION_DAYS * 86400
    for directory in (state_dir(), _confirmed_dir()):
        _remove_older_files(directory, limit)


def _transcript_size(payload: dict) -> Optional[int]:
    """会話記録の今の大きさ。分からないときは None。"""
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not path:
        return None
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def _pr_stops_file(key: str) -> Path:
    return state_dir() / f"{key}.pr-stops.json"


# 状態ファイルの読み書きの失敗（壊れた JSON は ValueError、権限や容量は OSError）
STATE_ERRORS = (OSError, ValueError)


def _stops_unusable(file: Path, error: Exception, messages: List[str]) -> Stage:
    """止めた記録を読み書きできないときは、検査できなかったことを通過に畳まず、消せば戻るパスを示して止める。"""
    return Stage("deny", f"PR 作成時の読み手確認の段の記録 {file} を読み書きできなかったので、このPRはまだ作っていない"
                         f"（{type(error).__name__}: {error}）。ファイルが壊れているなら、消してからもう一度 gh pr create を実行して"
                         "（読み手確認の段からやり直しになる）。", messages)


def _names(paths: Iterable[str]) -> str:
    return "、".join(Path(path).name for path in paths)


def _excluded_messages(scan: SpecScan) -> List[str]:
    messages = []
    if scan.unsafe:
        messages.append(f"制御文字を含むパスの{scan.unsafe}件は、設計書の読み手確認の対象から外した。名前を確かめてほしい")
    if scan.missing:
        messages.append(f"作業ツリーに無い設計書の{scan.missing}件は、読み手確認の対象から外した")
    return messages


def pr_reason(paths: List[str], confirmed: Set[str]) -> str:
    """読み手確認の段で止める理由。設計書の 11-2 の4つの手順を、この順に番号を付けて書く。"""
    lines = [
        "新しい設計書を含むPRを作る前に、会話の外の読み手による確認（読み手確認）が要る。このPRはまだ作っていない。",
        "対象の設計書:",
        *(f"- {path}{CONFIRMED_NOTE if path in confirmed else ''}" for path in paths),
        "次の順で進め、途中を飛ばさない。",
        f"1. 設計書ごとに、Agent ツールで subagent_type を {READER_AGENT} にして起動し、完了させる。依頼文には設計書の絶対パスだけを書く。"
        "バックグラウンドで起動したときは、完了の通知が届くまで次へ進まない。確認済みの記録と内容が同じと添えた設計書は省く。",
        "2. 読み手役の指摘のうち、出どころ（会話・コード・計測・既存の文書）のあるものは直し、元 → 後をユーザーに見せる。"
        "出どころの無いもの（誰も決めていない理由・比べた案・失敗するケース）は書かずにユーザーに問い、"
        "答えを設計書に入れるか「未決のこと」へ移す。",
        "3. 確定した設計書を実装と照らしたうえで、次の5項目をユーザーに見せ、AskUserQuestion で確かめ、回答があるまで進まない。",
        *(f"   - {item}" for item in SELF_REVIEW_ITEMS),
        "4. 直したらコミットしてpushし、もう一度 gh pr create を実行する。2回目は読み手確認の段では止めない"
        "（日本語の文書があれば、日本語レビューの段で1回止まる）。",
    ]
    return "\n".join(lines)


def _incomplete_messages(payload: dict, entry: dict) -> List[str]:
    """止めた後の初めての呼び出しで、確認済みでない設計書について、止めた時点より後に読み手役を起動して完了したかを確かめる。

    止めた時点で「起動は不要」と伝えた設計書は、その後にセルフレビューで直して中身が変わっていても、確かめる対象から外す。
    """
    paths = entry.get("paths")
    recorded = entry.get("confirmed")
    confirmed = {path for path in recorded if isinstance(path, str)} if isinstance(recorded, list) else set()
    offset = entry.get("transcript_offset")
    start = offset if isinstance(offset, int) else 0
    try:
        missing = [path for path in (paths if isinstance(paths, list) else [])
                   if isinstance(path, str) and path not in confirmed and not is_confirmed(path)
                   and not reader_completed(payload.get("transcript_path"), path, start_offset=start)]
    except TranscriptError as error:
        return [f"{READER_AGENT} の起動が完了したかを確認できないまま、読み手確認の段を通した（{error}）"]
    if not missing:
        return []
    return [f"{READER_AGENT} の起動が完了しないまま、読み手確認の段を通した。読み手確認が完了していない設計書: {_names(missing)}"]


def pr_stage(key: str, payload: dict, root: Path, base_ref: str, state_id: str, git: Git) -> Stage:
    """PR 作成時の読み手確認の段。日本語レビューの段の前に、セッション・リポジトリ・ブランチ（state_id）ごとに1回だけ止める。

    git の失敗は呼び出し元の git が投げる例外のまま返す。止めた記録は state_dir()/<key>.pr-stops.json に持ち、
    読み書きできなければ通さずに、消せば戻るそのパスを示して止める。
    """
    cleanup_old_state()
    scan = new_specs_at_pr(git, root, base_ref)
    messages = _excluded_messages(scan)
    if not scan.paths:
        return Stage("continue", "", messages)
    file = _pr_stops_file(key)
    try:
        stops = read_json(file)
    except STATE_ERRORS as error:
        return _stops_unusable(file, error, messages)
    entry = stops.get(state_id)
    size = _transcript_size(payload)
    if isinstance(entry, dict):
        # 止めた記録は消さずに残し、以降は通す。1回のBashでフックが2回呼ばれる環境があるので、
        # 会話記録が止めた時点から伸びていなければ同じ呼び出しの重複とみなし、日本語レビューの段を消費せずに通す
        offset = entry.get("transcript_offset")
        if isinstance(offset, int) and offset == size:
            return Stage("pass", "", [])
        if not entry.get("reported"):
            try:
                write_json(file, {**stops, state_id: {**entry, "reported": True}})
            except STATE_ERRORS as error:
                return _stops_unusable(file, error, messages)
            messages += _incomplete_messages(payload, entry)
        return Stage("continue", "", messages)
    if payload.get("agent_type"):
        return Stage("continue", "", messages + [
            f"サブエージェントは {READER_AGENT} を起動できないので、読み手確認の段では止めない。"
            f"次の設計書は、読み手確認をしないままPRになる: {_names(scan.paths)}"])
    if not agent_definition().is_file():
        return Stage("continue", "", messages + [
            f"{READER_AGENT} の定義が見つからない（{agent_definition()}）ので、設計書の読み手確認を省略した。"
            f"setup.sh を実行したかと、{READER_AGENT} の定義を含むブランチを開いているかを確かめてほしい。"])
    confirmed = {path for path in scan.paths if is_confirmed(path)}
    # 大きさが分からないか0の会話記録では null で残す。読めない会話記録で 0 == 0 を重複と取り違えないため
    offset = size if isinstance(size, int) and size > 0 else None
    try:
        write_json(file, {**stops, state_id: {"paths": scan.paths, "confirmed": sorted(confirmed), "transcript_offset": offset}})
    except STATE_ERRORS as error:
        return _stops_unusable(file, error, messages)
    return Stage("deny", pr_reason(scan.paths, confirmed), messages)


# 設計完了時のフック（spec-reader-gate.py）が使う値と文面
# 実測（Task 1）: Skill にはどちらの名前も渡したとおりに届き、UserPromptExpansion の command_name は
# どちらの打ち方でも superpowers:writing-plans になる。省略形の値が変わっても拾えるよう、どちらも持つ
WRITING_PLANS_SKILLS = frozenset({"superpowers:writing-plans", "writing-plans"})
WRITING_PLANS_COMMANDS = frozenset({"superpowers:writing-plans", "writing-plans"})
EXPANSION_CONTEXT = (
    "計画を書く前に、新しく足した設計書があれば、outside-reader で読み手確認を済ませる（rules/design-docs.md）。"
    "未確認のまま writing-plans を呼ぶと、フックが1回止める。"
)
ERROR_STOP_KEY = "<error>"  # 設計書ではなく、フック自身の失敗で止めたことを記録するキー


def design_reason(paths: List[str]) -> str:
    """設計完了時に止める理由。設計書ごとの読み手役の起動と完了、指摘の扱い（設計判断8-2）、再呼び出しで通ることを書く。"""
    lines = [
        "新しい設計書を、会話の外の読み手（読み手確認）に読ませてから、計画を書く。writing-plans はまだ読み込んでいない。",
        "読み手役の起動が完了していない設計書:",
        *(f"- {path}" for path in paths),
        f"1. 設計書ごとに、Agent ツールで subagent_type を {READER_AGENT} にして起動し、完了させる。依頼文には設計書の絶対パスだけを書く。"
        "バックグラウンドで起動したときは、完了の通知が届くまで次へ進まない。",
        "2. 読み手役の指摘のうち、出どころ（会話・コード・計測・既存の文書）のあるものは直し、元 → 後をユーザーに見せる。"
        "出どころの無いもの（誰も決めていない理由・比べた案・失敗するケース）は書かずにユーザーに問い、"
        "答えを設計書に入れるか「未決のこと」へ移す。",
        "3. 読み手役がすべて完了してから、もう一度 writing-plans を呼ぶ。同じ設計書では2回目は止めない。",
    ]
    return "\n".join(lines)


def design_stops_path(key: str) -> Path:
    """設計完了時に止めた記録のファイル。状態が壊れたとき、利用者が消して復旧できるよう、パスを知らせるために公開する。"""
    return _design_stops_file(key)


def excluded_messages(scan: SpecScan) -> List[str]:
    """対象から外した設計書の件数を知らせる文。"""
    return _excluded_messages(scan)
