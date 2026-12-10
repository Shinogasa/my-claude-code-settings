"""設計書を会話の外の読み手に読ませるための、設計書の検出と安全な git 実行。

フックの入口ではなく、他のフックから import されるモジュール。
設計書: docs/superpowers/specs/2026-12-10-spec-outside-reader-design.md
ADR: docs/adr/0071-*.md
"""
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Callable, List, NamedTuple, Optional

READER_AGENT = "outside-reader"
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
