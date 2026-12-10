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
from typing import Callable, Iterable, List, NamedTuple, Optional

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import TranscriptError, read_entries, tool_uses  # noqa: E402

READER_AGENT = "outside-reader"
AGENT_TOOL_NAMES = frozenset({"Agent", "Task"})
STATE_RETENTION_DAYS = 7
UNSAFE_ID_CHARS = re.compile(r"[^A-Za-z0-9_-]")
# 依頼文の中の絶対パスらしい語。.md までで切り、助詞や句読点が空白なしで続いても取れるようにする
PATH_TOKEN = re.compile(r"/[^\s`'\"<>()\[\]「」、。]+?\.md(?![A-Za-z0-9_\-/])")
CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f]")
GIT_TIMEOUT_SECONDS = 10
# jp-doc-review.py と同じ値。リポジトリの設定から起動されうるコマンドを止める
SAFE_GIT_CONFIG = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.attributesFile=/dev/null",
                   "-c", "protocol.allow=never", "-c", "core.sshCommand=false", "-c", "core.askPass=",
                   "-c", "credential.helper=")
# 差分の中身を作るサブコマンド。textconv と外部 diff を使わせない
DIFF_SUBCOMMANDS = {"diff", "log", "diff-tree"}
SPEC_DIRS = (("docs", "specs"), ("docs", "superpowers", "specs"))

Git = Callable[..., str]


class GitError(Exception):
    """設計書を見つけるための git の操作に失敗した。"""


class SpecScan(NamedTuple):
    paths: List[str]  # realpath の絶対パス（並べ替え済み）
    unsafe: int  # 制御文字を含むため外した件数
    missing: int  # 作業ツリーに無いため外した件数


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
    if spec_path in prompt:
        return True
    target = os.path.realpath(spec_path)
    return any(os.path.realpath(token) == target for token in PATH_TOKEN.findall(prompt))


def reader_invoked(transcript_path: object, spec_path: str, start_offset: int = 0) -> bool:
    """会話記録の start_offset より後に、この設計書を渡して読み手役を起動したか。読めなければ TranscriptError。"""
    entries = read_entries(transcript_path if isinstance(transcript_path, str) else None, start_offset)
    return any(
        name in AGENT_TOOL_NAMES and tool_input.get("subagent_type") == READER_AGENT
        and _prompt_mentions(tool_input.get("prompt"), spec_path)
        for name, tool_input in tool_uses(entries)
    )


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
