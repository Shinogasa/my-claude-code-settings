#!/usr/bin/env python3
"""hooks/reply-language-check.py を検証する。

実行: python3 -m unittest tests.test_reply_language_check
設計: docs/superpowers/specs/2026-12-16-reply-language-check-design.md
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "reply-language-check.py"

# 2026-12-16 に実際に英語で出た報告の形
EN = ("Wrote the B design doc to `docs/x.md`. An outside reader (a subagent that hasn't seen "
      "this conversation) checked it, and it is ready for your review now.")


def load_hook():
    spec = importlib.util.spec_from_file_location("reply_language_check", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(hook, mode, payload, entrypoint="cli"):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}
    env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
    return subprocess.run([sys.executable, str(hook), mode], input=json.dumps(payload),
                          env=env, capture_output=True, text=True, timeout=30)


class StopTests(unittest.TestCase):
    def stop(self, payload, **kwargs):
        return run(HOOK, "stop", payload, **kwargs)

    def assert_passes(self, completed):
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "")

    def test_english_report_is_blocked(self):
        completed = self.stop({"last_assistant_message": EN, "stop_hook_active": False})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertEqual(output["decision"], "block")
        self.assertEqual(output["reason"], load_hook().STOP_REASON)

    def test_second_stop_passes(self):
        self.assert_passes(self.stop({"last_assistant_message": EN, "stop_hook_active": True}))

    def test_japanese_report_passes(self):
        self.assert_passes(self.stop(
            {"last_assistant_message": "設計書を書いたよ。読み手確認も通ったので、見てほしい。"}))

    def test_japanese_with_many_identifiers_passes(self):
        text = ("`hooks/reply-language-check.py` を足して、`settings.json.template` の Stop に登録したよ。"
                "`bash tests/run.sh` は全部通った。")
        self.assert_passes(self.stop({"last_assistant_message": text}))

    def test_english_only_in_code_passes(self):
        text = "\n".join([
            "ログを見ると、次のように出ていたよ。",
            "```",
            "This is the first line of the log and it is in English.",
            "Then the hook ran, and it was the last one to finish.",
            "Now we are done with all of the steps in the run.",
            "```",
            "原因は、設定の読み込みの順番だった。",
        ])
        self.assert_passes(self.stop({"last_assistant_message": text}))

    def test_unfenced_english_log_in_japanese_report_passes(self):
        # 最終レビューの指摘2: フェンスなしの英語のエラーが数行あっても、日本語の報告は差し戻さない
        text = "\n".join([
            "テストを流したら、次のエラーで落ちたよ。",
            "Error: the file is not found in the repo",
            "Then it tried to read the config from the home dir",
            "and it failed with a permission error on the path",
            "原因は、パスの組み立て方だった。",
        ])
        self.assert_passes(self.stop({"last_assistant_message": text}))

    def test_kanji_bullets_with_english_log_passes(self):
        # ひらがなが3つ未満の箇条書きは日本語の行に数えられないが、日本語の文字はある
        text = "\n".join(["## 結果", "- テスト: 全件 PASS", "- 残課題: 無し",
                          "Error: the file is not found in the repo"])
        self.assert_passes(self.stop({"last_assistant_message": text}))

    def test_english_report_with_japanese_only_in_code_is_blocked(self):
        text = "I updated `設計書.md` and it is ready for the review now. Let me know what you think of it."
        completed = self.stop({"last_assistant_message": text})
        self.assertEqual(json.loads(completed.stdout)["decision"], "block")

    def test_missing_message_passes(self):
        self.assert_passes(self.stop({"stop_hook_active": False}))
        self.assert_passes(self.stop({"last_assistant_message": ""}))

    def test_sdk_entrypoint_is_not_checked(self):
        self.assert_passes(self.stop({"last_assistant_message": EN}, entrypoint="sdk-cli"))

    def test_missing_measure_script_reports_and_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            hooks = Path(tmp) / "hooks"
            hooks.mkdir()
            copied = hooks / HOOK.name
            shutil.copy(HOOK, copied)
            completed = run(copied, "stop", {"last_assistant_message": EN})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertIn("検査しなかった", output["systemMessage"])
        self.assertNotIn("decision", output)

    def test_runs_through_symlinked_hooks_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "hooks"
            link.symlink_to(REPO_ROOT / "hooks", target_is_directory=True)
            completed = run(link / HOOK.name, "stop", {"last_assistant_message": EN})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["decision"], "block")

    def test_unknown_mode_fails(self):
        self.assertEqual(run(HOOK, "foo", {}).returncode, 1)


def question(text, options, header="確認"):
    return {"question": text, "header": header, "multiSelect": False,
            "options": [{"label": label, "description": description} for label, description in options]}


def ask_payload(*questions):
    return {"tool_name": "AskUserQuestion", "tool_input": {"questions": list(questions)}}


ENGLISH_QUESTION = question(
    "Decision 3 is my proposal: each linter run appends one line to the log. Is that OK with you?",
    [("Yes, keep it", "Keep the log as it is in the design."),
     ("No, drop it", "We do not need the log at all.")],
    header="Decision 3")


class AskTests(unittest.TestCase):
    def ask(self, payload, **kwargs):
        return run(HOOK, "ask", payload, **kwargs)

    def assert_passes(self, completed):
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "")

    def assert_denied(self, completed):
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertEqual(output["permissionDecisionReason"], load_hook().ASK_REASON)

    def test_english_question_is_denied(self):
        self.assert_denied(self.ask(ask_payload(ENGLISH_QUESTION)))

    def test_denied_every_time(self):
        self.assert_denied(self.ask(ask_payload(ENGLISH_QUESTION)))
        self.assert_denied(self.ask(ask_payload(ENGLISH_QUESTION)))

    def test_japanese_question_passes(self):
        self.assert_passes(self.ask(ask_payload(question(
            "この設計書で承認していい？", [("承認", "計画を書き始める"), ("直したい", "直す点を伝える")]))))

    def test_english_option_labels_with_japanese_question_pass(self):
        # 最終レビューの指摘1: 機能語を含む実際の形のラベルと、漢字だけの説明
        self.assert_passes(self.ask(ask_payload(question(
            "PR のタイトルを選んでね",
            [("fix(hooks): stop the hook from blocking on the first run", "案A"),
             ("Add a check for the reply language to the hooks", "案B")]))))

    def test_english_question_with_japanese_options_is_denied(self):
        # 最終レビューの指摘3: 問いが英語なら、選択肢が日本語でも拒否する
        self.assert_denied(self.ask(ask_payload(question(
            "Which option do you want to go with for the hook?",
            [("このまま", "このまま進める"), ("やめる", "今回は入れない")]))))

    def test_short_english_question_is_denied(self):
        # 最終レビューの指摘4: 機能語の少ない短い英語の問いも拒否する
        self.assert_denied(self.ask(ask_payload(question("Proceed?", [("Yes", ""), ("No", "")]))))

    def test_any_english_question_among_several_is_denied(self):
        self.assert_denied(self.ask(ask_payload(
            question("この設計書で承認していい？", [("承認", "計画を書き始める")]),
            question("Should I push the branch now?", [("はい", "push する")]))))

    def test_quoted_english_review_passes(self):
        self.assert_passes(self.ask(ask_payload(question(
            "レビューに「This is the reviewer's comment, and it says the hook is too strict for us.」と"
            "書かれていたけど、直す？",
            [("直す", "判定を緩める"), ("直さない", "今のままにする")]))))

    def test_malformed_input_passes(self):
        self.assert_passes(self.ask({"tool_name": "AskUserQuestion"}))
        self.assert_passes(self.ask({"tool_name": "AskUserQuestion", "tool_input": {"questions": "x"}}))
        self.assert_passes(self.ask(ask_payload({"question": "これでいい？", "header": "確認"})))

    def test_sdk_entrypoint_is_not_checked_for_ask(self):
        self.assert_passes(self.ask(ask_payload(ENGLISH_QUESTION), entrypoint="sdk-cli"))


def commands(entries):
    return [hook["command"] for entry in entries for hook in entry.get("hooks", [])]


class WiringTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))

    def test_stop_runs_reply_language_check(self):
        stop = commands(self.settings["hooks"]["Stop"])
        self.assertTrue(any("reply-language-check.py stop" in command for command in stop))
        for existing in ("skill-read-check.py", "principle-relay-check.py", "report-evidence-check.py"):
            self.assertTrue(any(existing in command for command in stop), existing)

    def test_ask_user_question_is_checked(self):
        entries = [entry for entry in self.settings["hooks"]["PreToolUse"]
                   if entry.get("matcher") == "AskUserQuestion"]
        self.assertEqual(len(entries), 1)
        self.assertTrue(any("reply-language-check.py ask" in command for command in commands(entries)))

    def test_codex_hooks_do_not_register_it(self):
        codex = json.loads((REPO_ROOT / "codex" / "hooks.json").read_text(encoding="utf-8"))
        for entries in codex.get("hooks", codex).values():
            for command in commands(entries):
                self.assertNotIn("reply-language-check", command)


if __name__ == "__main__":
    unittest.main()
