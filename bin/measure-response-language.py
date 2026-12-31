#!/usr/bin/env python3
"""Claude Code の会話記録から、英語で書かれた応答を数える。

使い方: python3 bin/measure-response-language.py [--since 2026-12-03] [--project keiba] [--root ~/.claude/projects]

設定やモデルを変えた前後で、英語の応答の割合を比べるために使う。出力は件数だけで、会話の中身は出さない。会話記録は guard-secret-read.py が
エージェントからの読み取りを止めるので、ユーザーが端末（Claude Codeでは `!`）で実行する。

数える単位は、メインの会話（サブエージェントを除く）のアシスタントの text ブロック1つ。
長い途中経過の要約は thinking ブロックに入るので数えない。英語が0件でも、画面に英語が出なかったとは言えない。
APIエラーの表示もアシスタントの発言として記録されるが、Claudeが書いた文章ではないので数えない。
- 場面: 同じターンの後ろにツール呼び出しが続くものを「途中経過」、続かないものを「ターン末」とする
- 直前: その text より前で最後に来た、ユーザー発言・ツール結果・ハーネスの通知（タグで始まる発言）のどれか。圧縮の後かどうかも別に数える
- 前後は会話記録の timestamp（UTC）と --since を、UTC の日時にそろえて比べて分ける。--since に日付だけを渡すと、その日の
  0時（UTC）から後になる。変更を入れた時刻から数えたいときは `2026-12-05T06:00` のように時刻まで渡す
- 区切りより前に圧縮したセッションの続きは、「圧縮後の英語」の行で「区切り前の圧縮」に分ける

英語の判定は行ごとに行う。コード・「」『』の中・引用・URL を除いた行のうち、英語の機能語（the, is, now など）が
2つ以上あり、ひらがながその数より少ない行を英語の行、ひらがなが3つ以上ある行を日本語の行とし、
英語の行が日本語の行より多い text を英語の応答とする。日本語の文に識別子が混じっても英語にしない一方、
「Now rewrite the reviewer's 返す形 section.」のような英語の文は英語として拾う。

「言語フック」の行は、英語の報告と問いを差し戻していたフック（reply-language-check。2026-12-31 に外した）の件数（数え方は measure_hook）。
フックを外した後の期間では、差し戻しの件数は0になる。「指示し直し」は、フックが無くても数えられる。
導入の前後を同じ長さの期間で比べるときは、--window-days を付ける:
  python3 bin/measure-response-language.py --since 2026-12-17T01:22 --window-days 14
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

# CommonMark のコードフェンス。閉じるのは、開いたときと同じ文字が同じ長さ以上並び、後ろが空白だけの行
FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"`[^`\n]*`")
QUOTED = re.compile(r"「[^」]*」|『[^』]*』")
URL = re.compile(r"https?://\S+")
HIRAGANA = re.compile(r"[ぁ-ゟ]")
STOPWORDS = frozenset("""
a an the is are was were be been being am to of and or but in on at for with from by as into about
now next then so it its it's this that these those i i'll i'm let let's me my we we'll you your
will would can could should not no all done has have had do does did here there what which
""".split())


# ひらがな・カタカナ・漢字（半角カタカナを含む）。全角の記号は含めない
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")
REDO_REQUEST = re.compile(r"日本語[でに]")
FEEDBACK_PREFIX = "Stop hook feedback:"
# 外した言語フックの理由文の一部。過去の会話記録に残る差し戻しを数えるために使う
STOP_MARKER = "最後の報告が英語で書かれていた"
ASK_MARKER = "AskUserQuestion の問いが英語で書かれていた"
HOOK_LABELS = (
    ("redo", "指示し直し"), ("own_report", "差し戻し（報告）"), ("own_ask", "差し戻し（問い）"),
    ("other", "別のフックの差し戻し"), ("unchecked", "検査されずに通った英語"), ("still_english", "差し戻しの後も英語"),
)


def strip_fenced_code(text: str) -> str:
    kept = []
    fence = None  # 開いているフェンスの文字列（``` や ~~~~ など）
    for line in text.splitlines():
        if fence is None:
            opened = FENCE_OPEN.match(line)
            if opened:
                fence = opened.group(1)
            else:
                kept.append(line)
        elif re.match(rf"^ {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}\s*$", line):
            fence = None
    return "\n".join(kept)


def prose_lines(text: str):
    text = strip_fenced_code(text)
    text = INLINE_CODE.sub(" ", text)
    text = QUOTED.sub(" ", text)
    text = URL.sub(" ", text)
    for line in text.splitlines():
        if line.lstrip().startswith(">"):
            continue
        yield line


def stopword_count(line: str) -> int:
    count = 0
    for token in line.split():
        word = token.strip(".,:;!?()[]{}\"*_").lower()
        if word in STOPWORDS:
            count += 1
    return count


def language_of(text: str) -> str:
    """"en"・"ja"・"unknown" のどれかを返す。英語と判定できないものを日本語に数えないため、3つに分ける。"""
    english = japanese = 0
    for line in prose_lines(text):
        hiragana = len(HIRAGANA.findall(line))
        stops = stopword_count(line)
        if stops >= 2 and hiragana < stops:
            english += 1
        elif hiragana >= 3:
            japanese += 1
    if english > 0 and english > japanese:
        return "en"
    if japanese > 0 and japanese >= english:
        return "ja"
    return "unknown"


def parse_time(value: str) -> datetime:
    """ISO 8601 の日付か日時を UTC の datetime にする。タイムゾーンの無いものは UTC とみなす。

    文字列のまま比べると、`06:00:00.100Z` が `06:00:00Z` より前に並ぶので、日時にしてから比べる。
    読めない時刻（記録に timestamp が無いなど）は、いちばん古い時刻として「前」に入れる。
    """
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return datetime.min.replace(tzinfo=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def is_english(text: str) -> bool:
    return language_of(text) == "en"


def is_prompt(entry: dict) -> bool:
    """ユーザーが打った発言か（ツール結果・メタ情報・圧縮の要約は除く）。"""
    if entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        return any(isinstance(c, dict) and c.get("type") == "text" for c in content)
    return False


def is_notice(entry: dict) -> bool:
    """ハーネスが差し込む通知か（<task-notification> や <local-command-stdout> など、タグで始まる発言）。"""
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        content = next((c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"), "")
    return isinstance(content, str) and content.lstrip().startswith("<")


def is_tool_result(entry: dict) -> bool:
    content = (entry.get("message") or {}).get("content")
    return isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content)


def message_text(entry: dict) -> str:
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def measure_summaries(path: Path):
    """圧縮の要約ごとに (時刻, 言語) を返す。圧縮の後の文脈の先頭に入る、いちばん大きな文の塊なので別に数える。"""
    summaries = []
    for line in path.open(encoding="utf-8", errors="replace"):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and entry.get("isCompactSummary") and not entry.get("isSidechain"):
            summaries.append((entry.get("timestamp") or "", language_of(message_text(entry))))
    return summaries


def measure(path: Path):
    """(時刻, 英語か, 場面, 直前, 直近の圧縮) を text ブロックごとに返す。

    直近の圧縮は、圧縮の前なら None、後なら (要約の言語, 圧縮の時刻)。要約の言語は "en"・"ja"・"unknown"
    （どちらとも判定できない）、要約が見つからなければ "missing"。
    """
    records = []
    pending = []  # このターンでまだ場面が決まっていない text
    context = "none"
    compaction = None

    def close(scene):
        for record in pending:
            records.append((*record[:2], scene, *record[2:]))
        pending.clear()

    for line in path.open(encoding="utf-8", errors="replace"):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict) or entry.get("isSidechain") or entry.get("isApiErrorMessage"):
            continue
        kind = entry.get("type")
        if kind == "system" and entry.get("subtype") == "compact_boundary":
            compaction = ("missing", entry.get("timestamp") or "")
        elif kind == "user":
            if entry.get("isCompactSummary"):
                compaction = (language_of(message_text(entry)), compaction[1] if compaction else entry.get("timestamp") or "")
            elif is_tool_result(entry):
                context = "tool"
            elif is_prompt(entry):
                close("final")
                context = "notice" if is_notice(entry) else "user"
        elif kind == "assistant":
            for content in (entry.get("message") or {}).get("content") or []:
                if not isinstance(content, dict):
                    continue
                if content.get("type") == "tool_use":
                    close("progress")
                elif content.get("type") == "text" and content.get("text", "").strip():
                    pending.append((entry.get("timestamp") or "", is_english(content["text"]), context, compaction))
    close("final")
    return records


def read_lines(path: Path):
    with path.open(encoding="utf-8", errors="replace") as lines:
        yield from lines


def is_english_report(text: str) -> bool:
    """言語フックが差し戻していた報告と同じ条件: 英語で、本文に日本語の文字が1つも無い。"""
    return is_english(text) and not JAPANESE.search("\n".join(prose_lines(text)))


def denied_questions(entry: dict) -> int:
    """言語フックが拒否した AskUserQuestion の数。フックのファイルを読んだだけの結果は is_error が無いので数えない。"""
    count = 0
    for item in (entry.get("message") or {}).get("content") or []:
        if isinstance(item, dict) and item.get("type") == "tool_result" and item.get("is_error"):
            count += ASK_MARKER in json.dumps(item.get("content"), ensure_ascii=False)
    return count


def measure_hook(path: Path):
    """言語フックで足りたかを決めるための出来事を、(時刻, 種類) で返す。種類は HOOK_LABELS のキー。

    - redo: 1つ前のユーザー発言より後に英語の応答があり、次の発言が「日本語で」か「日本語に」を含む。
      「英語やめて」のような別の言い方と、AskUserQuestion の回答欄に書かれた指示は数えられない
    - own_report / own_ask / other: 言語フックによる報告・問いの差し戻しと、別の Stop フックの差し戻し。
      other が0なら、差し戻しの行の形が変わって数えられていない疑いがある
    - unchecked: 別のフックだけに差し戻された後の、英語の報告（stop_hook_active が true で検査されない）
    - still_english: 言語フックに差し戻された後も英語のままの報告。利用者が英語を求めた報告も入る
    """
    events = []
    english_since_prompt = False
    report = None  # 後ろにツール呼び出しが無い、いちばん新しい text（時刻, 本文）
    sent_back_by = None  # 直前の停止を差し戻したフック（"own"・"other"）。同じ停止で両方なら "own"

    def close_report():
        nonlocal report, sent_back_by
        if report is None:
            return
        if sent_back_by and is_english_report(report[1]):
            events.append((report[0], "still_english" if sent_back_by == "own" else "unchecked"))
        report = sent_back_by = None

    for line in read_lines(path):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict) or entry.get("isSidechain") or entry.get("isApiErrorMessage"):
            continue
        at = entry.get("timestamp") or ""
        if entry.get("type") == "assistant":
            for content in (entry.get("message") or {}).get("content") or []:
                if not isinstance(content, dict):
                    continue
                if content.get("type") == "tool_use":
                    report = None
                elif content.get("type") == "text" and content.get("text", "").strip():
                    report = (at, content["text"])
                    english_since_prompt = english_since_prompt or is_english(content["text"])
        elif entry.get("type") == "user":
            text = message_text(entry)
            if entry.get("isMeta") and text.startswith(FEEDBACK_PREFIX):
                close_report()
                own = STOP_MARKER in text
                events.append((at, "own_report" if own else "other"))
                if own or sent_back_by is None:
                    sent_back_by = "own" if own else "other"
            elif is_tool_result(entry):
                events.extend([(at, "own_ask")] * denied_questions(entry))
            elif is_prompt(entry):
                if text.startswith("[Request interrupted"):
                    report = sent_back_by = None  # 途中で止められた文章は、最後の報告ではない
                    continue
                close_report()
                sent_back_by = None
                if is_notice(entry):
                    continue
                if english_since_prompt and REDO_REQUEST.search(text):
                    events.append((at, "redo"))
                english_since_prompt = False
    close_report()
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--since", default="2026-12-03", help="この日付か日時（UTC、例 2026-12-05T06:00）以降を「後」とする")
    parser.add_argument("--project", default="", help="プロジェクトのディレクトリ名にこの文字列を含むものだけ数える")
    parser.add_argument("--window-days", type=float, help="--since の前後それぞれ、この日数だけを数える（省略すると全期間）")
    args = parser.parse_args()
    since = parse_time(args.since)
    if since == datetime.min.replace(tzinfo=timezone.utc):
        # 読めない区切りで黙って全件を「後」に入れないよう、目立つ形で失敗させる
        print(f"--since を日時として読めない: {args.since!r}", file=sys.stderr)
        return 2

    files = sorted(p for p in args.root.glob("*/*.jsonl") if args.project in p.parent.name)
    if not files:
        # 0件を「英語が無い」と区別できなくなるので、目立つ形で失敗させる
        print(f"会話記録が見つからない: {args.root}/*/*.jsonl（--project {args.project!r}）", file=sys.stderr)
        return 2

    def in_window(at: str) -> bool:
        return args.window_days is None or abs(parse_time(at) - since) <= timedelta(days=args.window_days)

    days = defaultdict(lambda: [0, 0])
    periods = {name: Counter() for name in ("前", "後")}
    unreadable = 0
    for path in files:
        try:
            records = measure(path)
            summaries = measure_summaries(path)
            hook_events = measure_hook(path)
        except OSError:
            unreadable += 1
            continue
        for at, english, scene, context, compaction in records:
            if not in_window(at):
                continue
            compacted = compaction is not None
            after = parse_time(at) >= since
            if not compacted:
                summary_lang = None
            elif after and parse_time(compaction[1]) < since:
                # 区切りより前に圧縮したセッションの続き。区切りの後の変更が効いた圧縮ではないので分ける
                summary_lang = "carried"
            else:
                summary_lang = compaction[0]
            day = at[:10] or "(時刻なし)"
            days[day][0] += 1
            days[day][1] += int(english)
            counter = periods["後" if after else "前"]
            counter["total"] += 1
            counter[scene] += 1
            counter[f"after_{context}"] += 1
            counter["compacted"] += int(compacted)
            counter[f"summary_{summary_lang}"] += 1
            if english:
                counter["english"] += 1
                counter[f"english_{scene}"] += 1
                counter[f"english_after_{context}"] += 1
                counter["english_compacted"] += int(compacted)
                counter[f"english_summary_{summary_lang}"] += 1
        for at, lang in summaries:
            if not in_window(at):
                continue
            counter = periods["後" if parse_time(at) >= since else "前"]
            counter["summary"] += 1
            counter[f"summary_lang_{lang}"] += 1
        for at, kind in hook_events:
            if in_window(at):
                periods["後" if parse_time(at) >= since else "前"][f"hook_{kind}"] += 1

    print(f"区切り: {args.since}（UTC）。数える単位はメインの会話のアシスタントの text ブロック")
    for name, c in periods.items():
        print(f"{name} 応答 {c['total']} 英語 {c['english']} "
              f"途中経過 {c['english_progress']}/{c['progress']} ターン末 {c['english_final']}/{c['final']}")
    for name, c in periods.items():
        # 英語の件数だけでは、その場面がもともと多いのか、英語になりやすいのかを分けられないので、分母も出す
        print(f"{name} 直前別の英語 "
              + " ".join(f"{label} {c[f'english_{key}']}/{c[key]}" for label, key in (
                  ("ユーザー発言", "after_user"), ("ツール結果", "after_tool"),
                  ("通知", "after_notice"), ("圧縮後", "compacted"))))
    for name, c in periods.items():
        print(f"{name} 圧縮の要約 英語 {c['summary_lang_en']}/{c['summary']} "
              f"日本語 {c['summary_lang_ja']} 判定不能 {c['summary_lang_unknown']}")
    for name, c in periods.items():
        # 要約が英語だから応答が英語になるのかを、日本語の要約の後と比べて確かめる
        print(f"{name} 圧縮後の英語 "
              + " ".join(f"{label} {c[f'english_summary_{key}']}/{c[f'summary_{key}']}" for label, key in (
                  ("要約が英語", "en"), ("要約が日本語", "ja"), ("要約が判定不能", "unknown"),
                  ("要約なし", "missing"), ("区切り前の圧縮", "carried"))))
    for name, c in periods.items():
        print(f"{name} 言語フック " + " ".join(f"{label} {c[f'hook_{kind}']}" for kind, label in HOOK_LABELS))
    print("日 応答 英語")
    for day in sorted(days):
        print(day, *days[day])
    print("読めなかったファイル", unreadable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
