#!/usr/bin/env python3
"""共有指示の入口とCodex固有差分の境界を検証する。"""
import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
AGENTS_MD = REPO_ROOT / "AGENTS.md"
CODEX_AGENTS_MD = REPO_ROOT / "codex" / "AGENTS.md"

SESSION_RULES = (
    "rules/learning-mode.md",
    "rules/proving-absence.md",
    "rules/task-management.md",
    "rules/output-formatting.md",
    "rules/persona.md",
    "rules/security-review-policy.md",
    "rules/fix-completion-criteria.md",
    "rules/off-learning-observations.md",
    "rules/skill-routing.md",
)

# Claude Code が必要な作業の前にだけ読む rule。paths: で起動時の読み込みから外し、CLAUDE.md の表で読む場面を示す
ON_DEMAND_RULES = (
    "rules/design-docs.md",
    "rules/parallel-worktree.md",
)

# 生成物の rule と、setup.sh が既定で書き写す元
GENERATED_RULES = {"rules/persona.md": "personas/casual.md"}


class TestSharedInstructionIndex(unittest.TestCase):
    """CLAUDE.mdが、Claude Codeの指示のindexになっているか。"""

    @classmethod
    def setUpClass(cls):
        cls.text = CLAUDE_MD.read_text(encoding="utf-8")

    def test_routes_to_every_on_demand_rule(self):
        for rule in ON_DEMAND_RULES:
            with self.subTest(rule=rule):
                self.assertRegex(self.text, rf"(?m)^\| .+ \| `~/\.claude/{rule}` \|$")

    def test_on_demand_rules_are_not_loaded_at_startup(self):
        for rule in ON_DEMAND_RULES:
            with self.subTest(rule=rule):
                self.assertRegex((REPO_ROOT / rule).read_text(encoding="utf-8"), r"\A---\npaths:\n(  - .+\n)+---\n")

    def test_keeps_points_that_apply_outside_on_demand_scenes(self):
        for point in ("経緯ではなく対象", "指摘ごとのテストクラスは作らない", 'コミットを作るサブエージェントは `isolation: "worktree"`', "使っていないかを本人に確かめる"):
            with self.subTest(point=point):
                self.assertIn(point, self.text)

    def test_stays_under_official_size_target(self):
        # 公式: CLAUDE.md 1ファイル200行未満（https://code.claude.com/docs/en/memory）
        self.assertLess(len(self.text.splitlines()), 200)

    def test_leaves_codex_instructions_to_codex_guide(self):
        # Codex は codex/AGENTS.md を読む。ここに書くと、Claude Code の全セッションで無駄に読まれる
        self.assertNotIn("Codex CLIでは", self.text)

    def test_session_rules_are_always_loaded(self):
        # 常に効く必要があるruleに paths: を付けると、触るファイルが無い会話で読み込まれない
        for rule in SESSION_RULES:
            if rule in GENERATED_RULES:
                rule = GENERATED_RULES[rule]
            with self.subTest(rule=rule):
                head = (REPO_ROOT / rule).read_text(encoding="utf-8").split("\n", 5)[:5]
                self.assertNotIn("paths:", head)

    def test_migrated_commands_are_codex_only(self):
        # Claude Code には commands/ があるので、写しのskillも配ると同じ項目が二重に並ぶ
        manifest = json.loads((REPO_ROOT / "manifests/skills.json").read_text(encoding="utf-8"))
        for name in ("source-command-explain", "source-command-pr-create"):
            with self.subTest(name=name):
                self.assertIn(name, manifest["codex"])
                self.assertNotIn(name, manifest["shared"] + manifest["claude"])

    def test_aws_skills_are_listed_by_name_only(self):
        # 説明文は12個で約1万字ある。上流の更新で skill が増えたときの付け忘れも、ここで見つける
        manifest = json.loads((REPO_ROOT / "manifests/skills.json").read_text(encoding="utf-8"))
        settings = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
        aws_skills = [name for name in manifest["shared"] if name.startswith("aws-") or name == "signing-in-to-aws"]
        self.assertEqual({name: "name-only" for name in aws_skills}, settings.get("skillOverrides"))

    def test_routes_aws_work_to_name_only_skills(self):
        # 説明文が一覧に載らないので、使う場面を本文で示す
        self.assertRegex(self.text, r"AWS.*アラート調査.*`aws-\*` skill")

    def test_session_rules_exist_as_files(self):
        for rule in SESSION_RULES:
            # rules/persona.md は追跡しない生成物で、cloneした直後には無い。元になる既定の版を見る
            if rule in GENERATED_RULES:
                rule = GENERATED_RULES[rule]
            with self.subTest(rule=rule):
                self.assertTrue((REPO_ROOT / rule).is_file())


class TestCodexProjectDelta(unittest.TestCase):
    """AGENTS.mdがリポジトリ固有の小さな差分だけを持つか。"""

    @classmethod
    def setUpClass(cls):
        cls.content = AGENTS_MD.read_bytes()
        cls.text = cls.content.decode("utf-8")

    def test_stays_below_project_instruction_budget(self):
        self.assertLess(len(self.content), 4096)


class TestCodexGlobalGuidance(unittest.TestCase):
    """Codex が作業に応じて既存の規約へたどれるかを検証する。"""

    def test_requires_security_classification_before_completing_every_change(self):
        text = CODEX_AGENTS_MD.read_text(encoding="utf-8")
        self.assertRegex(
            text,
            r"(?m)^- 変更を完了する前に毎回、`rules/security-review-policy\.md` を読み、変更がセキュリティ境界に該当するかを判定する。",
        )

    def test_routes_to_the_shared_policies_and_codex_specific_guides(self):
        text = CODEX_AGENTS_MD.read_text(encoding="utf-8")
        for path in (*SESSION_RULES, *ON_DEMAND_RULES, "RTK.md", "MODEL_ROUTING.md"):
            with self.subTest(path=path):
                self.assertIn(f"`{path}`", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
