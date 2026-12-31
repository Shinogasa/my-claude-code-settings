#!/usr/bin/env python3
"""依頼の種類に応じた進め方の提案を促す文を、エージェントの文脈へ差し込むClaude Codeフック。

使い方: suggest-skill-routing.py {user-prompt-submit|user-prompt-expansion}（入力はstdinのJSON）
規約: rules/skill-routing.md
設計: docs/adr/0070-skill-routing-suggest-hook.md

- user-prompt-submit: 発言のたびに、提案の条件と行動の制約を差し込む。発言の内容は判定しない（判断はエージェントに任せる）
- user-prompt-expansion（matcher pstack:.*）: /pstack:* の展開時に、pstack で進める間の優先順位を差し込む

差し込まない場合（何も出力しない）:
- 非対話。CLAUDE_CODE_ENTRYPOINT が "sdk" で始まるとき。未知の値や未設定は対話として扱う。
  2026-12-05 の実測で、claude -p は sdk-cli、対話の CLI は cli だった
- submit で、先頭の空白を除いた発言がスラッシュコマンドの形のとき。ユーザーが手順を明示したターンなので
- submit で、Claude Code が自分で始めたターン（バックグラウンドの完了通知）のとき

2026-12-09 の実機確認（.claude/settings.local.json に記録だけのプローブを登録して測った）:
- UserPromptExpansion は /pstack:poteto-help で発火し、command_name は "pstack:poteto-help" で matcher pstack:.* が当たった。
  スラッシュコマンドでは UserPromptSubmit が展開前の1行で先に発火する
- バックグラウンドの完了通知で始まるターンでも UserPromptSubmit が発火し、prompt は "<task-notification>" で始まった
- CLAUDE_CODE_ENTRYPOINT は CLI と Rex（中で CLI を動かす端末アプリ）でどちらも "cli"。
  Remote Control・VS Code・デスクトップは未確認

状態は持たない（状態ファイルも会話記録の解析も無い）。発言を止めない: decision: block を出さず、終了コード2で終えない
（UserPromptSubmit では終了コード2で発言が消える）。入力が読めないときは systemMessage で故障を知らせる。
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import TASK_NOTIFICATION, emit  # noqa: E402

SUBMIT = "user-prompt-submit"
EXPANSION = "user-prompt-expansion"
EVENT_NAMES = {SUBMIT: "UserPromptSubmit", EXPANSION: "UserPromptExpansion"}
# 名前は / を含まず、英数字と : - _ だけ。/tmp/foo/bar のようなパスは、名前の直後が / なので当たらない
SLASH_COMMAND = re.compile(r"^/[A-Za-z0-9_:-]+(?:\s|$)")
AUTO_TURN_PREFIXES: Tuple[str, ...] = (TASK_NOTIFICATION,)
SUBMIT_CONTEXT = (
    "進め方の提案（rules/skill-routing.md）: 今の作業が基準表の提案対象に当たり、現在のタスクでその種類の手順がまだ採否されていなければ、"
    "採否を聞く前に、`進め方の提案: <手順> — <理由>` を、応答の本文の1行か確認の問いの書き出しに、口調に合わせて言い換えずにそのまま書く"
    "（例: `進め方の提案: superpowers brainstorming — 前提を1問ずつ詰めてから作るため`）。"
    "採否が決まるまで Skill の起動もファイルの編集もせずにターンを終える。\n"
    "原因が未特定の不具合は、編集せずに読み取りと再現で原因を探し、特定できたか編集が要るようになった時点で提案する。"
    "採否済みか提案対象外なら、この指示には触れずにそのまま進める。"
)
# 優先順位の全文はここだけにある。rules/skill-routing.md には、差し込むことだけを書いている
EXPANSION_CONTEXT = (
    "pstack は聞かずに進めることを原則にしているが、次の場面では、それより優先して止まり、ユーザーを待つ。\n"
    "1. 作業中に依頼の種類が変わったとき。rules/skill-routing.md に従って、進め方を提案し直す。"
    "2. 完了条件の合意（rules/fix-completion-criteria.md）。完了条件の対象のタスクでは、計測や編集を始める前に、"
    "完了条件を本文に書いて確認を取る（読み取りは先にしてよい）。"
    "3. 既存の確認の決まり（rules/output-formatting.md。確認を求めた操作は回答まで実行しない、外へ出る更新は1件ずつ確認する）と、"
    "学習モードで予想を頼むとき・コードを書いてもらうとき（rules/learning-mode.md）\n"
    "合意した完了条件の内側で、戻せる作業（読み取り、テストの実行、ブランチ上の編集とコミット）は聞かずに進めてよい。"
    "不可逆な書き込みで止まるのは、pstack の Autonomy と同じ。"
)


def is_non_interactive(env: Mapping[str, str]) -> bool:
    return env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")


def _inject(event: str, context: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": EVENT_NAMES[event], "additionalContext": context}}


def respond(event: str, payload: dict, env: Mapping[str, str]) -> Optional[dict]:
    """差し込む出力を返す。差し込まないときは None。入力の形が想定と違えば ValueError。"""
    if is_non_interactive(env):
        return None
    if event == EXPANSION:
        # matcher が pstack のコマンドに絞っているので、入力の中身は見ない
        return _inject(EXPANSION, EXPANSION_CONTEXT)
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        raise ValueError("入力に文字列の prompt が無い")
    if SLASH_COMMAND.match(prompt.lstrip()) or prompt.startswith(AUTO_TURN_PREFIXES):
        return None
    return _inject(SUBMIT, SUBMIT_CONTEXT)


def main(argv: List[str]) -> int:
    if len(argv) != 2 or argv[1] not in EVENT_NAMES:
        print(f"使い方: {Path(argv[0]).name} {{{'|'.join(EVENT_NAMES)}}}", file=sys.stderr)
        return 1
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise ValueError("入力がJSONオブジェクトではない")
        result = respond(argv[1], payload, os.environ)
    except Exception as error:  # 差し込めなかったことを黙って通さず、発言は止めずに画面へ出す
        result = {"systemMessage": f"suggest-skill-routing: {type(error).__name__}: {error}。進め方の提案の指示を差し込まなかった"}
    if result:
        emit(result)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
