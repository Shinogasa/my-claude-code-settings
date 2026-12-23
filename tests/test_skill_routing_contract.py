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
                     "writing-plans", "提案しない", "pstack blast-radius", "pstack create-verification-skill"):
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
        # blast-radius などは poteto-mode を通さないので、案内するコマンドは行ごとに変わる（ADR 0074）
        self.assertIn("採用する場合は `/pstack:<名前>` を実行してください（別の手順にする場合はそのまま返信してください）",
                      self.rule)
        # bug-fix・perf-issue は poteto-mode のプレイブックで、`/pstack:bug-fix` というコマンドは無い
        self.assertIn("bug-fix・perf-issue なら `poteto-mode`", self.rule)

    def table_row(self, skill):
        rows = [line for line in self.rule.splitlines() if line.startswith("| ") and skill in line]
        self.assertEqual(len(rows), 1, f"{skill} の行が1つではない")
        return rows[0]

    def test_rule_prefers_blast_radius_over_explanation_only(self):
        # 「何が壊れる？」は調査に見え、「調査・説明だけ → 提案しない」に吸われる
        self.assertIn("「調査・説明だけ」の行より blast-radius の行を優先する", self.rule)

    def test_rule_skips_arena_in_blast_radius(self):
        # arena は Claude Code で実質動かない（基準表の writing-plans の行と同じ扱い）
        self.assertIn("手順6（arena）は使わない", self.table_row("pstack blast-radius"))

    def test_rule_proposes_verification_skill_when_procedure_is_missing(self):
        # E2E などの操作用の基盤があっても、手順書が無ければ提案する（ADR 0074）
        row = self.table_row("pstack create-verification-skill")
        self.assertIn("手順書（`verify-*` スキルなど）がプロジェクトに無い", row)
        self.assertIn("範囲を絞って提案する", row)
        self.assertNotIn("仮", row)

    def test_rule_investigates_before_proposing_verification_skill(self):
        # 原因が未特定の不具合は両方の行に当たる。動かさずに原因が分かるなら、手順書は要らない
        self.assertIn("手順書の無いリポジトリでも調査を先にする", self.rule)
        self.assertIn("アプリを動かさないと再現できないと分かった時点で create-verification-skill を提案し", self.rule)
        # 手順書ができただけでは原因は分からない。調べるだけの依頼に、修正の採否を聞かない
        self.assertIn("作り終えたら、直す依頼なら bug-fix を提案し直し、調べるだけの依頼なら調査に戻る", self.rule)

    def stated_cause_item(self):
        self.assertIn("- **利用者が原因を挙げた不具合**", self.rule)
        return self.rule.split("- **利用者が原因を挙げた不具合**", 1)[1].split("\n- **", 1)[0]

    def test_rule_treats_user_stated_cause_as_identified(self):
        # 2026-12-22 の実機確認: 利用者が原因を挙げたのに、裏取りを先に始めて bug-fix の提案が出なかった
        item = self.stated_cause_item()
        self.assertIn("直すよう頼んだら（「〜かも」という推測でも）、特定済みとして扱い、確かめる前に bug-fix", item)
        self.assertIn("Codex は `systematic-debugging`", item)
        self.assertIn("原因の裏取りは bug-fix の手順の中で行う", item)

    def test_rule_limits_stated_cause_to_fix_requests(self):
        # 原因が書いてあるだけで bug-fix に寄せると、作り直し・性能・調査だけの行とぶつかる
        item = self.stated_cause_item()
        for phrase in ("作り直しを求めていれば brainstorming", "遅さの問題なら perf-issue", "調べるだけの依頼なら調査を優先する"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, item)

    def test_rule_proposes_bug_fix_before_verification_skill_for_stated_cause(self):
        self.assertIn("手順書が無くても bug-fix を先に提案し", self.stated_cause_item())

    def test_rule_returns_to_bug_fix_after_verification_skill_for_stated_cause(self):
        # bug-fix は採用済みのことがあるので、手順書を作った後に採否を聞き直さない
        self.assertIn("作り終えたら bug-fix に戻る（採用済みなら採否を聞き直さない）", self.stated_cause_item())

    def test_rule_does_not_route_new_pstack_rows_to_codex(self):
        # Codex に pstack は無い。代わりの手順は Codex を再び使うときに調べる（backlog）
        for skill in ("pstack blast-radius", "pstack create-verification-skill"):
            with self.subTest(skill=skill):
                codex_cell = self.table_row(skill).split("|")[3]
                self.assertIn("提案しない", codex_cell)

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

    PLAN_MODE_HEADING = "## plan mode の使いどころ（Claude Code）"

    def plan_mode_section(self):
        # 「調査・説明だけ」などは基準表にも出てくるので、plan mode の節の中だけで確かめる
        self.assertIn(self.PLAN_MODE_HEADING, self.rule)
        return self.rule.split(self.PLAN_MODE_HEADING, 1)[1].split("\n## ", 1)[0]

    def test_rule_scopes_plan_mode_to_edit_gate(self):
        # ADR 0072: plan mode は手順ではなく、編集を止める権限モード。必須にせず、編集を止めておきたい段階で使う
        section = self.plan_mode_section()
        self.assertIn("編集を止めておきたい段階で使ってよい", section)
        self.assertIn("必須ではない", section)
        self.assertIn("ADR 0072", section)
        for stage in ("調査・説明だけ", "変更しないレビュー", "知らないコードの探索",
                      "原因が未特定の不具合の調査", "手順の採否待ち"):
            with self.subTest(stage=stage):
                self.assertIn(stage, section)

    def test_rule_exits_plan_mode_before_writing(self):
        # plan mode の中では、設計書・計画・完了条件のファイル・コードを書けない
        section = self.plan_mode_section()
        self.assertIn("plan mode を抜けてから始める", section)
        self.assertIn("`tasks/todo/`", section)
        self.assertIn("採否が決まるまで plan mode を抜けない", section)

    def test_rule_overrides_brainstorm_before_plan_mode(self):
        # using-superpowers 7.0.2 は plan mode の前に brainstorming を求める
        section = self.plan_mode_section()
        self.assertIn("「plan mode の前に brainstorming」", section)
        self.assertIn("この節を優先する", section)

    def test_rule_keeps_codex_on_read_only_investigation(self):
        self.assertIn("Codex では使わない", self.plan_mode_section())

    def test_rule_treats_missing_plan_mode_notice_as_not_blocking(self):
        # 最終レビュー I-1: v2.1.346 以降、fullscreen では /plan がサイドバーを開き、編集は止まらない（公式 permission-modes）
        section = self.plan_mode_section()
        self.assertIn("Plan mode is active", section)
        self.assertIn("サイドバー", section)
        self.assertIn("編集は止まっていない", section)

    def test_rule_exits_before_writing_repro_or_records(self):
        # 最終レビュー I-2: plan mode 中の本体の指示は、書き込みを伴うツールの実行を他の指示より優先して止める
        section = self.plan_mode_section()
        self.assertIn("書き込みを伴う再現", section)
        self.assertIn("抜けた直後に保存する", section)

    def test_rule_counts_exit_approval_as_criteria_confirmation(self):
        # 最終レビュー I-3: 完了条件のファイルは plan mode の中では書けず、確認が二重になりうる
        section = self.plan_mode_section()
        self.assertIn("完了条件の確認とみなす", section)
        self.assertIn("抜けた直後に書き写す", section)


if __name__ == "__main__":
    unittest.main()
