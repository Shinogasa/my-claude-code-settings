#!/usr/bin/env python3
"""hooks/spec-reader-gate.py（設計完了時の読み手確認のフック）の振る舞いを、合成した入力と実リポジトリで検証する。

実行: python3 -m unittest tests.test_spec_reader_gate
"""
import hashlib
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
HOOK = REPO_ROOT / "hooks" / "spec-reader-gate.py"
SPEC = "app/server/docs/specs/2026-01-01-x-design.md"
SPEC_B = "app/server/docs/specs/2026-01-02-y-design.md"
# 個人の除外設定で fixture の git add が拒否されないよう、git の設定を空にする
GIT_ISOLATION = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "core.excludesFile",
    "GIT_CONFIG_VALUE_0": os.devnull,
}

_spec = importlib.util.spec_from_file_location("spec_reader", REPO_ROOT / "hooks" / "spec_reader.py")
spec_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_reader)


def reader_call(path):
    """設計書のパスを渡して outside-reader を起動した会話記録の行。"""
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "toolu_r", "name": "Agent",
         "input": {"subagent_type": "outside-reader", "description": "d", "prompt": path}}]}}


def reader_result(status):
    """reader_call の結果の行。同期で終われば status は completed、非同期で起動しただけなら async_launched。"""
    return {"type": "user", "toolUseResult": {"status": status},
            "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_r",
                                     "content": [{"type": "text", "text": "判定: PASS"}]}]}}


def reader_notification(status):
    """非同期で起動した reader_call が止まったときの通知の行。status は completed・killed・failed。"""
    prompt = ("<task-notification>\n<task-id>a1</task-id>\n<tool-use-id>toolu_r</tool-use-id>\n"
              f"<status>{status}</status>\n</task-notification>")
    return {"type": "attachment",
            "attachment": {"type": "queued_command", "commandMode": "task-notification", "prompt": prompt}}


class GateCase(unittest.TestCase):
    """main から feature を切った実リポジトリと、フックを動かす道具。テストは持たない。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.state = self.base / "state"
        self.agent_def = self.base / "agents" / "outside-reader.md"
        self.agent_def.parent.mkdir(parents=True)
        self.agent_def.write_text("---\nname: outside-reader\n---\n", encoding="utf-8")
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        (self.repo / "README.md").write_text("readme\n", encoding="utf-8")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "init")
        self.git("switch", "-q", "-c", "feature")
        self.transcript_path = self.base / "transcript.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                       env={**os.environ, **GIT_ISOLATION})

    def write_spec(self, relative=SPEC):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {relative}\n", encoding="utf-8")
        return os.path.realpath(path)

    def transcript(self, *entries):
        with self.transcript_path.open("a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def env(self):
        env = {**os.environ, **GIT_ISOLATION, "SPEC_READER_STATE_DIR": str(self.state),
               "SPEC_READER_AGENT_DEF": str(self.agent_def)}
        env.pop("FORCE_COLOR", None)
        return env

    def run_hook(self, mode, payload=None, raw=None):
        result = subprocess.run(
            [sys.executable, str(HOOK), mode],
            input=raw if raw is not None else json.dumps(payload, ensure_ascii=False),
            capture_output=True, text=True, env=self.env(), timeout=30)
        output = json.loads(result.stdout) if result.stdout.strip() else {}
        return result.returncode, output, result.stderr

    def skill(self, skill="superpowers:writing-plans", session="s1", cwd=None, transcript=True, **extra):
        payload = {"session_id": session, "cwd": str(cwd or self.repo), "tool_name": "Skill",
                   "tool_input": {"skill": skill, "args": ""}, **extra}
        if transcript:
            payload["transcript_path"] = str(self.transcript_path)
        return self.run_hook("pre-tool-use-skill", payload)

    def decision(self, result):
        return result[1].get("hookSpecificOutput", {}).get("permissionDecision")

    def reason(self, result):
        return result[1].get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


class SkillGateTests(GateCase):
    def test_other_skills_are_ignored(self):
        self.write_spec()
        self.assertEqual(self.skill("superpowers:brainstorming"), (0, {}, ""))

    def test_new_spec_without_reader_stops_once_then_passes_with_message(self):
        path = self.write_spec()
        self.transcript({"type": "user", "message": {"content": "x"}})
        first = self.skill()
        self.assertEqual((first[0], self.decision(first)), (0, "deny"))
        self.assertIn(path, self.reason(first))
        self.assertIn("outside-reader", self.reason(first))
        # 非同期で起動したら、完了の通知を待ってから writing-plans を呼び直すことが分かる
        self.assertIn("完了の通知", self.reason(first))
        second = self.skill()
        self.assertEqual((second[0], self.decision(second)), (0, None))
        self.assertIn("読み手確認をしないまま", second[1]["systemMessage"])

    def test_all_three_kinds_of_new_specs_are_listed(self):
        committed = self.write_spec("app/server/docs/specs/committed.md")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "spec")
        staged = self.write_spec("app/server/docs/specs/staged.md")
        self.git("add", "app/server/docs/specs/staged.md")
        untracked = self.write_spec("app/server/docs/specs/untracked.md")
        self.transcript({"type": "user", "message": {"content": "x"}})
        reason = self.reason(self.skill())
        for path in (committed, staged, untracked):
            self.assertIn(path, reason)

    def test_only_specs_without_reader_are_listed(self):
        completed = self.write_spec()
        other = self.write_spec(SPEC_B)
        self.transcript(reader_call(completed), reader_result("completed"))
        result = self.skill()
        self.assertEqual(self.decision(result), "deny")
        self.assertIn(other, self.reason(result))
        self.assertNotIn(completed, self.reason(result))

    def test_completed_reader_passes_and_records_confirmation(self):
        path = self.write_spec()
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for session, entries in (("sync", [reader_result("completed")]),
                                 ("async", [reader_result("async_launched"), reader_notification("completed")])):
            with self.subTest(session=session):
                self.transcript_path.unlink(missing_ok=True)
                shutil.rmtree(self.state, ignore_errors=True)
                self.transcript(reader_call(path), *entries)
                self.assertEqual(self.skill(session=session), (0, {}, ""))
                self.assertTrue((self.state / "confirmed" / digest).exists())

    def test_incomplete_reader_stops_and_is_not_recorded(self):
        # 利用上限・権限の拒否・中断で終わらなかった起動では、確認済みの記録を付けない（PR 作成時の段が起動を省かないように）
        path = self.write_spec()
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for session, entries in (("async-launched", [reader_result("async_launched")]),
                                 ("failed", [reader_result("async_launched"), reader_notification("failed")]),
                                 ("killed", [reader_result("async_launched"), reader_notification("killed")])):
            with self.subTest(session=session):
                self.transcript_path.unlink(missing_ok=True)
                self.transcript(reader_call(path), *entries)
                first = self.skill(session=session)
                self.assertEqual(self.decision(first), "deny")
                self.assertIn(path, self.reason(first))
                second = self.skill(session=session)
                self.assertEqual((second[0], self.decision(second)), (0, None))
                self.assertIn("完了して", second[1]["systemMessage"])
                self.assertFalse((self.state / "confirmed" / digest).exists())

    def test_unqualified_skill_name_is_gated(self):
        self.write_spec()
        self.transcript({"type": "user", "message": {"content": "x"}})
        self.assertEqual(self.decision(self.skill("writing-plans")), "deny")

    def test_subagent_call_passes_with_warning(self):
        self.write_spec()
        self.transcript({"type": "user", "message": {"content": "x"}})
        result = self.skill(agent_type="general-purpose")
        self.assertEqual((result[0], self.decision(result)), (0, None))
        self.assertIn("読み手確認をしないまま", result[1]["systemMessage"])

    def test_outside_git_repository_is_ignored(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.assertEqual(self.skill(cwd=outside), (0, {}, ""))

    def test_unreadable_transcript_stops_with_reason(self):
        self.write_spec()
        first = self.skill(transcript=False)
        self.assertEqual(self.decision(first), "deny")
        self.assertIn("会話記録", first[1]["systemMessage"])
        # 設計書ごとの止めとして数える。"<error>" の扱いに落ちていれば、2回目も止まる
        second = self.skill(transcript=False)
        self.assertEqual((second[0], self.decision(second)), (0, None))
        self.assertIn("会話記録", second[1]["systemMessage"])

    def test_git_failure_stops_once(self):
        broken = self.base / "broken"
        (broken / ".git").mkdir(parents=True)
        first = self.skill(cwd=broken)
        self.assertEqual(self.decision(first), "deny")
        self.assertIn("GitError", self.reason(first))
        second = self.skill(cwd=broken)
        self.assertEqual((second[0], self.decision(second)), (0, None))
        self.assertIn("GitError", second[1]["systemMessage"])

    def test_corrupt_state_file_fails_visibly_with_path(self):
        self.write_spec()
        self.transcript({"type": "user", "message": {"content": "x"}})
        self.state.mkdir(parents=True)
        stops = self.state / "s1.design-stops.json"
        stops.write_text("{broken", encoding="utf-8")
        result = self.skill()
        self.assertEqual(self.decision(result), "deny")
        self.assertIn(str(stops), self.reason(result))

    def test_missing_reader_definition_passes_with_message(self):
        self.write_spec()
        self.agent_def.unlink()
        result = self.skill()
        self.assertEqual((result[0], self.decision(result)), (0, None))
        self.assertIn("outside-reader", result[1]["systemMessage"])

    def test_missing_session_id_is_malformed_input(self):
        code, _, stderr = self.run_hook("pre-tool-use-skill", {
            "cwd": str(self.repo), "tool_input": {"skill": "writing-plans"}})
        self.assertEqual(code, 1)
        self.assertIn("session_id", stderr)

    def test_malformed_stdin_fails(self):
        code, _, stderr = self.run_hook("pre-tool-use-skill", raw="not json")
        self.assertEqual(code, 1)
        self.assertTrue(stderr)


class ExpansionTests(GateCase):
    def expansion(self, command):
        return self.run_hook("user-prompt-expansion", {
            "session_id": "s1", "cwd": str(self.repo), "hook_event_name": "UserPromptExpansion",
            "command_name": command})

    def test_writing_plans_expansion_adds_context(self):
        for command in sorted(spec_reader.WRITING_PLANS_COMMANDS):
            with self.subTest(command=command):
                code, output, _ = self.expansion(command)
                self.assertEqual(code, 0)
                self.assertEqual(output["hookSpecificOutput"], {
                    "hookEventName": "UserPromptExpansion",
                    "additionalContext": spec_reader.EXPANSION_CONTEXT})
                self.assertNotIn("decision", output)

    def test_other_commands_get_nothing(self):
        self.assertEqual(self.expansion("pstack:poteto-help"), (0, {}, ""))


if __name__ == "__main__":
    unittest.main()
