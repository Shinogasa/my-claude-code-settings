#!/usr/bin/env python3
"""bin/measure-learning-scenes.py を検証する（ADR 0086）。

実行: python3 -m unittest tests.test_measure_learning_scenes
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "bin" / "measure-learning-scenes.py"


def load_script():
    spec = importlib.util.spec_from_file_location("measure_learning_scenes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def say(text, at="2027-01-10T00:00:00.000Z", **extra):
    return {"type": "assistant", "timestamp": at, "message": {"content": [{"type": "text", "text": text}]}, **extra}


class SceneEventsTests(unittest.TestCase):
    """1つの発言から、場面と種類を取り出す。"""

    @classmethod
    def setUpClass(cls):
        cls.scene_events = staticmethod(load_script().scene_events)

    def test_counts_each_marker_by_scene(self):
        cases = {
            "★ 予想（設計）": ("設計", "asked"),
            "★ 予想（原因）": ("原因", "asked"),
            "★ 予想（読む）": ("読む", "asked"),
            "★ ここ書いて": ("書く", "asked"),
            "★ スキップ（書く）": ("書く", "skipped"),
            "予想どおり（読む）": ("読む", "matched"),
            "★ ずれ（設計） ─────────": ("設計", "gap"),
            "★ 出題メモ（原因）: 難しすぎた": ("原因", "memo"),
        }
        for line, event in cases.items():
            with self.subTest(line=line):
                self.assertEqual(self.scene_events(f"前の文。\n\n{line}\n次の行"), [event])

    def test_accepts_emphasis_and_half_width_parentheses(self):
        """太字や見出しにした行と、半角の括弧も、同じ目印として数える。"""
        for line in ("**★ 予想（設計）**", "### ★ 予想（設計）", "★ 予想(設計)"):
            with self.subTest(line=line):
                self.assertEqual(self.scene_events(line), [("設計", "asked")])

    def test_accepts_a_full_stop_after_the_scene(self):
        """句点を付けただけの行を、何も知らせずに落とさない。"""
        for line, event in (("予想どおり（読む）。", ("読む", "matched")), ("★ スキップ（書く）。", ("書く", "skipped"))):
            with self.subTest(line=line):
                self.assertEqual(self.scene_events(line), [event])

    def test_ignores_markers_in_code_quote_and_mid_sentence(self):
        for text in (
            "```\n★ ここ書いて\n```",
            "~~~~text\n★ 予想（設計）\n```\n★ ずれ（設計）\n~~~~",
            "> ★ ここ書いて",
            "目印は ★ ここ書いて の行",
            "`★ 予想（設計）` の行から始める",
            "★ 予想を頼む場面を直した",
            "★ ずれの書き方を変えた",
            "予想どおり、テストが落ちた",
            "予想どおりに動いた",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.scene_events(text), [])

    def test_old_markers_have_no_scene(self):
        """場面の無い旧形式と、決めていない場面の名前は、4場面に混ぜない。"""
        cases = {
            "★ 予想": "asked", "★ ずれ ─────": "gap", "予想どおり": "matched", "★ 予想（実装）": "asked",
        }
        for line, kind in cases.items():
            with self.subTest(line=line):
                self.assertEqual(self.scene_events(line), [("場面なし", kind)])


class MeasureTests(unittest.TestCase):
    """会話記録のファイルから数え、件数だけを出す。"""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write(self, name, *entries):
        path = self.root / "project" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), *arguments],
                              capture_output=True, text=True, timeout=30)

    def output(self, *arguments):
        result = self.run_script(*arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_prints_one_line_per_month_and_scene(self):
        self.write("a.jsonl", say("★ ここ書いて"), say("★ ずれ（書く）"), say("★ ここ書いて"), say("★ スキップ（書く）"),
                   say("★ 予想（設計）", at="2027-02-01T00:00:00.000Z"))
        self.assertEqual(self.output(), [
            "2027-01 書く 出題 2 スキップ 1 予想どおり 0 ずれ 1 メモ 0",
            "2027-02 設計 出題 1 スキップ 0 予想どおり 0 ずれ 0 メモ 0",
            "読めなかったファイル 0",
        ])

    def test_same_uuid_in_two_files_is_counted_once(self):
        """再開したセッションには、前のセッションと同じ発言が写ることがある。"""
        self.write("a.jsonl", say("★ ここ書いて", uuid="u1"))
        self.write("b.jsonl", say("★ ここ書いて", uuid="u1"), say("★ ここ書いて", uuid="u2"))
        self.assertIn("2027-01 書く 出題 2 スキップ 0 予想どおり 0 ずれ 0 メモ 0", self.output())

    def test_sidechain_and_tool_result_are_ignored(self):
        """skill や設計書を読んだ結果と、サブエージェントの発言は数えない。"""
        self.write("a.jsonl", say("★ ここ書いて", isSidechain=True),
                   {"type": "user", "timestamp": "2027-01-10T00:00:00.000Z", "message": {"content": [
                       {"type": "tool_result", "tool_use_id": "x", "content": "★ ここ書いて"}]}},
                   {"type": "user", "timestamp": "2027-01-10T00:00:00.000Z", "message": {"content": "★ ここ書いて"}})
        self.assertEqual(self.output(), ["目印の行は見つからなかった", "読めなかったファイル 0"])

    def test_since_excludes_earlier_messages(self):
        self.write("a.jsonl", say("★ ここ書いて", at="2027-01-09T23:59:59.000Z"), say("★ ここ書いて"))
        self.assertIn("2027-01 書く 出題 1 スキップ 0 予想どおり 0 ずれ 0 メモ 0", self.output("--since", "2027-01-10"))

    def test_broken_lines_are_skipped(self):
        self.write("a.jsonl", say("★ ここ書いて"))
        with (self.root / "project" / "a.jsonl").open("a", encoding="utf-8") as file:
            file.write('{"type": "assistant", "mess\n[]\n')
        self.assertIn("2027-01 書く 出題 1 スキップ 0 予想どおり 0 ずれ 0 メモ 0", self.output())

    def test_missing_transcripts_fail_with_exit_2(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("会話記録が見つからない", result.stderr)

    def test_invalid_since_fails_with_exit_2(self):
        self.write("a.jsonl", say("★ ここ書いて"))
        result = self.run_script("--since", "先月")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--since", result.stderr)

    def test_memos_option_prints_the_summaries(self):
        """見直しで本人の感触を読めるように、頼まれたときだけ出題メモの要約を出す。"""
        self.write("a.jsonl", say("★ 出題メモ（書く）: 期間より前", at="2027-01-01T00:00:00.000Z"),
                   say("前の文。\n★ 出題メモ（書く）: 条件が多すぎた\n後の文。"),
                   say("★ ここ書いて"), say("★ 出題メモ（原因）： ちょうどよかった", at="2027-01-12T00:00:00.000Z"))
        output = self.output("--since", "2027-01-05", "--memos")
        self.assertEqual([line for line in output if line.startswith("メモ ")], [
            "メモ 2027-01-10 書く 条件が多すぎた",
            "メモ 2027-01-12 原因 ちょうどよかった",
        ])

    def test_output_has_counts_only(self):
        self.write("a.jsonl", say("★ 出題メモ（書く）: 秘密の業務名"))
        self.assertNotIn("秘密の業務名", "\n".join(self.output()))


if __name__ == "__main__":
    unittest.main()
