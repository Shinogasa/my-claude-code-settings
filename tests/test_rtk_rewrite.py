#!/usr/bin/env python3
"""hooks/rtk-rewrite.py と、その登録を検証する。

偽の rtk を PATH の先頭に置き、本物の `rtk hook claude` の出力の形をまねる。
本物（1.4.0）は、書き換えるときだけ updatedInput を持つ JSON を標準出力へ出し、書き換えないときは何も出さない。

実行: python3 -m unittest tests.test_rtk_rewrite
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from tests.stub_command import write_stub
else:
    from stub_command import write_stub

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "rtk-rewrite.py"
SETTINGS = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))

FAKE_RTK = """#!/bin/sh
cat > /dev/null
printf '%s' "$FAKE_RTK_STDOUT"
printf '%s' "$FAKE_RTK_STDERR" >&2
exit "${FAKE_RTK_STATUS:-0}"
"""


def rtk_output(command: str, **extra) -> str:
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecisionReason": "RTK auto-rewrite",
        "updatedInput": {"command": command, "description": "説明", "timeout": 5000}, **extra}})


class RtkRewriteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name)
        write_stub(self.bin / "rtk", FAKE_RTK)

    def run_hook(self, original: str, stdout: str, **env) -> subprocess.CompletedProcess:
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "tool_input": {"command": original, "description": "説明", "timeout": 5000}}
        return subprocess.run(
            [sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, timeout=60,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "FAKE_RTK_STDOUT": stdout, **env})

    def final_command(self, original: str, rewritten: str) -> str:
        """フックを通した後に、Bash が実行するコマンド。"""
        result = self.run_hook(original, rtk_output(rewritten))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        if not result.stdout:
            return original
        return json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]["command"]

    def assert_final(self, cases):
        for original, rewritten, expected in cases:
            with self.subTest(original=original):
                self.assertEqual(self.final_command(original, rewritten), expected)

    def test_listing_piped_to_head_or_tail_runs_as_written(self):
        # rtk は、見出し・空行・伏せた件数の案内を足す。head と tail は、それを中身の行として切り出す
        self.assert_final([(original, rewritten, original) for original, rewritten in (
            ("ls docs | tail -1", "rtk ls docs | tail -1"),
            ("find . -name '*.md' | head -5", "rtk find . -name '*.md' | head -5"),
            ("grep -rn 'a\\|b' docs | head -3", "rtk grep -rn 'a\\|b' docs | head -3"),
            ('grep -rn "a|b" docs 2>&1 | head -3', 'rtk grep -rn "a|b" docs 2>&1 | head -3'),
            ("grep -rn x docs 2>/dev/null|head", "rtk grep -rn x docs 2>/dev/null|head"),
            ("grep -rn x docs | head -n 40", "rtk grep -rn x docs | head -n 40"),
            ("ls docs | tail -100", "rtk ls docs | tail -100"),
        )])

    def test_long_head_stays_rewritten(self):
        # 41行以上を切り出すときは、rtk が減らす量が大きいので任せる
        self.assert_final([(original, rewritten, rewritten) for original, rewritten in (
            ("grep -rn x docs | head -41", "rtk grep -rn x docs | head -41"),
            ("ls docs | head -n 100", "rtk ls docs | head -n 100"),
            ("find . -name x | head -n60; git status", "rtk find . -name x | head -n60; rtk git status"),
        )])

    def test_other_parts_of_the_command_stay_rewritten(self):
        self.assert_final([
            ("git status && ls docs | tail -1; cat a.md", "rtk git status && rtk ls docs | tail -1; rtk read a.md",
             "rtk git status && ls docs | tail -1; rtk read a.md"),
            ("ls docs; ls docs | head -2", "rtk ls docs; rtk ls docs | head -2", "rtk ls docs; ls docs | head -2"),
            # 前半の文字列は、後半の先頭と一致する。41行以上の後半まで戻さない
            ("ls docs | head -1; ls docs | head -100", "rtk ls docs | head -1; rtk ls docs | head -100",
             "ls docs | head -1; rtk ls docs | head -100"),
        ])

    def test_plain_listing_and_other_commands_stay_rewritten(self):
        self.assert_final([(original, rewritten, rewritten) for original, rewritten in (
            ("ls docs", "rtk ls docs"),
            ("grep -rn x docs", "rtk grep -rn x docs"),
            ("git diff | head -50", "rtk git diff | head -50"),
            ("ls docs || head -1 a.md", "rtk ls docs || rtk read a.md --head-lines 1"),
            ("ls docs; echo x | head -1", "rtk ls docs; echo x | head -1"),
        )])

    def test_command_prefix_opts_out_of_rtk(self):
        self.assert_final([
            ("command grep -rn x docs", "command rtk grep -rn x docs", "command grep -rn x docs"),
            ("cd a && command ls docs; git status", "cd a && command rtk ls docs; rtk git status",
             "cd a && command ls docs; rtk git status"),
            # cat は引数の形まで変わる。元の形へ戻せないので、コマンド全体を書き換えずに通す
            ("command cat a.md; git status", "command rtk read a.md; rtk git status", "command cat a.md; git status"),
        ])

    def test_rtk_written_by_the_agent_is_kept(self):
        self.assert_final([(original, rewritten, rewritten) for original, rewritten in (
            ("rtk ls docs | tail -1; git status", "rtk ls docs | tail -1; rtk git status"),
            ("command rtk grep x a; git status", "command rtk grep x a; rtk git status"),
            ("git commit -m 'rtk ls docs | tail -1 を直す'", "rtk git commit -m 'rtk ls docs | tail -1 を直す'"),
        )])
        # エージェントが書いた rtk があっても、ほかのコマンドの書き換えは戻す
        self.assert_final([
            ("command rtk grep x a; command grep x b", "command rtk grep x a; command rtk grep x b",
             "command rtk grep x a; command grep x b"),
        ])

    def test_only_the_command_changes_in_the_output(self):
        original, rewritten = "git status; ls docs | tail -1", "rtk git status; rtk ls docs | tail -1"
        result = self.run_hook(original, rtk_output(rewritten, permissionDecision="ask"))
        self.assertEqual(json.loads(result.stdout), json.loads(
            rtk_output("rtk git status; ls docs | tail -1", permissionDecision="ask")))

    def test_rtk_result_passes_through_unchanged(self):
        deny = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny"}})
        for stdout, status, stderr in (("", "0", ""), (deny, "0", ""), ("壊れた出力", "0", ""), ("", "2", "止める理由")):
            with self.subTest(stdout=stdout, status=status):
                result = self.run_hook("ls docs | tail -1", stdout, FAKE_RTK_STATUS=status, FAKE_RTK_STDERR=stderr)
                self.assertEqual((result.stdout, result.returncode, result.stderr), (stdout, int(status), stderr))

    def test_missing_rtk_leaves_the_command_alone(self):
        result = self.run_hook("ls docs", "", PATH=str(self.bin / "none"))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_registered_in_place_of_rtk(self):
        # rtk hook claude も一緒に登録すると、戻した書き換えがもう一度入る
        commands = [hook["command"] for group in SETTINGS["hooks"]["PreToolUse"] for hook in group["hooks"]]
        self.assertEqual(sum("python3 ~/.claude/hooks/rtk-rewrite.py" in command for command in commands), 1)
        self.assertFalse([command for command in commands if "rtk hook claude" in command])


if __name__ == "__main__":
    unittest.main()
