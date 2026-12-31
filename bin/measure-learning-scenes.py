#!/usr/bin/env python3
"""学習モードの出題を、会話記録から月と場面ごとに数える（ADR 0086）。

使い方: python3 ~/.claude/bin/measure-learning-scenes.py [--since 2027-01-01] [--memos] [--root ~/.claude/projects]

学習モードの見直しで、よく飛ばす場面や、一度も出ていない場面を見つけるために使う。
出力は件数だけで、会話の中身は出さない。`--memos` を付けたときだけ、出題メモの要約も出す。
ずれの中身は `learning-store.py gaps` で読む。

数えるのは、メインの会話でアシスタントが書いた、行頭の目印だけである。目印の書き方は
skills/learning-mode/SKILL.md で定める。コードブロックと引用の中、文の途中の目印は数えない。
- 「場面なし」は、ADR 0086 より前の形式か、決めた4場面の名前が付いていない目印
- 月の区切りは UTC。会話記録はこのマシンにある Claude Code の分だけなので、ほかのマシンの分は入らない
- 出題が0件でも、出す場面が無かったのか、出し忘れたのかは区別できない
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Tuple

SCENES = ("設計", "原因", "書く", "読む")
NO_SCENE = "場面なし"
KINDS = (("asked", "出題"), ("skipped", "スキップ"), ("matched", "予想どおり"), ("gap", "ずれ"), ("memo", "メモ"))
MARKERS = {
    "★ 予想": "asked", "★ ここ書いて": "asked", "★ スキップ": "skipped",
    "予想どおり": "matched", "★ ずれ": "gap", "★ 出題メモ": "memo",
}
# 太字や見出しにした行も拾う。後ろに文が続く「★ 予想を頼む」「予想どおり、〜」は拾わない
MARKER_LINE = re.compile(
    r"^ {0,3}[#*]* ?(" + "|".join(map(re.escape, MARKERS)) + r")(?:[（(]([^）)]*)[）)])?\**(?:$|[\s:：─。])"
)
# CommonMark のコードフェンス。閉じるのは、開いたときと同じ文字が同じ長さ以上並び、後ろが空白だけの行
FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def marker_lines(text: str) -> Iterator[Tuple[str, str, str]]:
    """1つの発言から、目印の (場面, 種類, 目印より後ろの文) を出てきた順に返す。"""
    fence = None  # 開いているフェンスの文字列
    for line in text.splitlines():
        if fence is not None:
            if re.match(rf"^ {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}\s*$", line):
                fence = None
            continue
        opened = FENCE_OPEN.match(line)
        if opened:
            fence = opened.group(1)
            continue
        found = MARKER_LINE.match(line)
        if not found:
            continue
        marker, scene = found.groups()
        if marker == "★ ここ書いて":
            scene = "書く"
        yield (scene if scene in SCENES else NO_SCENE, MARKERS[marker], line[found.end():].strip(" :：*"))


def scene_events(text: str) -> List[Tuple[str, str]]:
    """1つの発言から、目印の (場面, 種類) を出てきた順に返す。"""
    return [(scene, kind) for scene, kind, _ in marker_lines(text)]


def count(files: Iterable[Path], since: str) -> Tuple[Dict[Tuple[str, str], Counter], List[Tuple[str, str, str]], int]:
    """(月, 場面) ごとの種類の件数、出題メモの (日付, 場面, 要約)、読めなかったファイルの数を返す。

    since が空なら全期間を数える。
    """
    counts: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    memos = []
    seen = set()  # 再開したセッションに写った同じ発言を、2回数えないため
    unreadable = 0
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            unreadable += 1
            continue
        for line in lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict) or entry.get("type") != "assistant" or entry.get("isSidechain"):
                continue
            at = entry.get("timestamp") or ""
            if at[:10] < since:
                continue
            identifier = entry.get("uuid")
            if identifier in seen:
                continue
            if identifier:
                seen.add(identifier)
            for content in (entry.get("message") or {}).get("content") or []:
                if isinstance(content, dict) and content.get("type") == "text":
                    for scene, kind, rest in marker_lines(content.get("text", "")):
                        counts[(at[:7], scene)][kind] += 1
                        if kind == "memo":
                            memos.append((at[:10], scene, rest))
    return counts, sorted(memos), unreadable


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--since", default="", help="この日（UTC、YYYY-MM-DD）以降だけを数える。省略すると全期間")
    parser.add_argument("--memos", action="store_true", help="出題メモの要約も出す")
    args = parser.parse_args()
    if args.since:
        try:
            args.since = date.fromisoformat(args.since).isoformat()
        except ValueError:
            print(f"--since を日付として読めない: {args.since!r}", file=sys.stderr)
            return 2

    files = sorted(args.root.glob("*/*.jsonl"))
    if not files:
        # 0件を「出題が無かった」と区別できなくなるので、目立つ形で失敗させる
        print(f"会話記録が見つからない: {args.root}/*/*.jsonl", file=sys.stderr)
        return 2

    counts, memos, unreadable = count(files, args.since)
    order = {scene: index for index, scene in enumerate((*SCENES, NO_SCENE))}
    for month, scene in sorted(counts, key=lambda key: (key[0], order[key[1]])):
        kinds = counts[(month, scene)]
        print(month, scene, " ".join(f"{label} {kinds[kind]}" for kind, label in KINDS))
    if not counts:
        print("目印の行は見つからなかった")
    if args.memos:
        for memo in memos:
            print("メモ", *memo)
    print("読めなかったファイル", unreadable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
