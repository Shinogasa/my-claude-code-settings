#!/usr/bin/env python3
"""学習モード（予想とのずれ）の両ホスト契約を検証する（ADR 0073）。"""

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
GAP_MODES = ("generate", "read", "review", "handwrite")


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

    def test_rule_marks_every_ask_so_it_can_be_counted(self):
        self.assertIn("`★ 予想`", RULE)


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

    def test_every_ask_template_starts_with_the_marker(self):
        skill = self.skill_text()
        for heading, end in (("### 生成前の予想", "### 読む前の予想"),
                             ("### 読む前の予想", "### レビューの問い")):
            section = skill[skill.index(heading):skill.index(end)]
            with self.subTest(heading=heading):
                quoted = [line for line in section.splitlines() if line.startswith(">")]
                self.assertEqual(quoted[:1], ["> ★ 予想"])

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
