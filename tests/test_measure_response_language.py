#!/usr/bin/env python3
"""bin/measure-response-language.py を検証する。

実行: python3 -m unittest tests.test_measure_response_language
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "bin" / "measure-response-language.py"


def load_script():
    spec = importlib.util.spec_from_file_location("measure_response_language", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prompt(text, at):
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content": text}}


def tool_result(at):
    return {"type": "user", "timestamp": at,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}]}}


def say(text, at, **extra):
    return {"type": "assistant", "timestamp": at, "message": {"content": [{"type": "text", "text": text}]}, **extra}


def call(at):
    return {"type": "assistant", "timestamp": at,
            "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}}


def compacted(at):
    return {"type": "system", "subtype": "compact_boundary", "timestamp": at}


class IsEnglishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.is_english = staticmethod(load_script().is_english)

    def test_japanese_report_is_not_english(self):
        self.assertFalse(self.is_english("テストが通ったので、コミットするね。"))

    def test_english_report_is_english(self):
        self.assertTrue(self.is_english("The full test suite is running in the background."))

    def test_japanese_with_identifiers_is_not_english(self):
        self.assertFalse(self.is_english("settings.json.template に language を入れて、setup.sh を実行する。"))

    def test_english_with_a_japanese_word_is_english(self):
        self.assertTrue(self.is_english("Now rewrite the reviewer's 返す形 section."))

    def test_quoted_english_inside_japanese_is_not_english(self):
        self.assertFalse(self.is_english("通知は「The task is complete and all tests pass.」と書いてあった。"))

    def test_code_is_ignored(self):
        text = "結果はこうだよ。\n```\nThe build is broken and the tests fail.\nIt is not ok.\n```\n`it is the end`"
        self.assertFalse(self.is_english(text))

    def test_mostly_english_lines_win(self):
        text = "Done. The hook is now wired.\nThe tests pass and the PR is open.\n補足: 未確認。"
        self.assertTrue(self.is_english(text))

    def test_tilde_fenced_code_is_ignored(self):
        text = "結果をまとめました。\n~~~text\nThe build is broken and the tests fail.\nIt is not ok.\n~~~"
        self.assertFalse(self.is_english(text))

    def test_shorter_fence_inside_code_does_not_close_it(self):
        text = "結果をまとめました。\n~~~~text\n~~~\nThe build is broken and the tests fail.\nIt is not ok.\n~~~~"
        self.assertFalse(self.is_english(text))

    def test_closing_fence_must_use_the_same_character(self):
        text = "結果をまとめました。\n```\n~~~\nThe build is broken and the tests fail.\nIt is not ok.\n```"
        self.assertFalse(self.is_english(text))

    def test_text_without_prose_is_not_english(self):
        self.assertFalse(self.is_english("```\nthe and is to\n```"))


class MeasureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "proj").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, name, entries, project="proj"):
        (self.root / project).mkdir(exist_ok=True)
        path = self.root / project / f"{name}.jsonl"
        path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")

    def run_script(self, *args):
        result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), *args],
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_counts_progress_and_final_lines_per_period(self):
        en = "Now the tests are running in the background."
        self.session("a", [
            prompt("やって", "2026-12-01T00:00:00Z"),
            say(en, "2026-12-01T00:01:00Z"),            # 途中経過・英語・ユーザー発言の後
            call("2026-12-01T00:02:00Z"),
            tool_result("2026-12-01T00:03:00Z"),
            say("終わったよ。", "2026-12-01T00:04:00Z"),  # ターン末・日本語
            prompt("次", "2026-12-05T00:00:00Z"),
            call("2026-12-05T00:01:00Z"),
            tool_result("2026-12-05T00:02:00Z"),
            say("The fix is in and the tests pass.", "2026-12-05T00:03:00Z"),  # ターン末・英語・ツール結果の後
        ])
        output = self.run_script("--since", "2026-12-03")
        self.assertIn("前 応答 2 英語 1 途中経過 1/1 ターン末 0/1", output)
        self.assertIn("後 応答 1 英語 1 途中経過 0/0 ターン末 1/1", output)
        self.assertIn("前 直前別の英語 ユーザー発言 1/1 ツール結果 0/1 通知 0/0 圧縮後 0/0", output)
        self.assertIn("後 直前別の英語 ユーザー発言 0/0 ツール結果 1/1 通知 0/0 圧縮後 0/0", output)
        self.assertIn("2026-12-01 2 1", output)
        self.assertIn("読めなかったファイル 0", output)

    def test_counts_english_after_compaction(self):
        self.session("a", [
            prompt("やって", "2026-12-05T00:00:00Z"),
            compacted("2026-12-05T00:01:00Z"),
            say("All done and the tests pass.", "2026-12-05T00:02:00Z"),
        ])
        self.assertIn("後 直前別の英語 ユーザー発言 1/1 ツール結果 0/0 通知 0/0 圧縮後 1/1", self.run_script("--since", "2026-12-03"))

    def test_counts_language_of_compact_summaries(self):
        def summary(text, at):
            return {**prompt(text, at), "isCompactSummary": True}

        self.session("a", [
            summary("This session is being continued.\nThe user asked for a hook and the tests pass.", "2026-12-01T00:00:00Z"),
            summary("前の会話の要約です。\nユーザーはフックを頼んでいて、テストは通っている。", "2026-12-05T00:00:00Z"),
            summary("The user wants the plan.\nAll tests pass and the PR is open.", "2026-12-05T01:00:00Z"),
        ])
        output = self.run_script("--since", "2026-12-03")
        self.assertIn("前 圧縮の要約 英語 1/1", output)
        self.assertIn("後 圧縮の要約 英語 1/2", output)

    def test_splits_lines_after_compaction_by_summary_language(self):
        def summary(text, at):
            return {**prompt(text, at), "isCompactSummary": True}

        en = "The tests pass and the PR is open."
        self.session("a", [
            compacted("2026-12-05T00:00:00Z"),
            summary("The user asked for a hook.\nAll the tests pass now.", "2026-12-05T00:00:01Z"),
            say(en, "2026-12-05T00:01:00Z"),
            say("日本語で続けるね。", "2026-12-05T00:02:00Z"),
            compacted("2026-12-05T01:00:00Z"),
            summary("ユーザーはフックを頼んでいる。\nテストは通っている。", "2026-12-05T01:00:01Z"),
            say("日本語で続けるね。", "2026-12-05T01:01:00Z"),
        ])
        self.assertIn("後 圧縮後の英語 要約が英語 1/2 要約が日本語 0/1", self.run_script("--since", "2026-12-03"))

    def test_summary_that_is_neither_english_nor_japanese_is_not_counted_as_japanese(self):
        def summary(text, at):
            return {**prompt(text, at), "isCompactSummary": True}

        self.session("a", [
            compacted("2026-12-05T00:00:00Z"),
            summary("Fixed bug. Updated tests.", "2026-12-05T00:00:01Z"),
            say("The tests pass and the PR is open.", "2026-12-05T00:01:00Z"),
        ])
        output = self.run_script("--since", "2026-12-03")
        self.assertIn("後 圧縮の要約 英語 0/1 日本語 0 判定不能 1", output)
        self.assertIn("要約が日本語 0/0 要約が判定不能 1/1", output)

    def test_since_accepts_a_time_of_day(self):
        self.session("a", [
            prompt("やって", "2026-12-05T05:00:00Z"),
            say("The tests pass and the PR is open.", "2026-12-05T05:01:00Z"),
            prompt("次", "2026-12-05T07:00:00Z"),
            say("終わったよ。", "2026-12-05T07:01:00Z"),
        ])
        output = self.run_script("--since", "2026-12-05T06:00")
        self.assertIn("前 応答 1 英語 1", output)
        self.assertIn("後 応答 1 英語 0", output)

    def test_since_is_compared_as_a_time_not_as_a_string(self):
        self.session("a", [
            prompt("やって", "2026-12-05T06:00:00.100Z"),
            say("The tests pass and the PR is open.", "2026-12-05T06:00:00.100Z"),
        ])
        self.assertIn("後 応答 1 英語 1", self.run_script("--since", "2026-12-05T06:00:00Z"))

    def test_compaction_before_since_is_not_counted_as_after_the_change(self):
        def summary(text, at):
            return {**prompt(text, at), "isCompactSummary": True}

        self.session("a", [
            compacted("2026-12-01T00:00:00Z"),
            summary("The user asked for a hook.\nAll the tests pass now.", "2026-12-01T00:00:01Z"),
            prompt("次", "2026-12-05T00:00:00Z"),
            say("The tests pass and the PR is open.", "2026-12-05T00:01:00Z"),
        ])
        output = self.run_script("--since", "2026-12-03")
        self.assertIn("後 圧縮後の英語 要約が英語 0/0", output)
        self.assertIn("区切り前の圧縮 1/1", output)

    def test_harness_notice_is_counted_apart_from_user_prompt(self):
        self.session("a", [
            prompt("<task-notification>The agent finished.</task-notification>", "2026-12-05T00:00:00Z"),
            say("The agent is done and the tests pass.", "2026-12-05T00:01:00Z"),
        ])
        self.assertIn("後 直前別の英語 ユーザー発言 0/0 ツール結果 0/0 通知 1/1 圧縮後 0/0", self.run_script("--since", "2026-12-03"))

    def test_subagent_lines_are_not_counted(self):
        self.session("a", [prompt("やって", "2026-12-05T00:00:00Z"),
                           say("The agent is done and it is fine.", "2026-12-05T00:01:00Z", isSidechain=True)])
        self.assertIn("後 応答 0 英語 0", self.run_script("--since", "2026-12-03"))

    def test_project_filter(self):
        self.session("a", [say("The tests pass and it is fine.", "2026-12-05T00:00:00Z")], project="keiba")
        self.session("b", [say("The tests pass and it is fine.", "2026-12-05T00:00:00Z")], project="other")
        self.assertIn("後 応答 1 英語 1", self.run_script("--since", "2026-12-03", "--project", "keiba"))

    def test_fails_loudly_when_root_has_no_transcripts(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root)],
                                text=True, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("会話記録", result.stderr)


if __name__ == "__main__":
    unittest.main()
