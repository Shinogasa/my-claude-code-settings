#!/usr/bin/env python3
"""hooks/principle-relay-check.py を検証する。

実行: python3 -m unittest tests.test_principle_relay_check
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "principle-relay-check.py"
LINES = (
    "- 決着済みとして外した問い: なし\n"
    "- ほかに引っかかった原則: なし\n"
    "- 照らし合わせた原則: P03a, P17a\n"
    "- not_applicable で外した原則: なし\n"
)


def prompt(text="コミットして"):
    return {"type": "user", "message": {"role": "user", "content": text}}


def ask(*headers):
    questions = [{"header": header, "question": "q", "options": []} for header in headers]
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "AskUserQuestion", "input": {"questions": questions}}]}}


def answer():
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "x", "content": "answered"}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class PrincipleRelayCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = Path(self.tmp.name) / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, entries, **payload):
        self.transcript.write_text("\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries) + "\n",
                                   encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(HOOK), "stop"],
            input=json.dumps({"transcript_path": str(self.transcript), **payload}),
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def test_blocks_when_lines_are_missing_after_principle_questions(self):
        entries = [prompt(), ask("Q1 P03a", "Q2 P17a"), answer(), say("答えに合わせて直したよ。\n- 照らし合わせた原則: P03a")]
        output = self.run_hook(entries)
        self.assertEqual(output.get("decision"), "block")
        for label in ("決着済みとして外した問い:", "ほかに引っかかった原則:", "not_applicable で外した原則:"):
            self.assertIn(label, output["reason"])
        self.assertNotIn("照らし合わせた原則:、", output["reason"])

    def test_passes_when_all_lines_are_written(self):
        entries = [prompt(), ask("Q1 P03a"), answer(), say("直したよ。\n" + LINES)]
        self.assertEqual(self.run_hook(entries), {})

    def test_labels_mentioned_inside_a_sentence_do_not_count(self):
        # 見出しを文中で並べただけの応答を通さない（PR #169 CodeRabbit）
        sentence = ("決着済みとして外した問い:、ほかに引っかかった原則:、照らし合わせた原則:、"
                    "not_applicable で外した原則: は省略しました。")
        entries = [prompt(), ask("Q1 P03a"), answer(), say(sentence)]
        self.assertEqual(self.run_hook(entries).get("decision"), "block")

    def test_lines_in_last_assistant_message_count_before_transcript_is_written(self):
        entries = [prompt(), ask("Q1 P03a"), answer()]
        self.assertEqual(self.run_hook(entries, last_assistant_message=LINES), {})

    def test_lines_written_before_the_question_do_not_count(self):
        entries = [prompt(), say(LINES), ask("Q1 P03a"), answer(), say("直したよ。")]
        self.assertEqual(self.run_hook(entries).get("decision"), "block")

    def test_ignores_other_questions(self):
        entries = [prompt(), ask("確かめ方", "Q1 方針"), answer(), say("了解")]
        self.assertEqual(self.run_hook(entries), {})

    def test_ignores_turns_without_questions(self):
        self.assertEqual(self.run_hook([prompt(), say("ok")]), {})

    def test_questions_from_an_earlier_turn_do_not_count(self):
        entries = [prompt(), ask("Q1 P03a"), answer(), say(LINES), prompt("次"), say("ok")]
        self.assertEqual(self.run_hook(entries), {})

    def test_does_not_block_twice(self):
        entries = [prompt(), ask("Q1 P03a"), answer(), say("直したよ。")]
        output = self.run_hook(entries, stop_hook_active=True)
        self.assertNotIn("decision", output)
        self.assertIn("原則レビューの確認", output.get("systemMessage", ""))

    def test_unreadable_transcript_is_reported_not_silently_passed(self):
        output = self.run_hook([], transcript_path=str(Path(self.tmp.name) / "missing.jsonl"))
        self.assertNotIn("decision", output)
        self.assertIn("確認していない", output.get("systemMessage", ""))


class WiringTests(unittest.TestCase):
    def test_registered_as_stop_hook(self):
        template = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
        commands = [hook.get("command", "") for group in template["hooks"]["Stop"] for hook in group["hooks"]]
        self.assertTrue(any("principle-relay-check.py stop" in command for command in commands), commands)

    def test_reviewer_always_writes_other_principles_line(self):
        body = (REPO_ROOT / "agents" / "principle-reviewer.md").read_text(encoding="utf-8")
        self.assertIn("4件目以降が無くても「なし」と書く", body)

    def test_parent_always_writes_dropped_questions_line(self):
        hook = (REPO_ROOT / "hooks" / "principle-review.py").read_text(encoding="utf-8")
        self.assertIn("外した問いが無くても「決着済みとして外した問い: なし」と書く", hook)


if __name__ == "__main__":
    unittest.main()
