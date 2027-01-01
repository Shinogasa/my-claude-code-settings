#!/usr/bin/env python3
"""学習モード（実作業の出題と、予想とのずれ）の両ホスト契約を検証する（ADR 0073・0086）。"""

import importlib.util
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
OUTPUT_RULE = (ROOT / "rules" / "output-formatting.md").read_text(encoding="utf-8")
SKILL_MANIFEST = json.loads(
    (ROOT / "manifests" / "skills.json").read_text(encoding="utf-8")
)
GAP_MODES = ("design", "debug", "write", "read", "review", "handwrite")
# 実作業の出題の場面と、出題の先頭に書く目印。bin/measure-learning-scenes.py が数える形と同じ
SCENE_MARKERS = {"設計": "★ 予想（設計）", "原因": "★ 予想（原因）", "書く": "★ ここ書いて", "読む": "★ 予想（読む）"}
TUNING_LOG = REFERENCES / "tuning-log.md"


def load_counter():
    path = ROOT / "bin" / "measure-learning-scenes.py"
    spec = importlib.util.spec_from_file_location("measure_learning_scenes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def section(text, heading):
    """見出しの行から、同じ深さか、より浅い次の見出しの手前までを返す。"""
    lines = text.splitlines()
    start = lines.index(heading)
    depth = len(heading) - len(heading.lstrip("#"))
    for end in range(start + 1, len(lines)):
        found = re.match(r"(#+) ", lines[end])
        if found and len(found.group(1)) <= depth:
            return "\n".join(lines[start:end])
    return "\n".join(lines[start:])


class TestGapRuleContract(unittest.TestCase):
    """常時ruleの読み込み方・大きさ・参照先・目印を固定する。"""

    def test_rule_is_small_always_on_and_has_no_path_filter(self):
        self.assertTrue(RULE.startswith("---\nalwaysApply: true\n---\n"))
        self.assertNotIn("paths:", RULE)
        # 旧版は約13KBだった。常時読み込む量を減らす
        self.assertLess(len(RULE.encode("utf-8")), 6000)

    def test_rule_names_skill_entry_and_recovery(self):
        for marker in (
            "skills/learning-mode/SKILL.md",
            "~/.claude/skills/learning-mode/SKILL.md",
            "~/.agents/skills/learning-mode/SKILL.md",
            "skillを再読", "導入未完了",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, RULE)

    def test_rule_defines_four_scenes_and_their_markers(self):
        for scene, mode in (("設計", "design"), ("原因", "debug"), ("書く", "write"), ("読む", "read")):
            with self.subTest(scene=scene):
                self.assertIn(f"| {scene}（{mode}） |", RULE)
        self.assertIn("`★ 予想（<場面>）`", RULE)
        self.assertIn("`★ ここ書いて`", RULE)
        self.assertNotIn("生成前の予想", RULE)

    def test_rule_keeps_the_part_the_user_writes_out_of_plans(self):
        self.assertIn("「本人が書く」", RULE)
        # サブエージェントは出題しないので、渡すとそのまま実装される
        self.assertIn("サブエージェントに渡さず", RULE)

    def test_rule_holds_the_only_review_date(self):
        """skill は出題するときしか読まれないので、出題が0回でも気づけるように、日付は常時読むruleに置く。"""
        self.assertRegex(RULE, r"(?m)^次の見直し: \d{4}-\d{2}-\d{2}$")
        self.assertNotRegex(SKILL.read_text(encoding="utf-8"), r"次の見直し: \d{4}")


class TestGapSkillContract(unittest.TestCase):
    """発火後のskillの読み込み方・目印・記録の種類を固定する。"""

    def skill_text(self):
        self.assertTrue(SKILL.is_file(), f"skillが見つからない: {SKILL}")
        return SKILL.read_text(encoding="utf-8")

    def test_frontmatter_describes_post_gate_use(self):
        skill = self.skill_text()
        self.assertTrue(skill.startswith("---\nname: learning-mode\n"))
        self.assertIn("description: Use when", skill)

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

    def test_reply_step_looks_up_past_gaps_before_recording(self):
        """同じ種類のずれに気づくのは、記録を引くAIの役目にする。本人に数えさせない。"""
        reply = section(self.skill_text(), "## 本人の一言")
        for marker in ("learning-store.py gaps --since", "> 前にも同じ種類: ", "15分", "無ければ、何も書かない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, reply)

    def test_every_ask_template_starts_with_the_marker(self):
        skill = self.skill_text()
        for scene, marker in SCENE_MARKERS.items():
            with self.subTest(scene=scene):
                quoted = [line for line in section(skill, f"### {scene}").splitlines() if line.startswith(">")]
                self.assertEqual(quoted[:1], [f"> {marker}"])

    def test_templates_are_counted_by_the_counter(self):
        """skill の書式どおりに出した行を、集計コマンドが同じ場面として数える。"""
        scene_events = load_counter().scene_events
        skill = self.skill_text()
        for scene in SCENE_MARKERS:
            quoted = [line[2:] for line in section(skill, f"### {scene}").splitlines() if line.startswith("> ")]
            with self.subTest(scene=scene):
                self.assertEqual(set(scene_events("\n".join(quoted))), {(scene, "asked")})
        for template, kind in (("★ スキップ（<場面>）", "skipped"), ("予想どおり（<場面>）", "matched"),
                               ("★ ずれ（<場面>）", "gap"), ("★ 出題メモ（<場面>）: <要約>", "memo")):
            with self.subTest(template=template):
                self.assertIn(f"`{template}`", section(skill, "## 目印"))
                self.assertEqual(scene_events(template.replace("<場面>", "書く")), [("書く", kind)])

    def test_write_scene_gives_a_checkable_task_and_hands_over_on_request(self):
        write = section(self.skill_text(), "### 書く")
        for marker in ("場所:", "すること:", "条件:", "確かめ方:", "ヒント", "「書いて」", "`★ スキップ（書く）`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, write)

    def test_write_scene_moves_on_when_the_users_test_fails_as_intended(self):
        """本人がテストを書いた回は、狙いどおりの失敗で止まらず、AIが実装へ進む。"""
        done = next(line for line in section(self.skill_text(), "### 書く").split("\n- ") if "「できた」" in line)
        self.assertIn("本人がテストを書いた回は", done)
        self.assertIn("AIが実装", done)

    def test_write_scene_returns_the_vital_points_after_review(self):
        """本人が書いたコードをAIがレビューし、間違えると壊れる所を返す。"""
        write = section(self.skill_text(), "### 書く")
        self.assertIn("> 勘所: ", write)
        self.assertIn("`rules/security-review-policy.md`", write)

    def test_review_section_has_a_counter_and_a_log(self):
        review = section(self.skill_text(), "## 見直し")
        for marker in ("学習モードを見直して", "~/.claude/bin/measure-learning-scenes.py", "--memos", "learning-store.py gaps",
                       "references/tuning-log.md", "最大2つ", "本人が決める"):
            with self.subTest(marker=marker):
                self.assertIn(marker, review)

    def test_review_checks_the_condition_to_stop_the_exercises(self):
        """本人が承認した「出題をやめる案を検討する条件」（ADR 0086）を、見直しの手順から外さない。"""
        review = section(self.skill_text(), "## 見直し")
        row = next((line for line in review.splitlines() if line.startswith("|") and "3つ以上の場面" in line), "")
        for marker in ("2回続", "月1回の手書きだけ"):
            with self.subTest(marker=marker):
                self.assertIn(marker, row)
        # 前回の割合と比べられるように、回数を記録に残す
        self.assertIn("場面ごとの出題とスキップの回数", review)

    def test_review_guide_uses_only_what_the_counter_shows(self):
        """集計は件数だけで、順番を出さない。続いた回数を条件にすると、確かめられない。"""
        self.assertNotIn("予想どおりが3回続いた", section(self.skill_text(), "## 見直し"))

    def test_skill_is_short_and_host_neutral(self):
        skill = self.skill_text()
        self.assertLessEqual(len(skill), 9000)
        self.assertIsNone(re.search(r"\bClaude Code\b", skill))
        for forbidden in ("/Users/", "~/garage"):
            self.assertNotIn(forbidden, skill)


class TestReferencesAndManifest(unittest.TestCase):
    """参照資料の置き場所と、skillの配布先を固定する。"""

    def test_language_references_moved_next_to_the_skill(self):
        for name in ("go-patterns.md", "kotlin-patterns.md", "go-conventions.md", "kotlin-conventions.md"):
            with self.subTest(name=name):
                self.assertTrue((REFERENCES / name).is_file())

    def test_every_tuning_log_entry_says_what_to_check_next(self):
        """次の見直しで答え合わせができるように、変更ごとに4つの欄を必ず書く。"""
        entries = TUNING_LOG.read_text(encoding="utf-8").split("\n## ")[1:]
        self.assertGreaterEqual(len(entries), 1)
        for entry in entries:
            with self.subTest(entry=entry.splitlines()[0]):
                self.assertRegex(entry, r"^\d{4}-\d{2}-\d{2} ")
                for field in ("- 変えたこと: ", "- 理由: ", "- 期待する変化: ", "- 次に見る数字: "):
                    self.assertIn(field, entry)

    def test_observation_reference_stays(self):
        self.assertTrue((REFERENCES / "observations.md").is_file())

    def test_manifest_distributes_only_the_gap_skill(self):
        self.assertIn("learning-mode", SKILL_MANIFEST["shared"])
        self.assertNotIn("code-learning", SKILL_MANIFEST["shared"])


class TestOutputReport(unittest.TestCase):
    """学習とは別に残る、完了報告の契約。"""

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
