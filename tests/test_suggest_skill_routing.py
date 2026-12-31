#!/usr/bin/env python3
"""hooks/suggest-skill-routing.py を検証する。

実行: python3 -m unittest tests.test_suggest_skill_routing
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "suggest-skill-routing.py"
SUBMIT = "user-prompt-submit"
EXPANSION = "user-prompt-expansion"


def run_hook(event, raw_input, entrypoint=None):
    env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_ENTRYPOINT"}
    if entrypoint is not None:
        env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
    return subprocess.run([sys.executable, str(HOOK), event], input=raw_input, text=True,
                          capture_output=True, check=False, env=env)


def submit(prompt):
    return json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt}, ensure_ascii=False)


def expansion(command_name="pstack:poteto-mode"):
    return json.dumps({"hook_event_name": "UserPromptExpansion", "command_name": command_name,
                       "prompt": f"/{command_name} 直して"}, ensure_ascii=False)


class SuggestSkillRoutingTests(unittest.TestCase):
    def assert_injected(self, event, raw_input, entrypoint=None):
        result = run_hook(event, raw_input, entrypoint)
        self.assertEqual(result.returncode, 0, result.stderr)
        specific = json.loads(result.stdout)["hookSpecificOutput"]
        expected = "UserPromptSubmit" if event == SUBMIT else "UserPromptExpansion"
        self.assertEqual(specific["hookEventName"], expected)
        context = specific["additionalContext"]
        self.assertLessEqual(len(context.splitlines()), 3)
        return context

    def assert_silent(self, event, raw_input, entrypoint=None):
        result = run_hook(event, raw_input, entrypoint)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_submit_injects_context_for_plain_prompt(self):
        context = self.assert_injected(SUBMIT, submit("止まっている、原因は？"))
        for word in ("rules/skill-routing.md", "進め方の提案:", "現在のタスク", "Skill", "編集"):
            with self.subTest(word=word):
                self.assertIn(word, context)

    def test_submit_context_puts_proposal_line_in_response_body(self):
        # 2026-12-09 の受け入れ確認 (a): 提案を AskUserQuestion の問いの中だけに書き、本文の行が出なかった
        context = self.assert_injected(SUBMIT, submit("設計し直したい"))
        self.assertIn("応答の本文", context)

    def test_submit_context_shows_filled_example_line(self):
        # 2026-12-09 の受け入れ確認 (a) 2回目: 書式を明記しても、口調に合わせた文に言い換えて書式の行が出なかった
        context = self.assert_injected(SUBMIT, submit("設計し直したい"))
        self.assertIn("進め方の提案: superpowers brainstorming — ", context)
        self.assertIn("言い換えず", context)

    def test_submit_context_allows_proposal_at_question_start(self):
        # 2026-12-09 の受け入れ確認 (a) 3回目: 見本を足しても、提案は確認の問いの中にしか書かれなかった（ユーザー決定で問いの書き出しも認める）
        context = self.assert_injected(SUBMIT, submit("設計し直したい"))
        self.assertIn("問いの書き出し", context)

    def test_submit_injects_for_path_like_prompts(self):
        # 名前の直後が / のパス、/ 単独、全角の／、空の発言はコマンドではない
        for prompt in ["/tmp/foo/bar を読んで", "/", "／clear", ""]:
            with self.subTest(prompt=prompt):
                self.assert_injected(SUBMIT, submit(prompt))

    def test_submit_silent_for_slash_commands(self):
        for prompt in ["/pstack:poteto-mode 直して", "/clear", "  /rename x", "\n/pstack:poteto-help"]:
            with self.subTest(prompt=prompt):
                self.assert_silent(SUBMIT, submit(prompt))

    def test_submit_silent_for_auto_turn(self):
        # 2026-12-09 の実機確認: バックグラウンドの完了通知で始まるターンの prompt はこの形で始まる
        self.assert_silent(SUBMIT, submit("<task-notification>\n<task-id>abc</task-id>\n</task-notification>"))

    def test_silent_when_non_interactive(self):
        for entrypoint in ["sdk-cli", "sdk-ts"]:
            with self.subTest(entrypoint=entrypoint):
                self.assert_silent(SUBMIT, submit("設計し直したい"), entrypoint)
                self.assert_silent(EXPANSION, expansion(), entrypoint)

    def test_injects_when_entrypoint_unknown_or_unset(self):
        for entrypoint in [None, "cli", "claude-vscode"]:
            with self.subTest(entrypoint=entrypoint):
                self.assert_injected(SUBMIT, submit("設計し直したい"), entrypoint)

    def test_expansion_injects_priority(self):
        for raw in [expansion(), "{}"]:
            with self.subTest(raw=raw):
                context = self.assert_injected(EXPANSION, raw)
                self.assertIn("rules/skill-routing.md", context)
                self.assertIn("完了条件", context)
                self.assertNotIn("進め方の提案:", context)

    def test_expansion_confirms_completion_criteria_before_measuring(self):
        # 2026-12-09 の受け入れ確認 (c): 差し込みは届いたが、止まる時機が書かれておらず、完了条件に触れずに計測を続けた
        context = self.assert_injected(EXPANSION, expansion())
        self.assertIn("計測や編集を始める前", context)
        # 最終レビュー: 無条件だと、明確な依頼（fix-completion-criteria の対象外）や /pstack:poteto-help でも止まる
        self.assertIn("完了条件の対象のタスク", context)
        self.assertIn("読み取りは先にしてよい", context)

    def test_expansion_carries_every_stop_and_go_condition(self):
        # 優先順位の全文は rule に無く、この差し込みだけで届く
        context = self.assert_injected(EXPANSION, expansion())
        for condition in ("優先して止まり", "提案し直す", "回答まで実行しない", "1件ずつ確認", "予想を頼む", "書いてもらう", "戻せる作業", "不可逆な書き込み"):
            with self.subTest(condition=condition):
                self.assertIn(condition, context)

    def test_broken_input_reports_without_blocking(self):
        cases = [(SUBMIT, raw) for raw in ["", "not json", "[]", json.dumps({"prompt": 1}), "{}"]]
        cases += [(EXPANSION, raw) for raw in ["", "not json", "[]"]]
        for event, raw in cases:
            with self.subTest(event=event, raw=raw):
                result = run_hook(event, raw)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertEqual(set(output), {"systemMessage"})
                self.assertIn("差し込まなかった", output["systemMessage"])

    def test_unknown_event_argument_fails_without_blocking(self):
        # UserPromptSubmit で終了コード2を返すと発言が消えるので、使い方の誤りは1で返す
        result = run_hook("stop", submit("こんにちは"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "")


def registered_groups(event_name):
    """settings.json.template で、このフックを呼ぶグループを返す。"""
    settings = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
    return [group for group in settings["hooks"][event_name]
            if any("suggest-skill-routing.py" in hook["command"] for hook in group["hooks"])]


def registered_command(event_name):
    hooks = [hook for group in registered_groups(event_name) for hook in group["hooks"]
             if "suggest-skill-routing.py" in hook["command"]]
    assert len(hooks) == 1, hooks
    return hooks[0]


def expected_command(event):
    # フックの無いブランチへ設定リポジトリを戻しても、発言を止めずに表示して通す。
    # 文言はほかのフックと揃える（tests/test_missing_hook_files.py）
    return (
        f"if [ -f ~/.claude/hooks/suggest-skill-routing.py ]; then python3 ~/.claude/hooks/suggest-skill-routing.py {event}; "
        "else echo '{\"systemMessage\":\"フック（~/.claude/hooks/suggest-skill-routing.py）が見つからないので検査しなかった。"
        "設定リポジトリのブランチを切り替えたなら bash setup.sh --claude を実行する\"}'; fi"
    )


class WiringTests(unittest.TestCase):
    def test_registered_on_user_prompt_submit_without_matcher(self):
        groups = registered_groups("UserPromptSubmit")
        self.assertEqual(len(groups), 1)
        self.assertNotIn("matcher", groups[0])
        hook = registered_command("UserPromptSubmit")
        self.assertEqual((hook["command"], hook["timeout"]), (expected_command(SUBMIT), 10))

    def test_registered_on_pstack_expansion(self):
        # 2026-12-09 の実機確認で、command_name は "pstack:poteto-help" の形だった
        groups = registered_groups("UserPromptExpansion")
        self.assertEqual([group.get("matcher") for group in groups], ["pstack:.*"])
        hook = registered_command("UserPromptExpansion")
        self.assertEqual((hook["command"], hook["timeout"]), (expected_command(EXPANSION), 10))


class MissingHookTests(unittest.TestCase):
    """設定リポジトリをフックの無いブランチへ戻した状態を、一時 HOME で再現する。"""

    def run_registered(self, event_name, home):
        # テンプレートに登録された文字列そのものを走らせる。テスト側の定数を走らせても検証にならない
        command = registered_command(event_name)["command"]
        return subprocess.run(["sh", "-c", command], input=submit("こんにちは"), capture_output=True, text=True,
                              env={**os.environ, "HOME": str(home)})

    def test_missing_hook_file_passes_with_message(self):
        for event_name in ("UserPromptSubmit", "UserPromptExpansion"):
            with self.subTest(event_name=event_name), tempfile.TemporaryDirectory() as home:
                result = self.run_registered(event_name, home)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertIn("見つからない", output["systemMessage"])
                self.assertNotIn("hookSpecificOutput", output)

    def test_present_hook_file_is_run(self):
        for event_name, event in (("UserPromptSubmit", SUBMIT), ("UserPromptExpansion", EXPANSION)):
            with self.subTest(event_name=event_name), tempfile.TemporaryDirectory() as home:
                hooks = Path(home) / ".claude" / "hooks"
                hooks.mkdir(parents=True)
                (hooks / "suggest-skill-routing.py").write_text("import sys\nprint('ran', sys.argv[1])\n",
                                                               encoding="utf-8")
                result = self.run_registered(event_name, home)
                self.assertEqual((result.returncode, result.stdout.strip()), (0, f"ran {event}"))


if __name__ == "__main__":
    unittest.main()
