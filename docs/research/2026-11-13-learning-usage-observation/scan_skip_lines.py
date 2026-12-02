"""判定の一行のうち「見送り」とその根拠を、開始日以降のメイン会話から列挙する（読み取り専用）。

使い方: scan_skip_lines.py <開始日 YYYY-MM-DD> <会話記録の jsonl> ...
"""
import json
import os
import re
import sys

PAT = re.compile(r"^\W*コード学習[:：].*?(?:→|->)\s*見送り[（(]([^）)]+)", re.M)
since = sys.argv[1]
seen = set()
for path in sys.argv[2:]:
    for lineno, line in enumerate(open(path, encoding="utf-8", errors="replace")):
        if "見送り" not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        ts = o.get("timestamp") or ""
        if ts < since or o.get("type") != "assistant" or o.get("isSidechain"):
            continue
        for x in (o.get("message") or {}).get("content") or []:
            if isinstance(x, dict) and x.get("type") == "text":
                for m in PAT.finditer(x["text"]):
                    # 同じメッセージは、分割された記録や再開したセッションに重ねて出る。メッセージのIDで1件にまとめる
                    message_id = (o.get("message") or {}).get("id") or f"{path}:{lineno}"
                    key = (message_id, m.group(1))
                    if key not in seen:
                        seen.add(key)
                        print(ts[:16], os.path.basename(os.path.dirname(path))[-28:], "|", m.group(1)[:160])
print("件数:", len(seen), "ファイル:", len(sys.argv) - 2, file=sys.stderr)
