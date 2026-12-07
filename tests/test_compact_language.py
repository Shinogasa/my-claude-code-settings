#!/usr/bin/env python3
"""hooks/compact-language.py と、その登録を検証する。

実行: python3 -m unittest tests.test_compact_language
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "compact-language.py"
SETTINGS = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
BLOCKING_EXIT = 2


def run_hook(raw_input):
    return subprocess.run([sys.executable, str(HOOK)], input=raw_input,
                          text=True, capture_output=True, check=False)


def groups_calling_hook(event):
    return [group for group in SETTINGS["hooks"].get(event, [])
            if any("compact-language.py" in hook.get("command", "") for hook in group["hooks"])]


class CompactLanguageHookTests(unittest.TestCase):
    def test_pre_compact_asks_for_a_japanese_summary(self):
        result = run_hook(json.dumps({"hook_event_name": "PreCompact", "trigger": "auto"}))
        self.assertEqual(result.returncode, 0, result.stderr)
        # PreCompact の標準出力は、要約を作るときの指示になる
        self.assertIn("要約は日本語で書く", result.stdout)
        self.assertIn("原文のまま", result.stdout)

    def test_session_start_after_compaction_reinjects_the_language_rule(self):
        result = run_hook(json.dumps({"hook_event_name": "SessionStart", "source": "compact"}))
        self.assertEqual(result.returncode, 0, result.stderr)
        # SessionStart の標準出力は、そのまま文脈に入る
        self.assertIn("途中経過", result.stdout)
        self.assertIn("日本語", result.stdout)

    def test_other_session_starts_are_silent(self):
        for source in ("startup", "resume", "clear", "fork"):
            with self.subTest(source=source):
                result = run_hook(json.dumps({"hook_event_name": "SessionStart", "source": source}))
                self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_broken_input_never_blocks_compaction(self):
        # PreCompact が終了コード2で終わると圧縮が止まるので、読めない入力でも0で黙って終える
        for raw in ("", "not json", "[]", json.dumps({"hook_event_name": "Unknown"})):
            with self.subTest(raw=raw):
                result = run_hook(raw)
                self.assertEqual((result.returncode, result.stdout), (0, ""))


class CompactLanguageWiringTests(unittest.TestCase):
    def test_registered_for_pre_compact(self):
        self.assertEqual(len(groups_calling_hook("PreCompact")), 1)

    def test_registered_for_session_start_only_after_compaction(self):
        groups = groups_calling_hook("SessionStart")
        self.assertEqual([group.get("matcher") for group in groups], ["compact"])


if __name__ == "__main__":
    unittest.main()
