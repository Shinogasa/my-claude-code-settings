#!/usr/bin/env python3
"""毎回の応答の末尾に「学習外の観測」の一行が無ければ差し戻すClaude Codeフック。

使い方: off-learning-observation-check.py stop（入力はstdinのJSON）
規約: rules/off-learning-observations.md
設計: docs/adr/0063-off-learning-observations.md の決定6

確かめられるのは一行の有無と形式だけで、観測の中身が正しいかは確かめられない。
Stopで走るので、本文は表示された後になる。役割は書き忘れの検出である。
限界: 同じターンのどこかに一行があれば通す。応答の末尾にあるかは見ない。

非対話（claude -p）の見分け方:
  環境変数 CLAUDE_CODE_ENTRYPOINT が "sdk" で始まるなら非対話とみなして確かめない。
  出典: 2026-12-05 に bin/claude-headless（claude -p）で Stop フックの環境を書き出して実測し、
  sdk-cli だった。対話セッション（親）では cli だった。Stop の入力JSONのキー
  （background_tasks, cwd, effort, hook_event_name, last_assistant_message, permission_mode,
  prompt_id, session_crons, session_id, stop_hook_active, transcript_path）には
  対話かどうかを示すものが無い。claude-code-best-practice の hooks の資料にも記載が無かった。
  未知の値や未設定は対話として扱い、検査を黙って外さない。
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Mapping, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hook_support import (  # noqa: E402
    TranscriptError, after_last_compact, emit, read_entries, since_last_prompt,
)

MODES = "overturn|articulate|critiqued"
# 推敲で起きやすい揺れ（全角コロン、ダッシュの種類、行頭の装飾、太字・バッククォート、末尾の句点や空白、
# modeの大文字）は受け付ける。区切りの空白は [ \t] に限り、改行をまたいで次の行を要約と取り違えない。行頭は code-learning-check.py の JUDGMENT_LINE と同じく `^\W*` で装飾を許す
DASHES = "—–―ー−-"
OBSERVATION_LINE = re.compile(
    rf"^\W*学習外の観測\**[:：][ \t]*(?:なし(?=[ \t\r。.`*]*$)|(?:{MODES})[ \t]*[{DASHES}]+[ \t]*\S)",
    re.MULTILINE | re.IGNORECASE)
FORMATS = "学習外の観測: <mode> — <抽象化した要約>\n学習外の観測: なし"


def assistant_texts(entries: List[dict]) -> List[str]:
    texts = []
    for entry in entries:
        message = entry.get("message") if entry.get("type") == "assistant" else None
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
    return texts


def check(payload: dict, env: Mapping[str, str]) -> Optional[dict]:
    if env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return None
    try:
        window = since_last_prompt(after_last_compact(read_entries(payload.get("transcript_path"))))
    except TranscriptError as error:
        return {"systemMessage": f"学習外の観測の確認: 会話記録を読めなかったので確認していない（{error}）"}
    # Stopの時点では最後の本文がまだ会話記録に無いことがある。入力の本文も検索に含める
    last_message = payload.get("last_assistant_message")
    texts = assistant_texts(window) + ([last_message] if isinstance(last_message, str) else [])
    if any(OBSERVATION_LINE.search(text) for text in texts):
        return None
    if payload.get("stop_hook_active"):
        return {"systemMessage": "学習外の観測の確認: 一行が無いまま応答が終わった"}
    reason = ("毎回の応答の末尾に、rules/off-learning-observations.md の「学習外の観測」の一行が無い。"
              f"次のどちらかの形式で書いて。\n{FORMATS}\n"
              f"mode は {MODES.replace('|', ' / ')} のどれか。")
    return {"decision": "block", "reason": reason}


def main(argv: List[str]) -> int:
    if len(argv) != 2 or argv[1] != "stop":
        print(f"使い方: {Path(argv[0]).name} stop", file=sys.stderr)
        return 1
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("入力がJSONオブジェクトではない")
        result = check(payload, os.environ)
        if result:
            emit(result)
    except Exception as error:  # 検査できなかったことを黙って通さず、フックのエラーとして画面に出す
        print(f"off-learning-observation-check: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
