#!/usr/bin/env python3
"""hooks/suggest-skill-routing.py を検証する。

実行: python3 -m unittest tests.test_suggest_skill_routing
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "suggest-skill-routing.py"
SUBMIT = "user-prompt-submit"
EXPANSION = "user-prompt-expansion"


def run_hook(event, raw_input, entrypoint=None):
    env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_ENTRYPOINT"}
    if entrypoint is not None:
        env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
    return subprocess.run([sys.executable, str(HOOK), event], input=raw_input, text=True,
                          capture_output=True, check=False, env=env)


def submit(prompt):
    return json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt}, ensure_ascii=False)


def expansion(command_name="pstack:poteto-mode"):
    return json.dumps({"hook_event_name": "UserPromptExpansion", "command_name": command_name,
                       "prompt": f"/{command_name} 直して"}, ensure_ascii=False)


class SuggestSkillRoutingTests(unittest.TestCase):
    def assert_injected(self, event, raw_input, entrypoint=None):
        result = run_hook(event, raw_input, entrypoint)
        self.assertEqual(result.returncode, 0, result.stderr)
        specific = json.loads(result.stdout)["hookSpecificOutput"]
        expected = "UserPromptSubmit" if event == SUBMIT else "UserPromptExpansion"
        self.assertEqual(specific["hookEventName"], expected)
        context = specific["additionalContext"]
        self.assertLessEqual(len(context.splitlines()), 3)
        return context

    def assert_silent(self, event, raw_input, entrypoint=None):
        result = run_hook(event, raw_input, entrypoint)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_submit_injects_context_for_plain_prompt(self):
        context = self.assert_injected(SUBMIT, submit("止まっている、原因は？"))
        for word in ("rules/skill-routing.md", "進め方の提案:", "現在のタスク", "Skill", "編集"):
            with self.subTest(word=word):
                self.assertIn(word, context)

    def test_submit_injects_for_path_like_prompts(self):
        # 名前の直後が / のパス、/ 単独、全角の／、空の発言はコマンドではない
        for prompt in ["/tmp/foo/bar を読んで", "/", "／clear", ""]:
            with self.subTest(prompt=prompt):
                self.assert_injected(SUBMIT, submit(prompt))

    def test_submit_silent_for_slash_commands(self):
        for prompt in ["/pstack:poteto-mode 直して", "/clear", "  /rename x", "\n/pstack:poteto-help"]:
            with self.subTest(prompt=prompt):
                self.assert_silent(SUBMIT, submit(prompt))

    def test_submit_silent_for_auto_turn(self):
        # 2026-12-09 の実機確認: バックグラウンドの完了通知で始まるターンの prompt はこの形で始まる
        self.assert_silent(SUBMIT, submit("<task-notification>\n<task-id>abc</task-id>\n</task-notification>"))

    def test_silent_when_non_interactive(self):
        for entrypoint in ["sdk-cli", "sdk-ts"]:
            with self.subTest(entrypoint=entrypoint):
                self.assert_silent(SUBMIT, submit("設計し直したい"), entrypoint)
                self.assert_silent(EXPANSION, expansion(), entrypoint)

    def test_injects_when_entrypoint_unknown_or_unset(self):
        for entrypoint in [None, "cli", "claude-vscode"]:
            with self.subTest(entrypoint=entrypoint):
                self.assert_injected(SUBMIT, submit("設計し直したい"), entrypoint)

    def test_expansion_injects_priority(self):
        for raw in [expansion(), "{}"]:
            with self.subTest(raw=raw):
                context = self.assert_injected(EXPANSION, raw)
                self.assertIn("rules/skill-routing.md", context)
                self.assertIn("完了条件", context)
                self.assertNotIn("進め方の提案:", context)

    def test_broken_input_reports_without_blocking(self):
        cases = [(SUBMIT, raw) for raw in ["", "not json", "[]", json.dumps({"prompt": 1}), "{}"]]
        cases += [(EXPANSION, raw) for raw in ["", "not json", "[]"]]
        for event, raw in cases:
            with self.subTest(event=event, raw=raw):
                result = run_hook(event, raw)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertEqual(set(output), {"systemMessage"})
                self.assertIn("差し込まなかった", output["systemMessage"])

    def test_unknown_event_argument_fails_without_blocking(self):
        # UserPromptSubmit で終了コード2を返すと発言が消えるので、使い方の誤りは1で返す
        result = run_hook("stop", submit("こんにちは"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
