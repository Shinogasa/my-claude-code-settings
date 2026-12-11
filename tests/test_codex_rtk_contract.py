#!/usr/bin/env python3
"""Codex 向けの codex/RTK.md が、rtk を付けないコマンドの例外を書き続けているかを検査する。

Codex には rtk の書き換えフックが無く、エージェントが自分で `rtk` を付ける。
rtk の設定の exclude_commands は自動の書き換えだけを止めるので、明示した `rtk git log` には効かない。
例外が消えると、Codex でマージコミットやリモートのブランチが案内なしで消える
（docs/superpowers/specs/2026-12-11-rtk-silent-elision-design.md の設計判断4）。
"""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RTK_DOC = ROOT / "codex" / "RTK.md"


class CodexRtkContract(unittest.TestCase):
    def setUp(self):
        text = RTK_DOC.read_text(encoding="utf-8")
        start = text.index("## Rule")
        end = text.find("\n## ", start + 1)
        self.rule_section = text[start:] if end == -1 else text[start:end]

    def test_excludes_git_log_and_git_branch(self):
        # rtk は git log のマージコミットと git branch -a のリモート側を、案内なしで消す
        self.assertIn("`git log`", self.rule_section)
        self.assertIn("`git branch`", self.rule_section)


if __name__ == "__main__":
    unittest.main()
