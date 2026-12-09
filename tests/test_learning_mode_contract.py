#!/usr/bin/env python3
"""学習モードとdeprecated command入口の両ホスト契約を検証する。"""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
SKILL = ROOT / "skills" / "learning-mode" / "SKILL.md"
DELTA_SUPPLEMENTS = ROOT / "skills" / "learning-mode" / "references" / "delta-supplements.md"
RATIONALIZATIONS = ROOT / "skills" / "learning-mode" / "references" / "rationalizations.md"
SETTINGS = json.loads((ROOT / "settings.json.template").read_text(encoding="utf-8"))
PLUGIN_POLICY = json.loads(
    (ROOT / "codex" / "plugin-policy.json").read_text(encoding="utf-8")
)
README = (ROOT / "README.md").read_text(encoding="utf-8")
CLAUDE = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
SETUP = (ROOT / "setup.sh").read_text(encoding="utf-8")
OUTPUT_RULE = (ROOT / "rules" / "output-formatting.md").read_text(encoding="utf-8")
SKILL_MANIFEST = json.loads(
    (ROOT / "manifests" / "skills.json").read_text(encoding="utf-8")
)


class TestLearningBoundaryContract(unittest.TestCase):
    """設計Predictと独立したコード学習の境界を固定する。"""

    def test_old_code_participation_protocol_is_removed(self):
        self.assertNotIn("## コード参加（Predictの代替イベント）", RULE)
        self.assertNotIn("Predict とコード参加", RULE)
        self.assertNotIn("意味のある5〜10行", RULE)

    def test_code_learning_is_delegated_to_its_skill(self):
        self.assertIn("skills/code-learning/SKILL.md", RULE)
        self.assertIn("同じ箇所で二重に", RULE)
        self.assertIn("合計最大2イベント", RULE)

    def test_predict_layer_gate_does_not_exclude_code_practice(self):
        self.assertIn("L2", RULE)
        self.assertIn("コード学習には適用しない", RULE)
        self.assertEqual(RULE.count("- **上限:"), 1)

    def test_common_policy_is_single_owner_for_routing_disclosure_and_storage(self):
        code_rule = (ROOT / "rules" / "code-learning.md").read_text(encoding="utf-8")
        code_skill = (ROOT / "skills" / "code-learning" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("## 両学習モードの共通方針", RULE)
        for marker in (
            "同じ能力・同じ解法",
            "合計最大2イベント",
            "理由まで回答する前",
            "status",
            "未保存",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)
        for consumer in (code_rule, code_skill):
            with self.subTest(consumer=consumer[:30]):
                self.assertIn("rules/learning-mode.md", consumer)
                self.assertIn("共通方針", consumer)

    def test_cap_is_two_per_task_including_read_and_focus_area(self):
        # 重点学習中でも上限を広げず、Readも合計2イベントの枠に含める
        self.assertIn("1タスクあたり合計最大2イベント", RULE)
        self.assertIn("Readもこの枠に含める", RULE)
        self.assertIn("重点学習中の領域でも変えない", RULE)
        for removed in ("コード学習は最大3イベント", "合計の上限は設けない", "Readは別枠"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, RULE)

    def test_cap_reached_candidates_are_not_recorded(self):
        # 上限到達のoperationは保存しない。保存済みのoperationは旧運用として読み取りだけに残る
        self.assertNotIn("cap_reached", RULE)
        self.assertIn("出題も記録もせずに通常作業を続ける", RULE)
        code_readme = (ROOT / "learning" / "code" / "README.md").read_text(encoding="utf-8")
        self.assertIn("## operation record（旧運用・読み取りのみ）", code_readme)
        self.assertIn("新規には保存しない", code_readme)

    def test_global_instructions_do_not_duplicate_cap_values(self):
        # 上限の数値は共通方針だけが持つ。CLAUDE.mdは宣言と参照だけを持つ
        self.assertNotIn("上限2回", CLAUDE)
        self.assertNotIn("最大1回", CLAUDE)
        self.assertNotIn("最大2回", CLAUDE)
        self.assertIn("重点学習中", CLAUDE)
        # 宣言は上限を変えない。operationを保存しないので cap_reached も見ない
        self.assertNotIn("上限がこの宣言で変わる", CLAUDE)
        self.assertNotIn("cap_reached", CLAUDE)

    def test_multiple_options_do_not_force_predict_and_hit_rate_is_not_mastery(self):
        self.assertIn("複数案", RULE)
        self.assertIn("強制発火", RULE)
        self.assertNotIn("必ず発火する場面: こちらが複数案", RULE)
        self.assertNotIn("外した予測ほど後の定着に効く", RULE)
        self.assertIn("結論の一致", RULE)
        self.assertIn("習得の証拠", RULE)

    def test_retention_candidate_requires_related_work_after_seven_days(self):
        self.assertIn("7日以上", RULE)
        self.assertIn("関連実作業", RULE)
        self.assertIn("保持は未確認", RULE)


class TestLearningModeSplit(unittest.TestCase):
    """常時ruleと発火後のskillの所在・開示順・配布契約を固定する。"""

    def skill_text(self):
        """skillが未作成なら、欠落したパスを示して失敗する。"""
        self.assertTrue(SKILL.is_file(), f"skillが見つからない: {SKILL}")
        return SKILL.read_text(encoding="utf-8")

    def reference_text(self, path):
        """補助資料が未作成なら、欠落したパスを示して失敗する。"""
        self.assertTrue(path.is_file(), f"補助資料が見つからない: {path}")
        return path.read_text(encoding="utf-8")

    def test_always_on_rule_is_small_and_has_no_path_filter(self):
        """判定ruleが常時読み込めるサイズとfrontmatterを保つ。"""
        self.assertLess(len(RULE), 6000)
        self.assertNotIn("paths:", RULE)

    def test_always_on_rule_does_not_duplicate_procedures(self):
        """詳細手順とDelta書式が常時ruleに残る退行を検出する。"""
        for marker in (
            "## ★ Delta の返し方", "## 概念名の供給", "## 定石の供給",
            "## 次の問いの立て方", "## 合理化防止", "★ Delta ───",
        ):
            with self.subTest(marker=marker):
                self.assertFalse(marker in RULE, f"常時ruleに手順が残っている: {marker}")

    def test_always_on_rule_names_skill_entry_and_recovery(self):
        """発火時とcompact後に詳細手順へ到達できるようにする。"""
        for marker in (
            "skills/learning-mode/SKILL.md",
            "~/.claude/skills/learning-mode/SKILL.md",
            "~/.agents/skills/learning-mode/SKILL.md",
            "skillを再読", "導入未完了",
        ):
            with self.subTest(marker=marker):
                self.assertTrue(marker in RULE, f"常時ruleの入口が欠けている: {marker}")

    def test_always_on_rule_keeps_pre_disclosure_guards(self):
        """予測前に答えを漏らさないためのホスト別停止手段と禁止を保つ。"""
        for marker in ("AskUserQuestion", "（推奨）", "理由を聞く前", "上書き宣言"):
            with self.subTest(marker=marker):
                self.assertTrue(marker in RULE, f"開示前の禁止事項が欠けている: {marker}")

    def test_skill_frontmatter_describes_post_gate_use(self):
        """skill一覧から発火後の用途を判別できるようにする。"""
        skill = self.skill_text()
        self.assertTrue(skill.startswith("---\nname: learning-mode\n"))
        self.assertIn("description: Use when", skill)

    def test_skill_steps_follow_learning_event_order(self):
        """予測と理由の後に答えと記録が来る順序を固定する。"""
        skill = self.skill_text()
        headings = ("## ループ", "## 予測フェーズ", "## 理由フェーズ", "## ★ Delta", "## 記録")
        for heading in headings:
            self.assertIn(heading, skill)
        positions = [skill.index(heading) for heading in headings]
        self.assertEqual(positions, sorted(positions))

    def test_skill_contains_feedback_storage_and_reference_entries(self):
        """Deltaの評価軸、抽象化、補助資料への入口を保つ。"""
        skill = self.skill_text()
        for marker in (
            "★ Delta ───", "トレードオフ", "失敗モード", "前提の検証",
            "全軸充足", 'kind: "decision"', "PUBLIC",
            "references/delta-supplements.md", "references/rationalizations.md",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, skill)

    def test_predict_answers_user_question_and_gives_context_first(self):
        """質問を問いで置き換えず、文脈と理由を添え、有力案の漏れを確かめてから問う。"""
        skill = self.skill_text()
        predict = skill[skill.index("## 予測フェーズ"):skill.index("## 理由フェーズ")]
        for marker in (
            "### ユーザーの質問に先に答える",
            "### 問いの前に、出題の経緯を書く",
            "何を決める問いか",
            "はっきり言えるときだけ",
            "### 有力な案が漏れていないか確かめる",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, predict)
        self.assertIn("出題の経緯", RULE)
        self.assertIn(
            "質問に答えると説明になる",
            self.reference_text(RATIONALIZATIONS),
        )

    def test_skill_fits_disclosure_limits(self):
        """compact後の再読に使える短いskillを保つ。"""
        skill = self.skill_text()
        self.assertLess(skill.count("\n"), 500)
        self.assertLessEqual(len(skill), 8000)

    def test_references_keep_record_lookup_key_and_gate_terms(self):
        """過去記録の検索キーと合理化防止の判定語を保つ。"""
        self.assertIn("次に同種の判断で確認する問い", self.reference_text(DELTA_SUPPLEMENTS))
        rationalizations = self.reference_text(RATIONALIZATIONS)
        self.assertIn("層ゲート", rationalizations)
        self.assertIn("下限", rationalizations)

    def test_rationalizations_do_not_push_overfiring_or_nitpicking(self):
        """論点の捏造、重箱の隅の指摘、定石のひねり出しを求めない。"""
        rationalizations = self.reference_text(RATIONALIZATIONS)
        for removed in ("「見つからない」は「探していない」と区別がつかない",
                        "評価を投げ出すことになる", "調べていないだけ"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, rationalizations)
        for marker in ("無理に論点を捏造せず通常開発の速度を優先する",
                       "重箱の隅", "自明でないコード定石が無いときは、無理に出さず省いてよい"):
            with self.subTest(marker=marker):
                self.assertIn(marker, rationalizations)

    def test_all_axes_met_is_accepted_without_forced_critique(self):
        """全軸充足なら妥当と認めて終え、破れる条件の見出しを求めない（Pythonはこの見出しを読まない）。"""
        skill = self.skill_text()
        self.assertNotIn("基準が破れる条件", skill)
        self.assertNotIn("無指摘で終えない", skill)
        self.assertIn("欠点を無理に探して批判しない", skill)
        self.assertIn("全軸充足なら省く", skill)
        self.assertIn("全軸充足）回は、次の問いを省く", self.reference_text(DELTA_SUPPLEMENTS))

    def test_supplement_reference_returns_to_skill_from_its_directory(self):
        """補助資料から判断原則の説明へ相対パスで戻れるようにする。"""
        self.assertIn("`../SKILL.md`「過去の判断原則を接続する」", self.reference_text(DELTA_SUPPLEMENTS))

    def test_common_policy_has_only_one_owner(self):
        """上限と共通方針の正本がrule以外に複製されないようにする。"""
        for text in (self.skill_text(), self.reference_text(DELTA_SUPPLEMENTS),
                     self.reference_text(RATIONALIZATIONS)):
            for marker in ("## 両学習モードの共通方針", "- **上限:"):
                with self.subTest(marker=marker):
                    self.assertNotIn(marker, text)

    def test_manifest_distributes_skill_to_both_hosts(self):
        """新skillがshared分類から配布されることを固定する。"""
        self.assertIn("learning-mode", SKILL_MANIFEST["shared"])

    def test_shared_skill_files_do_not_depend_on_host_name(self):
        """sharedのskillと補助資料にホスト固有の実行契約を置かない。"""
        for text in (self.skill_text(), self.reference_text(DELTA_SUPPLEMENTS),
                     self.reference_text(RATIONALIZATIONS)):
            self.assertIsNone(re.search(r"\bClaude Code\b", text))

    def test_removed_legacy_protocol_stays_out_of_skill_and_references(self):
        """旧コード参加プロトコルなどが移動先へ復活しないようにする。"""
        forbidden = (
            "## コード参加（Predictの代替イベント）", "Predict とコード参加",
            "意味のある5〜10行", "必ず発火する場面: こちらが複数案",
            "外した予測ほど後の定着に効く",
        )
        for text in (self.skill_text(), self.reference_text(DELTA_SUPPLEMENTS),
                     self.reference_text(RATIONALIZATIONS)):
            for marker in forbidden:
                with self.subTest(marker=marker):
                    self.assertNotIn(marker, text)

    def test_claude_guidance_points_to_rule_and_skill_owners(self):
        """学習モードの判定と手順を別の正本へ案内する。"""
        self.assertTrue("判定は `rules/learning-mode.md`、手順と書式は `skills/learning-mode/SKILL.md`" in CLAUDE)
        self.assertTrue("`skills/learning-mode/SKILL.md` の抽象化ルール参照" in CLAUDE)

    def test_review_and_design_style_is_retired(self):
        """学習と重複していた出力スタイルを、ファイルと既定設定の両方から外す。"""
        self.assertFalse((ROOT / "output-styles" / "review-and-design.md").exists())
        self.assertNotIn("outputStyle", SETTINGS)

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

    def test_readme_directory_tree_names_split_responsibilities(self):
        """ディレクトリ一覧から新skillと軽量ruleを見つけられる。"""
        self.assertTrue("├── learning-mode/" in README)
        self.assertTrue("学習モードの判定と共通方針" in README)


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



class TestAxesContract(unittest.TestCase):
    """設計Predictを固定3軸で数え、欠落時だけ追加で問う契約を固定する（ADR 0058）。"""

    AXES_REFERENCE = ROOT / "skills" / "learning-mode" / "references" / "axes.md"

    def test_axes_reference_defines_values_premortem_and_cli(self):
        self.assertTrue(self.AXES_REFERENCE.is_file(), f"補助資料が見つからない: {self.AXES_REFERENCE}")
        text = self.AXES_REFERENCE.read_text(encoding="utf-8")
        for marker in (
            "met", "partial", "missing", "not_applicable", "事実の主張",
            "learning-store.py axes", "schema_version: 2",
            # 失敗モードは事前検死に絞り、軽微で戻せる変更では該当なしを使える
            "事前検死", "最もありそうな破綻シナリオ1つ", "容易に戻せる変更", "値を下げるために欠点を探さない",
            # axes が missing の回の次の問いを引く見出し（store.py の NEXT_QUESTION_HEADINGS）
            "## 次に同種の判断で確認する問い",
            "固定12領域",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        self.assertNotIn("## 追加の問い", text)

    def test_reason_phase_asks_three_points_once_and_goes_to_delta(self):
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("references/axes.md", skill)
        reason = skill[skill.index("## 理由フェーズ"):skill.index("## ★ Delta")]
        for marker in ("トレードオフ:", "事前検死:", "前提の検証:", "1往復", "再質問を挟まずに",
                       "`tradeoff`", "`failure_mode`", "`assumption_check`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, reason)
        self.assertNotIn("### 追加の問い", skill)
        self.assertNotIn("1メッセージに1問", skill)

    def test_premortem_has_two_fixed_wordings_by_domain(self):
        # 2問目だけ、設計・実装方針と原因分析・レビュー力で文面を差し替える。1問目と3問目は共通
        skill = SKILL.read_text(encoding="utf-8")
        reason = skill[skill.index("## 理由フェーズ"):skill.index("## ★ Delta")]
        for marker in (
            "設計判断・実装方針（案や方針を選ぶ問い）",
            "`2. 事前検死: 本番導入後にこの案が失敗したと仮定して、最もありそうな破綻原因1つと、その検知手段か切り戻し・互換性の扱い`",
            "原因分析・レビュー力（原因レイヤーや最優先リスクを選ぶ問い）",
            "`2. 事前検死: その見立てが外れていた（別の箇所や別のリスクが本丸だった）と仮定して、生じる手戻り・見落とし1つと、外れに早く気づく観測・確認手段`",
            "1問目と3問目はどの判断でも同じ文面で出し、2問目は上の2つ以外の文面にしない",
            "この判断に固有のヒント",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, reason)
        self.assertNotIn("どの判断でも同じ文面で出す。", reason)
        for path in (SKILL, self.AXES_REFERENCE):
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("見立てが外れたときの悪影響1つ", text)
                self.assertIn("外れを検知する反証・観測手段", text)

    def test_skill_and_axes_point_to_fixed_capability_ids(self):
        # 一覧の正本は rule。skill と axes.md は rule を指す
        self.assertIn("設計Predict（12領域）", RULE)
        for path in (SKILL, self.AXES_REFERENCE):
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("固定12領域", text)
                self.assertIn("rules/learning-mode.md", text)

    def test_rule_counts_predict_by_fixed_axes(self):
        self.assertIn("固定3軸で数える", RULE)

    def test_shared_axes_documents_have_no_machine_paths(self):
        for path in (SKILL, self.AXES_REFERENCE):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for forbidden in ("/Users/", "~/garage"):
                with self.subTest(path=path.name, forbidden=forbidden):
                    self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
