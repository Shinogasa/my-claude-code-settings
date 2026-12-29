#!/usr/bin/env python3
"""PreToolUse(Bash)フック: マージ済みPRのブランチへコミットしようとしたら止める。

背景:
  PRがマージされた後も同じブランチでコミットを続ける事故が2回起きた（PR #22、PR #28）。
  git status も git push も成功し、gh pr view はマージ済みのPRの古い状態を正常に返すので、
  症状が正常系と区別できない。コミットのたびにPRの状態を照会して気づかせる。

挙動:
  コマンドの位置にある git commit だけを対象にする。コミット先のブランチのPRを gh で照会し、
  開いているPRが無く、マージ済みのPRがあれば止める（deny）。クローズされただけのPRは警告に留める。
  既定のブランチ（main / master）と detached HEAD は照会しない（直接のコミットは別のフックが止める）。

  コミット先は、cwd を起点に、同じコマンドの中の cd と git -C を guard-dangerous-bash.py と同じ手順で追って決める。
  候補が複数あるとき（コミットが2つある、cd の後ろが && でない）は、どれか1つでもマージ済みなら止める。
  変数や cd - などでコミット先を決められないときは、確かめられなかったことを表示して通す
  （この形のコミットは guard-dangerous-bash.py が止める。すり抜けても push の前なら戻せる）。

  照会に失敗したとき（gh が無い、認証が無い、ネットワークに届かない、時間切れ）は、
  確かめられなかったことを表示して通す。フック自身が作業を止め続けないことを優先する。

判断の経緯: tasks/backlog.md の「マージ済み PR のブランチに作業を積み続ける事故」（2026-10-03にコミット時の照会を選んだ）
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional, Set, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import NOT_RUN_NOTE  # noqa: E402

COMMIT_TEXT = re.compile(r"\bgit\b.*\bcommit\b", re.DOTALL)
DEFAULT_BRANCHES = {"main", "master", "HEAD"}
GH_TIMEOUT_SECONDS = 5
GIT_TIMEOUT_SECONDS = 5


def _load_guard():
    """guard-dangerous-bash.py を読み込む。cd の移動先の解決を、直接コミットの判定とそろえるために使う。"""
    spec = importlib.util.spec_from_file_location("guard_dangerous_bash", HOOK_DIR / "guard-dangerous-bash.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def commit_directories(command: str, cwd: str) -> Set[Optional[str]]:
    """git commit を実行しうるディレクトリの集合を返す。コミットが無ければ空。決められない候補は None になる。

    引用符の中（echo の文字列など）は1語として扱うので、コミットとみなさない。
    """
    guard = _load_guard()
    tokens = guard.tokenize_command(guard.strip_heredocs(command))
    if tokens is None:
        return {guard.UNRESOLVED}
    candidates = {os.path.abspath(cwd)}
    seen, directories = set(candidates), set()
    cdpath_possible = "CDPATH" in command or bool(os.environ.get("CDPATH"))
    outer = []  # 外側のシェルの状態。サブシェルの中の cd は、括弧を出ると効かない
    for previous_op, words, next_op, _raw in guard.split_with_operators(tokens):
        for char in previous_op:
            if char == "(":
                outer.append((candidates, seen))
            elif char == ")" and outer:
                candidates, seen = outer.pop()
        previous_op = previous_op.replace("(", "").replace(")", "")  # 残りは、括弧の無いコマンドと同じ区切りとして扱う
        if guard.operator_kind(previous_op) in ("SEQ", "BREAK"):
            candidates = set(seen)
        candidates = guard.apply_directory_change(previous_op, words, next_op, candidates, cdpath_possible)
        seen = seen | candidates  # 外側に積んだ集合を書き換えない
        if guard.is_git_commit(words):
            targets = guard.git_target_dirs(words, candidates)
            # 移動先を決められない cd の後は、移動前の場所も候補に残る。そこを調べても当て推量になるので外す
            directories |= {guard.UNRESOLVED} if guard.UNRESOLVED in targets else targets
    return directories


def _git(directory: Path, *args: str) -> Optional[str]:
    try:
        result = subprocess.run(["git", "-C", str(directory), *args], capture_output=True, text=True,
                                timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def check(directory: str) -> Tuple[Optional[str], Optional[str]]:
    """directory のブランチのPRを照会し、(止める理由, 知らせる文) を返す。問題が無ければどちらも None。"""
    branch = _git(Path(directory), "symbolic-ref", "--quiet", "--short", "HEAD")
    if not branch or branch in DEFAULT_BRANCHES:
        return None, None
    try:
        result = subprocess.run(
            ["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "number,state,url", "--limit", "20"],
            cwd=directory, capture_output=True, text=True, timeout=GH_TIMEOUT_SECONDS,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"終了コード {result.returncode}")
        prs = json.loads(result.stdout or "[]")
        if not isinstance(prs, list):
            raise ValueError("gh の出力が一覧ではない")
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as error:
        return None, f"ブランチ '{branch}' のPRがマージ済みかを確かめられなかった（{type(error).__name__}: {error}）"
    states = {pr.get("state") for pr in prs if isinstance(pr, dict)}
    if "OPEN" in states:
        return None, None
    merged = [pr for pr in prs if isinstance(pr, dict) and pr.get("state") == "MERGED"]
    if merged:
        numbers = "、".join(f"#{pr.get('number')}" for pr in merged)
        return (
            f"{directory} のブランチ '{branch}' のPR（{numbers}）はマージ済みで、開いているPRが無い。"
            "このままコミットしても、どのPRにも載らない。\n"
            "git switch -c <新しいブランチ> で移ってからコミットして（未コミットの変更は引き継がれる）。"
            "切り替えとコミットは、別々のコマンドで実行して（このフックはコマンドを実行する前のブランチを調べるので、"
            "&& でつなぐとまた止まる）。\n"
            "PRを作る前に git rebase origin/main で、マージ済みのコミットを取り除く。\n"
            "別のリポジトリへコミットするつもりなら、git -C <リポジトリのパス> commit の形で実行し直して"
            "（cd の後ろが && でないと、cd が失敗したときのコミット先も調べる）。\n"
            "意図して続ける場合は、ユーザー自身が端末でコミットする。"
        ), None
    closed = [pr for pr in prs if isinstance(pr, dict) and pr.get("state") == "CLOSED"]
    if closed:
        numbers = "、".join(f"#{pr.get('number')}" for pr in closed)
        return None, f"ブランチ '{branch}' のPR（{numbers}）はクローズされている。開いているPRは無い。"
    return None, None


def main() -> int:
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    if not isinstance(command, str) or not isinstance(cwd, str) or not cwd:
        return 0
    if not COMMIT_TEXT.search(command):
        return 0  # ほとんどの Bash 呼び出しはここで終わる
    directories = commit_directories(command, cwd)
    known = sorted(directory for directory in directories if directory is not None)
    with ThreadPoolExecutor() as pool:  # 順に照会すると、settings.json の timeout（15秒）を超えうる
        results = list(pool.map(check, known))
    reasons = [reason for reason, _ in results if reason]
    messages = [message for _, message in results if message]
    if len(known) < len(directories):
        messages.append("コミット先のリポジトリを決められず、ブランチのPRがマージ済みかを確かめられなかった")
    output = {}
    if reasons:
        output["hookSpecificOutput"] = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "\n\n".join([*reasons, NOT_RUN_NOTE]),
        }
    if messages:
        output["systemMessage"] = "\n".join(messages)
    if output:
        print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # 検査できなかったことを黙って通さず、画面に出す
        print(f"block-commit-on-merged-pr: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
