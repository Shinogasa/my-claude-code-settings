#!/usr/bin/env python3
"""全件テストの通過を記録し、PR作成時にその記録を確かめる仕組みを検証する。"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.git_fixture import git


ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "hooks" / "require-full-tests-before-pr.py"
RUN_SCRIPT = ROOT / "tests" / "run.sh"
SETTINGS_TEMPLATE = ROOT / "settings.json.template"
READ_WATCH = ROOT / "tests" / "read_watch"
STAMP_NAME = "tests-all-passed"
SCOPE_FILE = "tests/full-run-scope.json"
SCOPE = {"skip_dirs": ["docs", "tasks"], "read_by_tests": ["docs/read.md"]}


def make_repository(base: Path, *, with_run_script: bool = True, test_body: str = "pass",
                    docs: bool = False) -> Path:
    repository = base / "repository"
    (repository / "tests").mkdir(parents=True)
    if with_run_script:
        shutil.copy2(RUN_SCRIPT, repository / "tests" / "run.sh")
    (repository / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repository / "tests" / "test_sample.py").write_text(
        "import unittest\n\n\nclass Sample(unittest.TestCase):\n"
        f"    def test_sample(self):\n        {test_body}\n",
        encoding="utf-8",
    )
    if docs:  # 文書の読み取りを見張る構成
        shutil.copytree(READ_WATCH, repository / "tests" / "read_watch", ignore=shutil.ignore_patterns("__pycache__"))
        (repository / SCOPE_FILE).write_text(json.dumps(SCOPE), encoding="utf-8")
        (repository / "docs").mkdir()
        for name in ("read.md", "note.md"):
            (repository / "docs" / name).write_text("文書\n", encoding="utf-8")
    git(repository, "init", "-q", "-b", "main")
    git(repository, "add", ".")
    git(repository, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "init")
    return repository


def stamp_path(repository: Path) -> Path:
    relative = git(repository, "rev-parse", "--git-path", STAMP_NAME).stdout.strip()
    return repository / relative


def head(repository: Path) -> str:
    return git(repository, "rev-parse", "HEAD").stdout.strip()


def commit_files(repository: Path, files: dict[str, str | None]) -> None:
    """files を書いてコミットする。値が None のファイルは消す。"""
    for relative, content in files.items():
        path = repository / relative
        if content is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    git(repository, "add", "-A", "--", *files)  # テストの実行でできた __pycache__ は含めない
    git(repository, "commit", "-q", "-m", "change")


def make_recorded_repository(base: Path, scope: object = SCOPE) -> Path:
    """範囲ファイルと文書とコードをコミットし、その HEAD を通過記録に書いたリポジトリ。scope が文字列なら、そのまま書く。"""
    repository = make_repository(base)
    commit_files(repository, {
        SCOPE_FILE: scope if isinstance(scope, str) else json.dumps(scope),
        "docs/read.md": "読む\n",
        "docs/note.md": "読まない\n",
        "src.py": "x = 1\n",
    })
    stamp_path(repository).write_text(head(repository) + "\n", encoding="utf-8")
    return repository


def run_all_without_uv(repository: Path, base: Path) -> subprocess.CompletedProcess[str]:
    # uvを外したPATHで逐次実行させ、ネットワークを使わずに記録の挙動だけを確かめる
    bindir = base / "bin"
    bindir.mkdir(exist_ok=True)
    for tool in ("python3", "git"):
        link = bindir / tool
        if not link.exists():
            link.symlink_to(shutil.which(tool))
    env = os.environ.copy()
    env["PATH"] = f"{bindir}{os.pathsep}/usr/bin{os.pathsep}/bin"
    env.pop("PYTEST_CURRENT_TEST", None)  # 残すと、読み取りの見張りが外側のテストの名前を出す
    return subprocess.run(["bash", "tests/run.sh", "--all"], cwd=repository, text=True,
                          capture_output=True, env=env, check=False)


def run_hook(command: str, cwd: Path, env=None) -> subprocess.CompletedProcess[str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run(["python3", str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, check=False, env={**os.environ, **(env or {})})


def decision(result: subprocess.CompletedProcess[str]):
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


class RunScriptStampTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()

    def tearDown(self):
        self.temporary.cleanup()

    def test_passing_all_run_on_clean_tree_records_head(self):
        repository = make_repository(self.base)
        result = run_all_without_uv(repository, self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stamp_path(repository).read_text(encoding="utf-8").strip(), head(repository))

    def test_failing_run_does_not_record(self):
        repository = make_repository(self.base, test_body="self.fail('x')")
        result = run_all_without_uv(repository, self.base)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(stamp_path(repository).exists())

    def test_run_with_uncommitted_tracked_change_does_not_record(self):
        repository = make_repository(self.base)
        (repository / "tests" / "test_sample.py").write_text(
            "import unittest\n\n\nclass Sample(unittest.TestCase):\n"
            "    def test_sample(self):\n        pass\n\n# 未コミットの変更\n",
            encoding="utf-8",
        )
        result = run_all_without_uv(repository, self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(stamp_path(repository).exists())
        self.assertIn("記録しない", result.stderr)

    def assert_run_fails_without_record(self, repository: Path, *expected: str) -> str:
        result = run_all_without_uv(repository, self.base)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertFalse(stamp_path(repository).exists())
        self.assertIn("\nOK\n", result.stdout)  # 落ちたのはテストではなく見張り
        for text in expected:
            self.assertIn(text, result.stderr)
        return result.stderr

    def test_reading_unlisted_document_fails_and_does_not_record(self):
        reads = (("open('docs/note.md').close()", "docs/note.md"),
                 ("__import__('os').listdir('docs')", "docs\t"),
                 ("list(__import__('pathlib').Path('docs').glob('*.md'))", "docs\t"))
        for index, (body, expected) in enumerate(reads):
            with self.subTest(body=body):
                repository = make_repository(self.base / str(index), test_body=body, docs=True)
                self.assert_run_fails_without_record(repository, expected, "test_sample.py")

    def test_child_python_reading_unlisted_document_fails(self):
        body = "__import__('subprocess').run(['python3', '-c', \"open('docs/note.md').close()\"], check=True)"
        repository = make_repository(self.base, test_body=body, docs=True)
        self.assert_run_fails_without_record(repository, "docs/note.md")

    def test_reading_listed_document_records_head(self):
        repository = make_repository(self.base, test_body="open('docs/read.md').close()", docs=True)
        result = run_all_without_uv(repository, self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stamp_path(repository).read_text(encoding="utf-8").strip(), head(repository))

    def test_failure_prints_scope_list_to_paste(self):
        repository = make_repository(self.base, test_body="open('docs/note.md').close()", docs=True)
        stderr = self.assert_run_fails_without_record(repository)
        [line] = [line for line in stderr.splitlines() if line.strip().startswith('"read_by_tests": ')]
        self.assertEqual(json.loads("{" + line + "}")["read_by_tests"], ["docs/note.md", "docs/read.md"])

    def test_failing_run_discards_older_record(self):
        # 残すと、文書だけの変更で全件テストが失敗しても、前の記録で PR を作れてしまう
        body = "self.assertEqual(__import__('subprocess').check_output(['cat', 'docs/note.md'], text=True), '文書\\n')"
        repository = make_repository(self.base, test_body=body, docs=True)
        self.assertEqual(run_all_without_uv(repository, self.base).returncode, 0)
        commit_files(repository, {"docs/note.md": "直した\n"})
        self.assertNotEqual(run_all_without_uv(repository, self.base).returncode, 0)
        self.assertEqual(decision(run_hook("gh pr create --fill", repository)), "deny")

    def test_failure_before_tests_start_discards_older_record(self):
        # 見張りの準備で止まったときも、失敗した全件テストとして前の記録を使わせない
        repository = make_repository(self.base, docs=True)
        self.assertEqual(run_all_without_uv(repository, self.base).returncode, 0)
        (repository / SCOPE_FILE).write_text("{", encoding="utf-8")
        self.assertNotEqual(run_all_without_uv(repository, self.base).returncode, 0)
        self.assertFalse(stamp_path(repository).exists())

    def test_watch_that_never_started_fails(self):
        # 見張れなかったことを「読み取りなし」に畳まない
        repository = make_repository(self.base, docs=True)
        commit_files(repository, {"tests/read_watch/sitecustomize.py": ""})
        self.assert_run_fails_without_record(repository, "見張り")


class RequireFullTestsHookTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()

    def tearDown(self):
        self.temporary.cleanup()

    def test_other_commands_pass_through(self):
        repository = make_repository(self.base)
        result = run_hook("git status", repository)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result))

    def test_quoted_pr_create_is_not_treated_as_pr_creation(self):
        repository = make_repository(self.base)
        result = run_hook("echo 'gh pr create'", repository)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result))

    def test_repository_without_marked_run_script_is_not_checked(self):
        repository = make_repository(self.base, with_run_script=False)
        (repository / "tests" / "run.sh").write_text("#!/bin/bash\necho other project\n", encoding="utf-8")
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result))

    def test_pr_creation_without_record_is_denied(self):
        repository = make_repository(self.base)
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)
        self.assertIn("bash tests/run.sh --all", result.stdout)

    def test_denial_tells_to_finish_review_fixes_first(self):
        # 日本語レビューの直しで HEAD が変わり、流し直しになっていた（日本語レビューで止まった後の実行が115回。2026-12-26 の集計）
        repository = make_repository(self.base)
        result = run_hook("gh pr create --fill", repository)
        self.assertIn("直しをすべてコミットした後に1回だけ流す", result.stdout)

    def test_denial_says_the_whole_command_did_not_run(self):
        # 前段の push まで走ったと誤読して「push 済み」と報告した（2026-12-08）
        repository = make_repository(self.base)
        result = run_hook("git push -u origin feature && gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)
        self.assertIn("コマンドは丸ごと実行していない", result.stdout)

    def test_pr_creation_with_record_for_head_is_allowed(self):
        repository = make_repository(self.base)
        stamp_path(repository).write_text(head(repository) + "\n", encoding="utf-8")
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result))

    def test_pr_creation_with_record_for_older_commit_is_denied(self):
        repository = make_repository(self.base)
        stamp_path(repository).write_text("0" * 40 + "\n", encoding="utf-8")
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def assert_denied(self, repository: Path, *expected: str) -> None:
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)
        for text in expected:
            self.assertIn(text, result.stdout)

    def assert_allowed(self, repository: Path) -> None:
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result), result.stdout)

    def test_doc_only_change_after_record_is_allowed(self):
        repository = make_recorded_repository(self.base)
        commit_files(repository, {"docs/note.md": "直した\n", "tasks/メモ 1.md": "足した\n"})
        self.assert_allowed(repository)

    def test_change_to_doc_read_by_tests_is_denied(self):
        repository = make_recorded_repository(self.base)
        commit_files(repository, {"docs/read.md": "直した\n", "docs/note.md": "直した\n"})
        self.assert_denied(repository, "docs/read.md", "bash tests/run.sh --all")

    def test_change_under_directory_read_by_tests_is_denied(self):
        # テストがフォルダの一覧を取るなら、その中のどのファイルを足しても結果が変わりうる
        scope = {"skip_dirs": ["docs"], "read_by_tests": ["docs/adr"]}
        repository = make_recorded_repository(self.base, scope)
        commit_files(repository, {"docs/adr-x.md": "名前の前半が同じだけ\n"})
        self.assert_allowed(repository)
        commit_files(repository, {"docs/adr/a.md": "足した\n"})
        self.assert_denied(repository, "docs/adr/a.md")

    def test_change_outside_skip_dirs_is_denied(self):
        for index, path in enumerate(("src.py", "docsx/a.md")):
            with self.subTest(path=path):
                repository = make_recorded_repository(self.base / str(index))
                commit_files(repository, {"docs/note.md": "直した\n", path: "変えた\n"})
                self.assert_denied(repository, path)

    def test_file_moved_into_docs_is_denied(self):
        repository = make_recorded_repository(self.base)
        commit_files(repository, {"src.py": None, "docs/src.py": "x = 1\n"})
        self.assert_denied(repository, "流し直しが要る変更: src.py")

    def test_submodule_change_is_denied_even_if_diff_ignores_submodules(self):
        repository = make_recorded_repository(self.base)
        git(repository, "config", "diff.ignoreSubmodules", "all")
        git(repository, "update-index", "--add", "--cacheinfo", f"160000,{head(repository)},vendor/x")
        git(repository, "commit", "-q", "-m", "submodule")
        self.assert_denied(repository, "vendor/x")

    def test_broken_scope_file_is_denied(self):
        broken = ("{", "[]", '{"skip_dirs": "docs", "read_by_tests": []}', '{"skip_dirs": [""], "read_by_tests": []}',
                  '{"skip_dirs": ["docs"]}')
        for index, scope in enumerate(broken):
            with self.subTest(scope=scope):
                repository = make_recorded_repository(self.base / str(index), scope)
                commit_files(repository, {"docs/note.md": "直した\n"})
                self.assert_denied(repository, "full-run-scope.json")

    def test_uncommitted_scope_change_is_ignored(self):
        repository = make_recorded_repository(self.base)
        commit_files(repository, {"src.py": "変えた\n"})
        widened = {"skip_dirs": ["docs", "tasks", "src.py"], "read_by_tests": []}
        (repository / SCOPE_FILE).write_text(json.dumps(widened), encoding="utf-8")
        self.assert_denied(repository, "src.py")
        (repository / SCOPE_FILE).unlink()
        self.assert_denied(repository, "src.py")

    def test_malformed_record_is_denied(self):
        repository = make_recorded_repository(self.base)
        stamp_path(repository).write_text("--output=x\n", encoding="utf-8")
        commit_files(repository, {"docs/note.md": "直した\n"})
        self.assert_denied(repository)
        self.assertFalse((repository / "x").exists())

    def test_scope_file_lists_existing_documents(self):
        scope = json.loads((ROOT / SCOPE_FILE).read_text(encoding="utf-8"))
        self.assertEqual(scope["skip_dirs"], ["docs", "tasks"])
        for path in scope["read_by_tests"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_pr_creation_in_cd_target_without_run_script_is_allowed(self):
        # cwd ではなく、cd した先のリポジトリでPRを作る。cwd 側の記録で止めない
        target = make_repository(self.base / "target")
        other = make_repository(self.base / "other", with_run_script=False)
        result = run_hook(f"cd {other} && gh pr create --fill", target)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result), result.stdout)

    def test_pr_creation_in_cd_target_without_record_is_denied(self):
        target = make_repository(self.base / "target")
        other = make_repository(self.base / "other", with_run_script=False)
        result = run_hook(f"cd {target} && gh pr create --fill", other)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)
        self.assertIn("bash tests/run.sh --all", result.stdout)

    def test_unresolved_cd_target_is_denied(self):
        # 移動先を確定できなければ、検査できなかったとして止める
        other = make_repository(self.base / "other", with_run_script=False)
        result = run_hook('cd "$HOME/somewhere" && gh pr create --fill', other)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_pr_creation_without_cwd_is_denied(self):
        # PR 作成と分かった後で cwd が無いのは、検査できなかったのであって問題なしではない（2026-10-23 の調査）
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh pr create --fill"}}
        result = subprocess.run(["python3", str(HOOK)], input=json.dumps(payload), text=True,
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_other_commands_without_cwd_pass(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
        result = subprocess.run(["python3", str(HOOK)], input=json.dumps(payload), text=True,
                                capture_output=True, check=False)
        self.assertIsNone(decision(result))

    def test_pr_creation_through_rtk_is_checked(self):
        # rtk hook claude はコマンドを rtk gh ... へ書き換える。書き換え後を受け取っても判定する
        repository = make_repository(self.base)
        result = run_hook("rtk gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_pr_creation_with_gh_flags_or_path_is_checked(self):
        # -R / --repo を前に置いた形や、パス付きの gh も判定する（jp-doc-review.py の is_pr_create を共有）
        repository = make_repository(self.base)
        for command in ("gh -R org/repo pr create --fill", "/usr/bin/gh pr create --fill"):
            with self.subTest(command=command):
                result = run_hook(command, repository)
                self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_exhausted_time_budget_is_denied(self):
        # settings.json の timeout で打ち切られると、Claude Code は通してしまう。先に自分で止める
        repository = make_repository(self.base)
        stamp_path(repository).write_text(head(repository) + "\n", encoding="utf-8")
        result = run_hook("gh pr create --fill", repository, env={"REQUIRE_FULL_TESTS_TIME_BUDGET": "0"})
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)
        self.assertIn("時間予算", result.stdout)
        self.assertIn("自分の端末で gh pr create", result.stdout)

    def test_unreadable_head_is_denied_instead_of_passed(self):
        # 検査できなかったことを「問題なし」に畳まない
        repository = make_repository(self.base)
        stamp_path(repository).write_text(head(repository) + "\n", encoding="utf-8")
        shutil.rmtree(repository / ".git" / "refs")
        (repository / ".git" / "HEAD").write_text("broken\n", encoding="utf-8")
        result = run_hook("gh pr create --fill", repository)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_unreadable_input_that_looks_like_pr_creation_is_denied(self):
        # 終了コード1は止める扱いにならないので、例外で抜けずにdenyを返す
        result = subprocess.run(["python3", str(HOOK)], input='{"tool_input": {"command": "gh pr create"',
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_unreadable_input_for_other_commands_is_passed_with_notice(self):
        # hookの故障で、あらゆるBashを止めない
        result = subprocess.run(["python3", str(HOOK)], input='{"tool_input": {"command": "git status"',
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(decision(result))
        self.assertIn("require-full-tests-before-pr", result.stderr)

    def test_broken_shared_detector_falls_back_and_denies_pr_creation(self):
        hooks = self.base / "hooks"
        hooks.mkdir()
        shutil.copy2(HOOK, hooks / HOOK.name)
        (hooks / "jp-doc-review.py").write_text("this is not python\n", encoding="utf-8")
        repository = make_repository(self.base)
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh pr create --fill"}, "cwd": str(repository)}
        stamp_path(repository).write_text(head(repository) + "\n", encoding="utf-8")
        result = subprocess.run(["python3", str(hooks / HOOK.name)], input=json.dumps(payload),
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(decision(result), "deny", result.stdout + result.stderr)

    def test_hook_is_wired_for_bash_in_settings_template(self):
        settings = json.loads(SETTINGS_TEMPLATE.read_text(encoding="utf-8"))
        commands = [
            hook["command"]
            for group in settings["hooks"]["PreToolUse"]
            if group.get("matcher") == "Bash"
            for hook in group["hooks"]
        ]
        self.assertTrue(any("require-full-tests-before-pr.py" in command for command in commands))


if __name__ == "__main__":
    unittest.main()
