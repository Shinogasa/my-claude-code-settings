#!/usr/bin/env python3
"""完了条件の固定（rules/fix-completion-criteria.md）の契約を検証する。

文字列の契約なので、書いてあることしか確かめない。振る舞いは計画の代表検証で確かめる。
"""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE_PATH = ROOT / "rules" / "fix-completion-criteria.md"
GITIGNORE = (ROOT / ".gitignore").read_text(encoding="utf-8")


def read_rule() -> str:
    return RULE_PATH.read_text(encoding="utf-8") if RULE_PATH.is_file() else ""


class TestFixCompletionCriteriaRule(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RULE_PATH.is_file(), f"{RULE_PATH} がありません")
        self.rule = read_rule()

    def test_rule_is_always_on_and_under_official_size_target(self):
        # 公式: CLAUDE.md 1ファイル200行未満（https://code.claude.com/docs/en/memory）
        self.assertNotIn("paths:", self.rule)
        self.assertLess(len(self.rule.splitlines()), 200)


class TestFixCompletionCriteriaWiring(unittest.TestCase):
    """既存の指示とignoreが新しいruleにつながっていることを確かめる。"""

    def test_gitignore_covers_task_files(self):
        self.assertIn("tasks/todo/", GITIGNORE.splitlines())


if __name__ == "__main__":
    unittest.main()
