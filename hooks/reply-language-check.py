#!/usr/bin/env python3
"""読ませる文章が英語なら、日本語で出し直させるClaude Codeフック。

使い方: reply-language-check.py stop|ask（入力はstdinのJSON）
設計: docs/superpowers/specs/2026-12-16-reply-language-check-design.md

- stop: ターンの最後の報告（last_assistant_message）が英語なら、decision: block で書き直させる。
  stop_hook_active が true なら通す（差し戻しは1回まで）。そのため、別の Stop フックが先に差し戻すと、
  書き直した英語の報告は検査されずに通る（設計判断3の失敗するケース）
- ask: AskUserQuestion（PreToolUse）の問い・見出し・選択肢のラベルと説明をつないで判定し、英語なら毎回拒否する。
  例外は作らない（設計判断4）
- 英語の判定は bin/measure-response-language.py の language_of をそのまま使う（設計判断5）
- CLAUDE_CODE_ENTRYPOINT が "sdk" で始まる非対話の実行では検査しない（設計判断6）
- 判定の関数を読み込めないときは、検査せずに通し、systemMessage で検査しなかったことを知らせる
"""
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Callable, List, Mapping, Optional

MEASURE_SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "measure-response-language.py"

STOP_REASON = (
    "最後の報告が英語で書かれていた。同じ内容を日本語で書き直して、もう一度報告して。"
    "コード・識別子・パス・引用は原文のままでよい。"
    "ユーザーが英語の出力を求めていたなら、書き直さずにそのまま終えてよい。"
)

ASK_REASON = (
    "AskUserQuestion の問いが英語で書かれていた。問い・見出し・選択肢を日本語にして、もう一度呼び出して。"
    "英語の素材（レビュー本文、コミットメッセージの候補など）は、「」で囲むかコードの形で載せれば英語として数えない。"
)


def load_language_of() -> Callable[[str], str]:
    spec = importlib.util.spec_from_file_location("measure_response_language", MEASURE_SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"{MEASURE_SCRIPT} を読み込めない")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.language_of


def is_non_interactive(env: Mapping[str, str]) -> bool:
    return env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")


def check_stop(payload: dict, env: Mapping[str, str],
               language_of: Callable[[str], str]) -> Optional[dict]:
    if is_non_interactive(env) or payload.get("stop_hook_active"):
        return None
    message = payload.get("last_assistant_message")
    if not isinstance(message, str) or language_of(message) != "en":
        return None
    return {"decision": "block", "reason": STOP_REASON}


def ask_text(tool_input: dict) -> str:
    """画面に表示される項目（問い・見出し・選択肢のラベルと説明）を、1項目1行でつなぐ。"""
    questions = tool_input.get("questions") if isinstance(tool_input, dict) else None
    if not isinstance(questions, list):
        return ""
    lines = []
    for item in questions:
        if not isinstance(item, dict):
            continue
        lines += [item.get("question"), item.get("header")]
        options = item.get("options")
        for option in options if isinstance(options, list) else []:
            if isinstance(option, dict):
                lines += [option.get("label"), option.get("description")]
    return "\n".join(line for line in lines if isinstance(line, str))


def check_ask(payload: dict, env: Mapping[str, str],
              language_of: Callable[[str], str]) -> Optional[dict]:
    if is_non_interactive(env):
        return None
    if language_of(ask_text(payload.get("tool_input"))) != "en":
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": ASK_REASON}}


CHECKS = {"stop": check_stop, "ask": check_ask}


def main(argv: List[str]) -> int:
    if len(argv) != 2 or argv[1] not in CHECKS:
        print(f"使い方: {Path(argv[0]).name} stop|ask", file=sys.stderr)
        return 1
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("入力がJSONオブジェクトではない")
        if is_non_interactive(os.environ):
            return 0
        try:
            language_of = load_language_of()
        except Exception as error:  # 検査できなかったことを黙って通さず、画面に出す
            print(json.dumps({"systemMessage": (
                "reply-language-check: 英語の判定（bin/measure-response-language.py）を読み込めず、"
                f"検査しなかった（{type(error).__name__}: {error}）")}, ensure_ascii=False))
            return 0
        result = CHECKS[argv[1]](payload, os.environ, language_of)
        if result:
            print(json.dumps(result, ensure_ascii=False))
    except Exception as error:  # 想定外の失敗は、フックのエラーとして画面に出す
        print(f"reply-language-check: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
