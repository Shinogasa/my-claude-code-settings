#!/usr/bin/env python3
"""hooks/spec_reader.py の設計書の検出を検証する。

実行: python3 -m unittest tests.test_spec_reader -v
"""
import importlib.util
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import List
from unittest import mock

from tests.git_fixture import git

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from hook_support import TranscriptError  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
MODULE = REPO_ROOT / "hooks" / "spec_reader.py"

_spec = importlib.util.spec_from_file_location("spec_reader", MODULE)
spec_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_reader)


def _realpath(root: Path, relative: str) -> str:
    return os.path.realpath(root / relative)


class IsSpecTests(unittest.TestCase):
    def test_spec_dirs_at_any_depth(self):
        for path in ("docs/specs/a.md", "docs/superpowers/specs/a.md",
                     "app/server/docs/specs/a.md", "docs/specs/2026/a.md"):
            self.assertTrue(spec_reader.is_spec(path), path)

    def test_lookalikes_and_readme_are_not_specs(self):
        for path in ("docs/specs-old/a.md", "mydocs/specs/a.md", "docs/specs/README.md",
                     "docs/specs/a.txt", "specs/a.md", "docs/adr/0001-a.md", "docs/superpowers/plans/a.md"):
            self.assertFalse(spec_reader.is_spec(path), path)


class NewSpecScanTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="spec-reader-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        self._write("README.md", "# repo\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "init")
        git(self.root, "switch", "-q", "-c", "feature")

    def _write(self, relative: str, text: str = "設計書\n") -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def _commit(self, message: str) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def _design(self):
        return spec_reader.new_specs_at_design(spec_reader.safe_git, self.root, "main")

    def _pr(self):
        return spec_reader.new_specs_at_pr(spec_reader.safe_git, self.root, "main")

    def test_design_scan_unions_untracked_staged_and_committed(self):
        committed = "docs/specs/committed.md"
        self._write(committed)
        self._commit("add committed spec")
        staged = "docs/superpowers/specs/staged.md"
        self._write(staged)
        git(self.root, "add", staged)
        untracked = "app/server/docs/specs/untracked.md"
        self._write(untracked)
        scan = self._design()
        self.assertEqual(scan.paths, sorted(_realpath(self.root, p) for p in (untracked, staged, committed)))
        self.assertEqual((scan.unsafe, scan.missing), (0, 0))

    def test_pr_scan_sees_only_committed_additions(self):
        committed = "docs/specs/committed.md"
        self._write(committed)
        self._commit("add committed spec")
        self._write("docs/specs/staged.md")
        git(self.root, "add", "docs/specs/staged.md")
        self._write("docs/specs/untracked.md")
        self.assertEqual(self._pr().paths, [_realpath(self.root, committed)])

    def test_spec_on_base_branch_or_modified_is_not_new(self):
        git(self.root, "switch", "-q", "main")
        self._write("docs/specs/old.md", "古い設計書\n")
        self._commit("add spec on main")
        git(self.root, "switch", "-q", "feature")
        git(self.root, "merge", "-q", "main")
        self._write("docs/specs/old.md", "書き換えた設計書\n")
        self._commit("modify spec")
        self.assertEqual(self._design().paths, [])
        self.assertEqual(self._pr().paths, [])

    def test_new_spec_similar_to_deleted_file_is_still_new(self):
        body = "".join(f"行{i}\n" for i in range(30))
        git(self.root, "switch", "-q", "main")
        self._write("notes/old.md", body)
        self._commit("add notes on main")
        git(self.root, "switch", "-q", "feature")
        git(self.root, "merge", "-q", "main")
        (self.root / "notes" / "old.md").unlink()
        spec = "docs/specs/new.md"
        self._write(spec, body)
        self._commit("move notes into a spec")
        expected = [_realpath(self.root, spec)]
        self.assertEqual(self._design().paths, expected)
        self.assertEqual(self._pr().paths, expected)

    def test_control_character_paths_are_counted_not_listed(self):
        self._write("docs/specs/bad\nname.md")
        scan = self._design()
        self.assertEqual((scan.paths, scan.unsafe), ([], 1))

    def test_specs_missing_from_working_tree_are_counted_not_listed(self):
        committed = "docs/specs/committed.md"
        self._write(committed)
        self._commit("add committed spec")
        (self.root / committed).unlink()
        staged = "docs/specs/staged.md"
        self._write(staged)
        git(self.root, "add", staged)
        (self.root / staged).unlink()
        design = self._design()
        pr = self._pr()
        self.assertEqual((design.paths, design.missing), ([], 2))
        self.assertEqual((pr.paths, pr.missing), ([], 1))

    def test_non_spec_files_count_toward_neither(self):
        self._write("docs/adr/0001-a.md")
        self._write("docs/specs/README.md")
        scan = self._design()
        self.assertEqual((scan.paths, scan.unsafe, scan.missing), ([], 0, 0))

    def test_repository_configured_diff_commands_are_not_run(self):
        marker = Path(self._tmp.name) / "marker"
        script = Path(self._tmp.name) / "run.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        git(self.root, "config", "diff.external", str(script))
        git(self.root, "config", "diff.spec.textconv", str(script))
        self._write(".gitattributes", "*.md diff=spec\n")
        self._write("docs/specs/a.md")
        self._commit("add spec")
        self._write("docs/specs/a.md", "書き換え\n")
        git(self.root, "add", "-A")
        self._design()
        self._pr()
        spec_reader.safe_git(self.root, "diff", "HEAD")
        self.assertFalse(marker.exists())


class ResolveBaseTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="spec-reader-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "trunk")
        (self.root / "a.txt").write_text("a\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "init")

    def test_falls_back_to_main_or_master(self):
        git(self.root, "branch", "master")
        self.assertEqual(spec_reader.resolve_base(spec_reader.safe_git, self.root), "master")
        git(self.root, "branch", "main")
        self.assertEqual(spec_reader.resolve_base(spec_reader.safe_git, self.root), "main")

    def test_raises_when_no_candidate_exists(self):
        with self.assertRaises(spec_reader.GitError):
            spec_reader.resolve_base(spec_reader.safe_git, self.root)


def _agent_entry(name: str, subagent_type: str, prompt: object, tool_use_id: str = "toolu_r") -> dict:
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tool_use_id, "name": name,
         "input": {"subagent_type": subagent_type, "prompt": prompt}}]}}


def _result_entry(status: str, tool_use_id: str = "toolu_r") -> dict:
    """Agent ツールの結果の行。同期で終われば status は completed、非同期で起動しただけなら async_launched。"""
    return {"type": "user", "toolUseResult": {"status": status},
            "message": {"content": [{"type": "tool_result", "tool_use_id": tool_use_id,
                                     "content": [{"type": "text", "text": "判定: PASS"}]}]}}


def _notification_entry(status: str, tool_use_id: str = "toolu_r") -> dict:
    """非同期で起動した読み手役が止まったときの通知の行。status は completed・killed・failed。"""
    prompt = (f"<task-notification>\n<task-id>a1</task-id>\n<tool-use-id>{tool_use_id}</tool-use-id>\n"
              f"<status>{status}</status>\n</task-notification>")
    return {"type": "attachment",
            "attachment": {"type": "queued_command", "commandMode": "task-notification", "prompt": prompt}}


def _completed_call(name: str, subagent_type: str, prompt: object, tool_use_id: str = "toolu_r") -> List[dict]:
    """起動して、同期で最後まで終わった読み手役の行。"""
    return [_agent_entry(name, subagent_type, prompt, tool_use_id), _result_entry("completed", tool_use_id)]


class _TempDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="spec-reader-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        patcher = mock.patch.dict(os.environ, {"SPEC_READER_STATE_DIR": str(self.tmp / "state")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _spec(self, name: str = "a.md", text: str = "設計書\n") -> Path:
        path = self.tmp / "app" / "docs" / "specs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class ReaderCompletedTests(_TempDirCase):
    def _transcript(self, *entries: dict) -> str:
        path = self.tmp / "transcript.jsonl"
        path.write_text("".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries), encoding="utf-8")
        return str(path)

    def test_outside_reader_with_spec_path_counts(self):
        spec = self._spec()
        transcript = self._transcript(*_completed_call("Agent", "outside-reader", f"{spec} を読んで"))
        self.assertTrue(spec_reader.reader_completed(transcript, str(spec)))

    def test_old_task_tool_name_counts(self):
        spec = self._spec()
        transcript = self._transcript(*_completed_call("Task", "outside-reader", f"{spec} を読んで"))
        self.assertTrue(spec_reader.reader_completed(transcript, str(spec)))

    def test_other_agent_or_other_path_does_not_count(self):
        spec = self._spec()
        other = self._spec("b.md")
        self.assertFalse(spec_reader.reader_completed(
            self._transcript(*_completed_call("Agent", "jp-doc-reviewer", f"{spec} を読んで")), str(spec)))
        self.assertFalse(spec_reader.reader_completed(
            self._transcript(*_completed_call("Agent", "outside-reader", f"{other} を読んで")), str(spec)))
        self.assertFalse(spec_reader.reader_completed(
            self._transcript(*_completed_call("Agent", "outside-reader", ["非文字列"])), str(spec)))

    def test_launch_without_completion_does_not_count(self):
        # 利用上限・権限の拒否・中断で終わらなかった起動を、読み手確認として数えない
        spec = self._spec()
        launch = _agent_entry("Agent", "outside-reader", f"{spec} を読んで")
        for name, entries in (
            ("起動だけ", [launch]),
            ("非同期の起動の結果だけ", [launch, _result_entry("async_launched")]),
            ("failed の通知", [launch, _result_entry("async_launched"), _notification_entry("failed")]),
            ("killed の通知", [launch, _result_entry("async_launched"), _notification_entry("killed")]),
        ):
            with self.subTest(name=name):
                self.assertFalse(spec_reader.reader_completed(self._transcript(*entries), str(spec)))

    def test_sync_or_async_completion_counts(self):
        spec = self._spec()
        launch = _agent_entry("Agent", "outside-reader", f"{spec} を読んで")
        for name, entries in (
            ("同期で completed の結果", [launch, _result_entry("completed")]),
            ("非同期で completed の通知", [launch, _result_entry("async_launched"), _notification_entry("completed")]),
        ):
            with self.subTest(name=name):
                self.assertTrue(spec_reader.reader_completed(self._transcript(*entries), str(spec)))

    def test_completion_of_another_launch_does_not_count(self):
        # 完了したのが別の設計書の起動なら、この設計書の読み手確認として数えない
        spec = self._spec()
        other = self._spec("b.md")
        transcript = self._transcript(
            _agent_entry("Agent", "outside-reader", f"{spec} を読んで", "toolu_a"),
            _result_entry("async_launched", "toolu_a"),
            *_completed_call("Agent", "outside-reader", f"{other} を読んで", "toolu_b"))
        self.assertFalse(spec_reader.reader_completed(transcript, str(spec)))

    def test_symlinked_absolute_path_counts(self):
        spec = self._spec()
        link = self.tmp / "link"
        link.symlink_to(spec.parent.parent.parent)  # app/ を指す
        via_link = link / "docs" / "specs" / "a.md"
        for prompt in (f"{via_link}を読んで", f"{via_link}、次に", f"{via_link}。", f"{via_link}.", f"`{via_link}` を読んで"):
            transcript = self._transcript(*_completed_call("Agent", "outside-reader", prompt))
            self.assertTrue(spec_reader.reader_completed(transcript, str(spec)), prompt)

    def test_path_with_space_counts(self):
        # 空白を含むパスは PATH_TOKEN が途中で切るので、文字列のままの一致で数える
        spec = self._spec("a b.md")
        for prompt in (f"{spec} を読んで", f"`{spec}`", f"「{spec}」を読んで", f"{spec}."):
            with self.subTest(prompt=prompt):
                transcript = self._transcript(*_completed_call("Agent", "outside-reader", prompt))
                self.assertTrue(spec_reader.reader_completed(transcript, str(spec)))

    def test_longer_path_containing_spec_path_does_not_count(self):
        # 別のファイルのパスの一部に、この設計書のパスがそのまま含まれていても、この設計書の起動として数えない
        spec = self._spec()
        backup = self._spec("a.md.backup.md")
        link = self.tmp / "link"
        link.symlink_to(spec.parent.parent.parent)  # app/ を指す
        for prompt in (f"{backup} を読んで", f"{link / 'docs' / 'specs' / 'a.md.backup.md'} を読んで", f"/x{spec} を読んで"):
            with self.subTest(prompt=prompt):
                transcript = self._transcript(*_completed_call("Agent", "outside-reader", prompt))
                self.assertFalse(spec_reader.reader_completed(transcript, str(spec)))

    def test_only_entries_after_offset_count(self):
        spec = self._spec()
        launch = _agent_entry("Agent", "outside-reader", f"{spec} を読んで")
        transcript = self._transcript(*_completed_call("Agent", "outside-reader", f"{spec} を読んで"))
        offset = os.path.getsize(transcript)
        self.assertFalse(spec_reader.reader_completed(transcript, str(spec), offset))
        with open(transcript, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(launch, ensure_ascii=False) + "\n")
        # offset より前の起動の完了ではなく、offset より後の起動が完了したかを見る
        self.assertFalse(spec_reader.reader_completed(transcript, str(spec), offset))
        with open(transcript, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(_result_entry("completed"), ensure_ascii=False) + "\n")
        self.assertTrue(spec_reader.reader_completed(transcript, str(spec), offset))

    def test_unreadable_transcript_raises(self):
        with self.assertRaises(TranscriptError):
            spec_reader.reader_completed(None, str(self._spec()))


class ConfirmedRecordTests(_TempDirCase):
    def test_recorded_content_is_confirmed_until_changed(self):
        spec = self._spec()
        spec_reader.record_confirmed([str(spec)])
        self.assertTrue(spec_reader.is_confirmed(str(spec)))
        spec.write_text("変えた", encoding="utf-8")
        self.assertFalse(spec_reader.is_confirmed(str(spec)))

    def test_missing_spec_is_not_confirmed(self):
        spec = self._spec()
        spec_reader.record_confirmed([str(spec)])
        spec.unlink()
        self.assertFalse(spec_reader.is_confirmed(str(spec)))

    def test_record_older_than_retention_is_not_confirmed(self):
        spec = self._spec()
        spec_reader.record_confirmed([str(spec)])
        record = spec_reader.state_dir() / "confirmed" / spec_reader.content_digest(str(spec))
        old = time.time() - 8 * 86400
        os.utime(record, (old, old))
        self.assertFalse(spec_reader.is_confirmed(str(spec)))
        spec_reader.cleanup_old_state()
        self.assertFalse(record.exists())

    def test_cleanup_without_state_dir_does_not_fail(self):
        spec_reader.cleanup_old_state()

    def test_state_is_private(self):
        spec = self._spec()
        spec_reader.record_confirmed([str(spec)])
        spec_reader.mark_design_stopped("s1", [str(spec)])
        self.assertEqual(stat.S_IMODE(os.stat(spec_reader.state_dir()).st_mode), 0o700)
        record = spec_reader.state_dir() / "confirmed" / spec_reader.content_digest(str(spec))
        self.assertEqual(stat.S_IMODE(os.stat(record).st_mode), 0o600)
        stops = spec_reader.state_dir() / "s1.design-stops.json"
        self.assertEqual(stat.S_IMODE(os.stat(stops).st_mode), 0o600)


class DesignStopTests(_TempDirCase):
    def test_stop_is_per_session_and_path(self):
        a, b = str(self._spec("a.md")), str(self._spec("b.md"))
        spec_reader.mark_design_stopped("s1", [a])
        self.assertTrue(spec_reader.design_stopped("s1", a))
        self.assertFalse(spec_reader.design_stopped("s1", b))
        self.assertFalse(spec_reader.design_stopped("s2", a))

    def test_session_key_hashes_unsafe_ids(self):
        self.assertEqual(spec_reader.session_key({"session_id": "abc-1_2"}), "abc-1_2")
        key = spec_reader.session_key({"session_id": "../x"})
        self.assertRegex(key, r"^[0-9a-f]{32}$")
        with self.assertRaises(ValueError):
            spec_reader.session_key({})


if __name__ == "__main__":
    unittest.main()
