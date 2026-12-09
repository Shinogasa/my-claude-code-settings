#!/usr/bin/env python3
"""push・PR作成・コミットを済ませたという報告に、成功したコマンドの裏付けが無ければ差し戻すClaude Codeフック。

使い方: report-evidence-check.py stop（入力はstdinのJSON）
設計: docs/adr/0065-report-evidence-stop-hook.md

報告の検出: このターンのアシスタントの本文から、コードフェンスとインラインコードを除き、肯定の完了形を拾う。
裏付け: 最後のcompact以降に、同じ種類のBashコマンド（git push / gh pr create / git commit）があり、
  その結果が is_error でないこと。is_error は、Bashが0以外で終わると立つ（2026-12-05 に会話記録で実測。本文は "Exit code 1"）。
限界: サブエージェントや別プロセスで実行した操作は見えないので、差し戻される。
  一度でも成功していれば、その後の報告はすべて通る。ハッシュやURLの値が正しいかは確かめない。
非対話（claude -p）の見分け方:
  環境変数 CLAUDE_CODE_ENTRYPOINT が "sdk" で始まるなら非対話とみなして確かめない。
  出典: 2026-12-05 に bin/claude-headless（claude -p）で Stop フックの環境を書き出して実測し、
  sdk-cli だった。対話セッション（親）では cli だった。Stop の入力JSONのキー
  （background_tasks, cwd, effort, hook_event_name, last_assistant_message, permission_mode,
  prompt_id, session_crons, session_id, stop_hook_active, transcript_path）には
  対話かどうかを示すものが無い。claude-code-best-practice の hooks の資料にも記載が無かった。
  未知の値や未設定は対話として扱い、検査を黙って外さない。
"""
import functools
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Set, Tuple

HOOK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOK_DIR))
from hook_support import (  # noqa: E402
    TranscriptError, after_last_compact, emit, read_entries, since_last_prompt, tool_results, tool_use_ids,
)

# 完了形だけを拾う。「したら」「したい」「したか」は条件・希望・疑問なので、「済みの」は状態の説明なので除く。
# 否定（していない）と未来（する）は形が合わない
NOT_AFTER_TA = r"(?![らいくがか])"
POLITE = r"ました(?!か)"  # 「しましたか」は疑問
DONE = rf"(?:し(?:た{NOT_AFTER_TA}|{POLITE}|てあ(?:る|りま(?:す|した)))|済み(?!の)|済(?![みの])|完了)"
# 最後の試みの成功を求める種類。push と PR作成を1つのコマンドにして別のフックに止められたのに、
# 前に成功した別の push を裏付けにして「pushした」と報告した事故があった（ADR 0065）。
# コミットは、成功の直後の別のコミットがフックに止められることが多いので、前の成功で足りるとする
LATEST_ATTEMPT_KINDS = {"push", "PR作成"}
CLAIMS: Dict[str, re.Pattern] = {
    "push": re.compile(rf"(?:push|プッシュ)[ \t]*(?:を)?[ \t]*{DONE}", re.IGNORECASE),
    "PR作成": re.compile(
        r"(?:PR|プルリク(?:エスト)?|pull request)(?:[ \t]*#?\d+)?[ \t]*(?:を)?[ \t]*"
        rf"(?:作(?:った{NOT_AFTER_TA}|り{POLITE})|作成(?:し(?:た{NOT_AFTER_TA}|{POLITE})|済み(?!の)|完了)"
        rf"|出し(?:た{NOT_AFTER_TA}|{POLITE})|立て(?:た{NOT_AFTER_TA}|{POLITE}))",
        re.IGNORECASE),
    "コミット": re.compile(rf"(?:コミット|commit)[ \t]*(?:を)?[ \t]*{DONE}", re.IGNORECASE),
}
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[`~]*[ \t]*$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
QUOTED = re.compile(r"「[^「」\n]*」")  # 文言として引いた語（「pushした」をどう拾うか）は報告ではない
# 結果が成功でも、操作の完了を示さない区切り。|| の両側は、失敗しても成功で終わるか、実行されないことがある。
# & は終わるのを待たない
UNPROVEN_SEPARATORS = {"||", "&"}
BACKGROUND_RESULT = re.compile(r"\A\s*Command (?:running in background|was moved to the background)")
Segment = Tuple[List[str], str, str]  # (語, 前の区切り, 後の区切り)


@functools.lru_cache(maxsize=None)
def _jp_doc_review():
    # コマンドの語の分け方（引用符の中は1語）と gh pr create の判定は、日本語レビューのフックと共有する
    spec = importlib.util.spec_from_file_location("jp_doc_review", HOOK_DIR / "jp-doc-review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _simple_commands(command: str, depth: int = 0) -> List[Segment]:
    """コマンドを単純コマンドに分け、前後の区切りと一緒に返す。

    ヒアドキュメントの本文は実行されないので先に外す。前置きの環境変数と rtk などは外す。bash -c の中も1段だけ見る。
    """
    module = _jp_doc_review()
    guard = module.guard()
    text = guard.strip_heredocs(guard.strip_line_continuations(command))
    found: List[Segment] = []
    segment: List[str] = []
    before = ";"
    for word in [*module._shell_words(text), ";"]:
        if word and all(char in module.SEPARATOR_CHARS for char in word):
            words, segment = segment, []
            while words and (module.ENV_ASSIGNMENT.match(words[0]) or words[0] in module.COMMAND_PREFIXES):
                words = words[1:]
            if depth == 0 and words and Path(words[0]).name in module.SHELLS and "-c" in words[1:-1]:
                found.extend(_simple_commands(words[words.index("-c", 1) + 1], depth + 1))
            elif words:
                found.append((words, before, word))
            before = word
            continue
        segment.append(word)
    return found


def _is_dry_run(subcommand: str, args: List[str]) -> bool:
    """予行実行か。push の -n は --dry-run だが、commit の -n は --no-verify なので commit では見ない。"""
    guard = _jp_doc_review().guard()
    if any(guard.is_long_option_prefix(arg, "--dry-run") for arg in args):
        return True
    return subcommand == "push" and any(guard.short_cluster_has(arg, {"n"}) for arg in args)


def _kinds(command: str, proven_only: bool) -> Set[str]:
    """コマンドが試みる操作の種類を返す。proven_only なら、成功が操作の成功を示す形だけに絞る。"""
    module = _jp_doc_review()
    kinds: Set[str] = set()
    for words, before, after in _simple_commands(command):
        # & で後ろに回るのは前のコマンドだけなので、前の区切りは || だけを見る
        if proven_only and (before == "||" or after in UNPROVEN_SEPARATORS):
            continue
        if module._is_gh_pr_create(words):
            kinds.add("PR作成")
            continue
        if Path(words[0]).name != "git":
            continue
        subcommand, args = module.guard().extract_subcommand(["git", *words[1:]])
        if subcommand in ("push", "commit") and not _is_dry_run(subcommand, args):
            kinds.add("push" if subcommand == "push" else "コミット")
    return kinds


def evidence_kinds(command: str) -> Set[str]:
    """コマンドの成功が裏付けになる報告の種類を返す。"""
    return _kinds(command, proven_only=True)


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
    """裏付けのある種類を返す。push・PR作成は最後の試みが、コミットはどれか1回が成功していればよい。"""
    results = tool_results(entries)
    kinds: Set[str] = set()
    for tool_id, name, tool_input in tool_use_ids(entries):
        command = tool_input.get("command")
        if name != "Bash" or not isinstance(command, str):
            continue
        attempted = _kinds(command, proven_only=False)
        if not attempted:
            continue
        is_error, text = results.get(tool_id, (True, ""))  # 結果が無い（中断など）ものも裏付けにしない
        succeeded = not (is_error or tool_input.get("run_in_background") or BACKGROUND_RESULT.match(text))
        proven = evidence_kinds(command) if succeeded else set()
        kinds -= (attempted & LATEST_ATTEMPT_KINDS) - proven
        kinds |= proven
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
              f"それを裏付ける成功したBashコマンドが無い。読むだけのコマンド（git log・git status・gh pr view など）で"
              f"今の状態を確かめて出力（ハッシュ・URL）を添えるか、確かめられないなら「未確認」と書き直して。"
              f"この差し戻しを理由に、頼まれていない操作（push・PR作成・コミット）を実行しない。")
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
