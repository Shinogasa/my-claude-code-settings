#!/usr/bin/env python3
"""学習モード（予想とのずれ）とdeprecated command入口の両ホスト契約を検証する（ADR 0073）。"""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE_PATH = ROOT / "rules" / "learning-mode.md"
RULE = RULE_PATH.read_text(encoding="utf-8")
SKILL = ROOT / "skills" / "learning-mode" / "SKILL.md"
REFERENCES = ROOT / "skills" / "learning-mode" / "references"
SETTINGS = json.loads((ROOT / "settings.json.template").read_text(encoding="utf-8"))
PLUGIN_POLICY = json.loads(
    (ROOT / "codex" / "plugin-policy.json").read_text(encoding="utf-8")
)
README = (ROOT / "README.md").read_text(encoding="utf-8")
CLAUDE = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
SETUP = (ROOT / "setup.sh").read_text(encoding="utf-8")
OUTPUT_RULE = (ROOT / "rules" / "output-formatting.md").read_text(encoding="utf-8")
LEARNING_README = (ROOT / "learning" / "README.md").read_text(encoding="utf-8")
ADR = (ROOT / "docs" / "adr" / "0073-learning-by-prediction-gaps.md").read_text(encoding="utf-8")
SKILL_ROUTING = (ROOT / "rules" / "skill-routing.md").read_text(encoding="utf-8")
SKILL_MANIFEST = json.loads(
    (ROOT / "manifests" / "skills.json").read_text(encoding="utf-8")
)
GAP_MODES = ("generate", "read", "review", "handwrite")


class TestGapRuleContract(unittest.TestCase):
    """常時ruleが、出題と採点をやめて予想とのずれだけを扱うことを固定する。"""

    def test_rule_is_small_always_on_and_has_no_path_filter(self):
        self.assertTrue(RULE.startswith("---\nalwaysApply: true\n---\n"))
        self.assertNotIn("paths:", RULE)
        # 旧版は約13KBだった。常時読み込む量を減らす
        self.assertLess(len(RULE.encode("utf-8")), 6000)

    def test_rule_names_four_scenes_and_no_scoring(self):
        for mode in GAP_MODES:
            with self.subTest(mode=mode):
                self.assertIn(f"（{mode}）", RULE)
        for marker in ("出題も採点もしない", "一致率", "習得の証拠にしない", "ADR 0073"):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_rule_turns_off_on_request_and_respects_explanations(self):
        for marker in ("「任せる」", "「急ぎ」", "「学習なし」", "パスしてよい", "説明や助言を求めたら"):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_rule_keeps_the_answer_out_of_the_ask(self):
        # 予想を頼む前に方針や答えを見せると、予想にならない
        for marker in ("答えになる情報", "ターンを終える", "関数名や流れを既に示した後"):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_rule_names_skill_entry_and_recovery(self):
        for marker in (
            "skills/learning-mode/SKILL.md",
            "~/.claude/skills/learning-mode/SKILL.md",
            "~/.agents/skills/learning-mode/SKILL.md",
            "skillを再読", "導入未完了",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_rule_saves_only_through_status_and_reports_unsaved(self):
        for marker in ("learning-store.py status", "未保存", "ずれが無ければ記録しない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_retired_machinery_stays_out_of_rule(self):
        for removed in (
            "★ Delta", "★ Predict", "固定3軸", "上書き宣言", "L2優先", "合計最大2イベント",
            "skills/code-learning", "rules/code-learning.md", "capability_id", "ヒント",
        ):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, RULE)

    def test_rule_asks_before_a_plan_is_written(self):
        self.assertIn("計画を書く前", RULE)

    def test_rule_marks_every_ask_so_it_can_be_counted(self):
        self.assertIn("`★ 予想`", RULE)

    def test_rule_resolves_plan_first_procedures(self):
        section = RULE[RULE.index("## 予想を頼むとき"):RULE.index("## 記録")]
        for marker in ("方針だけを示した段階なら、計画を書く前に頼む",
                       "この決まりを優先し、予想を先に頼む"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)

    def test_rule_marker_leads_the_ask_not_the_whole_message(self):
        self.assertIn("予想を頼む部分は `★ 予想` の行から始める", RULE)
        self.assertNotIn("予想を頼むメッセージは `★ 予想` の行で始める", RULE)

    def test_rule_asks_read_predictions_for_deep_languages_too(self):
        row = next(line for line in RULE.splitlines() if line.startswith("| 読む前の予想（read）"))
        self.assertIn("深く学ぶ言語と読めればよい言語", row)

    def test_grilling_does_not_double_ask(self):
        self.assertIn("grilling", RULE)


class TestGapSkillContract(unittest.TestCase):
    """発火後のskillの流れ・書式・記録を固定する。"""

    def skill_text(self):
        self.assertTrue(SKILL.is_file(), f"skillが見つからない: {SKILL}")
        return SKILL.read_text(encoding="utf-8")

    def test_frontmatter_describes_post_gate_use(self):
        skill = self.skill_text()
        self.assertTrue(skill.startswith("---\nname: learning-mode\n"))
        self.assertIn("description: Use when", skill)

    def test_steps_ask_before_work_and_record_last(self):
        skill = self.skill_text()
        headings = ("## 流れ", "## 予想を頼む", "## ずれを返す", "## 本人の一言", "## 記録")
        positions = [skill.index(heading) for heading in headings]
        self.assertEqual(positions, sorted(positions))

    def test_gap_block_lists_only_differences_without_grades(self):
        skill = self.skill_text()
        section = skill[skill.index("## ずれを返す"):skill.index("## 本人の一言")]
        for marker in ("★ ずれ ───", "予想:", "実際:", "ずれ:", "違った所だけ", "評価しない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)
        for removed in ("met", "partial", "missing", "全軸充足", "正解"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, section)

    def test_explanation_comes_after_the_users_own_reason(self):
        skill = self.skill_text()
        section = skill[skill.index("## 本人の一言"):skill.index("## 記録")]
        for marker in ("一言を受けてから", "パス"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)

    def test_skill_covers_every_scene(self):
        skill = self.skill_text()
        for heading in ("### 生成前の予想", "### 読む前の予想", "### レビューの問い", "### 月1回の手書き"):
            with self.subTest(heading=heading):
                self.assertIn(heading, skill)
        handwrite = skill[skill.index("### 月1回の手書き"):]
        self.assertIn("本人が始めたときだけ", handwrite)

    def test_record_section_uses_gap_kind_and_public_safety(self):
        skill = self.skill_text()
        record = skill[skill.index("## 記録"):]
        for marker in ('"kind": "gap"', "## 予想", "## 実際", "## ずれ", "## 本人の一言",
                       "learning-store.py gaps", "PUBLIC", "判断に迷ったら書かない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, record)
        for mode in GAP_MODES:
            with self.subTest(mode=mode):
                self.assertIn(f"`{mode}`", record)

    def test_read_example_uses_a_reading_language(self):
        skill = self.skill_text()
        section = skill[skill.index("### 読む前の予想"):skill.index("### レビューの問い")]
        self.assertNotIn(".go`", section)
        self.assertIn(".rb`", section)

    def test_every_ask_template_starts_with_the_marker(self):
        skill = self.skill_text()
        for heading, end in (("### 生成前の予想", "### 読む前の予想"),
                             ("### 読む前の予想", "### レビューの問い")):
            section = skill[skill.index(heading):skill.index(end)]
            with self.subTest(heading=heading):
                self.assertIn("> ★ 予想", section)

    def test_generate_ask_comes_before_any_plan(self):
        skill = self.skill_text()
        section = skill[skill.index("### 生成前の予想"):skill.index("### 読む前の予想")]
        self.assertIn("計画を書く前", section)

    def test_read_ask_shows_only_the_location_when_the_name_gives_it_away(self):
        skill = self.skill_text()
        section = skill[skill.index("### 読む前の予想"):skill.index("### レビューの問い")]
        for marker in ("名前が答えになる", "ファイルと行"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)
        self.assertNotIn("ファイルと関数）は示してよい", section)

    def test_supplements_never_name_books(self):
        skill = self.skill_text()
        section = skill[skill.index("## 本人の一言"):skill.index("## 記録")]
        self.assertIn("書籍名・記事名・章番号は出さない", section)

    def test_read_section_uses_catalog_detection_points(self):
        skill = self.skill_text()
        section = skill[skill.index("### 読む前の予想"):skill.index("### レビューの問い")]
        self.assertTrue(section.splitlines()[2].startswith("深く学ぶ言語と読めればよい言語で"))
        self.assertIn("「検出」", section)

    def test_skill_is_short_and_host_neutral(self):
        skill = self.skill_text()
        self.assertLessEqual(len(skill), 9000)
        self.assertIsNone(re.search(r"\bClaude Code\b", skill))
        for forbidden in ("/Users/", "~/garage"):
            self.assertNotIn(forbidden, skill)

    def test_skill_does_not_bring_back_scoring(self):
        skill = self.skill_text()
        for removed in ("★ Delta", "★ Code Delta", "固定3軸", "事前検死", "独立した成功", "転移確認"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, skill)


class TestRetiredFilesAndIndexes(unittest.TestCase):
    """退役したファイルと、それを指していた入口を固定する。"""

    def test_retired_files_are_gone(self):
        for path in (
            ROOT / "rules" / "code-learning.md",
            ROOT / "skills" / "code-learning",
            REFERENCES / "axes.md",
            REFERENCES / "rationalizations.md",
            REFERENCES / "delta-supplements.md",
        ):
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertFalse(path.exists())

    def test_language_references_moved_next_to_the_skill(self):
        for name in ("go-patterns.md", "kotlin-patterns.md", "go-conventions.md", "kotlin-conventions.md"):
            with self.subTest(name=name):
                self.assertTrue((REFERENCES / name).is_file())

    def test_observation_reference_stays(self):
        self.assertTrue((REFERENCES / "observations.md").is_file())

    def test_observation_reference_owns_the_layer_table(self):
        text = (REFERENCES / "observations.md").read_text(encoding="utf-8")
        for row in ("| L4 運用・進化 |", "| L3 システム設計 |", "| L2 モジュール設計 |", "| L1 実装 |"):
            with self.subTest(row=row):
                self.assertIn(row, text)
        for stale in ("`rules/learning-mode.md` の表", "開示順と保存状態"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, text)

    def test_output_rule_no_longer_points_at_the_retired_policy(self):
        self.assertNotIn("共通方針", OUTPUT_RULE)
        for marker in ("予想を頼んだ", "予想どおり", "パス"):
            with self.subTest(marker=marker):
                self.assertIn(marker, OUTPUT_RULE)

    def test_skill_routing_stops_pstack_for_predictions(self):
        self.assertNotIn("学習モードの出題", SKILL_ROUTING)
        self.assertIn("学習モードで予想を頼むとき", SKILL_ROUTING)

    def test_claude_profile_asks_deep_languages_to_predict_reading_too(self):
        line = next(l for l in CLAUDE.splitlines() if l.startswith("- 深く学ぶ言語:"))
        self.assertIn("読む前", line)

    def test_manifest_distributes_only_the_gap_skill(self):
        self.assertIn("learning-mode", SKILL_MANIFEST["shared"])
        self.assertNotIn("code-learning", SKILL_MANIFEST["shared"])

    def test_claude_profile_splits_deep_and_reading_languages(self):
        for marker in ("深く学ぶ言語: Kotlin、Go", "読めればよい言語: Ruby（Rails）、TypeScript"):
            with self.subTest(marker=marker):
                self.assertIn(marker, CLAUDE)
        for removed in ("重点学習中: Go", "rules/code-learning.md", "★ Code Delta", "★ Delta"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, CLAUDE)
        self.assertIn("判定は `rules/learning-mode.md`、手順と書式は `skills/learning-mode/SKILL.md`", CLAUDE)

    def test_learning_readme_documents_gap(self):
        for marker in ('kind: "gap"', '"$LEARNING_STORE" gaps', "ADR 0073"):
            with self.subTest(marker=marker):
                self.assertIn(marker, LEARNING_README)

    def test_learning_readme_warns_old_clis_before_the_first_gap(self):
        for marker in ("すべてのマシン", "旧CLI", "INVALID_RECORD"):
            with self.subTest(marker=marker):
                self.assertIn(marker, LEARNING_README)

    def test_readme_directory_tree_names_the_skill(self):
        self.assertIn("├── learning-mode/", README)
        self.assertIn("学習モード（予想とのずれ）の場面と記録", README)
        self.assertNotIn("code-learning", README)


class TestAdrLanguageReason(unittest.TestCase):
    """ADR 0073 が、言語の分け方と本人の理由を残していることを固定する。"""

    def test_adr_records_the_language_split_and_users_reason(self):
        for marker in ("Kotlin・Go", "Ruby（Rails）・TypeScript", "読めないとレビューができない",
                       "学ぶタイミングが無さそう", "2026-12-20"):
            with self.subTest(marker=marker):
                self.assertIn(marker, ADR)


    def test_adr_review_condition_compares_asks_with_gaps(self):
        section = ADR[ADR.index("### 見直す条件"):ADR.index("## 根拠")]
        for marker in ("会話記録", "行頭が `★ 予想`", "tool_result", "`generate`・`read`",
                       "codex-personal", "場面が無かった月"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)

    def test_adr_records_that_deep_languages_also_predict_reading(self):
        self.assertIn("読む前の予想は深く学ぶ言語でも頼む", ADR)

    def test_adr_table_covers_every_kept_mechanism(self):
        table = ADR[ADR.index("### 各仕組みが防ぐ失敗"):ADR.index("## 検討した代替案")]
        for row in ("| 学習外の観測", "| `grilling` の `[Core]`"):
            with self.subTest(row=row):
                self.assertIn(row, table)

    def test_adr_explains_why_it_was_amended_instead_of_0074(self):
        self.assertIn("ADR 0074", ADR)


class TestOutputReport(unittest.TestCase):
    """学習とは別に残る、完了報告と出力スタイルの契約。"""

    def test_output_styles_are_retired(self):
        """使っていない出力スタイルを、ファイル・既定設定・setup.sh のリンク定義から外す。"""
        self.assertFalse((ROOT / "output-styles").exists())
        self.assertNotIn("outputStyle", SETTINGS)
        self.assertNotIn("output-styles", SETUP)

    def test_completion_report_lists_three_items(self):
        """学習イベントの外でも、AIの仕事をレビューできる材料を完了報告に残す。"""
        self.assertIn("## 完了報告", OUTPUT_RULE)
        for marker in ("AIが自分で決めたこと", "理由を1行", "残っているリスク"):
            with self.subTest(marker=marker):
                self.assertIn(marker, OUTPUT_RULE)

    def test_completion_report_labels_are_countable(self):
        """効果を会話記録から数え直せるよう、3点のラベルを固定する（ADR 0042）。"""
        for label in ("`AIが決めたこと:`", "`理由:`", "`残るリスク・未確認:`"):
            with self.subTest(label=label):
                self.assertIn(label, OUTPUT_RULE)


class TestLearningPluginPolicy(unittest.TestCase):
    """統合後に旧pluginが二重発火しないことを固定する。"""

    PLUGIN_ID = "learning-output-style@claude-plugins-official"

    def test_claude_template_disables_learning_output_style(self):
        self.assertIs(SETTINGS["enabledPlugins"][self.PLUGIN_ID], False)

    def test_codex_policy_denies_learning_output_style(self):
        self.assertEqual(
            PLUGIN_POLICY["plugins"][self.PLUGIN_ID]["status"], "deny"
        )


class TestDeprecatedCommandRouting(unittest.TestCase):
    """Codexがdeprecated promptsではなくnative機能とskillsを使うことを固定する。"""

    def test_setup_does_not_distribute_codex_custom_prompts(self):
        self.assertNotIn("$CODEX_DIR/prompts", SETUP)
        self.assertNotIn("| `commands/` | `~/.codex/prompts/` |", README)



class TestSharedSkillPortability(unittest.TestCase):
    """shared分類のskillがClaude固有APIを実行契約にしないことを固定する。"""

    def test_shared_skills_are_host_neutral(self):
        forbidden = (
            r"\bClaude Code\b",
            r"\b(?:Use|use) (?:the )?(?:Read|Edit|Grep|Glob) tool\b",
            r"\buse Grep\b",
            r"Run: /verify",
        )
        for skill_name in SKILL_MANIFEST["shared"]:
            text = (ROOT / "skills" / skill_name / "SKILL.md").read_text(
                encoding="utf-8"
            )
            for pattern in forbidden:
                with self.subTest(skill=skill_name, pattern=pattern):
                    self.assertIsNone(re.search(pattern, text))



if __name__ == "__main__":
    unittest.main(verbosity=2)
