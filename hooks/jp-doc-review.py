#!/usr/bin/env python3
"""日本語文書のレビューをサブエージェントへ依頼するClaude Codeフック。

PR作成の前は jp-tech-reviewer、Confluence の投稿前は jp-doc-reviewer に依頼する（ADR 0078）。

使い方: jp-doc-review.py <pre-tool-use-bash|pre-tool-use-confluence|post-tool-use-confluence|pre-tool-use-agent|pre-tool-use-reviewer-bash|pre-tool-use-reviewer-edit>（入力はstdinのJSON）
設計: docs/superpowers/specs/2026-10-01-jp-doc-review-design.md
判断の経緯: docs/adr/0024-jp-doc-review-hook.md
"""
import difflib
import fcntl
import functools
import hashlib
import html
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import (  # noqa: E402
    NOT_RUN_NOTE, TranscriptError, completed_tool_use_ids, emit, read_entries, tool_use_ids, tool_uses, with_messages,
)


def _deny_bash(reason: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"{reason}\n{NOT_RUN_NOTE}",
    }}


@functools.lru_cache(maxsize=None)
def sources():
    """jp_doc_sources.py を読み込む。使う場面（レビュワーの起動と終わり、掃除）でだけ読み、PR作成の判定は巻き込まない。"""
    spec = importlib.util.spec_from_file_location("jp_doc_sources", HOOK_DIR / "jp_doc_sources.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def reader():
    """spec_reader.py を読み込む。PR作成の判定でだけ読み、ファイルが無いときにPR作成以外のBashを巻き込まない。"""
    spec = importlib.util.spec_from_file_location("spec_reader", HOOK_DIR / "spec_reader.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def diff_chunks():
    """diff_chunks.py を読み込む。PR作成を止めるときにだけ読む。"""
    spec = importlib.util.spec_from_file_location("diff_chunks", HOOK_DIR / "diff_chunks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def guard():
    """guard-dangerous-bash.py を読み込む。cd の移動先の解決を、コミットの判定とそろえるために使う。"""
    spec = importlib.util.spec_from_file_location("guard_dangerous_bash", HOOK_DIR / "guard-dangerous-bash.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

MIN_JP_CHARS = 100
PR_CHUNK_JP_CHARS = 2500  # レビュワーに一度に見せる、足した日本語の目安。超えるPRでは差分を分ける
DRAFT_SUFFIXES = {"markdown": ".md", "adf": ".json"}  # それ以外（html、指定なし）は .html
# 公式 Atlassian MCP v2 では、コメントは専用のツールではなく executeWrite の操作名で呼ぶ。ページの作成と更新も同じ形で呼べる
EXECUTE_WRITE_SUFFIX = "__executeWrite"
CONFLUENCE_POST_OPERATIONS = frozenset({
    "createConfluenceComment", "updateConfluenceComment", "createConfluenceContent", "updateConfluenceContent",
})
# 投稿先を見分けるキー。前にあるものを優先する（旧形式の pageId → parentCommentId → title の順は変えない）
CONFLUENCE_TARGET_FIELDS = ("pageId", "contentId", "contentUrl", "commentId", "parentCommentId", "title")
TARGET_SUFFIXES = {".md", ".toml", ".yaml", ".yml", ".json"}
STATE_RETENTION_DAYS = 7
CLEANUP_INTERVAL_SECONDS = 3600  # 掃除の走査は、この間隔に1回に抑える
CLEANUP_STAMP_NAME = ".last-cleanup"
REVIEWER_AGENT = "jp-doc-reviewer"  # Confluence の投稿前と、手動の推敲
PR_REVIEWER_AGENT = "jp-tech-reviewer"  # PR作成の前（ADR 0078）
REVIEWER_AGENTS = frozenset({REVIEWER_AGENT, PR_REVIEWER_AGENT})
AGENT_TOOL_NAMES = {"Agent", "Task"}  # 古い版ではサブエージェントの起動ツールがTaskという名前だった
EXCLUDED_DIR_NAMES = {"node_modules", "vendor", "dist", "build", ".git"}
LOCKFILE_NAMES = {
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock",
    "composer.lock", "Pipfile.lock", "poetry.lock", "uv.lock", "Cargo.lock",
}
KANA = re.compile(r"[ぁ-ゖァ-ヺー]")
JP_CHAR = re.compile(r"[ぁ-ゖァ-ヺー々一-鿿]")
SENTENCE_END = re.compile(r"(?<=[。！？])")
MAX_SHOWN_CHANGES = 3  # 確認画面に出す違いの数と、1つの長さ
MAX_SHOWN_CHARS = 80
CONTEXT_CHARS = 20  # 違いの前後に付ける、同じ部分の長さ
MAX_COMPARED_SENTENCES = 2000  # これまでに送った最長の本文は約4万文字
HTML_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
SUBMODULE_GITDIR = re.compile(r"\.git/modules/")
PATH_LIKE = re.compile(r"[A-Za-z0-9_~./\-]+")
UNSAFE_ID_CHARS = re.compile(r"[^A-Za-z0-9_-]")
# PR作成の判定に使う。区切りの文字だけでできた語を、コマンドの区切りとみなす
SEPARATOR_CHARS = ";&|()<>\n"
ENV_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
COMMAND_PREFIXES = {"command", "builtin", "exec", "env", "time", "nohup", "noglob", "rtk"}  # rtk hook claude が rtk を前に付ける
PR_CREATE_WORDS = ["pr", "create"]  # gh の後の、フラグを除いた最初の2語
GH_FLAGS_WITH_VALUE = {"-R", "--repo"}  # 値を次の語に取る gh のフラグ。値を pr / create と取り違えない
SHELLS = {"bash", "sh", "zsh"}
HEREDOC_OPENING = re.compile(r"<<\s*(['\"]?)(\w+)\1(?=[\s;&|<>)]|$)")  # 終端の語に引用符があれば、本文は展開されない
DOCUMENT_WRITE = re.compile(r"(?:cat\s*>>?\s*|tee\s+(?:-a\s+)?)[\"']?[^\s\"'<>|;&()`]+\.(?:md|txt)[\"']?")
COMMAND_JOINT = re.compile(r"&&|\|\||;")
CLAUDE_TRAILER = re.compile(r"^Co-Authored-By:\s*Claude\b", re.IGNORECASE | re.MULTILINE)
GIT_TIMEOUT_SECONDS = 10
# リポジトリの設定から起動されうるコマンドを止める（fsmonitor・フック・属性・通信・認証）
SAFE_GIT_CONFIG = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.attributesFile=/dev/null",
                   "-c", "protocol.allow=never", "-c", "core.sshCommand=false", "-c", "core.askPass=",
                   "-c", "credential.helper=")
# 差分の中身を作るサブコマンド。textconv と外部 diff を使わせない
DIFF_SUBCOMMANDS = {"diff", "log", "diff-tree"}
TIME_BUDGET_SECONDS = 20  # settings.json の timeout（30秒）より先に、自分で止める。打ち切られたフックは止めたことにならない
CONFLUENCE_TIME_BUDGET_SECONDS = 5  # Confluenceのフックの timeout（10秒）より先に止める
AGENT_DIFF_TIME_BUDGET_SECONDS = 5  # Agentのフックの timeout（10秒）より先に、差分の書き出しを諦める
LOCK_POLL_SECONDS = 0.05
STARTED = time.monotonic()
_deadline: Optional[float] = None  # PR作成とConfluenceの検査中、レビュワー起動時の差分の書き出しだけ決める
CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f]")


class BudgetError(Exception):
    """時間予算を使い切った。GitErrorと分け、1回だけ止めて2回目は通す扱いにしない。"""


def time_budget(default: float = TIME_BUDGET_SECONDS) -> float:
    override = os.environ.get("JP_DOC_REVIEW_TIME_BUDGET")
    return float(override) if override is not None else default


def _remaining(step: str) -> Optional[float]:
    """時間予算の残り（秒）。予算を決めていなければ None。使い切っていれば BudgetError。"""
    if _deadline is None:
        return None
    remaining = _deadline - time.monotonic()
    if remaining <= 0:
        raise BudgetError(f"時間予算（{_deadline - STARTED:g}秒）を、{step}で使い切った")
    return remaining


def state_dir() -> Path:
    override = os.environ.get("JP_DOC_REVIEW_STATE_DIR")
    return Path(override) if override else Path.home() / ".claude" / "state" / "jp-doc-review"


def drafts_dir() -> Path:
    return state_dir() / "drafts"


def diffs_dir() -> Path:
    """PR作成時の差分の置き場。レビュワーは読むだけで、Editはできない（_protected_paths）。"""
    return state_dir() / "diffs"


def yomiyasu_skill() -> Path:
    override = os.environ.get("JP_DOC_REVIEW_YOMIYASU_SKILL")
    return Path(override) if override else Path.home() / ".claude" / "skills" / "yomiyasu" / "SKILL.md"


def claude_home() -> Path:
    override = os.environ.get("JP_DOC_REVIEW_CLAUDE_HOME")
    return Path(override) if override else Path.home() / ".claude"


def temporary_roots() -> List[Path]:
    """一時ディレクトリの置き場。JP_DOC_REVIEW_TEMP_DIRS（os.pathsep区切り）で差し替えられる。"""
    override = os.environ.get("JP_DOC_REVIEW_TEMP_DIRS")
    if override is not None:
        return [Path(item) for item in override.split(os.pathsep) if item]
    return [Path(tempfile.gettempdir()), Path("/tmp"), Path("/private/tmp")]


def _is_disposable(path: Path) -> bool:
    """使い捨ての作業ファイルか。pathはsymlinkを解決した絶対パスで渡す。

    ~/.claude/ の下は、このリポジトリが管理する設定ならsymlinkを解決するとリポジトリ側になるので、ここには当たらない。
    """
    if path.name == "todo.md" and path.parent.name == "tasks":
        return True
    # タスクごとの使い捨てファイル（rules/fix-completion-criteria.md）
    if path.parent.name == "todo" and path.parent.parent.name == "tasks":
        return True
    if ".superpowers" in path.parts[:-1]:
        return True
    roots = [claude_home(), drafts_dir(), *temporary_roots()]
    return any(Path(os.path.realpath(root)) in path.parents for root in roots)


def reviewer_definition() -> Path:
    override = os.environ.get("JP_DOC_REVIEW_AGENT_DEF")
    return Path(override) if override else Path.home() / ".claude" / "agents" / f"{REVIEWER_AGENT}.md"


def pr_reviewer_definition() -> Path:
    override = os.environ.get("JP_DOC_REVIEW_PR_AGENT_DEF")
    return Path(override) if override else Path.home() / ".claude" / "agents" / f"{PR_REVIEWER_AGENT}.md"


def session_key(payload: dict) -> str:
    """状態ファイルの名前に使うセッションIDを返す。使えない文字を含むときはハッシュにする。"""
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("入力にsession_idが無い")
    if UNSAFE_ID_CHARS.search(session_id):
        return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:32]
    return session_id


def count_jp_chars(text: str) -> int:
    """日本語の文字数を数える。かなを含まない文字列は、中国語と区別できないので0とみなす。"""
    if not text or not KANA.search(text):
        return 0
    return len(JP_CHAR.findall(text))


def _git_marker_kind(marker: Path) -> str:
    """.git の種類を返す。repo（通常の作業ツリーかworktree）、submodule、none のどれか。"""
    if marker.is_dir():
        return "repo"
    if not marker.is_file():
        return "none"
    try:
        first_line = marker.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return "repo"
    return "submodule" if SUBMODULE_GITDIR.search(first_line.replace("\\", "/")) else "repo"


def _find_git_root(start: Path) -> Tuple[Optional[Path], str]:
    """ディレクトリ start から親へたどり、最初に見つかった .git の場所と種類を返す。"""
    for candidate in (start, *start.parents):
        kind = _git_marker_kind(candidate / ".git")
        if kind != "none":
            return candidate, kind
    return None, "none"


def is_target(path: Path) -> bool:
    """レビューの記録対象か。pathはsymlinkを解決した絶対パスで渡す。"""
    if path.suffix not in TARGET_SUFFIXES or path.name in LOCKFILE_NAMES:
        return False
    if _is_disposable(path):
        return False
    root, kind = _find_git_root(path.parent)
    if kind == "submodule":
        return False
    inner = path.relative_to(root).parts if root else path.parts
    return not any(part in EXCLUDED_DIR_NAMES for part in inner[:-1])


def _ensure_private_dir(path: Path) -> None:
    """状態ファイルと下書きは社内文書の写しを含みうるので、ディレクトリを0700にする。"""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)


@contextmanager
def session_lock(key: str) -> Iterator[None]:
    """セッションごとのロック。状態ファイルを読んで書き戻す処理を囲む。

    同じセッションのメインとサブエージェントのフックは並行して動く。囲まないと、書き戻すときに
    別のプロセスの追記が消えたり、2つのプロセスが同じ投稿を1回目とみなしたりする。
    """
    _ensure_private_dir(state_dir())
    lock_path = state_dir() / f"{key}.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _acquire(fd)
        os.utime(lock_path)  # 使っているロックを、古い状態の掃除で消さないようにする
        yield
    finally:
        os.close(fd)


def _acquire(fd: int) -> None:
    """ロックを取る。時間予算があるときは、待つ時間も予算から払う。"""
    if _deadline is None:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            time.sleep(min(LOCK_POLL_SECONDS, _remaining("ロックの待ち")))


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


def _flags_path(key: str) -> Path:
    return state_dir() / f"{key}.flags.json"


def _mark_once(key: str, flag: str) -> bool:
    """初めて立てるフラグなら記録してTrueを返す。2回目以降はFalse。"""
    flags = read_json(_flags_path(key))
    if flags.get(flag):
        return False
    write_json(_flags_path(key), {**flags, flag: True})
    return True


def cleanup_old_state() -> None:
    """保存日数を過ぎた状態ファイルと下書きを消す。走査は1時間に1回に抑える（印のファイルのmtimeで判定）。"""
    if not state_dir().is_dir():
        return
    stamp = state_dir() / CLEANUP_STAMP_NAME
    now = time.time()
    try:
        if now - stamp.stat().st_mtime < CLEANUP_INTERVAL_SECONDS:
            return
    except FileNotFoundError:
        pass
    limit = now - STATE_RETENTION_DAYS * 86400
    for directory in (state_dir(), drafts_dir(), diffs_dir()):
        _remove_older_files(directory, limit)
    cleanup_old_sources()  # Stop が走らず、レビュワーを二度と起動しなくても、写しを残し続けない
    _write_private(stamp, "")


def _remove_older_files(directory: Path, limit: float) -> None:
    if not directory.is_dir():
        return
    for entry in directory.iterdir():
        try:
            if entry.is_file() and entry.stat().st_mtime < limit:
                entry.unlink()
        except FileNotFoundError:
            continue  # 並行して動いた別のフックが先に消した


def cleanup_old_sources() -> None:
    """レビュワーが途中で落ちて Stop が走らなかった写しを、保存日数を過ぎたら消す。レビュワーを起動するときだけ呼ぶ。"""
    root = sources().sources_dir()
    if not root.is_dir():
        return
    limit = time.time() - STATE_RETENTION_DAYS * 86400
    for directory in (entry for entry in root.iterdir() if entry.is_dir()):
        _remove_older_files(directory, limit)
        try:
            directory.rmdir()  # 写しが残っていれば消えない
        except OSError:
            pass


def _transcript_size(payload: dict) -> Optional[int]:
    """会話記録の今の大きさ。分からないときは None。"""
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not path:
        return None
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def reviewer_launches_after(transcript_path: object, offset: object, agent: str) -> int:
    """会話記録の offset より後に、agent を起動した回数。確かめられないときは TranscriptError。"""
    if not isinstance(offset, int):
        raise TranscriptError("依頼した時点の会話記録の大きさが分からない")
    entries = read_entries(transcript_path if isinstance(transcript_path, str) else None, offset)
    return sum(
        name in AGENT_TOOL_NAMES and tool_input.get("subagent_type") == agent
        for name, tool_input in tool_uses(entries)
    )


def reviewer_completed_after(transcript_path: object, offset: object) -> bool:
    """会話記録の offset より後に、jp-doc-reviewerを起動し、それが最後まで終わったか。確かめられないときは TranscriptError。"""
    if not isinstance(offset, int):
        raise TranscriptError("止めた時点の会話記録の大きさが分からない")
    entries = read_entries(transcript_path if isinstance(transcript_path, str) else None, offset)
    launched = {tool_use_id for tool_use_id, name, tool_input in tool_use_ids(entries)
                if name in AGENT_TOOL_NAMES and tool_input.get("subagent_type") == REVIEWER_AGENT}
    return bool(launched & completed_tool_use_ids(entries))


def _lint_runs_path(key: str) -> Path:
    """jp-doc-lint.py が、走ったときに1行ずつ足す記録。"""
    return state_dir() / f"{key}.lint-runs.jsonl"


def unlinted_paths(key: str, paths: List[str], since: object) -> List[str]:
    """since より後にリンターが走った記録の無い文書を返す。

    止めた時刻が分からないとき、記録が無いか読めないときは、確かめられなかったものとして全部を返す。
    壊れた行は読み飛ばす（追記が途中で止まっても、ほかの行は数える）。
    UTF-8 の文字の途中で切れた行もあるので、バイトのまま行に分けてから1行ずつ読む。
    """
    if isinstance(since, bool) or not isinstance(since, (int, float)):
        return list(paths)
    try:
        data = _lint_runs_path(key).read_bytes()
    except OSError:
        return list(paths)
    linted: Set[str] = set()
    for line in data.split(b"\n"):
        try:
            run = json.loads(line.decode("utf-8"))
        except ValueError:  # UnicodeDecodeError も ValueError の仲間
            continue
        if not isinstance(run, dict):
            continue
        path, at = run.get("path"), run.get("at")
        if isinstance(path, str) and isinstance(at, (int, float)) and not isinstance(at, bool) and at >= since:
            linted.add(path)
    return [path for path in paths if os.path.realpath(path) not in linted]


def lint_notice(summary: str, context: List[str], messages: List[str]) -> dict:
    """リンターが走らなかった知らせ。投稿は止めず、端末には summary を、AI には context を出す。"""
    output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "\n".join(context)}}
    return with_messages(output, [*messages, summary])


class GitError(Exception):
    """レビューの候補を決めるためのgitの操作に失敗した。"""


def _git_env() -> dict:
    """利用者の GIT_* 環境変数（GIT_DIR・GIT_EXTERNAL_DIFF など）を引き継がない環境を返す。

    GIT_NO_LAZY_FETCH=1 で、partial clone の欠けたオブジェクトを取りに行かない（取りに行くと remote の設定のコマンドが走る）。
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**env, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"}


def _git(root: Path, *args: str, errors: str = "strict") -> str:
    """利用者がコマンドを承認する前に走るので、リポジトリの設定のコマンドを起動させない（principle-review.py の _git と同じ考え方）。"""
    step = f"git {args[0]}"
    remaining = _remaining(step)
    timeout = GIT_TIMEOUT_SECONDS if remaining is None else min(GIT_TIMEOUT_SECONDS, remaining)
    if args[0] in DIFF_SUBCOMMANDS:
        args = (args[0], "--no-ext-diff", "--no-textconv", *args[1:])
    try:
        result = subprocess.run(["git", "-C", str(root), *SAFE_GIT_CONFIG, *args], capture_output=True, text=True,
                                errors=errors, timeout=timeout, env=_git_env(), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        _remaining(step)  # 予算の側で切れたなら BudgetError にする
        raise GitError(f"git {' '.join(args)}: {type(error).__name__}") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise GitError(f"git {' '.join(args)}: {type(error).__name__}") from error
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip() or result.returncode}")
    return result.stdout


def _shell_words(command: str) -> List[str]:
    """コマンドを語と区切りに分ける。最後まで分けられないときは、分けられたところまでを返す。"""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=SEPARATOR_CHARS)
    lexer.whitespace = " \t\r"  # 改行は区切りとして返させる
    words: List[str] = []
    try:
        for word in lexer:
            words.append(word)
    except ValueError:
        pass
    return words


def _is_gh_pr_create(words: List[str]) -> bool:
    """単純コマンドの語が gh pr create か。gh はパス付きでもよく、gh の後のフラグ（-R / --repo は値ごと）は読み飛ばす。"""
    if not words or Path(words[0]).name != "gh":
        return False
    positionals: List[str] = []
    rest = iter(words[1:])
    for word in rest:
        if word in GH_FLAGS_WITH_VALUE:
            next(rest, None)
        elif not word.startswith("-"):
            positionals.append(word)
            if len(positionals) == len(PR_CREATE_WORDS):
                break
    return positionals == PR_CREATE_WORDS


def _writes_document_only(line: str, opening: "re.Match[str]") -> bool:
    """ヒアドキュメントの開始行が、展開されない本文を文書（.md / .txt）へ書き出すだけか。"""
    before = COMMAND_JOINT.split(line[:opening.start()])[-1]
    after = COMMAND_JOINT.split(line[opening.end():])[0]
    return bool(opening.group(1) and DOCUMENT_WRITE.fullmatch(f"{before} {after}".strip()))


def _quotes_closed(text: str) -> bool:
    try:
        shlex.split(text)
    except ValueError:
        return False
    return True


def _drop_document_bodies(command: str) -> str:
    """文書を書き出すヒアドキュメントの本文を取り除く。ほかのヒアドキュメントの本文は残す。

    実行されうる本文を落とすとPR作成を見逃すので、本文の範囲を決められない形に出会ったら、そこから後ろはそのまま残す。
    """
    lines = command.split("\n")
    kept: List[str] = []
    outside: List[str] = []  # 本文を除いた行。引用符が閉じているかを調べる
    index = 0
    while index < len(lines):
        line = lines[index]
        kept.append(line)
        outside.append(line)
        index += 1
        if "<<" not in line:
            continue
        opening = HEREDOC_OPENING.search(line)
        if (not opening or line.count("<<") != 1 or opening.group(2) not in lines[index:]
                or not _quotes_closed("\n".join(outside))):
            return "\n".join(kept + lines[index:])
        body_end = lines.index(opening.group(2), index) + 1
        if not _writes_document_only(line, opening):
            kept += lines[index:body_end]
        index = body_end
    return "\n".join(kept)


def is_pr_create(command: str, depth: int = 0) -> bool:
    """コマンドの位置に gh pr create があるか。bash -c などの文字列の中も1段だけ調べる。

    引用符の中（コミットメッセージや echo の文字列）は1語として扱うので、PRの作成とみなさない。
    文書を書き出すヒアドキュメントの本文も調べない。
    """
    segment: List[str] = []
    for word in [*_shell_words(_drop_document_bodies(command)), ";"]:
        if word and all(char in SEPARATOR_CHARS for char in word):
            words = segment
            segment = []
            while words and (ENV_ASSIGNMENT.match(words[0]) or words[0] in COMMAND_PREFIXES):
                words = words[1:]
            if _is_gh_pr_create(words):
                return True
            if depth == 0 and words and Path(words[0]).name in SHELLS and "-c" in words[1:-1]:
                if is_pr_create(words[words.index("-c", 1) + 1], depth + 1):
                    return True
            continue
        segment.append(word)
    return False


def pr_create_dirs(command: str, cwd: str) -> Set[Optional[str]]:
    """gh pr create を実行するときに、シェルがいる可能性のあるディレクトリの集合を返す。

    同じコマンドの中の cd は、guard-dangerous-bash.py の main と同じ手順で追う。移動先を確定できなければ、
    集合に guard().UNRESOLVED（None）が入る。is_pr_create が見つけたのにここで見つからない形
    （ヒアドキュメントの本文の行頭など）は、従来どおり cwd で判定する。
    """
    dirs = _pr_create_dirs(command, {os.path.abspath(cwd)}, 0)
    return dirs or {os.path.abspath(cwd)}


def _pr_create_dirs(command: str, start: Set[Optional[str]], depth: int) -> Set[Optional[str]]:
    g = guard()
    tokens = g.tokenize_command(g.strip_heredocs(command))
    if tokens is None:
        return {g.UNRESOLVED}
    candidates, seen, dirs = set(start), set(start), set()
    cdpath_possible = "CDPATH" in command or bool(os.environ.get("CDPATH"))
    for previous_op, words, next_op, _raw in g.split_with_operators(tokens):
        if g.operator_kind(previous_op) in ("SEQ", "BREAK"):
            candidates = set(seen)
        candidates = g.apply_directory_change(previous_op, words, next_op, candidates, cdpath_possible)
        seen |= candidates
        if words[:1] == ["rtk"]:
            words = words[1:]  # rtk hook claude が書き換えた形
        if _is_gh_pr_create(words):
            dirs |= candidates
        elif depth == 0 and words and Path(words[0]).name in SHELLS and "-c" in words[1:-1]:
            dirs |= _pr_create_dirs(words[words.index("-c", 1) + 1], candidates, depth + 1)
    return dirs


def _target_reason(dirs: Set[Optional[str]], roots: List[Path]) -> str:
    """PRを作るリポジトリを1つに決められないときの、止める理由。"""
    if guard().UNRESOLVED in dirs:
        lines = ["PRを作るリポジトリを決められなかった。同じコマンドの中の cd の移動先を、文字列から確定できない"
                 "（変数、cd -、pushd / popd、まだ無いディレクトリなど）。"]
    else:
        lines = ["PRを作るリポジトリを1つに決められなかった。cd の後ろが && でないと、cd が失敗しても後ろが走る。"
                 "次のどれでもPRが作られうる。"]
        lines += [f"- {root}" for root in roots if not CONTROL_CHAR.search(str(root))]
    return "\n".join(lines)


def _pr_base(command: str) -> Optional[str]:
    """gh pr create の --base / -B の値。指定が無ければ None。"""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    for index, word in enumerate(words):
        if word in ("--base", "-B") and index + 1 < len(words):
            return words[index + 1]
        if word.startswith("--base="):
            return word.split("=", 1)[1]
    return None


def _resolve_base(root: Path, base: Optional[str]) -> str:
    """比べる相手のref。指定があれば origin/<base> か <base>、無ければ既定のブランチ。"""
    if base:
        candidates = [f"origin/{base}", base]
    else:
        try:
            candidates = [_git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()]
        except GitError:
            candidates = []
        candidates += ["origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        try:
            _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            return ref
        except GitError:
            continue
    raise GitError(f"比べる相手のブランチを決められない（候補: {', '.join(candidates)}）")


def _claude_authored(root: Path, merge_base: str) -> set:
    """merge_base より後で、Co-Authored-By: Claude の行が付いたコミットが触ったファイル（リポジトリからの相対パス）。"""
    files: set = set()
    for sha in _git(root, "rev-list", f"{merge_base}..HEAD").split():
        if CLAUDE_TRAILER.search(_git(root, "log", "-1", "--format=%B", sha)):
            files.update(name for name in _git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", sha).split("\0") if name)
    return files


def _renamed_from(root: Path, *revisions: str) -> Dict[str, str]:
    """名前を変えたファイルの、新しいパスから元のパスへの対応（どちらもリポジトリからの相対パス）。"""
    fields = _git(root, "diff", "-M", "--name-status", "--diff-filter=R", "-z", *revisions).split("\0")
    return dict(zip(fields[2::3], fields[1::3]))  # 「R<類似度>」「元」「新」の繰り返し


def _pathspecs(relative: str, renamed_from: Dict[str, str]) -> List[str]:
    """1つのファイルの差分を取るときに渡すパス。元のパスも渡さないと、名前を変えたファイルの全文が新しい行になる。

    実体のファイル名に * などがあっても、パターンとして別のファイルに一致させない。
    """
    return [f":(literal){path}" for path in (relative, renamed_from.get(relative)) if path]


def _added_text(root: Path, merge_base: str, pathspecs: List[str]) -> str:
    diff = _git(root, "diff", "-M", "--no-color", "--unified=0", merge_base, "HEAD", "--", *pathspecs)
    return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def pr_candidates(root: Path, base_ref: str) -> Tuple[List[str], List[str], int]:
    """ブランチで変わった日本語の文書を、Claudeが書いたものとそれ以外に分けて返す（絶対パス）。

    3つ目は、制御文字を含むために外したパスの数。パスは止める理由の文面にそのまま並ぶので、
    ファイル名の改行で偽の指示を書き込めないよう、候補にしない。
    """
    merge_base = _git(root, "merge-base", base_ref, "HEAD").strip()
    changed = [name for name in _git(root, "diff", "-M", "--name-only", "--diff-filter=AMR", "-z", merge_base, "HEAD").split("\0") if name]
    claude = _claude_authored(root, merge_base)
    renamed_from = _renamed_from(root, merge_base, "HEAD")
    authored, others, unsafe = [], [], 0
    for relative in sorted(changed):
        if CONTROL_CHAR.search(relative):
            unsafe += 1
            continue
        path = Path(os.path.realpath(root / relative))
        if not path.is_file() or not is_target(path):
            continue
        if count_jp_chars(_added_text(root, merge_base, _pathspecs(relative, renamed_from))) < MIN_JP_CHARS:
            continue
        if not KANA.search(path.read_text(encoding="utf-8", errors="replace")):
            continue
        (authored if relative in claude else others).append(str(path))
    return authored, others, unsafe


class PrDiff(NamedTuple):
    """1回の起動で見せる差分。"""
    path: Path
    documents: List[str]
    partial: List[str]  # documents のうち、続きがほかの差分にもある文書


class PrDiffs(NamedTuple):
    whole: Optional[Path]  # 分けないときの差分。分けたときは None で、下の2つに入る
    authored: List[PrDiff]
    others: List[PrDiff]


def _write_pr_diffs(key: str, root: Path, base_ref: str, authored: List[str], others: List[str]) -> PrDiffs:
    """候補のファイルについて、ブランチで変わった差分を書き出す。レビュワーは git diff を実行できない。

    足した日本語が目安を超えるときだけ分ける。利用者の文書は、レビューに含めないと決まったら渡さずに済むよう、
    Claudeの文書とは別の差分にする。
    """
    merge_base = _git(root, "merge-base", base_ref, "HEAD").strip()
    digest = hashlib.sha256(f"{root}\0{base_ref}".encode("utf-8")).hexdigest()
    name = f"{key}-{digest[:12]}"
    renamed_from = _renamed_from(root, merge_base, "HEAD")
    files = {path: _file_diff(root, merge_base, path, renamed_from) for path in authored + others}

    def split(paths: List[str]) -> list:
        return diff_chunks().split_diffs([files[path] for path in paths], PR_CHUNK_JP_CHARS)

    if len(split(authored + others)) <= 1:
        whole = diffs_dir() / f"{name}.diff"
        _write_private(whole, "".join(file.diff for file in files.values()))
        return PrDiffs(whole, [], [])
    written = []
    for group, chunks in (("a", split(authored)), ("b", split(others))):
        diffs = [PrDiff(diffs_dir() / f"{name}-{group}{number}.diff", chunk.paths, chunk.partial)
                 for number, chunk in enumerate(chunks, 1)]
        for diff, chunk in zip(diffs, chunks):
            _write_private(diff.path, chunk.diff)
        written.append(diffs)
    return PrDiffs(None, *written)


def _file_diff(root: Path, merge_base: str, path: str, renamed_from: Dict[str, str]):
    relative = os.path.relpath(path, root)
    diff = _git(root, "diff", "-M", "--no-color", merge_base, "HEAD", "--", *_pathspecs(relative, renamed_from))
    # 差分が無いのは、リンクの先などでコミットに無いファイル。全文は取り出せない
    # 全文は切る位置を決めるだけに使う。変えていない行に UTF-8 でないバイトがあっても、PR作成を止め続けない
    text = _git(root, "show", f"HEAD:{relative}", errors="replace") if diff else ""
    return diff_chunks().FileDiff(path, diff, text)


def _pr_reason(base_ref: str, authored: List[str], others: List[str], diffs: PrDiffs) -> str:
    head = "日本語の文書を含むPRを作る前に、レビューが要る。このPRはまだ作っていない。"
    launch = _one_launch(base_ref, authored, others, diffs.whole) if diffs.whole else _split_launches(base_ref, diffs)
    return "\n".join([
        head, *launch,
        "文書を直したらコミットしてpushし、gh pr create を、本文の指定だけ --body-file <PR本文のファイル> に替えて、"
        "もう一度実行して。2回目は止めない。",
        "PRの前に全件テストが要るリポジトリでは、直しをコミットした後に流す（先に流すと、流し直しになる）。",
        "レビュワーの報告を受けたら、重要な直しの「元 → 後」の対を要約せずにそのままユーザーに見せ、"
        "書き手に確かめたい点も伝えて。",
    ])


PATHS_IN_REQUEST = "依頼文には、対象のパスを絶対パスでそのまま書く。書かれていないファイルは、レビュワーが直せない。"
PR_BODY_FILE = "起動の前に、PR本文を一時ファイルに書き出し、英数字だけの絶対パスを依頼文に書く。"


def _one_launch(base_ref: str, authored: List[str], others: List[str], diff: Path) -> List[str]:
    lines = []
    if authored:
        lines += [f"Agentツールで、subagent_typeを{PR_REVIEWER_AGENT}にしたサブエージェントを1回起動し、次のファイルを渡して。",
                  *(f"- {path}" for path in authored)]
    if others:
        lines += ["次のファイルは、Claudeのコミット（Co-Authored-By: Claude）では変わっていない。"
                  "レビューに含めてよいかを、AskUserQuestionでユーザーに確かめて。",
                  *(f"- {path}" for path in others),
                  f"含めることになったファイルは、subagent_typeを{PR_REVIEWER_AGENT}にしたサブエージェントに渡して。"
                  "起動は全部で1回にまとめる。"]
    return lines + [
        PATHS_IN_REQUEST,
        f"{base_ref} から変わった行の差分を、{diff} に書き出した。依頼文にはこのパスも書き、",
        "レビュワーには、この差分で足された行だけを直させること。差分のファイルは読むだけで、レビュワーは直せない。",
        f"PR本文も同じ依頼でレビューさせる。{PR_BODY_FILE}",
    ]


def _split_launches(base_ref: str, diffs: PrDiffs) -> List[str]:
    lines = [f"{base_ref} から足された日本語が多く、一度に見せると見落としが増えるので、差分を分けて書き出した。"]
    if diffs.authored:
        lines += [f"Agentツールで、subagent_typeを{PR_REVIEWER_AGENT}にしたサブエージェントを、次の差分ごとに1回ずつ、"
                  f"1つのメッセージで同時に起動して（起動は{len(diffs.authored)}回）。",
                  *_diff_list(diffs.authored)]
    if diffs.others:
        lines += ["次の差分の文書は、Claudeのコミット（Co-Authored-By: Claude）では変わっていない。"
                  "レビューに含めてよいかを、AskUserQuestionでユーザーに確かめて。",
                  *_diff_list(diffs.others),
                  f"含めることになった差分も、差分ごとに{PR_REVIEWER_AGENT}を1回ずつ起動して渡して。"]
    return lines + [
        PATHS_IN_REQUEST,
        "それぞれの依頼文には、担当の差分のパスを書き、文書のパスは、その差分にあるものだけを書く。",
        "レビュワーには、担当の差分で足された行だけを直させること。差分のファイルは読むだけで、レビュワーは直せない。",
        "「一部だけ」と付いた文書では、直す前に文書の全体を読み、直すのは担当の行だけにするよう、依頼文に書く。",
        f"PR本文は、このうち1つの依頼でだけレビューさせる。{PR_BODY_FILE}",
        "全員が終わったら、コミットの前に git diff で直しを通して読む。同じものを指す言葉が別々に直されていたり、"
        "差分のつなぎ目で話がずれていたりしたら、そろえる。",
    ]


def _diff_list(diffs: List[PrDiff]) -> List[str]:
    lines = []
    for diff in diffs:
        lines.append(f"- 差分: {diff.path}")
        lines += [f"  - 文書: {path}{'（一部だけ）' if path in diff.partial else ''}" for path in diff.documents]
    return lines


def _pr_state_path(key: str) -> Path:
    return state_dir() / f"{key}.pr-dispatched.json"


def _pr_dispatch_message(payload: dict, entry: dict) -> Optional[str]:
    """止めた後の2回目に、レビュワーが要る回数だけ起動したかを確かめる。足りないか、確かめられなければ、その文を返す。"""
    try:
        launches = reviewer_launches_after(payload.get("transcript_path"), entry.get("transcript_offset"),
                                           PR_REVIEWER_AGENT)
    except TranscriptError as error:
        return f"{PR_REVIEWER_AGENT}が起動したかを確認できなかった（{error}）"
    expected = entry.get("expected", 1)  # 差分を分けるようになる前に書いた記録には無い
    if launches >= max(expected, 1):
        return None
    if launches:
        return (f"{expected}つに分けた差分に対して、{PR_REVIEWER_AGENT}の起動が{launches}回のまま、2回目のPR作成を通した。"
                "レビューされていない差分がある。")
    names = "、".join(sorted(Path(path).name for path in entry.get("paths", [])))
    return f"{PR_REVIEWER_AGENT}が起動されないまま、2回目のPR作成を通した。レビューされていない文書: {names}"


def _retry_after_jp_stop(key: str, payload: dict, root: Path, command: str, state: dict, state_id: str,
                         entry: dict) -> None:
    """日本語レビューの段で止めた後の呼び出し。日本語レビューの段は通すが、読み手確認の段は毎回確かめる。

    日本語の文書だけで止めた後に新しい設計書を足しても、読み手確認の段を飛ばさないため。
    """
    messages: List[str] = []
    try:
        stage = reader().pr_stage(key, payload, root, _resolve_base(root, _pr_base(command)), state_id, _git)
    except GitError as error:
        # 日本語レビューの段は git の失敗でも1回止め、「2回目は止めない」と伝えてある。確かめられなかったことを伝えて通す
        stage = None
        messages.append(f"新しい設計書の読み手確認の段を確かめられなかった（{error}）")
    if stage is not None:
        if stage.action == "deny":
            emit(with_messages(_deny_bash(stage.reason), stage.messages))
            return
        messages += stage.messages
        if stage.action == "pass":
            emit(with_messages({}, messages))
            return
    # 止めた記録は消さずに残し、以降は通す。1回のBashでフックが2回呼ばれる環境があり、
    # 記録を消すと止める・通すが交互になる。レビュワーが起動したかは、会話記録が伸びた後に1回だけ確かめる
    size, offset = _transcript_size(payload), entry.get("transcript_offset")
    grown = size is None or not isinstance(offset, int) or size > offset
    if grown and not entry.get("reported"):
        write_json(_pr_state_path(key), {**state, state_id: {**entry, "reported": True}})
        message = _pr_dispatch_message(payload, entry)
        if message:
            messages.append(message)
    emit(with_messages({}, messages))


def handle_pre_tool_use_bash(payload: dict) -> None:
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        raise ValueError("Bashの入力にcommand（文字列）が無い")
    if not is_pr_create(command):
        return
    global _deadline
    _deadline = STARTED + time_budget()
    try:
        _check_pr_create(payload, command)
    except Exception as error:  # PR作成と分かった後の失敗は、終了コード1で通さず止める側に倒す
        print(f"jp-doc-review pre-tool-use-bash: {type(error).__name__}: {error}", file=sys.stderr)
        emit(_deny_bash(f"日本語の文書のレビュー対象を確かめられなかったので、このPRはまだ作っていない"
                        f"（{type(error).__name__}: {error}）。原因を直してから、もう一度 gh pr create を実行して。"
                        "急ぐときは、ユーザーが自分の端末で gh pr create を実行すれば、このフックを通らずに作れる。"))


def _check_pr_create(payload: dict, command: str) -> None:
    key = session_key(payload)
    cleanup_old_state()
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        raise ValueError("入力にcwdが無く、PRを作るリポジトリを決められない")
    dirs = pr_create_dirs(command, cwd)
    unresolved = guard().UNRESOLVED
    found = (_find_git_root(Path(os.path.realpath(path))) for path in dirs if path is not unresolved)
    roots = {root: kind for root, kind in found if root is not None}
    if unresolved in dirs or len(roots) > 1:
        # 検査できなかったことを「問題なし」に畳まない。書き直せば判定できるので、毎回止める
        reason = _target_reason(dirs, sorted(roots))
        if payload.get("agent_type"):
            emit({"systemMessage": f"{reason}\n日本語の文書をレビューしないまま、サブエージェントのPR作成を通した。"})
            return
        emit(_deny_bash(f"{reason}\n日本語の文書のレビュー対象を決められないので、このPRはまだ作っていない。\n"
                        "cd <リポジトリの絶対パス> && gh pr create ... の形で、もう一度実行して。"))
        return
    if not roots:
        return
    [(root, kind)] = roots.items()
    if kind == "submodule":
        return
    with session_lock(key):
        _handle_pr_create(key, payload, root, command)


def _handle_pr_create(key: str, payload: dict, root: Path, command: str) -> None:
    state = read_json(_pr_state_path(key))
    try:
        branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    except GitError:
        branch = "HEAD"
    state_id = f"{root}\0{branch}"
    is_subagent = bool(payload.get("agent_type"))
    entry = state.get(state_id)
    if not is_subagent and isinstance(entry, dict):
        _retry_after_jp_stop(key, payload, root, command, state, state_id, entry)
        return
    base = _pr_base(command)
    stage = None
    try:
        base_ref = _resolve_base(root, base)
        # 日本語レビューの段の前に、新しい設計書の読み手確認の段を置く（中身は spec_reader.py が持つ）
        stage = reader().pr_stage(key, payload, root, base_ref, state_id, _git)
        if stage.action == "continue":
            authored, others, unsafe = pr_candidates(root, base_ref)
    except GitError as error:
        # 検査できなかったことを「問題なし」に畳まない。1回だけ止めて、理由を伝える。
        # 読み手確認の段の文は報告済みの印を立ててから作るので、ここで捨てると二度と出ない
        stage_messages = stage.messages if stage else []
        if is_subagent:
            emit(with_messages({}, [*stage_messages, f"日本語の文書のレビュー対象を決められなかった（{error}）"]))
            return
        write_json(_pr_state_path(key), {**state, state_id: {"paths": [], "transcript_offset": _transcript_size(payload)}})
        emit(with_messages(_deny_bash(f"日本語の文書のレビュー対象を決められなかった（{error}）。"
                                      "--base の指定を確かめて、もう一度 gh pr create を実行して。2回目は止めない。"),
                           stage_messages))
        return
    if stage.action == "deny":
        emit(with_messages(_deny_bash(stage.reason), stage.messages))
        return
    if stage.action == "pass":
        emit(with_messages({}, stage.messages))
        return
    # 1回のフックで出力は1回だけ。読み手確認の段の文を先頭に置き、以降のどの出力にも合わせる
    messages = list(stage.messages)
    if unsafe:
        messages.append(f"制御文字を含むパスの{unsafe}件は、日本語の文書のレビュー対象から外した。名前を確かめてほしい")
    candidates = authored + others
    if not candidates:
        emit(with_messages({}, messages))
        return
    if not pr_reviewer_definition().is_file():
        if _mark_once(key, "missing-reviewer"):
            messages.append(f"{PR_REVIEWER_AGENT} の定義が見つからないので、日本語の文書のレビューを省略した。"
                            "setup.shを実行したかを確かめてほしい。")
        emit(with_messages({}, messages))
        return
    if is_subagent:
        names = "、".join(Path(path).name for path in candidates)
        messages.append(f"サブエージェントは{PR_REVIEWER_AGENT}を起動できないので、このPR作成は止めない。"
                        f"次の日本語の文書は、レビューしないままPRになる: {names}")
        emit(with_messages({}, messages))
        return
    diffs = _write_pr_diffs(key, root, base_ref, authored, others)
    # 利用者の文書の差分は、レビューに含めないと決まることがあるので、起動の数に入れない
    write_json(_pr_state_path(key), {**state, state_id: {"paths": candidates, "expected": len(diffs.authored) or 1,
                                                         "transcript_offset": _transcript_size(payload)}})
    emit(with_messages(_deny_bash(_pr_reason(base or base_ref, authored, others, diffs)), messages))


def _confluence_path(key: str) -> Path:
    return state_dir() / f"{key}.confluence.json"


class ConfluencePost(NamedTuple):
    """投稿1件。旧 atlassian-http と公式 Atlassian MCP v2 の入力の形の違いを、ここで吸収する。"""
    label: str  # 投稿先のキーの接頭辞。executeWrite では操作名も含める
    fields: dict  # 投稿先を表すキー（pageId、contentId など）を含む入力
    body: str
    content_format: object


def _confluence_post(tool_name: str, tool_input: dict) -> Optional[ConfluencePost]:
    """Confluence への投稿でなければ None を返す。executeWrite は操作名で見分ける。"""
    label, fields = tool_name, tool_input
    if tool_name.endswith(EXECUTE_WRITE_SUFFIX):
        name = tool_input.get("name")
        if not isinstance(name, str) or name not in CONFLUENCE_POST_OPERATIONS:
            return None
        inputs = tool_input.get("inputs")
        label, fields = f"{tool_name}:{name}", inputs if isinstance(inputs, dict) else {}
    body, content_format = _confluence_body(fields)
    return ConfluencePost(label, fields, body, content_format)


def _confluence_body(fields: dict) -> Tuple[str, object]:
    """本文と形式を返す。旧形式は body が文字列で、形式は contentFormat。v2 は body: {format, value} か edits。"""
    body = fields.get("body")
    if isinstance(body, dict):
        return str(body.get("value") or ""), body.get("format")
    if body is None and isinstance(fields.get("edits"), list):
        # 部分編集は JSON のまま下書きにする。レビュワーは文字列だけを直し、構造は変えない
        return json.dumps(fields["edits"], ensure_ascii=False, sort_keys=True), "adf"
    return str(body or ""), fields.get("contentFormat")


def _confluence_target(post: ConfluencePost) -> str:
    for field in CONFLUENCE_TARGET_FIELDS:
        value = post.fields.get(field)
        if value:
            return f"{post.label}:{field}:{value}"
    return f"{post.label}:none"


def _write_draft(key: str, draft_id: str, body: str, content_format: object) -> Path:
    suffix = DRAFT_SUFFIXES.get(str(content_format or ""), ".html")
    path = drafts_dir() / f"{key}-{draft_id[:12]}{suffix}"
    _write_private(path, body)
    return path


def _remove_draft(value: object) -> None:
    """1回目で作った下書きを消す。下書きの置き場の外は、状態ファイルが書き換えられていても消さない。"""
    if isinstance(value, str) and Path(value).parent == drafts_dir():
        Path(value).unlink(missing_ok=True)


def _plain_text(body: str) -> str:
    """本文から文章だけを取り出す。タグ・空白・JSON の書き方の違いは落とす。日本語を含むタグは、文章とみなして残す。"""
    try:
        parsed = json.loads(body)
    except ValueError:
        parsed = None
    text = "\n".join(_json_strings(parsed)) if isinstance(parsed, (dict, list)) else body
    text = HTML_TAG.sub(lambda tag: tag.group() if JP_CHAR.search(tag.group()) else "", text)
    return re.sub(r"\s+", "", html.unescape(text))


def _json_strings(value: object) -> List[str]:
    if isinstance(value, dict):
        return [text for key in sorted(value) for text in _json_strings(value[key])]
    if isinstance(value, list):
        return [text for item in value for text in _json_strings(item)]
    return [value] if isinstance(value, str) else []


def _shown_changes(reviewed: str, sent: str) -> str:
    """レビュー後の文章と送る文章の違いを、確認画面に出す短い一覧にする。文ごとに比べ、長い違いは途中で切る。"""
    before, after = SENTENCE_END.split(reviewed), SENTENCE_END.split(sent)
    if max(len(before), len(after)) > MAX_COMPARED_SENTENCES:
        # 同じ文の繰り返しが多いと、比較が時間予算を超える。超えるとフックが打ち切られて投稿されるので、全体を1つの違いとして出す
        changes = [(reviewed, sent)]
    else:
        changes = [("".join(before[a:b]), "".join(after[c:d]))
                   for tag, a, b, c, d in difflib.SequenceMatcher(None, before, after).get_opcodes() if tag != "equal"]
    lines = [_shown_change(old, new) for old, new in changes[:MAX_SHOWN_CHANGES]]
    if len(changes) > MAX_SHOWN_CHANGES:
        lines.append(f"- ほかに{len(changes) - MAX_SHOWN_CHANGES}か所")
    return "\n".join(lines)


def _shown_change(old: str, new: str) -> str:
    """変わった所が必ず見えるように、前後の同じ部分は少しだけ残して切る。"""
    same_head = len(os.path.commonprefix([old, new]))
    same_tail = len(os.path.commonprefix([old[same_head:][::-1], new[same_head:][::-1]]))
    return (f"- レビュー後: {_excerpt(old, same_head, len(old) - same_tail)}"
            f" → 送る本文: {_excerpt(new, same_head, len(new) - same_tail)}")


def _excerpt(text: str, start: int, end: int) -> str:
    """text[start:end] を、前後の文脈を付けて返す。"""
    if not text:
        return "（なし）"
    first, last = max(0, start - CONTEXT_CHARS), min(len(text), end + CONTEXT_CHARS)
    shown_end = min(last, first + CONTEXT_CHARS + MAX_SHOWN_CHARS)
    # 制御文字と、表示の向きを変える文字や幅の無い文字は、画面の見え方を変えるので落とす
    shown = "".join(char for char in text[first:shown_end] if unicodedata.category(char) not in ("Cc", "Cf"))
    omitted = f"（変わった部分{end - start}文字のうち、先頭だけを表示）" if shown_end < end else ""
    return f"「{'…' if first else ''}{shown}{'…' if shown_end < len(text) else ''}」{omitted}"


def _confluence_reason(draft: Path) -> str:
    return (
        "Confluenceへ送る前に、日本語のレビューが要る。この投稿はまだ送っていない。\n"
        f"本文を下書き {draft} に書き出した。\n"
        f"Agentツールで、subagent_typeを{REVIEWER_AGENT}にしたサブエージェントを起動し、この下書きを渡して。\n"
        "依頼文には、対象のパスを絶対パスでそのまま書く。書かれていないファイルは、レビュワーが直せない。\n"
        "レビュワーには、このセッションで書いた箇所だけを直させること。"
        "HTMLのタグ、data-*属性、ADFの構造は変えさせない。\n"
        "レビューが終わったら、レビュワーが変えた点をユーザーに見せ、投稿してよいかを確かめてから送る。"
        "重要な直しの「元 → 後」の対は、要約せずにそのまま見せる。"
        "ユーザーの確認なしに2回目を送らない。\n"
        "確認が取れたら、直した下書きの内容で、同じツールを同じ投稿先へもう一度呼んで投稿して。"
    )


def handle_pre_tool_use_confluence(payload: dict) -> None:
    tool_name = str(payload.get("tool_name", ""))
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    cleanup_old_state()
    post = _confluence_post(tool_name, tool_input)
    if post is None:
        return
    title = str(post.fields.get("title") or "")
    is_short = count_jp_chars(f"{title}\n{post.body}") < MIN_JP_CHARS
    if is_short and not _confluence_path(session_key(payload)).exists():
        return
    global _deadline
    _deadline = STARTED + time_budget(CONFLUENCE_TIME_BUDGET_SECONDS)
    try:
        key = session_key(payload)
        with session_lock(key):
            _handle_confluence(key, payload, tool_name, post, is_short)
    except Exception as error:  # 終了コード1やタイムアウトでは止まらず投稿される。検査できなかったときはユーザーに確かめる
        print(f"jp-doc-review pre-tool-use-confluence: {type(error).__name__}: {error}", file=sys.stderr)
        _decide("ask", (
            f"Confluenceへ送る前の日本語レビューを検査できなかった（{type(error).__name__}: {error}）。"
            f"このまま{tool_name}で送ってよいかを確かめて。"
        ))


def _handle_confluence(key: str, payload: dict, tool_name: str, post: ConfluencePost, is_short: bool) -> None:
    """1回目は止める。2回目は、レビュワーが完了し、本文がレビュー後の下書きと同じ文章なら通し、通した本文を記録する。

    状態は、投稿が成功したとき（PostToolUse）に消す。投稿先のAPIが失敗したときは状態が残るので、
    同じ本文の再送はレビューをやり直さずに通す。
    短い本文は1回目では止めないが、止めた投稿先へ送るときは、長い本文と同じように比べる。
    """
    target = _confluence_target(post)
    digest = hashlib.sha256(post.body.encode("utf-8")).hexdigest()
    state = read_json(_confluence_path(key))
    entry = state.get(target)
    if entry is None:
        if is_short:
            return
        # 同じ本文を別の投稿先へ送っても、下書きを共有しないように、ファイル名には投稿先も含める
        draft_id = hashlib.sha256(f"{target}\0{post.body}".encode("utf-8")).hexdigest()
        draft = _write_draft(key, draft_id, post.body, post.content_format)
        write_json(_confluence_path(key), {
            **state, target: {"digest": digest, "transcript_offset": _transcript_size(payload), "draft": str(draft),
                              "blocked_at": time.time()},
        })
        _decide("deny", _confluence_reason(draft))
        return
    if entry.get("sent_digest") == digest:
        return
    problem = _review_problem(payload, entry) or _unreviewed_text(entry, post.body)
    if problem:
        _decide("ask", f"{problem}\nこのまま{tool_name}で送ってよいかを確かめて。")
        return
    write_json(_confluence_path(key), {**state, target: {**entry, "sent_digest": digest}})
    draft = entry.get("draft")
    if unlinted_paths(key, [draft] if isinstance(draft, str) else [], entry.get("blocked_at")):
        # 下書きは投稿が成功すると消え（PostToolUse）、失敗すると残る。端末には投稿先を出し、AI には両方の直し方を伝える
        where = str(post.fields.get("title") or "") or target
        emit(lint_notice(f"日本語レビューのリンターが走らないまま{tool_name}で送った。投稿先: {where}", [
            f"日本語レビューのリンター（jp-doc-lint.py）が、{REVIEWER_AGENT}のレビューでこの投稿の下書きに走っていない。この投稿は通した。",
            f"投稿が成功したら、送った本文を同じ投稿先へ更新として送って（作ったページなら、作られたページのIDを指定する）。"
            f"フックが1回目として止め、新しい下書きを作るので、その指示どおりに{REVIEWER_AGENT}を起動する。",
            f"投稿が失敗したら（応答の ok:false など）、下書き {draft} が残っている。同じ本文の再送はレビューし直さずに通るので、"
            f"この下書きを渡して{REVIEWER_AGENT}を起動し直し、直した本文で送り直す。",
            "変えた点をユーザーに見せ、確認を取ってから送る。",
        ], []))


def _review_problem(payload: dict, entry: dict) -> Optional[str]:
    """1回目の後のレビューに問題があれば、その説明を返す。確かめられなかったときも問題として扱う。"""
    try:
        completed = reviewer_completed_after(payload.get("transcript_path"), entry.get("transcript_offset"))
    except TranscriptError as error:
        return f"{REVIEWER_AGENT}のレビューが終わったかを確認できなかった（{error}）。"
    if not completed:
        return f"止めた後に、{REVIEWER_AGENT}のレビューが最後まで終わっていない（起動していない、途中で止まった、失敗した）。"
    return None


def _decide(decision: str, reason: str) -> None:
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }})


def _post_rejected(tool_response) -> bool:
    """ツール呼び出しは成功したが、投稿先が更新を受け付けなかったか。

    公式 Atlassian MCP は、版の競合（snapshot_stale）などを text に入れた JSON の
    {"data": {"ok": false, ...}} で返す。is_error は付かないので PostToolUse が動く。
    """
    blocks = tool_response if isinstance(tool_response, list) else [{"type": "text", "text": tool_response}]
    for block in blocks:
        text = block.get("text") if isinstance(block, dict) else None
        if not isinstance(text, str):
            continue
        try:
            body = json.loads(text)
        except ValueError:
            continue
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, dict) and data.get("ok") is False:
            return True
    return False


def _unreviewed_text(entry: dict, body: str) -> Optional[str]:
    """送る本文の文章が、レビュワーが終わったときの下書きと違えば、その説明を返す。

    今の下書きとは比べない。レビューの後に親のエージェントが下書きへ書き足した文章も、レビューを通っていないからである。
    """
    reviewed = entry.get("reviewed_text")
    if not isinstance(reviewed, str):
        return f"{REVIEWER_AGENT}がこの投稿の下書きをレビューした記録が無い（別の文書のレビューだった、記録に失敗した）。"
    sent = _plain_text(body)
    if sent == reviewed:
        return None
    return (f"本文が、{REVIEWER_AGENT}のレビューが終わった時点から変わった。次の違いはレビューを通っていない。\n"
            f"{_shown_changes(reviewed, sent)}")


def _record_reviewed_drafts(key: str, payload: dict) -> None:
    """終わったレビュワーへの依頼文に書かれた下書きについて、終わった時点の文章を記録する。

    同じレビュワーが再開されてもう一度終わっても、記録し直さない。再開の用件が別でも最初の依頼文は残るので、
    その間に親のエージェントが書き足した文章まで、レビュー済みになるからである。
    """
    if not _confluence_path(key).exists():
        return
    reviewer = payload.get("agent_transcript_path")
    entries = read_entries(reviewer)
    messages = [entry["message"].get("content") for entry in entries
                if entry.get("type") == "user" and isinstance(entry.get("message"), dict)]
    requests = "\n".join(message for message in messages if isinstance(message, str))
    state = read_json(_confluence_path(key))
    for entry in state.values():
        finished = entry.setdefault("reviewed_by", [])
        if entry["draft"] in requests and reviewer not in finished:
            finished.append(reviewer)
            entry["reviewed_text"] = _plain_text(Path(entry["draft"]).read_text(encoding="utf-8"))
    write_json(_confluence_path(key), state)


def handle_post_tool_use_confluence(payload: dict) -> None:
    """投稿が成功したら、その投稿先の状態と下書きを消す。

    失敗したとき（PostToolUseFailure、または応答の ok:false）は消さないので、同じ本文の再送はレビューし直さずに通る。
    """
    tool_name = str(payload.get("tool_name", ""))
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    post = _confluence_post(tool_name, tool_input)
    key = session_key(payload)
    if post is None or not _confluence_path(key).exists() or _post_rejected(payload.get("tool_response")):
        return
    target = _confluence_target(post)
    with session_lock(key):
        state = read_json(_confluence_path(key))
        if target not in state:
            return
        _remove_draft(state[target].get("draft"))
        write_json(_confluence_path(key), {name: value for name, value in state.items() if name != target})


# yomiyasu_lint.py を直接は呼ばせない。HTMLを0文字と数えてPASSにするので、ラッパーを通す
LINT_WRAPPER = Path(__file__).resolve().parent / "jp-doc-lint.py"
COMMAND_SEPARATORS = ("&&", "||", ";", "|", "&", "\n", "\r", "$(", "`", ">", "<")
# 3語目（対象のファイル）は、シェルが何も展開しない形だけ通す。禁止する文字を並べる形だと、
# zsh のグロブ修飾子 (e:...:) のような展開を取りこぼす
SAFE_TARGET = re.compile(r"'[^'\\]+'|[A-Za-z0-9_./-]+")


def _is_linter_command(command: str) -> bool:
    """python3 <リンターのラッパー> <ファイル1つ> の形か。区切りを含むもの、shlexで分けられないものは偽。

    ラッパーは実体で比べる。~/.claude/hooks は設定リポジトリの hooks へのリンクなので、どちらの書き方でも通す。

    1語目と2語目は、引用符やバックスラッシュを含まない生の語でなければならない。シェルは引用符の中の ~ を
    展開しないので、shlexの後に展開すると、シェルが実行するものと食い違う。
    """
    if any(separator in command for separator in COMMAND_SEPARATORS):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    raw_words = command.split(None, 2)  # 3語目は空白を含む引用符付きのことがあるので、分けない
    if len(words) != 3 or len(raw_words) != 3 or words[:2] != raw_words[:2]:
        return False
    program, linter, target = words
    if any(char in word for word in raw_words[:2] for char in "'\"\\") or target.startswith("-"):
        return False
    if not SAFE_TARGET.fullmatch(raw_words[2].rstrip()):
        return False
    if linter.startswith("~/"):
        linter = os.path.expanduser(linter)
    # 相対パスは、フックとシェルでcwdが違うと別のファイルを指すので通さない
    return program == "python3" and os.path.isabs(linter) and os.path.realpath(linter) == str(LINT_WRAPPER)


def handle_pre_tool_use_reviewer_bash(payload: dict) -> None:
    """jp-doc-reviewerのBashをリンターだけに絞る。想定外の入力は、フックのエラーでなく拒否にする。"""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    rewritten_suffix = f" --session {session_key(payload)}"
    if (isinstance(command, str) and command.endswith(rewritten_suffix)
            and _is_linter_command(command[:-len(rewritten_suffix)])):
        # auto mode は書き換えた後の形で打ち直させるので、フックが作る形そのものは書き換えずに通す
        emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}})
        return
    if isinstance(command, str) and _is_linter_command(command):
        # ラッパーが自分のセッションの写しを選べるよう、セッションを足す。レビュワー自身は --session を書けない
        # （3語の形しか通さない）。session_key は安全な文字だけを返すので、クォートは要らない
        emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": {"command": f"{command} --session {session_key(payload)}"},
        }})
        return
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"{REVIEWER_AGENT} が使える Bash はリンターだけ。"
            "python3 ~/.claude/hooks/jp-doc-lint.py '<ファイル>' の形で、区切りや別のコマンドを付けずに呼んで。"
        ),
    }})


# スキル本体（yomiyasu_skill().parent）の外にある、submoduleのルート。scripts/ などの古い版も書き換えさせない
YOMIYASU_SUBMODULE = HOOK_DIR.parent / "vendor" / "yomiyasu"
PROTECTED_CLAUDE_HOME_FILES = ("settings.json", "settings.local.json", "settings.personal.json")


def _allow_path(key: str) -> Path:
    return state_dir() / f"{key}.reviewer-allow.json"


def _requested_files(prompt: str, cwd: object) -> List[str]:
    """依頼文の中で、実在する通常ファイルのパス（実体）を返す。/ を含む語だけを候補にする。"""
    found: List[str] = []
    for word in PATH_LIKE.findall(prompt):
        word = word.rstrip(".,:")
        if "/" not in word:
            continue
        path = Path(os.path.expanduser(word) if word.startswith("~") else word)
        if not path.is_absolute():
            if not (isinstance(cwd, str) and cwd):
                continue
            path = Path(cwd) / path
        real = os.path.realpath(path)
        if os.path.isfile(real) and real not in found:
            found.append(real)
    return found


def _branch_diff_lines(key: str, root: Path, files: List[str]) -> List[str]:
    """root の中の files について、既定のブランチから変わった差分を書き出し、依頼文に足す行を返す。

    比べるのは merge-base と作業ツリー。PRより前のレビューでは、まだコミットしていない変更も対象になる。
    未追跡のファイルは git diff に出ないので、新しいファイルとして名前だけ挙げる。
    """
    relatives = [os.path.relpath(path, root) for path in files]
    literal = [spec for relative in relatives for spec in _pathspecs(relative, {})]
    try:
        base_ref = _resolve_base(root, None)
        merge_base = _git(root, "merge-base", base_ref, "HEAD").strip()
        tracked = {name for name in _git(root, "ls-files", "-z", "--", *literal).split("\0") if name}
        renamed_from = _renamed_from(root, merge_base) if tracked else {}
        changed = [spec for relative in relatives if relative in tracked for spec in _pathspecs(relative, renamed_from)]
        diff = _git(root, "diff", "-M", "--no-color", merge_base, "--", *changed) if changed else ""
        path = None
        if diff:
            # 起動ごとの対象と中身で名前を分ける。並行するレビュワーの差分を上書きしない
            digest = hashlib.sha256("\0".join([str(root), base_ref, *relatives, diff]).encode("utf-8")).hexdigest()
            path = diffs_dir() / f"{key}-{digest[:12]}.diff"
            _write_private(path, diff)
    except (GitError, BudgetError, OSError, UnicodeError) as error:
        # 何も足さない（変更なし）と区別できるよう、作れなかったことを書く
        return [f"- 差分を書き出せなかった（{error}）。対象: {'、'.join(files)}"]
    lines = []
    if path is not None:
        lines.append(f"- {base_ref} から変わった行の差分（まだコミットしていない変更を含む）: {path}")
    new_files = [path for path, relative in zip(files, relatives) if relative not in tracked]
    if new_files:
        lines.append(f"- まだgitに追加されていない新しいファイル（全体が新しい）: {'、'.join(new_files)}")
    return lines


def _diff_note(key: str, agent: str, prompt: str, paths: List[str]) -> Optional[str]:
    """依頼文の末尾に足す、差分の案内。足すものが無ければ None。"""
    if any(directory in prompt for directory in {str(diffs_dir()), os.path.realpath(diffs_dir())}):
        return None  # gh pr create を止めたときに書き出した差分が、もう依頼文にある
    groups: Dict[Path, List[str]] = {}
    for path in paths:
        root, kind = _find_git_root(Path(path).parent)
        if root is not None and kind != "submodule":
            groups.setdefault(root, []).append(path)
    lines = [line for root, files in groups.items() for line in _branch_diff_lines(key, root, files)]
    if not lines:
        return None
    return "\n".join(["", "", f"（jp-doc-review フックが追記）{agent}は git diff を実行できないので、"
                      "依頼文のファイルの差分を書き出した。差分のファイルは Read で読める。直すことはできない。", *lines])


def handle_pre_tool_use_agent(payload: dict) -> None:
    """レビュワーへの依頼文に書かれたファイルを、Editしてよいファイルとして記録する。許可リストは2つのレビュワーで共有する。"""
    tool_input = payload.get("tool_input")
    agent = tool_input.get("subagent_type") if isinstance(tool_input, dict) else None
    if not isinstance(agent, str) or agent not in REVIEWER_AGENTS:
        return
    if payload.get("agent_type"):
        return  # サブエージェントがさらに呼んだ依頼では、許可を広げない
    key = session_key(payload)
    cleanup_old_state()
    cleanup_old_sources()  # 掃除の間引き（1時間）に関係なく、起動のたびに見る
    prompt = tool_input.get("prompt")
    paths = _requested_files(prompt if isinstance(prompt, str) else "", payload.get("cwd"))
    if not paths:
        # systemMessage だけではメインのAIが気づかず、1か所も直せないレビュワーを待ち続けた（2026-12-07）。起動ごと止める
        _decide("deny", (
            f"{agent}への依頼文から、実在するファイルのパスを1件も取り出せなかった。このままでは、レビュワーは1か所も直せない。"
            "直させるファイルを、/ から始まる絶対パスで依頼文に書いて、もう一度起動して。"
            "ファイル名だけ（例: README.md）やディレクトリのパスは、直せるファイルとして扱わない。"
            "日本語やスペースを含むパスは、絶対パスで書いても取り出せない。そのファイルはレビュワーに直させず、ユーザーに伝えて。"
        ))
        return
    with session_lock(key):
        known = _read_allowed(key) or []
        write_json(_allow_path(key), {"paths": [*known, *(path for path in paths if path not in known)]})
        if agent == REVIEWER_AGENT:  # 写しを使うのはリンターの差分の検査だけで、PR作成の前のレビュワーは実行しない
            for path in paths:
                sources().write_snapshot(key, path)  # 差分の検査で比べる原文。レビュワーが直す前の本文
            sources().acquire(key)
    # PRより前の起動では、gh pr create のときの差分がまだ無い。書き出して、依頼文に足す（2026-12-07）
    global _deadline
    _deadline = STARTED + time_budget(AGENT_DIFF_TIME_BUDGET_SECONDS)
    note = _diff_note(key, agent, prompt, paths)
    if note:
        _decide_with_input("allow", {**tool_input, "prompt": prompt + note})


def _decide_with_input(decision: str, updated_input: dict) -> None:
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "updatedInput": updated_input,
    }})


def handle_reviewer_stop(payload: dict) -> None:
    """jp-doc-reviewer の定義の Stop（SubagentStop に変わる）。

    Confluence の下書きは、レビューが終わった時点の文章を記録する。記録に失敗したら、投稿の前に ask になる。
    動いているレビュワーが無くなったら、このセッションの写しを消す。
    """
    key = session_key(payload)
    with session_lock(key):
        try:
            _record_reviewed_drafts(key, payload)
        finally:
            sources().release(key)


def _read_allowed(key: str) -> Optional[List[str]]:
    """許可リストを読む。無い、読めない、形が違うときは None。"""
    try:
        value = json.loads(_allow_path(key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    paths = value.get("paths") if isinstance(value, dict) else None
    if isinstance(paths, list) and all(isinstance(path, str) for path in paths):
        return paths
    return None


def _protected_paths() -> List[str]:
    """レビュワーのEditで書き換えさせないものの実体。制限の仕組みそのもの。許可リストに入っていても守る。"""
    paths = [yomiyasu_skill().parent, YOMIYASU_SUBMODULE, Path(__file__).resolve().parent, reviewer_definition(),
             pr_reviewer_definition(), diffs_dir(),
             state_dir() / "sources",
             *(claude_home() / name for name in PROTECTED_CLAUDE_HOME_FILES)]
    return [os.path.realpath(path) for path in paths]


def _is_editable(key: str, file_path: str, cwd: object) -> bool:
    path = Path(file_path)
    if not path.is_absolute() and isinstance(cwd, str) and cwd:
        path = Path(cwd) / path
    real = os.path.realpath(path)
    if any(real == protected or real.startswith(protected + os.sep) for protected in _protected_paths()):
        return False
    if os.path.dirname(real) == os.path.realpath(state_dir()):
        return False  # 許可リストなどの状態ファイル。下書き（drafts/）はレビュワーが直す対象なので、直下だけを守る
    return real in (_read_allowed(key) or [])


def handle_pre_tool_use_reviewer_edit(payload: dict) -> None:
    """レビュワーのEditを、依頼文に書かれたファイルだけに絞る。想定外の入力と許可リストの不備は拒否にする。"""
    tool_input = payload.get("tool_input")
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if isinstance(file_path, str) and file_path and _is_editable(session_key(payload), file_path, payload.get("cwd")):
        return
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            "日本語文書のレビュワーは、依頼文に書かれたファイルだけを直せる。"
            "yomiyasuの置き場、フック、自身の定義、設定ファイルは、依頼文に書かれていても直せない。"
        ),
    }})


def handle_post_tool_use(payload: dict) -> None:
    """何もしない。書き込みの記録はやめた（ADR 0025）。setup.sh をやり直す前の古い settings.json が呼ぶので、入口だけ残す。"""


HANDLERS = {
    "post-tool-use": handle_post_tool_use,
    "pre-tool-use-bash": handle_pre_tool_use_bash,
    "pre-tool-use-confluence": handle_pre_tool_use_confluence,
    "post-tool-use-confluence": handle_post_tool_use_confluence,
    "pre-tool-use-agent": handle_pre_tool_use_agent,
    "pre-tool-use-reviewer-bash": handle_pre_tool_use_reviewer_bash,
    "pre-tool-use-reviewer-edit": handle_pre_tool_use_reviewer_edit,
    "reviewer-stop": handle_reviewer_stop,
}


FAIL_CLOSED_EVENTS = {"pre-tool-use-reviewer-bash", "pre-tool-use-reviewer-edit"}


def _deny_after_error(event: str, error: Exception) -> None:
    """制限のフックは、検査できなかったときに通さず、止める側に倒す。終了コード1は止めたことにならない。"""
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"{REVIEWER_AGENT}の操作を確かめられなかったので止めた（{type(error).__name__}: {error}）",
    }})


def main(argv: List[str]) -> int:
    if len(argv) != 2 or argv[1] not in HANDLERS:
        print(f"使い方: {Path(argv[0]).name} <{'|'.join(HANDLERS)}>", file=sys.stderr)
        return 1
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            raise ValueError("入力が空")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("入力がJSONオブジェクトではない")
        HANDLERS[argv[1]](payload)
    except Exception as error:  # 検査できなかったことを黙って通さず、フックのエラーとして画面に出す
        print(f"jp-doc-review {argv[1]}: {type(error).__name__}: {error}", file=sys.stderr)
        if argv[1] in FAIL_CLOSED_EVENTS:
            _deny_after_error(argv[1], error)
            return 0
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
