#!/usr/bin/env python3
"""依頼の種類に応じた手順の提案（rules/skill-routing.md）の契約を検証する。

文字列の契約なので、書いてあることしか確かめない。振る舞いは実機の受け入れ確認で確かめる
（設計: docs/superpowers/specs/2026-12-09-skill-routing-suggest-design.md）。

実行: python3 -m unittest tests.test_skill_routing_contract
"""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE_PATH = ROOT / "rules" / "skill-routing.md"


class TestSkillRoutingRule(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RULE_PATH.is_file(), f"{RULE_PATH} がありません")
        self.rule = RULE_PATH.read_text(encoding="utf-8")

    def test_rule_is_always_on_and_under_official_size_target(self):
        # 公式: CLAUDE.md 1ファイル200行未満（https://code.claude.com/docs/en/memory）
        self.assertNotIn("paths:", self.rule)
        self.assertLess(len(self.rule.splitlines()), 200)

    def test_rule_fixes_proposal_format(self):
        self.assertIn("進め方の提案: <手順> — <理由>", self.rule)

    def test_pstack_stop_conditions_survive_compact(self):
        # フックが差し込んだ全文は compact で要約される。常に読まれる rule に、止まる場面を残す
        section = self.rule.split("## pstack で進めている間の優先順位\n", 1)[1].split("\n## ", 1)[0]
        for condition in ("優先して止ま", "依頼の種類", "完了条件の合意", "確認の決まり", "学習モードで出題"):
            with self.subTest(condition=condition):
                self.assertIn(condition, section)


if __name__ == "__main__":
    unittest.main()
