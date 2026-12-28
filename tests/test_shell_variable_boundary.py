#!/usr/bin/env python3
"""シェルスクリプトで、`$変数` の直後に ASCII 以外の文字を続けていないことを検証する。

macOS の bash は UTF-8 ロケールで、全角文字の先頭バイトを変数名の一部として読む。
`"（$DIR）"` は `DIR` ではなく `DIR\\xef` を参照し、`set -u` の下では未割り当てとして止まる。
`${DIR}` と波括弧で囲めば、変数名の終わりが決まる。

実行: python3 -m unittest tests.test_shell_variable_boundary
"""
import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SHEBANG = re.compile(rb"^#!.*\b(ba|z)?sh\b")
UNBRACED_VARIABLE_BEFORE_NON_ASCII = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f]")


def tracked_shell_scripts():
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8").split("\0")
    scripts = []
    for name in listed:
        path = REPO_ROOT / name
        # submodule は git ls-files にディレクトリとして出る。中身は対象にしない
        if not name or not path.is_file():
            continue
        # 文書などは開かない。docs/ と tasks/ の文書を読むと、全件テストの見張りが止める（ADR 0081）
        if path.suffix not in ("", ".sh"):
            continue
        first_line = path.read_bytes().split(b"\n", 1)[0]
        if name.endswith(".sh") or SHEBANG.match(first_line):
            scripts.append(path)
    return scripts


class ShellVariableBoundaryTests(unittest.TestCase):
    def test_scripts_are_found(self):
        # 走査の対象が空なら、下のテストは何も見ずに通ってしまう
        names = {path.relative_to(REPO_ROOT).as_posix() for path in tracked_shell_scripts()}
        self.assertIn("setup.sh", names)

    def test_no_unbraced_variable_before_non_ascii(self):
        offenders = []
        for path in tracked_shell_scripts():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if UNBRACED_VARIABLE_BEFORE_NON_ASCII.search(line):
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{number}: {line.strip()}")
        self.assertEqual(offenders, [], "変数を ${NAME} と波括弧で囲む")


if __name__ == "__main__":
    unittest.main()
