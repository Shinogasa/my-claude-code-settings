#!/usr/bin/env python3
"""学習外の観測（ADR 0063）の rule・reference・運用文書の契約を検証する。

文字列の契約なので、書いてあることしか確かめない。
"""

import importlib.util
import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / "rules" / "off-learning-observations.md"
REFERENCE = ROOT / "skills" / "learning-mode" / "references" / "observations.md"
README = ROOT / "learning" / "README.md"
HOOK = ROOT / "hooks" / "off-learning-observation-check.py"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class TestRule(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RULE.is_file(), f"{RULE} がありません")
        self.text = read(RULE)

    def test_always_loaded_and_short(self):
        self.assertNotIn("paths:", "\n".join(self.text.splitlines()[:5]))
        self.assertLessEqual(len(self.text.splitlines()), 40)

    def test_has_both_line_formats(self):
        self.assertIn("学習外の観測: <mode> — <抽象化した要約>", self.text)
        self.assertIn("学習外の観測: なし", self.text)

    def test_has_criteria(self):
        for phrase in ("案が結果として変わった", "問われずに", "学習イベントの中", "harness が生成した"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_points_to_reference_and_store(self):
        self.assertIn("skills/learning-mode/references/observations.md", self.text)
        self.assertIn("store を引き", self.text)
        self.assertIn("過去の回数を確かめてから指摘", self.text)

    def test_example_lines_pass_the_hook_pattern(self):
        """ruleに書いた例の一行が、フックの正規表現を通る（プレースホルダは実値に置き換えて照合する）。"""
        spec = importlib.util.spec_from_file_location("off_observation_hook", HOOK)
        hook = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(HOOK.parent))
        try:
            spec.loader.exec_module(hook)
        finally:
            sys.path.remove(str(HOOK.parent))
        lines = re.findall(r"`(学習外の観測: [^`]+)`", self.text)
        self.assertGreaterEqual(len(lines), 2, lines)
        for line in lines:
            concrete = line.replace("<mode>", "overturn").replace("<抽象化した要約>", "案が変わった")
            with self.subTest(line=line):
                self.assertTrue(hook.OBSERVATION_LINE.search(concrete), concrete)

    def test_covers_off_mode_and_hosts(self):
        self.assertIn("OFF", self.text)
        self.assertIn("hooks/off-learning-observation-check.py", self.text)
        self.assertIn("Codex", self.text)
        self.assertIn("確かめるフックが無い", self.text)


class TestReference(unittest.TestCase):
    def setUp(self):
        self.assertTrue(REFERENCE.is_file(), f"{REFERENCE} がありません")
        self.text = read(REFERENCE)

    def test_body_headings_and_frontmatter_fields(self):
        for h in ("## 本人の発言", "## 覆されたAIの案", "## 本人の基準", "## AIの穴"):
            with self.subTest(h=h):
                self.assertIn(h, self.text)
        for f in ("verdict", "work_type", "layer", "project", "session_id", "supersedes"):
            with self.subTest(f=f):
                self.assertIn(f, self.text)

    def test_lists_every_schema_enum_value(self):
        sys.path.insert(0, str(ROOT / "bin"))
        try:
            from learning_store import schema
        finally:
            sys.path.remove(str(ROOT / "bin"))
        for name in ("OBSERVATION_MODES", "VERDICTS", "WORK_TYPES", "LAYERS"):
            for value in getattr(schema, name):
                with self.subTest(enum=name, value=value):
                    self.assertIn(f"`{value}`", self.text)

    def test_cli_and_abstraction(self):
        self.assertIn("learning-store.py observations --mode critiqued", self.text)
        self.assertIn("record --input", self.text)
        # 訂正で event_id を省略すると新しい event になり、supersedes の検査で拒否される
        self.assertIn("訂正元の `event_id` を写す", self.text)
        self.assertIn("SKILL.md", self.text)
        self.assertIn("抽象化ルール", self.text)

    def test_cues_project_and_session(self):
        self.assertIn("AI のおすすめに理由を書かずに乗る", self.text)
        self.assertIn("H3", self.text)
        self.assertIn("remote", self.text)
        self.assertIn("本人に聞", self.text)
        self.assertIn("CLAUDE_CODE_SESSION_ID", self.text)
        self.assertIn("null", self.text)


class TestThreshold(unittest.TestCase):
    def test_critiqued_threshold_is_behavioral(self):
        text = read(REFERENCE)
        self.assertIn("この session の中で2回目以上", text)
        self.assertIn("同種が1件以上", text)
        self.assertIn("1回目は指摘せず、何も記録しない", text)
        self.assertNotIn("心に留め", text)
        self.assertIn("半分ずれ", text)


class TestReadme(unittest.TestCase):
    def test_documents_observation(self):
        text = read(README)
        for phrase in ("observation", "棚卸し", "元の jsonl", "observations"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_usage_examples_run_in_bash(self):
        # コードブロックの `[--mode a|b]` は bash でパイプになる（PR #176 のレビュー）
        self.assertNotIn("[--mode", read(README))


if __name__ == "__main__":
    unittest.main()
