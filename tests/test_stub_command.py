#!/usr/bin/env python3
"""tests/stub_command.py が作る偽コマンドの振る舞いを検証する。"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stub_command import LAUNCHER, write_stub  # noqa: E402


class WriteStubTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stub = Path(self.tmp.name) / "fake command"

    def run_stub(self, *args, **options):
        env = {**os.environ, "PATH": f"{self.tmp.name}{os.pathsep}{os.environ['PATH']}"}
        return subprocess.run([self.stub.name, *args], env=env, capture_output=True, text=True, **options)

    def test_script_sees_its_name_arguments_and_stdin_and_sets_the_exit_code(self):
        write_stub(self.stub, 'printf "%s|" "${0##*/}" "$#" "$@"\ncat\nexit 7\n')
        result = self.run_stub("a b", "", "c", input="stdin")
        self.assertEqual((result.stdout, result.returncode), ("fake command|3|a b||c|stdin", 7), result.stderr)

    def test_no_new_executable_is_created(self):
        # macOS は新しい実行ファイルの初回起動を、システム全体で1つずつ検査する
        write_stub(self.stub, "exit 0\n")
        self.assertTrue(self.stub.samefile(LAUNCHER))
        executables = [p for p in Path(self.tmp.name).iterdir() if not p.is_symlink() and os.access(p, os.X_OK)]
        self.assertEqual(executables, [])

    def test_rewriting_replaces_the_script_and_keeps_the_launcher(self):
        launcher = LAUNCHER.read_bytes()
        write_stub(self.stub, "echo one\n")
        write_stub(self.stub, "echo two\n")
        self.assertEqual(self.run_stub().stdout, "two\n")
        self.assertEqual(LAUNCHER.read_bytes(), launcher)

    def test_launcher_is_read_only(self):
        # 偽コマンドへの write_text を、symlink の先の起動役を書き換える前に失敗させるため。
        # root は権限で拒まれず、実際に書くと起動役が壊れたまま残るので、書かずに確かめる
        LAUNCHER.chmod(0o755)
        write_stub(self.stub, "exit 0\n")
        self.assertEqual(LAUNCHER.stat().st_mode & 0o222, 0)


if __name__ == "__main__":
    unittest.main()
