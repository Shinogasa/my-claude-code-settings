#!/usr/bin/env python3
"""共有指示の入口とCodex固有差分の境界を検証する。"""
import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
AGENTS_MD = REPO_ROOT / "AGENTS.md"
LEARNING_README = REPO_ROOT / "learning" / "README.md"

EXPECTED_AGENTS = """# Codex project guidance

グローバル指示は ~/.codex/AGENTS.md から読み込まれる。
このファイルには、この設定リポジトリで必要なCodex差分だけを書く。

- Codex設定の変更・レビューでは codex-cli-best-practice skillを読む
- 根拠はOpenAI公式資料、ローカルCLI実測、固定submoduleの順で採る
- Claude由来資産は docs/adr/0003-codex-native-first-activation-policy.md に従う
- runtimeの強制境界は docs/adr/0004-codex-runtime-enforcement-policy.md に従う
- 作業を始める前に .claude/rules/config-repo-worktree.md を全文読む（Codexは自動で読み込まない）
"""

SESSION_RULES = (
    "rules/learning-mode.md",
    "rules/proving-absence.md",
    "rules/task-management.md",
    "rules/parallel-worktree.md",
    "rules/output-formatting.md",
    "rules/persona.md",
    "rules/security-review-policy.md",
    "rules/fix-completion-criteria.md",
    "rules/off-learning-observations.md",
    "rules/skill-routing.md",
    "rules/design-docs.md",
)

# 生成物の rule と、setup.sh が既定で書き写す元
GENERATED_RULES = {"rules/persona.md": "personas/casual.md"}


class TestSharedInstructionIndex(unittest.TestCase):
    """CLAUDE.mdが両ホスト共通の指示indexになっているか。"""

    @classmethod
    def setUpClass(cls):
        cls.text = CLAUDE_MD.read_text(encoding="utf-8")

    def test_requires_full_session_start_read_on_codex_only(self):
        # Claude Codeは paths: の無いruleを起動時に読み込むので、読み直させない
        self.assertIn("Codex CLIでは、セッション開始時に以下をすべて全文読む", self.text)
        self.assertNotIn("\n**セッション開始時に以下をすべて全文読む。**", self.text)

    def test_tells_claude_code_not_to_reread_session_rules(self):
        self.assertIn("Claude Codeでは、以下は起動時に読み込まれているので、読み直さない", self.text)

    def test_mentions_codex_configuration_path(self):
        self.assertIn("各 `rules/...` は `~/.codex/` を起点に解決する。", self.text)

    def test_documents_markdown_links_are_not_transclusion(self):
        self.assertIn(
            "Markdownリンクは参照先への経路にすぎず、内容がコンテキストへ展開（transclusion）された\n証明にはならない。",
            self.text,
        )

    def test_routes_to_every_session_rule(self):
        for rule in SESSION_RULES:
            with self.subTest(rule=rule):
                self.assertIn(rule, self.text)

    def test_codex_requires_model_routing_instructions(self):
        self.assertIn("~/.codex/MODEL_ROUTING.md", self.text)

    def test_language_conventions_stay_out_of_global_instructions(self):
        # CLAUDE.md は両ホストに常に読み込まれる。確かめた範囲で効かなかった一行は置かず、
        # Codex での読ませ方は Codex に最適化するときに決める（ADR 0061）
        self.assertNotIn("### 言語の規約", self.text)
        for rule in ("rules/go-conventions.md", "rules/kotlin-conventions.md"):
            with self.subTest(rule=rule):
                self.assertNotIn(rule, self.text)

    def test_retains_existing_shared_summary_headings(self):
        for heading in (
            "## 言語",
            "## Git",
            "## 学習モード",
            "## 不在の主張",
            "## ワークフロー設計",
            "## タスク管理",
            "## コア原則",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, self.text)

    def test_planning_defers_to_skill_routing(self):
        # ADR 0072: 「必ずPlanモードで始める」は rules/skill-routing.md の基準表とぶつかっていた
        section = self.text.split("## ワークフロー設計", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("必ずPlanモード", section)
        self.assertIn("rules/skill-routing.md", section)
        self.assertIn("plan mode は必須ではない", section)

    def test_session_rules_are_always_loaded(self):
        # 常に効く必要があるruleに paths: を付けると、触るファイルが無い会話で読み込まれない
        for rule in SESSION_RULES:
            if rule in GENERATED_RULES:
                rule = GENERATED_RULES[rule]
            with self.subTest(rule=rule):
                head = (REPO_ROOT / rule).read_text(encoding="utf-8").split("\n", 5)[:5]
                self.assertNotIn("paths:", head)

    def test_code_only_rule_is_path_scoped(self):
        # コードを書くときだけ要る言語の規約は、マッチするファイルを読んだときだけ読み込む
        for rule in ("rules/go-conventions.md", "rules/kotlin-conventions.md"):
            with self.subTest(rule=rule):
                text = (REPO_ROOT / rule).read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\npaths:\n"))

    def test_ecc_coding_style_is_removed(self):
        # 命名の指示が対象言語の半分で誤っていたので削除した（ADR 0061）
        self.assertFalse((REPO_ROOT / "rules/ecc-coding-style.md").exists())
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("ecc-coding-style", readme)

    def test_ecc_assets_are_removed(self):
        # ECC由来の一般論と手順は、今のモデルの既定動作や組み込み機能と重なるので削除した（ADR 0076）。
        # 自前に作り変えた security-reviewer だけを残す
        removed = [f"skills/{name}" for name in ("backend-patterns", "coding-standards")]
        removed += ["rules/ecc-development-workflow.md"]
        for name in ("build-error-resolver", "code-architect", "code-explorer", "code-simplifier",
                     "planner", "refactor-cleaner", "silent-failure-hunter"):
            removed += [f"agents/{name}.md", f"codex/agents/{name}.toml"]
        for path in removed:
            with self.subTest(path=path):
                self.assertFalse((REPO_ROOT / path).exists())
        self.assertTrue((REPO_ROOT / "agents/security-reviewer.md").is_file())

    def test_migrated_commands_are_codex_only(self):
        # Claude Code には commands/ があるので、写しのskillも配ると同じ項目が二重に並ぶ
        manifest = json.loads((REPO_ROOT / "manifests/skills.json").read_text(encoding="utf-8"))
        for name in ("source-command-explain", "source-command-pr-create"):
            with self.subTest(name=name):
                self.assertIn(name, manifest["codex"])
                self.assertNotIn(name, manifest["shared"] + manifest["claude"])

    def test_bug_fix_guidance_defers_to_skill_routing(self):
        # 「自律的に修正する」は、編集の前に止まって手順を提案する skill-routing.md と矛盾していた
        self.assertNotIn("自律的に修正する", self.text)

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

    def test_does_not_reference_invalid_codex_routes(self):
        self.assertNotIn("~/.Codex", self.text)
        self.assertNotIn("/Codex-best-practice", self.text)

    def test_matches_the_planned_document(self):
        self.assertEqual(self.content.decode("utf-8"), EXPECTED_AGENTS)

    def test_stays_below_project_instruction_budget(self):
        self.assertLess(len(self.content), 4096)


class TestLearningStoreDocumentation(unittest.TestCase):
    """新規記録の正本と両ホスト運用が一意に読めることを検査する。"""

    @classmethod
    def setUpClass(cls):
        cls.learning = LEARNING_README.read_text(encoding="utf-8")
        cls.claude = CLAUDE_MD.read_text(encoding="utf-8")
        cls.tasks = (REPO_ROOT / "rules/task-management.md").read_text(
            encoding="utf-8"
        )
        cls.readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    def test_external_store_is_the_new_record_authority(self):
        for marker in ("専用学習store", "新規記録の正本", "読み取り専用"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.learning)
        self.assertNotIn(
            "★ Delta を返したら `learning/entries/` に1エントリ1ファイルで作成",
            self.claude,
        )
        self.assertNotIn(
            "★ Predict の予測と ★ Delta の差分を `learning/entries/` に記録する",
            self.tasks,
        )
        self.assertNotIn(
            "実体は **このリポジトリの `learning/entries/`**",
            self.readme,
        )
        self.assertNotIn("`learning/code/entries/` に記録する", self.readme)

    def test_documentation_covers_both_hosts_and_store_lifecycle(self):
        for marker in (
            "~/.claude/bin/learning-store.py",
            "~/.codex/bin/learning-store.py",
            "init",
            "bind",
            "status",
            "list",
            "record",
            "import",
            "store_id",
            "clone",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.learning)
        self.assertIn("ファイル保存", self.learning)
        self.assertIn("Git commit", self.learning)
        self.assertIn("remote反映", self.learning)

    def test_legacy_hit_rate_is_not_interpreted_as_mastery_or_difficulty(self):
        self.assertNotIn(
            "hit 率が高いのは出題が易しすぎる兆候",
            self.learning,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
