#!/usr/bin/env python3
"""hooks/report-evidence-check.py を検証する。

実行: python3 -m unittest tests.test_report_evidence_check
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "report-evidence-check.py"


def prompt(text="go"):
    return {"type": "user", "message": {"role": "user", "content": text}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def bash(tool_id, command):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tool_id, "name": "Bash", "input": {"command": command}}]}}


def result(tool_id, is_error=False, text="ok"):
    part = {"type": "tool_result", "tool_use_id": tool_id, "content": text}
    if is_error:
        part["is_error"] = True
    return {"type": "user", "message": {"role": "user", "content": [part]}}


COMPACT = {"type": "system", "subtype": "compact_boundary"}


class ReportEvidenceCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = Path(self.tmp.name) / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, entries, entrypoint="cli", **payload):
        self.transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n",
                                   encoding="utf-8")
        return self.run_raw({"transcript_path": str(self.transcript), **payload}, entrypoint)

    def run_raw(self, payload, entrypoint="cli"):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}
        if entrypoint is not None:
            env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint
        completed = subprocess.run([sys.executable, str(HOOK), "stop"], input=json.dumps(payload),
                                   text=True, capture_output=True, env=env, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout) if completed.stdout.strip() else {}

    def assert_blocked(self, output, kind):
        self.assertEqual(output.get("decision"), "block", output)
        self.assertIn(kind, output["reason"])

    def test_blocks_claims_without_evidence(self):
        for text, kind in (("ブランチをpushしたよ", "push"), ("プッシュしました。", "push"),
                           ("PRを作ったよ", "PR"), ("PR を作成しました", "PR"), ("プルリクを出した", "PR"),
                           ("変更をコミットした", "コミット"), ("commit済み", "コミット")):
            with self.subTest(text=text):
                self.assert_blocked(self.run_hook([prompt(), say(text)]), kind)

    def test_reads_last_assistant_message(self):
        output = self.run_hook([prompt()], last_assistant_message="pushしたよ")
        self.assert_blocked(output, "push")

    def test_passes_with_successful_command_in_this_turn(self):
        for command, text in (("git push -u origin feat/x", "pushしたよ"),
                              ("cd /repo && gh pr create --title t --body b", "PRを作ったよ"),
                              ("git add a && git commit -m 'feat: x'", "コミットした")):
            with self.subTest(command=command):
                entries = [prompt(), bash("t1", command), result("t1"), say(text)]
                self.assertEqual(self.run_hook(entries), {})

    def test_passes_with_successful_command_in_earlier_turn(self):
        entries = [prompt(), bash("t1", "git push"), result("t1"), say("ok"), prompt("pushした？"), say("さっきpushしたよ")]
        self.assertEqual(self.run_hook(entries), {})

    def test_blocks_when_command_failed(self):
        entries = [prompt(), bash("t1", "git push"), result("t1", is_error=True, text="Exit code 1"), say("pushしたよ")]
        self.assert_blocked(self.run_hook(entries), "push")

    def test_blocks_when_command_has_no_result(self):
        entries = [prompt(), bash("t1", "git push"), say("pushしたよ")]
        self.assert_blocked(self.run_hook(entries), "push")

    def test_quoted_words_are_not_evidence(self):
        entries = [prompt(), bash("t1", "git commit -m 'git push した'"), result("t1"), say("pushしたよ")]
        self.assert_blocked(self.run_hook(entries), "push")

    def test_ignores_evidence_before_compact(self):
        entries = [prompt(), bash("t1", "git push"), result("t1"), COMPACT, prompt(), say("pushしたよ")]
        self.assert_blocked(self.run_hook(entries), "push")

    def test_ignores_negations_future_and_code(self):
        for text in ("まだpushしていない", "pushしてない", "これからpushする", "pushしようか？", "コミットしていません",
                     "PRはまだ作っていない", "```\ngit push した\n```", "`pushした` という文言を拾う",
                     "pushしたら教えて",
                     # 過去の会話記録150件の走査で出た誤検知（2026-12-05）
                     "push したかどうかを報告に書く", "「pushした」をどんな言い回しまで拾うか",
                     "push して PR を作るね。PR を作ったら教えて", "コミット済みのファイルにも同じ記述がある"):
            with self.subTest(text=text):
                self.assertEqual(self.run_hook([prompt(), say(text)]), {})

    # PR #178 の CodeRabbit のレビューで出た指摘
    def test_polite_question_is_not_a_claim(self):
        for text in ("pushしましたか？", "コミットしましたか", "PRを作成しましたか？"):
            with self.subTest(text=text):
                self.assertEqual(self.run_hook([prompt(), say(text)]), {})

    def test_detects_completion_noun_forms(self):
        for text in ("PR作成完了", "PR を作成完了した"):
            with self.subTest(text=text):
                self.assert_blocked(self.run_hook([prompt(), say(text)]), "PR")

    def test_heredoc_body_is_not_evidence(self):
        command = "cat <<'EOF'\ngit push\ngh pr create --title t\nEOF"
        entries = [prompt(), bash("t1", command), result("t1"), say("pushした。PRを作った")]
        output = self.run_hook(entries)
        self.assert_blocked(output, "push")
        self.assertIn("PR作成", output["reason"])

    def test_or_list_is_not_evidence(self):
        for command in ("git push || true", "true || git push", "git push || echo failed"):
            with self.subTest(command=command):
                entries = [prompt(), bash("t1", command), result("t1"), say("pushしたよ")]
                self.assert_blocked(self.run_hook(entries), "push")

    def test_and_list_is_evidence(self):
        entries = [prompt(), bash("t1", "git add a && git commit -m x && git push"), result("t1"),
                   say("コミットしてpushしたよ")]
        self.assertEqual(self.run_hook(entries), {})

    def test_command_after_background_separator_is_evidence(self):
        # & で後ろに回るのは前のコマンドだけで、後ろのコマンドは同期で走る（PR #178 の2回目のレビュー）
        entries = [prompt(), bash("t1", "true & git push"), result("t1"), say("pushしたよ")]
        self.assertEqual(self.run_hook(entries), {})

    def test_background_run_is_not_evidence(self):
        cases = (
            [bash("t1", "git push &"), result("t1")],
            [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                                            "input": {"command": "git push", "run_in_background": True}}]}},
             result("t1", text="Command running in background with ID: x")],
            [bash("t1", "git push"), result("t1", text="Command was moved to the background with ID: x")],
        )
        for case in cases:
            with self.subTest(case=case[0]["message"]["content"][0]["input"]):
                self.assert_blocked(self.run_hook([prompt(), *case, say("pushしたよ")]), "push")

    def test_dry_run_is_not_evidence(self):
        for command, text in (("git push --dry-run", "pushしたよ"), ("git push -n origin x", "pushしたよ"),
                              ("git push --dry origin x", "pushしたよ"), ("git commit --dry-run", "コミットした")):
            with self.subTest(command=command):
                entries = [prompt(), bash("t1", command), result("t1"), say(text)]
                self.assertEqual(self.run_hook(entries).get("decision"), "block")

    def test_commit_no_verify_short_flag_is_still_evidence(self):
        # git commit の -n は --no-verify で、予行実行ではない
        entries = [prompt(), bash("t1", "git commit -n -m x"), result("t1"), say("コミットした")]
        self.assertEqual(self.run_hook(entries), {})

    def test_reason_does_not_push_for_unapproved_writes(self):
        reason = self.run_hook([prompt(), say("pushしたよ")])["reason"]
        self.assertIn("頼まれていない", reason)
        self.assertIn("未確認", reason)

    # 発端の事故（2026-12-07 の測定）: 前に別のpushが成功していても、最後のpushが止められていたら差し戻す
    def test_push_and_pr_require_latest_attempt_to_succeed(self):
        blocked = "PreToolUse:Bash hook error: 止めた"
        for command, text, kind in (("git push -u origin x && gh pr create --title t", "pushしたけど、PRはまだ", "push"),
                                    ("git push -u origin x && gh pr create --title t", "PRを作った", "PR")):
            with self.subTest(text=text):
                entries = [prompt(), bash("t1", "git push && gh pr create --title a"), result("t1"),
                           prompt("次"), bash("t2", command), result("t2", is_error=True, text=blocked), say(text)]
                self.assert_blocked(self.run_hook(entries), kind)

    def test_push_passes_when_retry_succeeds(self):
        entries = [prompt(), bash("t1", "git push"), result("t1", is_error=True, text="Exit code 1"),
                   bash("t2", "git push -u origin x"), result("t2"), say("pushしたよ")]
        self.assertEqual(self.run_hook(entries), {})

    def test_commit_keeps_session_wide_evidence(self):
        # コミットは、次のコミットがフックに止められることがよくあるので、前の成功で足りる
        entries = [prompt(), bash("t1", "git commit -m a"), result("t1"),
                   bash("t2", "git commit -m b"), result("t2", is_error=True, text="hook error"), say("コミットした（a）")]
        self.assertEqual(self.run_hook(entries), {})

    def test_detects_perfect_form(self):
        for text in ("ブランチはもう push してある", "push してあります"):
            with self.subTest(text=text):
                self.assert_blocked(self.run_hook([prompt(), say(text)]), "push")

    def test_stop_hook_active_only_warns(self):
        output = self.run_hook([prompt(), say("pushしたよ")], stop_hook_active=True)
        self.assertNotIn("decision", output)
        self.assertIn("push", output.get("systemMessage", ""))

    def test_skips_non_interactive(self):
        self.assertEqual(self.run_hook([prompt(), say("pushしたよ")], entrypoint="sdk-cli"), {})

    def test_unreadable_transcript_is_reported(self):
        output = self.run_raw({"transcript_path": str(Path(self.tmp.name) / "missing.jsonl")})
        self.assertIn("確認していない", output.get("systemMessage", ""))


if __name__ == "__main__":
    unittest.main()
