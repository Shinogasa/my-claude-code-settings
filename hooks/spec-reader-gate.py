#!/usr/bin/env python3
"""設計完了時（writing-plans の前）に、新しい設計書の読み手確認を促すClaude Codeフック。

使い方: spec-reader-gate.py <pre-tool-use-skill|user-prompt-expansion>（入力はstdinのJSON）
設計書: docs/superpowers/specs/2026-12-10-spec-outside-reader-design.md
"""
import functools
import json
import os
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
import spec_reader  # noqa: E402
from hook_support import TranscriptError, emit, with_messages  # noqa: E402

TIME_BUDGET_SECONDS = 20


def _deny(reason: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def _find_git_root(cwd: str) -> Optional[Path]:
    """cwd から親へ .git（ディレクトリも、worktree のファイルも）を探す。無ければ None。"""
    current = Path(os.path.realpath(cwd))
    for directory in (current, *current.parents):
        if (directory / ".git").exists():
            return directory
    return None


def _decide(payload: dict, root: Path, deadline: float) -> Tuple[dict, List[str]]:
    """手順3〜8。(出力, 画面に出す文) を返す。例外は呼び出し側が「<error>」の止めとして扱う。"""
    spec_reader.cleanup_old_state()
    git = functools.partial(spec_reader.safe_git, deadline=deadline)
    scan = spec_reader.new_specs_at_design(git, root, spec_reader.resolve_base(git, root))
    messages = spec_reader.excluded_messages(scan)
    if not scan.paths:
        return {}, messages
    if not spec_reader.agent_definition().is_file():
        return {}, messages + [
            f"{spec_reader.READER_AGENT} の定義が見つからない（{spec_reader.agent_definition()}）ので、"
            "設計書の読み手確認を省略した。setup.sh を実行したかと、定義を含むブランチを開いているかを確かめてほしい。"]
    # 確認済みの記録は、読み手役の起動が完了した設計書にだけ付ける。終わらなかった起動で付けると、PR 作成時の段も起動を省く
    completed: List[str] = []
    incomplete: List[str] = []
    transcript_error: Optional[TranscriptError] = None
    for path in scan.paths:
        try:
            done = spec_reader.reader_completed(payload.get("transcript_path"), path)
        except TranscriptError as error:  # 読めないときは、どれも完了していないとみなす
            transcript_error = error
            done = False
        (completed if done else incomplete).append(path)
    if transcript_error:
        messages.append(
            f"会話記録を読めなかったので、{spec_reader.READER_AGENT} の起動が完了したかを確認できなかった（{transcript_error}）")
    names = "、".join(Path(path).name for path in incomplete)
    if incomplete and payload.get("agent_type"):
        return {}, messages + [
            f"サブエージェントは {spec_reader.READER_AGENT} を起動できないので止めない。読み手確認をしないまま計画に進む設計書: {names}"]
    if not incomplete:
        spec_reader.record_confirmed(completed)
        return {}, messages
    key = spec_reader.session_key(payload)
    if any(not spec_reader.design_stopped(key, path) for path in incomplete):
        spec_reader.mark_design_stopped(key, incomplete)
        return _deny(spec_reader.design_reason(incomplete)), messages
    spec_reader.record_confirmed(completed)
    return {}, messages + [
        f"{spec_reader.READER_AGENT} の起動が完了しておらず、読み手確認をしないまま計画に進む設計書: {names}"]


def _on_error(key: str, error: Exception) -> Tuple[dict, List[str]]:
    """セッションごとに1回だけ止め、2回目は知らせて通す。止めた記録を書けないときも、黙って通さずに止める。"""
    detail = f"{type(error).__name__}: {error}"
    print(f"spec-reader-gate pre-tool-use-skill: {detail}", file=sys.stderr)
    try:
        if not spec_reader.design_stopped(key, spec_reader.ERROR_STOP_KEY):
            spec_reader.mark_design_stopped(key, [spec_reader.ERROR_STOP_KEY])
            return _deny(f"設計書の読み手確認の対象を確かめられなかったので、writing-plans はまだ読み込んでいない（{detail}）。"
                         "原因を直すか、同じ内容でもう一度 writing-plans を呼ぶと、2回目は止めない。"), []
        return {}, [f"設計書の読み手確認の対象を確かめられないまま、計画に進む（{detail}）"]
    except Exception as recording:
        path = spec_reader.design_stops_path(key)
        return _deny(f"設計書の読み手確認の対象を確かめられず（{detail}）、止めた記録も書けなかった"
                     f"（{type(recording).__name__}: {recording}）。writing-plans はまだ読み込んでいない。"
                     f"状態ファイル {path} が壊れているなら、消してからもう一度呼ぶ。"), []


def pre_tool_use_skill(payload: dict) -> None:
    tool_input = payload.get("tool_input")
    skill = tool_input.get("skill") if isinstance(tool_input, dict) else None
    if not isinstance(skill, str) or skill not in spec_reader.WRITING_PLANS_SKILLS:
        return
    key = spec_reader.session_key(payload)
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        raise ValueError("入力にcwdが無く、リポジトリを決められない")
    root = _find_git_root(cwd)
    if root is None:
        return
    deadline = time.monotonic() + TIME_BUDGET_SECONDS
    try:
        decision, messages = _decide(payload, root, deadline)
    except Exception as error:
        decision, messages = _on_error(key, error)
    emit(with_messages(decision, messages))


def user_prompt_expansion(payload: dict) -> None:
    if payload.get("command_name") in spec_reader.WRITING_PLANS_COMMANDS:
        emit({"hookSpecificOutput": {"hookEventName": "UserPromptExpansion",
                                     "additionalContext": spec_reader.EXPANSION_CONTEXT}})


HANDLERS = {"pre-tool-use-skill": pre_tool_use_skill, "user-prompt-expansion": user_prompt_expansion}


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
    except Exception as error:  # 入力が壊れていて検査できなかったことを黙って通さず、フックのエラーとして画面に出す
        print(f"spec-reader-gate {argv[1]}: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
