#!/usr/bin/env python3
"""mods/ の mod に付いているテストを、全件実行に含める。

mod が効かなくなっても画面の見た目は変わらず、気づけない。手で流すテストだけでは見落とす（PR #160）。
捕まえるのは hook の組み立てまでで、本物の画面で mod が呼ばれるかは分からない。
"""

import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODS = sorted(path.parents[1] for path in ROOT.glob("mods/*/.claude-plugin/plugin.json"))


class ModTests(unittest.TestCase):
    def test_mods_are_found(self):
        # 置き場所が変わって0件になると、下のテストは何も確かめずに通る
        self.assertTrue(MODS)

    @unittest.skipUnless(shutil.which("claude"), "claude が無いので、mod のテストを流せない")
    def test_each_mod_passes_its_own_tests(self):
        for mod in MODS:
            with self.subTest(mod=mod.name):
                result = subprocess.run(
                    ["claude", "plugin", "test", str(mod)],
                    capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60, check=False,
                )
                output = result.stdout + result.stderr
                self.assertEqual(0, result.returncode, output)
                # テストが1件も無いまま成功しても、確かめたことにはならない
                self.assertRegex(output, r"\b[1-9]\d* pass\b")


if __name__ == "__main__":
    unittest.main()
