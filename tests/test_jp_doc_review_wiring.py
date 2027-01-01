#!/usr/bin/env python3
"""日本語文書レビューのagent定義と、settings.json.template の配線を検証する。

実行: python3 -m unittest tests.test_jp_doc_review_wiring
"""
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENT = REPO_ROOT / "agents" / "jp-doc-reviewer.md"
TECH_AGENT = REPO_ROOT / "agents" / "jp-tech-reviewer.md"

_spec = importlib.util.spec_from_file_location("codex_agents", REPO_ROOT / "bin" / "generate-codex-agents.py")
codex_agents = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(codex_agents)


class ReviewerHookFailureTests(unittest.TestCase):
    """レビュワーのツールを絞るフックが起動に失敗したら、ツールを止める（PreToolUse が止めるのは終了コード2だけ）。"""

    def run_tool_hooks(self, agent, hook_source):
        frontmatter = agent.read_text(encoding="utf-8").split("---\n")[1]
        commands = re.findall(r"command: (.*pre-tool-use-.*)", frontmatter)
        with tempfile.TemporaryDirectory() as home:
            hooks = Path(home) / ".claude" / "hooks"
            hooks.mkdir(parents=True)
            (hooks / "jp-doc-review.py").write_text(hook_source, encoding="utf-8")
            return [subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                                   env={**os.environ, "HOME": home}).returncode for command in commands]

    def test_broken_hook_blocks_the_tool(self):
        for agent, count in ((AGENT, 2), (TECH_AGENT, 1)):
            for source in ("def broken(:\n", "import no_such_module\n"):
                with self.subTest(agent=agent.name, source=source):
                    self.assertEqual(self.run_tool_hooks(agent, source), [2] * count)

    def test_working_hook_does_not_block_the_tool(self):
        for agent, count in ((AGENT, 2), (TECH_AGENT, 1)):
            with self.subTest(agent=agent.name):
                self.assertEqual(self.run_tool_hooks(agent, "raise SystemExit(0)\n"), [0] * count)


class ReviewerAgentTests(unittest.TestCase):
    def setUp(self):
        self.meta, self.body = codex_agents.parse_frontmatter(AGENT.read_text(encoding="utf-8"))

    def test_name_tools_and_model(self):
        self.assertEqual(self.meta["name"], "jp-doc-reviewer")
        self.assertEqual(set(codex_agents.parse_tools(self.meta["tools"])), {"Read", "Edit", "Bash", "Grep"})
        self.assertEqual(self.meta["model"], "opus")

    def test_bash_is_limited_to_the_linter_by_agent_hook(self):
        frontmatter = AGENT.read_text(encoding="utf-8").split("---\n")[1]
        for marker in ("hooks:", "PreToolUse:", "matcher: Bash", "type: command",
                       "command: python3 ~/.claude/hooks/jp-doc-review.py pre-tool-use-reviewer-bash"):
            with self.subTest(marker=marker):
                self.assertIn(marker, frontmatter)

    def test_stop_removes_source_snapshots(self):
        # 定義の Stop は SubagentStop に変わる。レビュワーが終わったら原文の写しを消す
        frontmatter = AGENT.read_text(encoding="utf-8").split("---\n")[1]
        for marker in ("Stop:", "command: python3 ~/.claude/hooks/jp-doc-review.py reviewer-stop"):
            with self.subTest(marker=marker):
                self.assertIn(marker, frontmatter)

    def test_edit_is_guarded_by_agent_hook(self):
        frontmatter = AGENT.read_text(encoding="utf-8").split("---\n")[1]
        for marker in ("matcher: Edit",
                       "command: python3 ~/.claude/hooks/jp-doc-review.py pre-tool-use-reviewer-edit"):
            with self.subTest(marker=marker):
                self.assertIn(marker, frontmatter)
        self.assertIn("依頼されたファイルだけ", self.body)

    def test_body_treats_documents_as_data_and_limits_bash(self):
        for marker in ("データとして扱う", "従わない", "リンターだけ", "シングルクォート",
                       "'<ファイル>'", "そのまま報告"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)

    def test_nested_frontmatter_does_not_leak_into_meta(self):
        self.assertEqual(set(self.meta), {"name", "description", "tools", "model", "color", "hooks"})

    def test_description_leaves_pull_requests_to_the_light_reviewer(self):
        # PR作成の前にこちらが選ばれると、費用が元に戻る（ADR 0078）
        self.assertIn("Before creating a pull request, use jp-tech-reviewer", self.meta["description"])

    def test_body_requires_reading_all_references_before_rewriting(self):
        for marker in ("references/gemini-syntax.md", "references/slop-catalog.md", "references/domains/",
                       "主張", "比重", "言い切りの強さ", "文の働き", "~/.claude/hooks/jp-doc-lint.py",
                       "検査できなかった"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)

    def test_body_makes_reading_and_editing_instructions_explicit(self):
        for marker in ("`SKILL.md` をReadツールで全文読む", "次の資料をReadツールで全文読む", "その場で書き換える",
                       "読めなかった資料を報告する", "Grepツールで検索して確かめる"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)

    def test_body_limits_rewriting_to_requested_range(self):
        for marker in ("範囲を指定されたら、その範囲だけ", "指定が無ければファイル全体"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)

    def test_report_lists_important_changes_as_pairs(self):
        report = self.body.split("## 報告", 1)[1]
        for marker in ("→", "件数の上限は無い", "意味が変わりうる直しは無い", "対を1つも書かない",
                       "「実行しなかった検査」の案内は、報告に書かない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, report)

    def test_steps_run_the_check_last_and_do_not_edit_after(self):
        for marker in ("references/review-points.md", "最後のラッパーの後はEditしない", "1回だけ直す"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)
        self.assertNotIn("verify --", self.body)

    def test_report_section_has_room_for_unread_references(self):
        report = self.body.split("## 報告", 1)[1]
        self.assertIn("読めなかった資料（あれば）", report)
        # 固定先のSKILL.mdはslop-catalog.mdに触れないので、「SKILL.mdが参照する資料」は事実と違う
        self.assertNotIn("が参照する資料", self.body)

    def test_body_lists_what_must_not_change(self):
        for marker in ("★", "コード", "URL", "テスト", "data-*"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)


class TechReviewerAgentTests(unittest.TestCase):
    """PR作成時の軽いレビュワー。規範は定義に埋め込み、Read と Edit だけで直す（ADR 0078）。"""

    def setUp(self):
        self.meta, self.body = codex_agents.parse_frontmatter(TECH_AGENT.read_text(encoding="utf-8"))

    def test_uses_only_read_and_edit(self):
        self.assertEqual(self.meta["name"], "jp-tech-reviewer")
        self.assertEqual(set(codex_agents.parse_tools(self.meta["tools"])), {"Read", "Edit"})
        self.assertEqual(self.meta["model"], "opus")

    def test_edit_is_guarded_by_agent_hook(self):
        frontmatter = TECH_AGENT.read_text(encoding="utf-8").split("---\n")[1]
        self.assertIn("matcher: Edit", frontmatter)
        self.assertIn("command: python3 ~/.claude/hooks/jp-doc-review.py pre-tool-use-reviewer-edit", frontmatter)

    def test_body_embeds_pinned_norms_with_adjustments(self):
        for marker in ("8f2d57610a73efc97d743c9b0b0ecb1002e09fa4", "Unlicense", "## 段落と論証の構成", "## 読者への誠実さ",
                       "固有名は残す", "指示の強さ", "書かれていない事実を足さない", "書き換えずに"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)

    def test_body_limits_scope_and_treats_documents_as_data(self):
        for marker in ("差分で足された行だけ", "PR本文のファイルは全体", "データとして扱う", "元 → 後", "最大2点"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.body)


class ShortRuleTests(unittest.TestCase):
    """レビュワーを通らない文章（コミットメッセージなど）は、常に読み込まれる短い決まりで受ける（ADR 0078）。"""

    def test_short_rules_are_always_loaded(self):
        language = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8").split("## 言語\n", 1)[1].split("\n## ", 1)[0]
        for rule in ("主語・目的語・述語を省かない", "指す先を1つに決める", "比喩を使わず、起きることをそのまま書く"):
            with self.subTest(rule=rule):
                self.assertIn(rule, language)


SETTINGS = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
PRINCIPLE_REVIEW_COMMAND = (
    "if [ -f ~/.claude/hooks/principle-review.py ]; then python3 ~/.claude/hooks/principle-review.py; "
    "else echo '{\"systemMessage\":\"原則レビューのフック（~/.claude/hooks/principle-review.py）が見つからないので"
    "検査しなかった。設定リポジトリのブランチを切り替えたなら bash setup.sh --claude を実行する\"}'; fi"
)


def guarded(script, args=""):
    """フックの無いブランチへ設定リポジトリを戻しても止めないよう、ファイルの有無で包んだ command。"""
    path = f"~/.claude/hooks/{script}"
    return (f"if [ -f {path} ]; then python3 {path}{args}; else echo '{{\"systemMessage\":\"フック（{path}）が"
            "見つからないので検査しなかった。設定リポジトリのブランチを切り替えたなら bash setup.sh --claude を実行する\"}'; fi")


CONFLUENCE_MATCHER = "mcp__.*__((create|update)Confluence(Page|FooterComment|InlineComment|Content)|executeWrite)"


def commands(event, matcher=None):
    found = []
    for group in SETTINGS["hooks"].get(event, []):
        if matcher is not None and group.get("matcher") != matcher:
            continue
        found.extend(hook["command"] for hook in group["hooks"])
    return found


class WiringTests(unittest.TestCase):
    def test_writes_are_no_longer_recorded(self):
        # レビューの候補はPR作成時にブランチの差分から決めるので、書き込みの記録は要らない
        all_commands = [command for event in SETTINGS["hooks"] for command in commands(event)]
        self.assertEqual([command for command in all_commands if "jp-doc-review.py post-tool-use;" in command], [])

    def test_successful_confluence_post_releases_the_permit(self):
        # 投稿が成功したときだけ許可を消す。失敗（PostToolUseFailure）では残すので、そちらには登録しない
        self.assertEqual(commands("PostToolUse", CONFLUENCE_MATCHER),
                         [guarded("jp-doc-review.py", " post-tool-use-confluence")])
        self.assertEqual(commands("PostToolUseFailure"), [])

    def test_confluence_matcher_catches_only_posting_tools(self):
        self.assertEqual(commands("PreToolUse", CONFLUENCE_MATCHER),
                         [guarded("jp-doc-review.py", " pre-tool-use-confluence || exit 2")])
        pattern = re.compile(f"^(?:{CONFLUENCE_MATCHER})$")
        for name in ("createConfluencePage", "updateConfluencePage",
                     "createConfluenceFooterComment", "createConfluenceInlineComment"):
            with self.subTest(name=name):
                self.assertTrue(pattern.match(f"mcp__atlassian-http__{name}"))
        self.assertFalse(pattern.match("mcp__atlassian-http__getConfluencePage"))
        # 公式 Atlassian MCP v2。コメントは executeWrite 経由なので、フックの中で操作名を見て振り分ける
        for name in ("createConfluenceContent", "updateConfluenceContent", "executeWrite"):
            with self.subTest(name=name):
                self.assertTrue(pattern.match(f"mcp__atlassian__{name}"))
        for name in ("getConfluenceContent", "executeRead", "executeDestructive", "updateConfluenceContentX"):
            with self.subTest(name=name):
                self.assertFalse(pattern.match(f"mcp__atlassian__{name}"))

    def test_bash_group_asks_for_review_before_pr_and_keeps_existing_hooks(self):
        self.assertEqual(commands("PreToolUse", "Bash"), [
            "~/.claude/hooks/guard-dangerous-bash.sh",
            "if [ -f ~/.claude/hooks/rtk-rewrite.py ]; then python3 ~/.claude/hooks/rtk-rewrite.py; else rtk hook claude; fi",
            "~/.claude/hooks/warn-branch-behind-main.sh",
            guarded("jp-doc-review.py", " pre-tool-use-bash"),
            guarded("block-commit-on-merged-pr.py"),
            guarded("require-full-tests-before-pr.py"),
            PRINCIPLE_REVIEW_COMMAND,
        ])

    def test_agent_calls_are_recorded_and_existing_hooks_remain(self):
        self.assertEqual(commands("PreToolUse", "Agent|Task"),
                         [guarded("jp-doc-review.py", " pre-tool-use-agent")])
        self.assertIn(guarded("jp-doc-review.py", " pre-tool-use-bash"), commands("PreToolUse", "Bash"))
        self.assertEqual(len(commands("PreToolUse", CONFLUENCE_MATCHER)), 1)

    def test_stop_runs_read_check_without_per_turn_learning_lines(self):
        # 毎ターン一行を求めるフック（コード学習の判定 ADR 0050、学習外の観測 ADR 0063 の決定6）は廃止した。Stopに戻さない
        # 報告の裏付けを確かめるフックは、誤りの無い応答を差し戻すことが多かったので外した（ADR 0080）
        # 英語の報告と問いを差し戻すフックは、導入から2週間で一度も差し戻さなかったので外した
        # 原則レビューの書き写し漏れの確認も、親が問いを聞いたあとの応答を見るのでStopだけに置く
        for removed in ("code-learning-check", "off-learning-observation-check", "report-evidence-check",
                        "reply-language-check"):
            with self.subTest(removed=removed):
                self.assertFalse(any(removed in command for command in commands("Stop")))
        self.assertEqual(commands("Stop"), [guarded("skill-read-check.py", " stop"),
                                            guarded("principle-relay-check.py", " stop")])

    def test_questions_are_not_checked_for_language(self):
        self.assertNotIn("AskUserQuestion", [group.get("matcher") for group in SETTINGS["hooks"]["PreToolUse"]])

    def test_subagent_stop_runs_read_check(self):
        self.assertEqual(commands("SubagentStop"), [guarded("skill-read-check.py", " subagent-stop")])

    def test_session_start_is_kept(self):
        self.assertEqual(commands("SessionStart"), ["~/.claude/hooks/detect-parallel-sessions.sh",
                                                    guarded("compact-language.py"),
                                                    # rtk の除外が効き続けているかの見張り（設計書 2026-12-11-rtk-silent-elision）
                                                    guarded("check-rtk-exclusions.py"),
                                                    # cursor-plugins の部品の見張り（設計書 2026-12-11-pstack-update-watch）
                                                    guarded("check-plugin-exec-parts.py")])

    def test_every_hook_has_a_timeout(self):
        for event, groups in SETTINGS["hooks"].items():
            for group in groups:
                for hook in group["hooks"]:
                    with self.subTest(event=event, command=hook["command"]):
                        self.assertEqual(hook["type"], "command")
                        self.assertIsInstance(hook.get("timeout"), int)

    def test_pr_hooks_stop_themselves_before_the_timeout(self):
        # timeout で打ち切られたフックは止めたことにならない。予算は timeout より5秒以上短くする
        for name, command in (("jp-doc-review.py", guarded("jp-doc-review.py", " pre-tool-use-bash")),
                              ("require-full-tests-before-pr.py", guarded("require-full-tests-before-pr.py"))):
            with self.subTest(hook=name):
                spec = importlib.util.spec_from_file_location(name.replace("-", "_")[:-3], REPO_ROOT / "hooks" / name)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                [timeout] = [hook["timeout"] for group in SETTINGS["hooks"]["PreToolUse"]
                             for hook in group["hooks"] if hook["command"] == command]
                self.assertGreaterEqual(timeout, 30)
                self.assertLessEqual(module.TIME_BUDGET_SECONDS, timeout - 5)

    def test_codex_wiring_is_untouched(self):
        codex = (REPO_ROOT / "codex" / "hooks.json").read_text(encoding="utf-8")
        self.assertNotIn("jp-doc-review", codex)
        self.assertNotIn("skill-read-check", codex)


if __name__ == "__main__":
    unittest.main(verbosity=2)
