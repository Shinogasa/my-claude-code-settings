#!/usr/bin/env python3
"""tests/run.sh が組み立てるテスト実行コマンドの契約を検証する。"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "run.sh"
SLOW_FILES = ("tests/test_setup_cli.py", "tests/test_setup_preflight.py")


def dry_run(*args: str, path: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if path is not None:
        env["PATH"] = path
    return subprocess.run(
        ["bash", str(SCRIPT), "--dry-run", *args],
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


class RunScriptTests(unittest.TestCase):
    def test_quick_mode_runs_in_parallel_without_slow_setup_tests(self):
        result = dry_run()
        self.assertEqual(result.returncode, 0, result.stderr)
        command = result.stdout
        self.assertIn("pytest==9.1.1", command)
        self.assertIn("pytest-xdist==3.8.0", command)
        self.assertIn("-n auto", command)
        self.assertIn("error::ResourceWarning", command)
        self.assertIn("tests/test_run_script.py", command)
        for slow in SLOW_FILES:
            with self.subTest(slow=slow):
                self.assertNotIn(slow, command)

    def test_all_mode_includes_slow_setup_tests(self):
        result = dry_run("--all")
        self.assertEqual(result.returncode, 0, result.stderr)
        for slow in SLOW_FILES:
            with self.subTest(slow=slow):
                self.assertIn(slow, result.stdout)

    def test_collection_is_limited_to_top_level_test_files(self):
        # pytestは既定でサブディレクトリまで集める。演習用のfixtureを実行させない
        result = dry_run("--all")
        # 空の出力でも「含まない」は成り立つので、先に実行とファイル列挙を確かめる
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tests/test_run_script.py", result.stdout)
        self.assertNotIn("tests/fixtures", result.stdout)
        self.assertNotIn(" tests/ ", f"{result.stdout} ")

    def test_falls_back_to_sequential_unittest_with_notice_without_uv(self):
        result = dry_run(path="/usr/bin:/bin")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-m unittest", result.stdout)
        self.assertIn("tests.test_run_script", result.stdout)
        self.assertNotIn("tests.test_setup_cli", result.stdout)
        self.assertIn("uv", result.stderr)

    def test_unknown_option_is_rejected(self):
        result = dry_run("--fast")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Usage:", result.stderr)


class FailureLogTests(unittest.TestCase):
    """失敗したときの出力を残す。たまにしか落ちないテストの原因を、後から調べられるようにするため。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "tests").mkdir(parents=True)
        shutil.copy(SCRIPT, self.root / "tests" / "run.sh")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.logs = self.root / ".git" / "test-failures"

    def run_tests(self, *args: str, passing: bool | str) -> subprocess.CompletedProcess[str]:
        (self.root / "tests" / "test_sample.py").write_text(
            "import unittest\n\n\nclass Sample(unittest.TestCase):\n"
            f"    def test_sample(self):\n        self.assertTrue({passing}, '目印の失敗')\n",
            encoding="utf-8")
        # uv の無い PATH にして、一時環境を作らずに unittest で流す
        env = dict(os.environ, PATH="/usr/bin:/bin")
        return subprocess.run(["bash", "tests/run.sh", *args], cwd=self.root, env=env,
                              text=True, capture_output=True, check=False)

    def test_failure_output_is_kept_and_its_path_is_shown(self):
        for args in ((), ("--all",)):
            with self.subTest(args=args):
                shutil.rmtree(self.logs, ignore_errors=True)
                result = self.run_tests(*args, passing=False)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("目印の失敗", result.stdout)
                (log,) = self.logs.glob("*.log")
                self.assertIn("目印の失敗", log.read_text(encoding="utf-8"))
                self.assertIn(log.name, result.stderr)

    def test_success_leaves_no_log(self):
        result = self.run_tests(passing=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(self.logs.glob("*.log")), [])

    def test_unwritable_log_dir_does_not_change_the_result(self):
        self.logs.write_text("", encoding="utf-8")  # フォルダを作れない状態にする
        for passing, code in ((True, 0), (False, 1)):
            with self.subTest(passing=passing):
                result = self.run_tests(passing=passing)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn("ログを残せない", result.stderr)
                self.assertNotIn("出力を残した", result.stderr)

    def test_running_log_is_not_a_target_of_pruning(self):
        # ほかの実行の整理は *.log を消すので、実行中のログがその名前だと消える
        result = self.run_tests(passing="not list(__import__('pathlib').Path('.git/test-failures').glob('*.log'))")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(self.logs.iterdir()), [])

    def test_old_logs_are_pruned(self):
        self.logs.mkdir()
        for number in range(25):
            old = self.logs / f"old-{number:02}.log"
            old.write_text("", encoding="utf-8")
            os.utime(old, (number, number))
        self.run_tests(passing=False)
        names = {path.name for path in self.logs.glob("*.log")}
        self.assertEqual(len(names), 20)
        self.assertIn("old-24.log", names)
        self.assertNotIn("old-00.log", names)


if __name__ == "__main__":
    unittest.main()
