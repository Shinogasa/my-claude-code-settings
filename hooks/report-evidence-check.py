#!/usr/bin/env python3
"""push・PR作成・コミットを済ませたという報告に、成功したコマンドの裏付けが無ければ差し戻すClaude Codeフック。

使い方: report-evidence-check.py stop（入力はstdinのJSON）
設計: docs/adr/0064-report-evidence-stop-hook.md

報告の検出: このターンのアシスタントの本文から、コードフェンスとインラインコードを除き、肯定の完了形を拾う。
裏付け: 最後のcompact以降に、同じ種類のBashコマンド（git push / gh pr create / git commit）があり、
  その結果が is_error でないこと。is_error は、Bashが0以外で終わると立つ（2026-12-05 に会話記録で実測。本文は "Exit code 1"）。
限界: サブエージェントや別プロセスで実行した操作は見えないので、差し戻される。
  一度でも成功していれば、その後の報告はすべて通る。ハッシュやURLの値が正しいかは確かめない。
非対話（claude -p）の見分け方は off-learning-observation-check.py と同じ（CLAUDE_CODE_ENTRYPOINT が sdk で始まる）。
"""
import functools
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Set

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import (  # noqa: E402
    TranscriptError, after_last_compact, emit, read_entries, since_last_prompt, tool_results, tool_use_ids,
)

# 完了形だけを拾う。「したら」「したい」「したか」は条件・希望・疑問なので、「済みの」は状態の説明なので除く。
# 否定（していない）と未来（する）は形が合わない
NOT_AFTER_TA = r"(?![らいくがか])"
DONE = rf"(?:し(?:た{NOT_AFTER_TA}|ました)|済み(?!の)|済(?![みの])|完了)"
CLAIMS: Dict[str, re.Pattern] = {
    "push": re.compile(rf"(?:push|プッシュ)[ \t]*(?:を)?[ \t]*{DONE}", re.IGNORECASE),
    "PR作成": re.compile(
        r"(?:PR|プルリク(?:エスト)?|pull request)(?:[ \t]*#?\d+)?[ \t]*(?:を)?[ \t]*"
        rf"(?:作(?:った{NOT_AFTER_TA}|りました)|作成(?:し(?:た{NOT_AFTER_TA}|ました)|済み(?!の))"
        rf"|出し(?:た{NOT_AFTER_TA}|ました)|立て(?:た{NOT_AFTER_TA}|ました))",
        re.IGNORECASE),
    "コミット": re.compile(rf"(?:コミット|commit)[ \t]*(?:を)?[ \t]*{DONE}", re.IGNORECASE),
}
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[`~]*[ \t]*$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
QUOTED = re.compile(r"「[^「」\n]*」")  # 文言として引いた語（「pushした」をどう拾うか）は報告ではない


@functools.lru_cache(maxsize=None)
def _jp_doc_review():
    # コマンドの語の分け方（引用符の中は1語）と gh pr create の判定は、日本語レビューのフックと共有する
    spec = importlib.util.spec_from_file_location("jp_doc_review", HOOK_DIR / "jp-doc-review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _simple_commands(command: str, depth: int = 0) -> List[List[str]]:
    """コマンドを単純コマンドの語の並びに分ける。前置きの環境変数と rtk などは外す。bash -c の中も1段だけ見る。"""
    module = _jp_doc_review()
    found: List[List[str]] = []
    segment: List[str] = []
    for word in [*module._shell_words(command), ";"]:
        if word and all(char in module.SEPARATOR_CHARS for char in word):
            words, segment = segment, []
            while words and (module.ENV_ASSIGNMENT.match(words[0]) or words[0] in module.COMMAND_PREFIXES):
                words = words[1:]
            if depth == 0 and words and Path(words[0]).name in module.SHELLS and "-c" in words[1:-1]:
                found.extend(_simple_commands(words[words.index("-c", 1) + 1], depth + 1))
            elif words:
                found.append(words)
            continue
        segment.append(word)
    return found


def evidence_kinds(command: str) -> Set[str]:
    """コマンドが裏付けになる報告の種類を返す。"""
    kinds: Set[str] = set()
    if _jp_doc_review().is_pr_create(command):
        kinds.add("PR作成")
    extract = _jp_doc_review().guard().extract_subcommand
    for words in _simple_commands(command):
        if Path(words[0]).name != "git":
            continue
        subcommand, _ = extract(["git", *words[1:]])
        if subcommand == "push":
            kinds.add("push")
        elif subcommand == "commit":
            kinds.add("コミット")
    return kinds


def claimed_kinds(text: str) -> Set[str]:
    prose = QUOTED.sub(" ", INLINE_CODE.sub(" ", FENCE.sub(" ", text)))
    return {kind for kind, pattern in CLAIMS.items() if pattern.search(prose)}


def assistant_texts(entries: List[dict]) -> List[str]:
    texts = []
    for entry in entries:
        message = entry.get("message") if entry.get("type") == "assistant" else None
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
    return texts


def proven_kinds(entries: List[dict]) -> Set[str]:
    results = tool_results(entries)
    kinds: Set[str] = set()
    for tool_id, name, tool_input in tool_use_ids(entries):
        command = tool_input.get("command")
        if name != "Bash" or not isinstance(command, str):
            continue
        if tool_id in results and not results[tool_id]:  # 結果が無い（中断など）ものも裏付けにしない
            kinds |= evidence_kinds(command)
    return kinds


def check(payload: dict, env: Mapping[str, str]) -> Optional[dict]:
    if env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return None
    try:
        session = after_last_compact(read_entries(payload.get("transcript_path")))
    except TranscriptError as error:
        return {"systemMessage": f"報告の裏付けの確認: 会話記録を読めなかったので確認していない（{error}）"}
    last_message = payload.get("last_assistant_message")
    texts = assistant_texts(since_last_prompt(session)) + ([last_message] if isinstance(last_message, str) else [])
    claimed: Set[str] = set()
    for text in texts:
        claimed |= claimed_kinds(text)
    missing = sorted(claimed - proven_kinds(session))
    if not missing:
        return None
    names = "・".join(missing)
    if payload.get("stop_hook_active"):
        return {"systemMessage": f"報告の裏付けの確認: {names}の報告に、成功したコマンドの裏付けが無いまま応答が終わった"}
    reason = (f"応答に{names}を済ませたという報告があるが、このセッション（最後のcompact以降）に、"
              f"それを裏付ける成功したBashコマンドが無い。コマンドを実行して出力（ハッシュ・URL）を添えるか、"
              f"確かめていないなら「未確認」と書き直して。サブエージェントなど別の場所で実行したなら、その出力を確かめてから書いて。")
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
        print(f"report-evidence-check: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
