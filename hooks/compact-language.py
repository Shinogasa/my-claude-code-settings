#!/usr/bin/env python3
"""圧縮（compaction）の前後で、応答の言語を日本語に保つClaude Codeフック（PreCompact / SessionStart の compact）。

- PreCompact: 標準出力が、圧縮の要約を作るときの指示になる。要約を日本語で書かせる
- SessionStart（source が compact）: 標準出力が、圧縮の後の文脈に入る。日本語で書く指示を入れ直す

経緯: 会話記録の測定（bin/measure-response-language.py、2026-12-04）で、英語の応答は圧縮の前で8%、
日本語の要約の後で12%、英語の要約の後で20%だった。要約は30件中18件が英語で、`language: japanese` を
入れた後も5件すべてが英語だった。効果は同じスクリプトで、要約の言語と圧縮後の割合を測って確かめる。

PreCompact が終了コード2で終わると圧縮そのものが止まり、作業を続けられなくなる。
そのため、読めない入力や想定外のイベントでは、何も出さずに0で終える（fail-open）。
"""
import json
import sys

SUMMARY_INSTRUCTION = (
    "要約は日本語で書く。コード、識別子、コマンド、ファイルパス、エラーメッセージ、ユーザーの発言の引用は原文のまま残す。"
    "圧縮の後の会話はこの要約を手本にして続くので、要約が英語だと、その後の応答も英語になりやすい。"
)
REINJECTED_RULE = (
    "会話を圧縮した直後。ユーザーへの応答は日本語で書く。ツールの合間に書く1行の途中経過も日本語で書く。"
    "要約、ツールの出力、通知、レビュー本文が英語でも、それに合わせて英語にしない。"
    "コード、識別子、引用は原文のまま残す。"
)


def message_for(payload: dict) -> str:
    event = payload.get("hook_event_name")
    if event == "PreCompact":
        return SUMMARY_INSTRUCTION
    # matcher で compact に絞って登録するが、登録を誤っても圧縮の後以外では黙る
    if event == "SessionStart" and payload.get("source") == "compact":
        return REINJECTED_RULE
    return ""


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, ValueError):
        return 0
    if not isinstance(payload, dict):
        return 0
    message = message_for(payload)
    if message:
        print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
