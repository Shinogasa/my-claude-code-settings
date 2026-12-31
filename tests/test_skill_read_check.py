#!/usr/bin/env python3
"""hooks/skill-read-check.py と manifests/skill-required-reads.json を検証する。

実行: python3 -m unittest tests.test_skill_read_check
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "skill-read-check.py"
MANIFEST = REPO_ROOT / "manifests" / "skill-required-reads.json"
COMPACT = {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"}


def prompt(text="go"):
    return {"type": "user", "message": {"role": "user", "content": text}}


def call(name, **tool_input):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": tool_input}]}}


def skill_body(base_dir, as_list=False):
    """スラッシュコマンドでスキルを呼んだときに残る、isMetaのuserの行。"""
    text = f"Base directory for this skill: {base_dir}\n\n# demo"
    content = [{"type": "text", "text": text}] if as_list else text
    return {"type": "user", "isMeta": True, "message": {"role": "user", "content": content}}


class HookTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / "skills" / "demo"
        for relative in ("SKILL.md", "references/a.md", "references/b.md",
                         "references/domains/x.md", "references/domains/y.md"):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")
            copy = self.base / "copy" / "skills" / "demo" / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text("x", encoding="utf-8")
        self.copy = self.base / "copy" / "skills" / "demo"
        self.alias = self.base / "alias-demo"
        self.alias.symlink_to(self.root)
        self.manifest = self.base / "manifest.json"
        self.manifest.write_text(json.dumps({"schemaVersion": 1, "skills": {"demo": {
            "root": str(self.alias),
            "alternateRoots": [str(self.copy)],
            "allOf": ["references/a.md", "references/b.md"],
            "anyOf": [["references/domains/x.md", "references/domains/y.md"]],
        }}}), encoding="utf-8")
        self.transcript_path = self.base / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, *entries):
        with self.transcript_path.open("a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def reads(self, *relatives, root=None):
        return [call("Read", file_path=str((root or self.root) / relative)) for relative in relatives]

    def run_hook(self, event="stop", active=False, agent_type="general-purpose"):
        key = "agent_transcript_path" if event == "subagent-stop" else "transcript_path"
        payload = {"session_id": "s1", key: str(self.transcript_path), "stop_hook_active": active}
        if event == "subagent-stop" and agent_type is not None:
            payload["agent_type"] = agent_type
        env = {**os.environ, "SKILL_READ_CHECK_MANIFEST": str(self.manifest)}
        env.pop("FORCE_COLOR", None)
        result = subprocess.run([sys.executable, str(HOOK), event], input=json.dumps(payload),
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else {}


class SkillReadCheckTests(HookTestCase):
    def test_not_invoked_is_silent(self):
        self.transcript(prompt(), *self.reads("references/a.md"))
        self.assertEqual(self.run_hook(), {})

    def test_all_required_reads_present_is_silent(self):
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/b.md", "references/domains/y.md"))
        self.assertEqual(self.run_hook(), {})

    def test_missing_read_blocks_with_full_path(self):
        self.transcript(prompt(), call("Skill", skill="demo"), *self.reads("references/a.md", "references/domains/x.md"))
        output = self.run_hook()
        self.assertEqual(output["decision"], "block")
        self.assertIn(str(self.root / "references" / "b.md"), output["reason"])
        self.assertNotIn("a.md", output["reason"].replace("b.md", ""))

    def test_partial_read_does_not_count(self):
        # offset / limit 付きの Read は一部しか読んでいない（2026-10-23 の調査）
        partial = [call("Read", file_path=str(self.root / "references" / "b.md"), offset=1, limit=10),
                   call("Read", file_path=str(self.root / "references" / "b.md"), limit=5)]
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/domains/y.md"), *partial)
        output = self.run_hook()
        self.assertEqual(output["decision"], "block")
        self.assertIn(str(self.root / "references" / "b.md"), output["reason"])

    def test_read_from_first_line_without_limit_counts(self):
        # 先頭から limit 無しで読めば全文になる
        whole = [call("Read", file_path=str(self.root / "references" / "b.md"), offset=offset) for offset in (0, 1)]
        for read in whole:
            with self.subTest(offset=read["message"]["content"][0]["input"]["offset"]):
                self.transcript_path.write_text("", encoding="utf-8")
                self.transcript(prompt(), call("Skill", skill="demo"),
                                *self.reads("references/a.md", "references/domains/y.md"), read)
                self.assertEqual(self.run_hook(), {})

    def test_missing_any_of_group_is_reported_once(self):
        self.transcript(prompt(), call("Skill", skill="demo"), *self.reads("references/a.md", "references/b.md"))
        reason = self.run_hook()["reason"]
        self.assertIn("x.md", reason)
        self.assertIn("y.md", reason)
        self.assertIn("のうち1つ", reason)

    def test_plugin_style_skill_name_counts(self):
        self.transcript(prompt(), call("Skill", skill="plugin:demo"))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_reading_skill_md_through_symlink_counts_as_invocation(self):
        self.transcript(prompt(), *self.reads("SKILL.md", root=self.alias))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_reads_through_symlink_satisfy_requirements(self):
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/b.md", "references/domains/x.md", root=self.alias))
        self.assertEqual(self.run_hook(), {})

    def test_reads_before_compact_do_not_count(self):
        self.transcript(*self.reads("references/a.md", "references/b.md", "references/domains/x.md"),
                        COMPACT, prompt(), call("Skill", skill="demo"))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_reads_from_earlier_turn_after_compact_count(self):
        self.transcript(COMPACT, prompt("1"),
                        *self.reads("references/a.md", "references/b.md", "references/domains/x.md"),
                        prompt("2"), call("Skill", skill="demo"))
        self.assertEqual(self.run_hook(), {})

    def test_invocation_in_earlier_turn_is_not_checked_on_main_stop(self):
        self.transcript(prompt("1"), call("Skill", skill="demo"), prompt("2"))
        self.assertEqual(self.run_hook(), {})

    def test_second_stop_passes_with_message(self):
        self.transcript(prompt(), call("Skill", skill="demo"))
        output = self.run_hook(active=True)
        self.assertNotIn("decision", output)
        self.assertIn("読まれないまま", output["systemMessage"])

    def test_subagent_stop_checks_whole_subagent_transcript(self):
        self.transcript(prompt("task"), call("Skill", skill="demo"), prompt("follow-up"))
        self.assertEqual(self.run_hook("subagent-stop")["decision"], "block")

    def test_subagent_stop_without_agent_type_does_nothing(self):
        self.transcript(prompt("task"), call("Skill", skill="demo"))
        self.assertEqual(self.run_hook("subagent-stop", agent_type=None), {})
        self.assertEqual(self.run_hook("subagent-stop", agent_type=""), {})

    def test_bash_command_with_relative_path_counts_as_read(self):
        self.transcript(prompt(), call("Skill", skill="demo"),
                        call("Bash", command="cat ~/.claude/skills/demo/references/a.md"),
                        call("Bash", command="sed -n '1,400p' references/b.md && cat references/domains/y.md"))
        self.assertEqual(self.run_hook(), {})

    def test_bash_command_with_real_path_counts_as_read(self):
        paths = " ".join(str(self.root / relative) for relative in
                         ("references/a.md", "references/b.md", "references/domains/x.md"))
        self.transcript(prompt(), call("Skill", skill="demo"), call("Bash", command=f"cat {paths}"))
        self.assertEqual(self.run_hook(), {})

    def test_bash_command_without_required_path_does_not_count(self):
        self.transcript(prompt(), call("Skill", skill="demo"), call("Bash", command="ls references"))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_reading_skill_md_in_alternate_root_counts_as_invocation(self):
        self.transcript(prompt(), *self.reads("SKILL.md", root=self.copy))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_reads_in_alternate_root_satisfy_requirements(self):
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/domains/y.md", root=self.copy),
                        *self.reads("references/b.md"))
        self.assertEqual(self.run_hook(), {})

    def test_slash_command_base_directory_counts_as_invocation(self):
        for base_dir, as_list in ((self.alias, False), (self.copy, True)):
            with self.subTest(base_dir=base_dir.name, as_list=as_list):
                self.transcript_path.unlink(missing_ok=True)
                self.transcript(prompt("/demo"), skill_body(base_dir, as_list))
                self.assertEqual(self.run_hook()["decision"], "block")

    def test_slash_command_counts_when_root_is_not_the_skill_directory(self):
        # brainstorming の root は規約の置き場で、スラッシュコマンドで残る行はプラグインの中の置き場を指す
        self.transcript(prompt("/plugin:demo"), skill_body(self.base / "plugin" / "7.0.2" / "skills" / "demo"))
        self.assertEqual(self.run_hook().get("decision"), "block")

    def test_base_directory_of_other_skill_is_ignored(self):
        self.transcript(prompt("/other"), skill_body(self.base / "skills" / "other"))
        self.assertEqual(self.run_hook(), {})

    def test_task_notification_does_not_end_the_turn_window(self):
        notification = {"type": "user", "message": {"role": "user",
                                                    "content": "<task-notification>\n<task-id>x</task-id>"}}
        self.transcript(prompt(), call("Skill", skill="demo"), notification)
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_stale_manifest_entry_is_reported(self):
        # どの置き場にも無いときだけ、対応表が古いとみなす
        (self.root / "references" / "b.md").unlink()
        (self.copy / "references" / "b.md").unlink()
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/domains/x.md"))
        output = self.run_hook()
        self.assertNotIn("decision", output)
        self.assertIn("対応表が古い", output["systemMessage"])

    def test_unreadable_transcript_is_reported(self):
        self.transcript_path.write_text("not json\n", encoding="utf-8")
        self.assertIn("確認していない", self.run_hook()["systemMessage"])

    def test_unreadable_manifest_is_reported(self):
        self.manifest.write_text("{", encoding="utf-8")
        self.transcript(prompt())
        self.assertIn("対応表を読めなかった", self.run_hook()["systemMessage"])

    def required_reads_with_result(self, tool, text, is_error=True):
        """必読資料をすべて読むツール呼び出しと、最初の1件（a.md）の結果。"""
        first, *rest = self.reads("references/a.md", "references/b.md", "references/domains/x.md")
        if tool == "Bash":
            first = call("Bash", command=f"cat {self.root}/references/a.md; ls missing")
        first["message"]["content"][0]["id"] = "toolu_1"
        result = {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "is_error": is_error, "content": text}]}}
        return [first, result, *rest]

    def test_denied_read_does_not_count(self):
        # 許可が無くて読めなかった Read を、読んだことにしない（2026-12-31 の確認で見つけた）
        cases = (("Read", "Claude requested permissions to read from a.md, but you haven't granted it yet."),
                 ("Bash", "This Bash command contains multiple operations. The following parts require approval: cat a.md"))
        for tool, text in cases:
            with self.subTest(tool=tool):
                self.transcript_path.write_text("", encoding="utf-8")
                self.transcript(prompt(), call("Skill", skill="demo"), *self.required_reads_with_result(tool, text))
                self.assertIn("a.md", self.run_hook().get("reason", ""))

    def test_command_that_ran_but_failed_later_counts(self):
        # 後ろのコマンドが失敗しただけなら、資料の中身は出ている
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.required_reads_with_result("Bash", "Exit code 1\n# a\nls: missing: No such file"))
        self.assertEqual(self.run_hook(), {})

    def test_second_stop_names_every_any_of_candidate(self):
        self.transcript(prompt(), call("Skill", skill="demo"),
                        *self.reads("references/a.md", "references/b.md"))
        output = self.run_hook(active=True)
        system_message = output["systemMessage"]
        self.assertIn("x.md", system_message)
        self.assertIn("y.md", system_message)
        self.assertIn("のうち1つ", system_message)


class WorktreeStartTests(HookTestCase):
    """スキルを呼ばずに worktree を作ったときも、必読資料の確認を始めるか。"""

    def setUp(self):
        super().setUp()
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["skills"]["demo"]["alsoStartedBy"] = ["worktree-create"]
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")

    def test_creating_worktree_starts_check(self):
        named = call("EnterWorktree")
        named["message"]["content"][0]["input"]["name"] = "x"
        for start in (named, call("EnterWorktree"),
                      call("Bash", command="git worktree add .claude/worktrees/x -b x"),
                      call("Bash", command="cd /repo && rtk git -C /repo worktree add x"),
                      call("Bash", command='git -C "/tmp/my repo" worktree add x')):
            with self.subTest(start=start["message"]["content"][0]["input"]):
                self.transcript_path.write_text("", encoding="utf-8")
                self.transcript(prompt(), start)
                self.assertEqual(self.run_hook().get("decision"), "block")

    def test_entering_existing_or_mentioning_worktree_does_not_start_check(self):
        for other in (call("EnterWorktree", path="/repo/.claude/worktrees/x"), call("Bash", command="git worktree list"),
                      call("Bash", command="grep -rn 'git worktree add' rules"),
                      call("Bash", command="printf '%s' 'example; git worktree add x'"),
                      call("Bash", command='git commit -m "docs: 手順\n\ngit worktree add を使う"')):
            with self.subTest(other=other["message"]["content"][0]["input"]):
                self.transcript_path.write_text("", encoding="utf-8")
                self.transcript(prompt(), other)
                self.assertEqual(self.run_hook(), {})

    def test_denied_creation_does_not_start_check(self):
        for start in (call("EnterWorktree"), call("Bash", command="git worktree add x")):
            with self.subTest(start=start["message"]["content"][0]["name"]):
                start["message"]["content"][0]["id"] = "toolu_1"
                denied = {"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "toolu_1", "is_error": True,
                     "content": "The user doesn't want to proceed with this tool use."}]}}
                self.transcript_path.write_text("", encoding="utf-8")
                self.transcript(prompt(), start, denied)
                self.assertEqual(self.run_hook(), {})

    def test_unknown_start_is_reported(self):
        # 書き間違えた名前を無視すると、確認が始まらないことに気づけない
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["skills"]["demo"]["alsoStartedBy"] = ["worktree-creat"]
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.transcript(prompt())
        self.assertIn("対応表を読めなかった", self.run_hook().get("systemMessage", ""))


class RepositoryManifestTests(unittest.TestCase):
    def test_on_demand_rules_are_checked(self):
        # 起動時に読み込まない rule は、読まずに作業を始めたことをこの確認で知らせる（ADR 0085）
        skills = json.loads(MANIFEST.read_text(encoding="utf-8"))["skills"]
        rules = {"root": "~/.claude/rules"}
        self.assertEqual(skills.get("brainstorming"), {**rules, "allOf": ["design-docs.md"]})
        self.assertEqual(skills.get("using-git-worktrees"),
                         {**rules, "allOf": ["parallel-worktree.md"], "alsoStartedBy": ["worktree-create"]})

    def test_yomiyasu_entry_points_to_existing_files_in_submodule(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["schemaVersion"], 1)
        entry = manifest["skills"]["yomiyasu"]
        self.assertEqual(entry["root"], "~/.claude/skills/yomiyasu")
        # v2ではスキル本体は1か所だけ。古い置き場を読んでも読んだことにしない
        self.assertNotIn("alternateRoots", entry)
        roots = [REPO_ROOT / "skills" / "yomiyasu"]
        for root in roots:
            # doc-types/pr.md はv2で増えた資料。v2の本体に届いている証拠として確かめる
            for relative in ["SKILL.md", "references/doc-types/pr.md"] + entry["allOf"] + [item for group in entry["anyOf"] for item in group]:
                with self.subTest(root=str(root), relative=relative):
                    self.assertTrue((root / relative).is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
