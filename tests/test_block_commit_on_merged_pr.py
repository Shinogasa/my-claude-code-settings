#!/usr/bin/env python3
"""hooks/block-commit-on-merged-pr.py の振る舞いを、スタブの gh と実際の git リポジトリで検証する。

実行: python3 -m unittest tests.test_block_commit_on_merged_pr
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
HOOK = REPO_ROOT / "hooks" / "block-commit-on-merged-pr.py"
sys.path.insert(0, str(REPO_ROOT / "hooks"))

from hook_support import NOT_RUN_NOTE  # noqa: E402

GIT_ISOLATION = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class MergedPrHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.make_repo("repo", "feature")
        # スタブの gh。実行した場所に gh-prs.json があればその中身を、無ければ GH_STUB_OUTPUT を返し、
        # GH_STUB_EXIT で終了する。呼ばれた引数を記録する
        self.bindir = self.base / "bin"
        self.bindir.mkdir()
        self.calls = self.base / "gh-calls.log"
        stub = self.bindir / "gh"
        write_stub(
            stub,
            'printf "%s\\n" "$*" >> "$GH_STUB_LOG"\n'
            'if [ -f gh-prs.json ]; then cat gh-prs.json; else printf "%s" "${GH_STUB_OUTPUT:-[]}"; fi\nexit "${GH_STUB_EXIT:-0}"\n',
        )

    def git(self, *args, repo=None):
        subprocess.run(["git", "-C", str(repo or self.repo), *args], check=True, capture_output=True,
                       env={**os.environ, **GIT_ISOLATION})

    def make_repo(self, name, branch, state=None):
        """branch をチェックアウトしたリポジトリを作る。state を渡すと、そのPRの状態を gh が返す。"""
        repo = self.base / name
        repo.mkdir()
        self.git("init", "-q", "-b", "main", repo=repo)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid",
                 "commit", "-q", "--allow-empty", "-m", "init", repo=repo)
        self.git("switch", "-q", "-c", branch, repo=repo)
        if state:
            prs = [{"number": 9, "state": state, "url": "u"}]
            (repo / "gh-prs.json").write_text(json.dumps(prs), encoding="utf-8")
        return repo

    def run_hook(self, command, prs=None, gh_exit=0, cwd=None, with_gh=True):
        env = {**os.environ, **GIT_ISOLATION, "GH_STUB_LOG": str(self.calls), "GH_STUB_EXIT": str(gh_exit)}
        env["PATH"] = f"{self.bindir}{os.pathsep}{env['PATH']}" if with_gh else "/usr/bin:/bin"
        if prs is not None:
            env["GH_STUB_OUTPUT"] = json.dumps(prs)
        payload = {"session_id": "s1", "cwd": str(cwd or self.repo), "tool_name": "Bash",
                   "tool_input": {"command": command, "description": "d"}}
        result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                                capture_output=True, text=True, env=env)
        output = json.loads(result.stdout) if result.stdout.strip() else {}
        return result.returncode, output

    def decision(self, output):
        return output.get("hookSpecificOutput", {}).get("permissionDecision")

    def gh_called(self):
        return self.calls.exists() and self.calls.read_text(encoding="utf-8").strip() != ""

    def test_commit_on_branch_with_only_merged_pr_is_blocked(self):
        code, output = self.run_hook("git commit -m x", prs=[
            {"number": 12, "state": "MERGED", "url": "https://example.invalid/pull/12"}])
        self.assertEqual(code, 0)
        self.assertEqual(self.decision(output), "deny")
        reason = output["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("#12", reason)
        self.assertIn("feature", reason)

    def test_reason_says_the_whole_command_did_not_run(self):
        # 後ろの push まで走ったと誤読すると、していない push を「した」と報告する（ADR 0080）
        _, output = self.run_hook("git commit -m x && git push", prs=[{"number": 12, "state": "MERGED", "url": "u"}])
        self.assertEqual(self.decision(output), "deny")
        reason = output["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertTrue(reason.endswith(NOT_RUN_NOTE), reason)

    def test_reason_says_to_split_switch_and_commit(self):
        # フックは実行前のブランチを調べるので、切り替えとコミットを1つのコマンドにつなぐと、案内どおりでも止まる
        _, output = self.run_hook("git switch -c next && git commit -m x", prs=[{"number": 12, "state": "MERGED", "url": "u"}])
        self.assertEqual(self.decision(output), "deny")
        reason = output["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("切り替えとコミットは、別々のコマンドで実行して", reason)

    def test_commit_with_open_pr_passes(self):
        code, output = self.run_hook("git commit -m x", prs=[
            {"number": 12, "state": "MERGED", "url": "u"}, {"number": 13, "state": "OPEN", "url": "u"}])
        self.assertEqual((code, output), (0, {}))

    def test_commit_without_pr_passes(self):
        self.assertEqual(self.run_hook("git commit -m x", prs=[]), (0, {}))

    def test_closed_unmerged_pr_warns_without_blocking(self):
        code, output = self.run_hook("git commit -m x", prs=[{"number": 7, "state": "CLOSED", "url": "u"}])
        self.assertEqual(code, 0)
        self.assertIsNone(self.decision(output))
        self.assertIn("#7", output.get("systemMessage", ""))

    def test_lookup_failure_warns_without_blocking(self):
        code, output = self.run_hook("git commit -m x", prs=[], gh_exit=1)
        self.assertEqual(code, 0)
        self.assertIsNone(self.decision(output))
        self.assertIn("確かめられなかった", output.get("systemMessage", ""))

    def test_missing_gh_warns_without_blocking(self):
        code, output = self.run_hook("git commit -m x", with_gh=False)
        self.assertEqual(code, 0)
        self.assertIsNone(self.decision(output))
        self.assertIn("確かめられなかった", output.get("systemMessage", ""))

    def test_other_commands_do_not_query(self):
        for command in ("git status", 'echo "git commit"', "git log --grep commit"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command, prs=[{"number": 1, "state": "MERGED", "url": "u"}]), (0, {}))
        self.assertFalse(self.gh_called())

    def test_commit_after_separator_or_prefix_is_checked(self):
        merged = [{"number": 3, "state": "MERGED", "url": "u"}]
        for command in ("git add . && git commit -m x", "GIT_EDITOR=true git commit", "git -c a=b commit -m x",
                        "git --config-env core.editor=GIT_EDITOR commit -m x"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(self.run_hook(command, prs=merged)[1]), "deny")

    def test_commit_through_rtk_is_checked(self):
        # エージェントが自分で rtk を付けると、照会せずに通していた（2026-10-23 の調査）
        merged = [{"number": 3, "state": "MERGED", "url": "u"}]
        for command in ("rtk git commit -m x", "rtk proxy git commit -m x", "rtk -v git commit -m x"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(self.run_hook(command, prs=merged)[1]), "deny")

    def test_default_branch_and_detached_head_are_not_queried(self):
        self.git("switch", "-q", "main")
        self.assertEqual(self.run_hook("git commit -m x", prs=[{"number": 1, "state": "MERGED", "url": "u"}]), (0, {}))
        self.git("switch", "-q", "--detach")
        self.assertEqual(self.run_hook("git commit -m x", prs=[{"number": 1, "state": "MERGED", "url": "u"}]), (0, {}))
        self.assertFalse(self.gh_called())

    def test_outside_git_repository_passes(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.assertEqual(self.run_hook("git commit -m x", cwd=outside), (0, {}))

    def test_queries_the_current_branch(self):
        self.run_hook("git commit -m x", prs=[])
        self.assertIn("--head feature", self.calls.read_text(encoding="utf-8"))

    def test_cd_to_repository_with_open_pr_passes(self):
        # cwd のブランチはマージ済みでも、コミット先のPRが開いていれば止めない（2026-12-24 に誤って止めた）
        merged = self.make_repo("merged", "merged-branch", "MERGED")
        opened = self.make_repo("opened", "opened-branch", "OPEN")
        for command in (f"cd {opened} && git commit -m x", f"cd {opened} && git add . && git commit -m x",
                        "cd ../opened && git commit -m x", f"cd {self.base} && git -C opened commit -m x"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command, cwd=merged), (0, {}))

    def test_cd_to_repository_with_merged_pr_is_blocked(self):
        merged = self.make_repo("merged", "merged-branch", "MERGED")
        opened = self.make_repo("opened", "opened-branch", "OPEN")
        for command in (f"cd {merged} && git commit -m x", f"cd {self.base} && git -C merged commit -m x"):
            with self.subTest(command=command):
                output = self.run_hook(command, cwd=opened)[1]
                self.assertEqual(self.decision(output), "deny")
                reason = output["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertIn("merged-branch", reason)
                self.assertIn(str(merged), reason)

    def test_cd_in_subshell_applies_only_inside_it(self):
        merged = self.make_repo("merged", "merged-branch", "MERGED")
        opened = self.make_repo("opened", "opened-branch", "OPEN")
        for cwd, command, expected in (
            (opened, f"(cd {merged} && git status); git commit -m x", None),
            (opened, f"(cd {merged} && git status) && git commit -m x", None),
            (merged, f"(cd {opened} && git commit -m x)", None),
            (merged, f"(cd {opened} && git status); git commit -m x", "deny"),
            (opened, f"(cd {merged} && git commit -m x)", "deny"),
            (opened, f"(cd {opened} && (cd {merged} && git commit -m x))", "deny"),
        ):
            with self.subTest(cwd=cwd.name, command=command):
                self.assertEqual(self.decision(self.run_hook(command, cwd=cwd)[1]), expected)

    def test_every_commit_in_one_command_is_checked(self):
        merged = self.make_repo("merged", "merged-branch", "MERGED")
        opened = self.make_repo("opened", "opened-branch", "OPEN")
        for first, second in ((opened, merged), (merged, opened)):
            command = f"git -C {first} commit -m x && git -C {second} commit -m x"
            with self.subTest(command=command):
                self.assertEqual(self.decision(self.run_hook(command)[1]), "deny")

    def test_unresolvable_commit_target_warns_without_blocking(self):
        # cwd のPRがマージ済みでも、コミット先が cwd とは限らないので、止めずに知らせる
        merged = self.make_repo("merged", "merged-branch", "MERGED")
        for command in ('cd "$DIR" && git commit -m x', "cd - && git commit -m x", "cd missing && git commit -m x",
                        'git -C "$DIR" commit -m x', "git commit -m 'x"):
            with self.subTest(command=command):
                code, output = self.run_hook(command, cwd=merged)
                self.assertEqual(code, 0)
                self.assertIsNone(self.decision(output))
                self.assertIn("確かめられなかった", output.get("systemMessage", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
