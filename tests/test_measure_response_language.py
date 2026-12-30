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


class TranscriptTestCase(unittest.TestCase):
    """会話記録の置き場所を作り、スクリプトを実行する。"""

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


class MeasureTests(TranscriptTestCase):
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


HOOK = REPO_ROOT / "hooks" / "reply-language-check.py"
ENGLISH = "The fix is in and the tests pass."


def load_hook():
    spec = importlib.util.spec_from_file_location("reply_language_check", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def feedback(reason, at="2026-12-20T00:00:00Z"):
    """Stop フックの差し戻し（形は docs/research/2026-10-02-claude-code-hook-payloads.md）。"""
    return {"type": "user", "isMeta": True, "timestamp": at,
            "message": {"role": "user", "content": f"Stop hook feedback:\n{reason}"}}


def result_text(text, is_error, at="2026-12-20T00:00:00Z"):
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "x", "is_error": is_error, "content": text}]}}


class LanguageHookTests(unittest.TestCase):
    """言語フック（hooks/reply-language-check.py）で足りたかを決めるための件数。"""

    AT = "2026-12-20T00:00:00Z"

    @classmethod
    def setUpClass(cls):
        cls.script = load_script()
        cls.hook = load_hook()

    def kinds(self, *entries):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.jsonl"
            path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
            return [kind for _, kind in self.script.measure_hook(path)]

    def ask(self, text):
        return prompt(text, self.AT)

    def say(self, text):
        return say(text, self.AT)

    def test_markers_are_part_of_the_hook_reasons(self):
        # フックの文面が変わると、黙って0件になる
        self.assertIn(self.script.STOP_MARKER, self.hook.STOP_REASON)
        self.assertIn(self.script.ASK_MARKER, self.hook.ASK_REASON)

    def test_counts_redo_request_after_english(self):
        for text in ("日本語でお願い", "日本語にして"):
            with self.subTest(text):
                self.assertEqual(self.kinds(self.ask("やって"), self.say(ENGLISH), self.ask(text)), ["redo"])

    def test_redo_request_needs_english_and_an_instruction(self):
        for label, answer, text in (
            ("英語の後の別の話", ENGLISH, "日本語レビューして"),
            ("日本語の後", "終わったよ。", "日本語でコミットして"),
        ):
            with self.subTest(label):
                self.assertEqual(self.kinds(self.ask("やって"), self.say(answer), self.ask(text)), [])

    def test_english_before_the_previous_prompt_is_not_counted(self):
        self.assertEqual(self.kinds(
            self.ask("やって"), self.say(ENGLISH), self.ask("次"), self.say("終わったよ。"), self.ask("日本語で書いて")), [])

    def test_interruption_and_notice_do_not_hide_redo_request(self):
        interrupted = {"type": "user", "timestamp": self.AT, "message": {"role": "user", "content": [
            {"type": "text", "text": "[Request interrupted by user]"}]}}
        self.assertEqual(self.kinds(
            self.ask("やって"), self.say(ENGLISH), interrupted,
            self.ask("<task-notification>日本語で</task-notification>"), self.ask("日本語で")), ["redo"])

    def test_counts_own_and_other_feedback(self):
        self.assertEqual(self.kinds(
            self.ask("やって"), self.say(ENGLISH), feedback(self.hook.STOP_REASON), self.say("直したよ。"),
            self.ask("次"), self.say("終わったよ。"), feedback("証拠が無い"), self.say("証拠を足したよ。"),
        ), ["own_report", "other"])

    def test_counts_denied_question_only_from_error_results(self):
        self.assertEqual(self.kinds(
            result_text(self.hook.ASK_REASON, True),
            result_text([{"type": "text", "text": self.hook.ASK_REASON}], True),
            # フックのファイルや設計書を読んだだけの結果
            result_text(self.hook.ASK_REASON, False),
        ), ["own_ask", "own_ask"])

    def test_counts_english_report_after_other_feedback(self):
        expected = ["other", "unchecked"]
        start = [self.ask("やって"), self.say("終わったよ。"), feedback("証拠が無い"), self.say(ENGLISH)]
        self.assertEqual(self.kinds(*start), expected, "記録の終わり")
        self.assertEqual(self.kinds(*start, self.ask("次")), expected, "次の発言")
        self.assertEqual(self.kinds(*start, feedback("まだ無い")), [*expected, "other"], "次の差し戻し")

    def test_counts_english_report_after_own_feedback(self):
        self.assertEqual(self.kinds(
            self.ask("やって"), self.say(ENGLISH), feedback(self.hook.STOP_REASON), self.say(ENGLISH),
        ), ["own_report", "still_english"])

    def test_both_hooks_on_the_same_stop_are_not_unchecked(self):
        for reasons in ((self.hook.STOP_REASON, "証拠が無い"), ("証拠が無い", self.hook.STOP_REASON)):
            with self.subTest(reasons[0][:5]):
                kinds = self.kinds(self.ask("やって"), self.say(ENGLISH), *map(feedback, reasons), self.say(ENGLISH))
                self.assertEqual(sorted(kinds), ["other", "own_report", "still_english"])

    def test_progress_and_mixed_reports_are_not_english_reports(self):
        start = [self.ask("やって"), self.say("終わったよ。"), feedback("証拠が無い")]
        self.assertEqual(self.kinds(*start, self.say(ENGLISH), call(self.AT), tool_result(self.AT),
                                    self.say("証拠を足したよ。")), ["other"])
        # 日本語の文字が1つでもあれば、フックも通す
        self.assertEqual(self.kinds(*start, self.say(f"了解。\n{ENGLISH}\n{ENGLISH}")), ["other"])


class ApiErrorTests(TranscriptTestCase):
    """APIエラーの表示は、アシスタントの発言として記録されるが、Claudeが書いた文章ではない。"""

    def test_api_error_messages_are_not_counted(self):
        self.session("a", [
            prompt("やって", "2026-12-20T00:00:00Z"),
            say("終わったよ。", "2026-12-20T00:01:00Z"),
            feedback("証拠が無い", "2026-12-20T00:02:00Z"),
            say(ENGLISH, "2026-12-20T00:03:00Z", isApiErrorMessage=True),
            prompt("日本語で続けて", "2026-12-20T00:04:00Z"),
        ])
        output = self.run_script("--since", "2026-12-17")
        self.assertIn("後 応答 1 英語 0 ", output)
        self.assertIn("後 言語フック 指示し直し 0 差し戻し（報告） 0 差し戻し（問い） 0 "
                      "別のフックの差し戻し 1 検査されずに通った英語 0 ", output)


class LanguageHookOutputTests(TranscriptTestCase):
    """件数の行と、前後の期間をそろえる --window-days。"""

    def redo(self, day):
        return [prompt("やって", f"{day}T00:00:00Z"), say(ENGLISH, f"{day}T00:01:00Z"),
                prompt("日本語で", f"{day}T00:02:00Z"), say("直したよ。", f"{day}T00:03:00Z")]

    def test_prints_counts_per_period(self):
        self.session("a", [*self.redo("2026-12-10"), *self.redo("2026-12-20"),
                           feedback("証拠が無い", "2026-12-20T00:04:00Z"), say(ENGLISH, "2026-12-20T00:05:00Z")])
        output = self.run_script("--since", "2026-12-17")
        self.assertIn("前 言語フック 指示し直し 1 差し戻し（報告） 0 差し戻し（問い） 0 "
                      "別のフックの差し戻し 0 検査されずに通った英語 0 差し戻しの後も英語 0", output)
        self.assertIn("後 言語フック 指示し直し 1 差し戻し（報告） 0 差し戻し（問い） 0 "
                      "別のフックの差し戻し 1 検査されずに通った英語 1 差し戻しの後も英語 0", output)

    def test_window_days_limits_both_periods(self):
        self.session("a", [entry for day in ("2026-12-01", "2026-12-16", "2026-12-18", "2026-12-30")
                           for entry in self.redo(day)])
        output = self.run_script("--since", "2026-12-17", "--window-days", "3")
        self.assertIn("前 応答 2 英語 1 ", output)
        self.assertIn("後 応答 2 英語 1 ", output)
        self.assertIn("前 言語フック 指示し直し 1 ", output)
        self.assertIn("後 言語フック 指示し直し 1 ", output)
        self.assertNotIn("2026-12-01", output)
        self.assertNotIn("2026-12-30", output)


if __name__ == "__main__":
    unittest.main()
