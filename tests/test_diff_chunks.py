#!/usr/bin/env python3
"""hooks/diff_chunks.py が、差分を漏れも重なりも無く、文の途中で切らずに分けることを確かめる。

実行: python3 -m unittest tests.test_diff_chunks
"""
import difflib
import importlib.util
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("diff_chunks", REPO_ROOT / "hooks" / "diff_chunks.py")
diff_chunks = importlib.util.module_from_spec(_spec)
sys.modules["diff_chunks"] = diff_chunks
_spec.loader.exec_module(diff_chunks)

HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
TEN = "あいうえおかきくけこ"


def file_diff(path, old, new):
    # splitlines は U+2028 や改ページでも切り、git diff の行と合わなくなる
    before, after = (re.findall(r"[^\n]*\n", text) for text in (old, new))
    body = "".join(difflib.unified_diff(before, after, f"a/{path}", f"b/{path}"))
    return diff_chunks.FileDiff(path, f"diff --git a/{path} b/{path}\n{body}", new)


def changes(text):
    """差分を (ファイル, 種類, 行番号, 中身) の並びに直す。hunk の行数が中身と合わなければ失敗させる。"""
    found, path, lines, index = [], None, text.split("\n"), 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if line.startswith("+++ "):
            path = line[6:]
        match = HUNK.match(line)
        if not match:
            continue
        old, old_left, new, new_left = (int(value) if value else 1 for value in match.groups())
        while old_left or new_left:
            kind, content = lines[index][:1], lines[index][1:]
            index += 1
            if kind == "+":
                found.append((path, "+", new, content))
            elif kind == "-":
                found.append((path, "-", old, content))
            if kind in "+ ":
                new, new_left = new + 1, new_left - 1
            if kind in "- ":
                old, old_left = old + 1, old_left - 1
    return found


class SplitDiffsTests(unittest.TestCase):
    def split(self, *files, limit=100):
        chunks = diff_chunks.split_diffs(list(files), limit)
        self.assertEqual(sorted(change for chunk in chunks for change in changes(chunk.diff)),
                         sorted(change for file in files for change in changes(file.diff)))
        return chunks

    def first_added(self, chunks):
        return [next(content for _, kind, _, content in changes(chunk.diff) if kind == "+") for chunk in chunks]

    def test_small_documents_share_a_chunk_up_to_the_limit(self):
        files = [file_diff(f"{name}.md", "", TEN * 4 + "\n") for name in "abc"]
        chunks = self.split(*files)
        self.assertEqual([chunk.paths for chunk in chunks], [["a.md", "b.md"], ["c.md"]])
        self.assertEqual([chunk.jp_chars for chunk in chunks], [80, 40])
        self.assertEqual([chunk.partial for chunk in chunks], [[], []])

    def test_large_document_is_split_evenly_at_blank_lines(self):
        new = "\n\n".join(f"{index}{TEN * 3}" for index in range(7)) + "\n"  # 210文字 → 3つ
        chunks = self.split(file_diff("a.md", "", new))
        self.assertEqual(len(chunks), 3)
        self.assertTrue(all(chunk.jp_chars <= 100 for chunk in chunks), [chunk.jp_chars for chunk in chunks])
        self.assertTrue(all(chunk.partial == ["a.md"] for chunk in chunks))
        self.assertTrue(all(line[:1].isdigit() for line in self.first_added(chunks)))

    def test_small_documents_fill_the_room_left_in_any_chunk(self):
        # 小さい文書だけのために起動を増やさない（過去のPRで、32文字だけの差分ができた）
        big = file_diff("b.md", "", "\n\n".join([TEN * 7] * 2) + "\n")
        chunks = self.split(file_diff("a.md", "", TEN * 4 + "\n"), big, file_diff("c.md", "", TEN + "\n"),
                            file_diff("d.md", "", TEN * 6 + "\n"))
        self.assertEqual([chunk.paths for chunk in chunks], [["b.md", "c.md"], ["b.md"], ["a.md", "d.md"]])
        self.assertEqual([chunk.partial for chunk in chunks], [["b.md"], ["b.md"], []])

    def test_heading_without_a_blank_line_is_a_cut(self):
        new = f"# 一\n{TEN * 8}\n# 二\n{TEN * 8}\n"
        self.assertEqual(self.first_added(self.split(file_diff("a.md", "", new))), ["# 一", "# 二"])

    def test_code_block_is_not_cut(self):
        code = "```\n" + "\n\n# 見出しではない\n".join([TEN * 8] * 3) + "\n```\n"
        self.assertEqual(len(self.split(file_diff("a.md", "", code))), 1)

    def test_longer_fence_is_not_closed_by_a_shorter_one(self):
        code = "````\n```\n" + "\n\n".join([TEN * 8] * 3) + "\n```\n\n" + TEN + "\n````\n"
        self.assertEqual(len(self.split(file_diff("a.md", "", code))), 1)

    def test_paragraph_and_table_are_not_cut(self):
        for name, new in (("段落", (TEN * 8 + "\n") * 3), ("表", f"| {TEN * 8} |\n" * 3)):
            with self.subTest(name=name):
                chunks = self.split(file_diff("a.md", "", new))
                self.assertEqual(len(chunks), 1)
                self.assertEqual(chunks[0].partial, [])

    def test_distant_changes_in_one_table_are_not_cut(self):
        # 変わっていない行を挟んで hunk が分かれても、間に空行も見出しも無ければ同じ塊
        rows = [f"| 行{index} |\n" for index in range(40)]
        changed = list(rows)
        changed[2], changed[35] = f"| {TEN * 8} |\n", f"| {TEN * 9} |\n"
        self.assertEqual(len(self.split(file_diff("a.md", "".join(rows), "".join(changed)))), 1)

    def test_distant_changes_in_different_paragraphs_are_cut(self):
        rows = [f"段落{index}\n\n" for index in range(40)]
        changed = list(rows)
        changed[2], changed[35] = f"{TEN * 8}\n\n", f"{TEN * 9}\n\n"
        self.assertEqual(len(self.split(file_diff("a.md", "".join(rows), "".join(changed)))), 2)

    def test_removed_and_added_lines_stay_together(self):
        old = "\n\n".join(f"元{index}" for index in range(4)) + "\n"
        new = "\n\n".join(f"後{index}{TEN * 6}" for index in range(4)) + "\n"
        chunks = self.split(file_diff("a.md", old, new))
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            removed = [content[1:] for _, kind, _, content in changes(chunk.diff) if kind == "-" and content]
            added = [content[1] for _, kind, _, content in changes(chunk.diff) if kind == "+" and content]
            self.assertEqual(removed, added)

    def test_missing_final_newline_and_unusual_line_separators_survive(self):
        file = file_diff("a.md", "", f"{TEN * 8}\u2028続き\x0c続き\n\n{TEN * 8}\n")
        file = file._replace(diff=file.diff + "\\ No newline at end of file\n")
        chunks = diff_chunks.split_diffs([file], 100)
        self.assertEqual(len(chunks), 2)
        self.assertIn("\\ No newline at end of file", chunks[-1].diff)
        self.assertIn("\u2028続き\x0c続き", chunks[0].diff)

    def test_replaced_last_line_without_newline_stays_together(self):
        old = f"前{TEN}\n\n末尾"
        new = f"前{TEN * 8}\n\n末尾{TEN * 8}"
        diff = ("diff --git a/a.md b/a.md\n--- a/a.md\n+++ b/a.md\n@@ -1,3 +1,3 @@\n"
                f"-前{TEN}\n+前{TEN * 8}\n \n-末尾\n\\ No newline at end of file\n"
                f"+末尾{TEN * 8}\n\\ No newline at end of file\n")
        chunks = self.split(diff_chunks.FileDiff("a.md", diff, new))
        self.assertEqual(len(chunks), 2)
        self.assertIn(f"-末尾\n\\ No newline at end of file\n+末尾{TEN}", chunks[1].diff)

    def test_part_without_japanese_joins_its_neighbor(self):
        # 直すものが無い差分のために、レビュワーを起動させない
        code = "```\n" + "make all\n" * 30 + "```\n"
        table = f"| {TEN * 13} |\n"
        for name, new in (("真ん中", f"{table}\n{code}\n{table}"), ("先頭", f"{code}\n{table}\n{table}")):
            with self.subTest(name=name):
                chunks = self.split(file_diff("a.md", "", new))
                self.assertGreater(len(chunks), 1)
                self.assertTrue(all(chunk.jp_chars for chunk in chunks), [chunk.jp_chars for chunk in chunks])

    def test_hash_comment_in_yaml_is_not_a_heading(self):
        comment = "".join(f"# {TEN * 5}\n" for _ in range(6))
        self.assertEqual(len(self.split(file_diff("a.yaml", "", comment))), 1)
        self.assertGreater(len(self.split(file_diff("a.md", "", comment))), 1)

    def test_indented_code_block_is_not_cut(self):
        for indent in ("    ", "\t"):
            with self.subTest(indent=indent):
                code = "\n\n".join([indent + TEN * 8] * 4) + "\n"
                self.assertEqual(len(self.split(file_diff("a.md", "", "前置き\n\n" + code))), 1)
                # YAML の字下げは入れ子で、コードブロックではない
                self.assertGreater(len(self.split(file_diff("a.yaml", "", code))), 1)

    def test_consecutive_blank_lines_in_an_indented_code_block_are_not_cut(self):
        for blank in ("\n\n\n", "\n\n\n\n", "\n    \n\n"):
            with self.subTest(blank=blank):
                code = blank.join(["    " + TEN * 8] * 4) + "\n"
                self.assertEqual(len(self.split(file_diff("a.md", "", code))), 1)
                # 字下げしていない段落どうしは、空行が続いても切れる
                self.assertEqual(len(self.split(file_diff("a.md", "", code.replace("    ", "")))), 4)

    def test_empty_range_starts_at_the_line_before(self):
        # unified diff では、行数が0の範囲の開始行は、挿入する位置の直前の行を指す
        new = "intro\n\n" + "".join(f"{TEN * 8}\n\n" for _ in range(4)) + "end\n"
        chunks = self.split(file_diff("a.md", "intro\n\nend\n", new))
        headers = [HUNK.match(line).groups() for chunk in chunks for line in chunk.diff.split("\n") if HUNK.match(line)]
        self.assertEqual([header[0] for header in headers if header[1] == "0"], ["2"] * (len(chunks) - 2))
        self.assertGreater(len(chunks), 2)
        added = self.split(file_diff("b.md", "", new))
        self.assertTrue(all("@@ -0,0 +" in chunk.diff for chunk in added), [chunk.diff[:90] for chunk in added])


if __name__ == "__main__":
    unittest.main()
