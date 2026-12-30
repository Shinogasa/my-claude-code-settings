"""PR の差分を、日本語の文字数を目安に分ける。jp-doc-review.py が、PR作成の前のレビューを分けて頼むときに使う。

長い差分を一度に見せると見落としが増えるので、分けて別々のレビュワーに見せる。
切るのは見出しの前か空行の後だけで、段落・表・コードブロックの途中では切らない。
"""
import math
import re
from typing import Iterator, List, NamedTuple, Set, Tuple

JP_CHAR = re.compile(r"[ぁ-ゖァ-ヺー々一-鿿]")
HUNK_HEADER = re.compile(r"@@ -(\d+)(,0)?(?:,\d+)? \+(\d+)(,0)?(?:,\d+)? @@")
HEADING = re.compile(r"#{1,6}\s")
INDENTED = re.compile(r" {4}|\t")
FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")


class FileDiff(NamedTuple):
    path: str
    diff: str  # git diff の出力（このファイルの分だけ）
    new_text: str  # 変えた後の全文。コードブロックの中かどうかは、差分だけでは分からない


class Chunk(NamedTuple):
    paths: List[str]
    diff: str
    jp_chars: int
    partial: List[str]  # 一部だけがこの差分に入っている文書


class _Hunk(NamedTuple):
    """hunk の全体か、その一部。開始行は、行数が0でも、次に読む行を指す（hunk の見出しは直前の行を指す）。"""
    old_start: int
    new_start: int
    lines: List[str]


class _Piece(NamedTuple):
    """これ以上は切らない塊。離れた hunk でも、間に切れる場所が無ければ1つの塊になる。"""
    hunks: List[_Hunk]
    jp_chars: int


def split_diffs(files: List[FileDiff], limit: int) -> List[Chunk]:
    """limit を超える文書を均等に近づけて分け、残りの文書は分けずに、空きのある差分へ入れる。"""
    split = [_split_file(file, limit) for file in files]
    chunks = [part for parts in split if len(parts) > 1 for part in parts]
    for [whole] in (parts for parts in split if len(parts) == 1):
        for index, chunk in enumerate(chunks):
            if chunk.jp_chars + whole.jp_chars <= limit:
                chunks[index] = Chunk([*chunk.paths, *whole.paths], chunk.diff + whole.diff,
                                      chunk.jp_chars + whole.jp_chars, chunk.partial)
                break
        else:
            chunks.append(whole)
    return chunks


def _split_file(file: FileDiff, limit: int) -> List[Chunk]:
    header, hunks = _parse(file.diff)
    pieces = _pieces(hunks, _cuts(file.new_text, file.path.endswith(".md")))
    total = sum(piece.jp_chars for piece in pieces)
    count = math.ceil(total / limit)
    if count <= 1 or len(pieces) <= 1:
        return [Chunk([file.path], file.diff, total, [])]
    groups: List[List[_Piece]] = [[] for _ in range(count)]
    seen = 0
    for piece in pieces:
        # 塊の真ん中がどの区間に入るかで決める。順番は変わらず、隣り合う塊は隣り合う区間に入る
        groups[min(count - 1, int((seen + piece.jp_chars / 2) * count / total))].append(piece)
        seen += piece.jp_chars
    groups = _join_empty(groups)
    partial = [file.path] if len(groups) > 1 else []
    return [Chunk([file.path], "\n".join([*header, *_render(group)]) + "\n", sum(piece.jp_chars for piece in group), partial)
            for group in groups]


def _join_empty(groups: List[List[_Piece]]) -> List[List[_Piece]]:
    """足した日本語の無いまとまりを、隣へ足す。直すものが無い差分のために、レビュワーを起動させない。"""
    joined: List[List[_Piece]] = []
    for group in groups:
        if joined and not (_has_japanese(group) and _has_japanese(joined[-1])):
            joined[-1] += group
        else:
            joined.append(group)
    return joined


def _has_japanese(group: List[_Piece]) -> bool:
    return any(piece.jp_chars for piece in group)


def _parse(diff: str) -> Tuple[List[str], List[_Hunk]]:
    # splitlines は U+2028 や改ページでも切るので使わない
    lines = diff.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    header: List[str] = []
    hunks: List[_Hunk] = []
    for line in lines:
        match = HUNK_HEADER.match(line)
        if match:
            hunks.append(_Hunk(int(match[1]) + bool(match[2]), int(match[3]) + bool(match[4]), []))
        elif hunks:
            hunks[-1].lines.append(line)
        else:
            header.append(line)
    return header, hunks


def _cuts(text: str, markdown: bool) -> Set[int]:
    """直前で切ってよい行の番号（1始まり）。YAML や TOML の # はコメントなので、見出しとみなさない。"""
    cuts: Set[int] = set()
    fence = ""
    after_blank = False
    for number, line in enumerate(text.split("\n"), 1):
        blank = not line.strip()
        # 空行の前では切らない（空行が続くとき、次に何が来るかがまだ分からない）。
        # Markdown の字下げした行は、コードブロックかリストの続きなので、空行の後でも切らない
        starts_block = after_blank and not blank and not (markdown and INDENTED.match(line))
        if not fence and (starts_block or (markdown and HEADING.match(line))):
            cuts.add(number)
        after_blank = blank
        match = FENCE.match(line)
        if match and not fence:
            fence = match[1]
        elif match and match[1].startswith(fence) and not match[2].strip():
            fence = ""
    return cuts


def _pieces(hunks: List[_Hunk], cuts: Set[int]) -> List[_Piece]:
    pieces: List[_Piece] = []
    previous_end = 0  # 前の hunk の最後の行（変えた後の行番号）
    for hunk in hunks:
        for index, part in enumerate(_cut_hunk(hunk, cuts)):
            joined = index == 0 and pieces and not any(
                number in cuts for number in range(previous_end + 1, part.new_start + 1))
            jp_chars = sum(len(JP_CHAR.findall(line)) for line in part.lines if line.startswith("+"))
            if joined:
                pieces[-1] = _Piece([*pieces[-1].hunks, part], pieces[-1].jp_chars + jp_chars)
            else:
                pieces.append(_Piece([part], jp_chars))
        previous_end = hunk.new_start + _count(hunk.lines, "+ ") - 1
    return pieces


def _cut_hunk(hunk: _Hunk, cuts: Set[int]) -> Iterator[_Hunk]:
    old, new = hunk.old_start, hunk.new_start
    part = _Hunk(old, new, [])
    previous = ""
    for line in hunk.lines:
        kind = line[:1]
        # 「-」の直後では切らない。置き換えの前と後が別々の差分に分かれる
        if part.lines and kind != "\\" and previous != "-" and new in cuts:
            yield part
            part = _Hunk(old, new, [])
        part.lines.append(line)
        old += kind in ("-", " ")
        new += kind in ("+", " ")
        if kind != "\\":  # 「\ No newline」の行は、前の行の付け足し
            previous = kind
    yield part


def _count(lines: List[str], kinds: str) -> int:
    return sum(line[:1] in kinds for line in lines if line)


def _render(pieces: List[_Piece]) -> Iterator[str]:
    merged: List[_Hunk] = []
    for hunk in (hunk for piece in pieces for hunk in piece.hunks):
        last = merged[-1] if merged else None
        if last and (last.old_start + _count(last.lines, "- "), last.new_start + _count(last.lines, "+ ")) == hunk[:2]:
            last.lines.extend(hunk.lines)  # 切ったけれど同じ差分に入った hunk を、元の1つに戻す
        else:
            merged.append(_Hunk(hunk.old_start, hunk.new_start, list(hunk.lines)))
    for hunk in merged:
        yield f"@@ -{_range(hunk.old_start, _count(hunk.lines, '- '))} +{_range(hunk.new_start, _count(hunk.lines, '+ '))} @@"
        yield from hunk.lines


def _range(start: int, count: int) -> str:
    return f"{start if count else start - 1},{count}"
