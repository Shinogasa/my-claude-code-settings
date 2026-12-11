#!/usr/bin/env python3
"""設計完了時の読み手確認のフックの、settings.json.template への配線を検証する。

実行: python3 -m unittest tests.test_spec_reader_wiring
"""
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SETTINGS = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
HOOK_NAME = "spec-reader-gate.py"


def registered(event, mode):
    """(matcher, timeout, command) の一覧。コマンドが指定のモードでこのフックを呼ぶものだけ。"""
    return [(group["matcher"], hook["timeout"], hook["command"])
            for group in SETTINGS["hooks"][event] for hook in group["hooks"]
            if f"{HOOK_NAME} {mode}" in hook["command"]]


class WiringTests(unittest.TestCase):
    def test_pre_tool_use_skill_registered(self):
        found = registered("PreToolUse", "pre-tool-use-skill")
        self.assertEqual([(matcher, timeout) for matcher, timeout, _ in found], [("Skill", 30)])

    def test_user_prompt_expansion_registered(self):
        found = registered("UserPromptExpansion", "user-prompt-expansion")
        self.assertEqual([(matcher, timeout) for matcher, timeout, _ in found],
                         [("(superpowers:)?writing-plans", 10)])

    def test_expansion_matcher_matches_both_forms(self):
        matcher = registered("UserPromptExpansion", "user-prompt-expansion")[0][0]
        for name in ("superpowers:writing-plans", "writing-plans"):
            self.assertRegex(name, f"^(?:{matcher})$")
        self.assertNotRegex("pstack:poteto-help", f"^(?:{matcher})$")


class MissingHookTests(unittest.TestCase):
    """設定リポジトリをフックの無いブランチへ戻した状態を、一時 HOME で再現する。"""

    def test_missing_hook_file_passes_with_message(self):
        commands = (registered("PreToolUse", "pre-tool-use-skill")
                    + registered("UserPromptExpansion", "user-prompt-expansion"))
        self.assertEqual(len(commands), 2)
        for _, _, command in commands:
            with self.subTest(command=command), tempfile.TemporaryDirectory() as home:
                result = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                                        env={**os.environ, "HOME": home})
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertIn("見つからないので検査しなかった", output["systemMessage"])
                self.assertNotIn("hookSpecificOutput", output)


if __name__ == "__main__":
    unittest.main()
