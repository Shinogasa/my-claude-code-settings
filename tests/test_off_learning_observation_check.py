#!/usr/bin/env python3
"""hooks/off-learning-observation-check.py を検証する。

実行: python3 -m unittest tests.test_off_learning_observation_check
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "off-learning-observation-check.py"


def prompt(text="go"):
    return {"type": "user", "message": {"role": "user", "content": text}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class OffLearningObservationCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = Path(self.tmp.name) / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, entries, entrypoint="cli", **payload):
        self.transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n",
                                   encoding="utf-8")
        return self.run_raw({"transcript_path": str(self.transcript), **payload}, entrypoint)

    def run_raw(self, payload, entrypoint="cli"):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}
        if entrypoint is not None:
            env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
        result = subprocess.run([sys.executable, str(HOOK), "stop"], input=json.dumps(payload),
                                text=True, capture_output=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def test_blocks_when_line_missing(self):
        output = self.run_hook([prompt(), say("本文だけ")])
        self.assertEqual(output.get("decision"), "block")
        self.assertIn("学習外の観測: <mode> — <抽象化した要約>", output["reason"])
        self.assertIn("学習外の観測: なし", output["reason"])

    def test_accepts_observation_and_none_lines(self):
        for line in ("学習外の観測: overturn — 案が変わった", "学習外の観測: なし",
                     "学習外の観測：articulate - 基準", "- 学習外の観測: critiqued — 指摘した"):
            with self.subTest(line=line):
                self.assertEqual(self.run_hook([prompt(), say(f"本文\n{line}")]), {})

    def test_accepts_common_formatting_variants(self):
        for line in ("学習外の観測: なし ", "学習外の観測: なし。", "`学習外の観測: なし`",
                     "**学習外の観測**: なし", "学習外の観測: なし\r",
                     "学習外の観測: overturn ― 案が変わった", "学習外の観測: overturn ー 案が変わった",
                     "学習外の観測: overturn − 案が変わった", "学習外の観測: overturn — 案が変わった",
                     "学習外の観測: overturn – 案が変わった", "学習外の観測: Overturn - 案が変わった",
                     "`学習外の観測: critiqued — 指摘した`"):
            with self.subTest(line=line):
                self.assertEqual(self.run_hook([prompt(), say(f"本文\n{line}\n")]), {})

    def test_rejects_malformed_lines(self):
        # 区切りの空白で改行をまたぐと、次の行の本文を要約と取り違える（PR #176 のレビュー）
        for line in ("学習外の観測: なしでした", "学習外の観測: defer — 何か", "学習外の観測: overturn — ",
                     "学習外の観測: overturn —\n通常の本文", "学習外の観測:\nなし",
                     "学習外の観測: overturn\n— 要約"):
            with self.subTest(line=line):
                self.assertEqual(self.run_hook([prompt(), say(line)]).get("decision"), "block")

    def test_rejects_unknown_mode(self):
        output = self.run_hook([prompt(), say("学習外の観測: guess — 何か")])
        self.assertEqual(output.get("decision"), "block")

    def test_line_from_an_earlier_turn_does_not_count(self):
        entries = [prompt("前"), say("学習外の観測: なし"), prompt("次"), say("本文")]
        self.assertEqual(self.run_hook(entries).get("decision"), "block")

    def test_uses_last_assistant_message(self):
        output = self.run_hook([prompt()], last_assistant_message="本文\n学習外の観測: なし")
        self.assertEqual(output, {})

    def test_reports_only_on_second_stop(self):
        output = self.run_hook([prompt(), say("本文")], stop_hook_active=True)
        self.assertNotIn("decision", output)
        self.assertIn("一行が無いまま", output.get("systemMessage", ""))

    def test_skips_non_interactive(self):
        # claude -p は CLAUDE_CODE_ENTRYPOINT=sdk-cli（2026-12-05 に claude-headless で実測）
        self.assertEqual(self.run_hook([prompt(), say("本文")], entrypoint="sdk-cli"), {})

    def test_unknown_entrypoint_is_still_checked(self):
        # 見分けられないものは対話として扱う（検査を黙って外さない）
        self.assertEqual(self.run_hook([prompt(), say("本文")], entrypoint=None).get("decision"), "block")

    def test_reports_unreadable_transcript(self):
        output = self.run_raw({"transcript_path": str(Path(self.tmp.name) / "missing.jsonl")})
        self.assertIn("確認していない", output["systemMessage"])

    def test_registered_in_settings_template(self):
        template = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
        commands = [h["command"] for g in template["hooks"]["Stop"] for h in g["hooks"]]
        self.assertTrue(any("off-learning-observation-check.py stop" in c for c in commands))


if __name__ == "__main__":
    unittest.main()
