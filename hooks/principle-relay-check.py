#!/usr/bin/env python3
"""原則レビューの問いを聞いたターンで、親が見せるべき行を落としていたら差し戻すClaude Codeフック。

使い方: principle-relay-check.py stop（入力はstdinのJSON）
設計: docs/superpowers/specs/2026-12-04-principle-relay-check-design.md

確かめるのは行の見出しの有無だけで、中身がレビュワーの出力と一致するかは確かめない。
親が問いを外したのに「決着済みとして外した問い: なし」と書いた場合は検出できない（設計で受け入れた）。
"""
import json
import re
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hook_support import (  # noqa: E402
    TranscriptError, after_last_compact, emit, read_entries, since_last_prompt,
)

# 原則レビューの問いの見出し（hooks/principle-review.py の指示文の「見出しは Q<番号> <原則ID>」）
PRINCIPLE_HEADER = re.compile(r"^Q\d+\s+P\d{2}[a-z]$")
REQUIRED_LABELS = (
    "決着済みとして外した問い:",
    "ほかに引っかかった原則:",
    "照らし合わせた原則:",
    "not_applicable で外した原則:",
)


def _parts(entry: dict) -> list:
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []


def is_principle_question(part: dict) -> bool:
    if part.get("type") != "tool_use" or part.get("name") != "AskUserQuestion":
        return False
    tool_input = part.get("input")
    questions = tool_input.get("questions") if isinstance(tool_input, dict) else None
    return isinstance(questions, list) and any(
        isinstance(question, dict) and PRINCIPLE_HEADER.match(str(question.get("header", "")).strip())
        for question in questions)


def texts_after_last_question(entries: List[dict]) -> Optional[List[str]]:
    """最後の原則レビューの問いより後のアシスタントの本文。問いが無ければ None。"""
    last = None
    for index, entry in enumerate(entries):
        if entry.get("type") == "assistant" and any(is_principle_question(part) for part in _parts(entry)):
            last = index
    if last is None:
        return None
    return [part["text"] for entry in entries[last + 1:] if entry.get("type") == "assistant"
            for part in _parts(entry) if part.get("type") == "text" and isinstance(part.get("text"), str)]


def check(payload: dict) -> Optional[dict]:
    try:
        window = since_last_prompt(after_last_compact(read_entries(payload.get("transcript_path"))))
    except TranscriptError as error:
        return {"systemMessage": f"原則レビューの確認: 会話記録を読めなかったので確認していない（{error}）"}
    texts = texts_after_last_question(window)
    if texts is None:
        return None
    # Stopの時点では、最後の本文がまだ会話記録に書かれていないことがある
    last_message = payload.get("last_assistant_message")
    if isinstance(last_message, str):
        texts.append(last_message)
    # 見出しは行の頭（箇条書きの記号や空白の後）にあるものだけ数える。文中で並べただけの応答を通さない
    heads = {line.strip().lstrip("-*・ ").strip() for text in texts for line in text.splitlines()}
    missing = [label for label in REQUIRED_LABELS if not any(head.startswith(label) for head in heads)]
    if not missing:
        return None
    if payload.get("stop_hook_active"):
        return {"systemMessage": f"原則レビューの確認: {'、'.join(missing)} の行が無いまま応答が終わった"}
    reason = ("原則レビューの問いを聞き終えたのに、見せるべき行が無い: " + "、".join(missing) + "\n"
              "レビュワーの出力から、これらの行をそのまま書き写して見せて。中身が無い行も「なし」と書く。")
    return {"decision": "block", "reason": reason}


def main(argv: List[str]) -> int:
    if len(argv) != 2 or argv[1] != "stop":
        print(f"使い方: {Path(argv[0]).name} stop", file=sys.stderr)
        return 1
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("入力がJSONオブジェクトではない")
        result = check(payload)
        if result:
            emit(result)
    except Exception as error:  # 検査できなかったことを黙って通さず、フックのエラーとして画面に出す
        print(f"principle-relay-check: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
