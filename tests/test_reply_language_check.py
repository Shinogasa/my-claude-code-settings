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


if __name__ == "__main__":
    unittest.main()
