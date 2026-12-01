"""grilling のラウンドへのユーザーの返答で、問いごとに理由が書かれているかを数える（読み取り専用）。

ラウンド: メイン会話の AI 本文で「❓ **Q<n>**」を含むもの。➡️ の有無で分ける。
返答: その次の、人が打ったユーザー発言。番号（「1.」「Q1」「1 」）で問いごとに分け、
番号が無ければ返答全体を1つとして数える。
理由あり: 理由の印（なぜなら・ので・から・ため・理由・と思う・だと・なら）を含む。
承認のみ: 理由の印が無く、20字以下。
引数: jsonl のパス群"""
import json
import re
import sys
from collections import Counter

QUESTION = re.compile(r"❓\s*\*\*Q(\d+)")
REASON = re.compile(r"なぜなら|ので|から|ため|理由|と思う|だと|なら|けど|が、")
SPLIT = re.compile(r"(?:^|\s)(?:Q)?(\d{1,2})\s*[.．、:：]?\s*(?=\S)")


def human_text(o):
    if o.get("type") != "user" or o.get("isMeta") or o.get("toolUseResult"):
        return None
    cont = (o.get("message") or {}).get("content")
    if isinstance(cont, list):
        if any(isinstance(x, dict) and x.get("type") == "tool_result" for x in cont):
            return None
        cont = "\n".join(x.get("text", "") for x in cont if isinstance(x, dict) and x.get("type") == "text")
    if not isinstance(cont, str) or cont.startswith(("<", "Stop hook", "Base directory")):
        return None
    return cont.strip() or None


counts = {True: Counter(), False: Counter()}
for path in sys.argv[1:]:
    pending = None  # (arrow, question numbers)
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("isSidechain"):
            continue
        if o.get("type") == "assistant":
            for x in (o.get("message") or {}).get("content") or []:
                if isinstance(x, dict) and x.get("type") == "text" and QUESTION.search(x["text"]):
                    pending = ("➡️" in x["text"], sorted(set(QUESTION.findall(x["text"]))))
            continue
        text = human_text(o)
        if text is None or pending is None:
            continue
        arrow, numbers = pending
        pending = None
        pieces = [p for p in re.split(r"(?:^|\s)(?:Q)?\d{1,2}\s*[.．、:：]\s*", text) if p.strip()]
        if len(pieces) < 2:
            pieces = [text]
        c = counts[arrow]
        c["rounds"] += 1
        c["questions"] += len(numbers)
        c["blob_reply"] += len(pieces) == 1 and len(numbers) > 1
        for piece in pieces:
            c["answers"] += 1
            if REASON.search(piece):
                c["with_reason"] += 1
            elif len(piece.strip()) <= 20:
                c["approval_only"] += 1
for arrow, c in counts.items():
    print("➡️あり" if arrow else "➡️なし", dict(c))
