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

    def test_rule_has_routing_table_rows(self):
        for name in ("pstack bug-fix", "pstack perf-issue", "systematic-debugging", "brainstorming",
                     "writing-plans", "提案しない"):
            with self.subTest(name=name):
                self.assertIn(name, self.rule)

    def test_rule_fixes_proposal_format(self):
        self.assertIn("進め方の提案: <手順> — <理由>", self.rule)

    def test_rule_puts_proposal_line_in_response_body(self):
        # 2026-12-09 の受け入れ確認 (a): 提案を確認の問いの中だけに書くと、出た回を会話記録から数えられない
        self.assertIn("応答の本文", self.rule)

    def test_rule_allows_proposal_at_question_start(self):
        # 2026-12-09 の受け入れ確認 (a) 3回目: 本文に書かせる指示を2回強めても、問いの中にしか書かれなかった
        self.assertIn("問いの書き出し", self.rule)
        self.assertNotIn("問いの中だけに書くと", self.rule)

    def test_rule_uses_task_as_decision_unit(self):
        # 会話単位だと、前のタスクの完了後に来た別件に提案が出なくなる（設計書の「提案する条件」）
        self.assertIn("現在のタスク", self.rule)
        self.assertNotIn("この会話で", self.rule)

    def test_rule_stops_before_edit_for_unknown_cause(self):
        self.assertIn("編集が要る時点", self.rule)
        self.assertIn("調査のための編集", self.rule)

    def test_rule_asks_only_when_intent_or_scope_unclear(self):
        self.assertIn("意図や範囲", self.rule)

    def test_rule_guides_pstack_by_text(self):
        # pstack の skill はエージェントから起動できず、回答欄からスラッシュコマンドも実行できない
        self.assertIn("採用する場合は `/pstack:poteto-mode` を実行してください（別の手順にする場合はそのまま返信してください）",
                      self.rule)

    def test_rule_orders_priorities_during_pstack(self):
        for ref in ("rules/fix-completion-criteria.md", "rules/output-formatting.md", "学習モード"):
            with self.subTest(ref=ref):
                self.assertIn(ref, self.rule)

    def test_rule_confirms_completion_criteria_before_measuring(self):
        # 2026-12-09 の受け入れ確認 (c): pstack が完了条件に触れずに計測を始め、ターンの終わりまで続けた
        self.assertIn("計測や編集を始める前", self.rule)
        # 最終レビュー: 無条件だと、明確な依頼（fix-completion-criteria の対象外）や /pstack:poteto-help でも止まる
        self.assertIn("完了条件の対象のタスク", self.rule)
        self.assertIn("読み取りは先にしてよい", self.rule)

    def test_rule_overrides_using_superpowers(self):
        self.assertIn("using-superpowers", self.rule)
        self.assertIn("優先", self.rule)

    def test_rule_skips_where_user_cannot_answer(self):
        for word in ("非対話", "サブエージェント"):
            with self.subTest(word=word):
                self.assertIn(word, self.rule)

    def test_rule_allows_one_reproposal_after_compact(self):
        self.assertIn("高々1回", self.rule)

    def test_rule_lists_host_specific_means_in_table(self):
        self.assertIn("| Claude Code |", self.rule)
        self.assertIn("Codex", self.rule)


if __name__ == "__main__":
    unittest.main()
