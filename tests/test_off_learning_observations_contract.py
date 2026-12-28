#!/usr/bin/env python3
"""学習外の観測（ADR 0063）の rule・reference・運用文書の契約を検証する。

文字列の契約なので、書いてあることしか確かめない。
"""

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / "rules" / "off-learning-observations.md"
REFERENCE = ROOT / "skills" / "learning-mode" / "references" / "observations.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class TestRule(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RULE.is_file(), f"{RULE} がありません")
        self.text = read(RULE)

    def test_always_loaded_and_short(self):
        self.assertNotIn("paths:", "\n".join(self.text.splitlines()[:5]))
        self.assertLessEqual(len(self.text.splitlines()), 40)

    def test_writes_a_line_only_when_an_observation_occurs(self):
        # 毎ターンの一行の強制は廃止した。該当したときだけ一行を添え、通常ターンは何も出さない
        self.assertIn("学習外の観測: <mode> — <抽象化した要約>", self.text)
        self.assertIn("該当しない通常ターンでは、観測について何も出力しない", self.text)
        self.assertIn("`overturn` / `articulate` / `critiqued` に該当するやり取りが起きたときだけ", self.text)
        for removed in ("学習外の観測: なし", "毎回の応答の末尾", "反射的な"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, self.text)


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


if __name__ == "__main__":
    unittest.main()
