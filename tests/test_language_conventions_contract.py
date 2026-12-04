#!/usr/bin/env python3
"""言語ごとの規約 rule と、出典つき参照資料の対応を検査する（ADR 0061）。

rule はAIがコードを書くときに守る書き方を短く並べる。参照資料は、各項目の出典・対象・理由を持つ。
内容の正しさは一次資料で確かめるもので、ここでは構造だけを固定する。
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REFS = ROOT / "skills" / "code-learning" / "references"

RULES = {
    "go": ROOT / "rules" / "go-conventions.md",
    "kotlin": ROOT / "rules" / "kotlin-conventions.md",
}
REFERENCES = {
    "go": REFS / "go-conventions.md",
    "kotlin": REFS / "kotlin-conventions.md",
}
GLOBS = {
    "go": '"**/*.go"',
    "kotlin": '"**/*.{kt,kts}"',
}
VERSIONS = {
    "go": ("Go 1.27",),
    "kotlin": ("Kotlin 2.1.0", "Ktor 2.3.12", "Kotest 5.9.1"),
}
# 設計書で必ず扱うと決めた話題。項目に入れるか、「## 外した項目」に理由を書く
REQUIRED_TOPICS = {
    "go": ("早期 return", "レシーバ", "interface"),
    "kotlin": ("ルーティング", "モジュール", "設定ファイル"),
}

ID_IN_RULE = re.compile(r"\[([GK]\d{2})\]")
ID_IN_REFERENCE = re.compile(r"^### ([GK]\d{2}) ", re.M)
CONFIRMATIONS = ("原文（source jar）", "原文", "実行", "未確認")
LIBRARY_CHOICES = ("Arrow", "cockroachdb", "testify", "Koin", "Exposed")
MAX_RULE_BODY_LINES = 80


def read(path):
    return path.read_text(encoding="utf-8")


def rule_body(text):
    # frontmatter（先頭の --- から次の --- まで）を除いた本文
    return text.split("\n---\n", 1)[1]


class LanguageConventionsContract(unittest.TestCase):
    def test_rule_is_path_scoped(self):
        for lang, path in RULES.items():
            with self.subTest(lang=lang):
                text = read(path)
                self.assertTrue(text.startswith("---\npaths:\n"))
                frontmatter = text.split("\n---\n", 1)[0]
                self.assertIn(GLOBS[lang], frontmatter)

    def test_rule_defers_to_project(self):
        for lang, path in RULES.items():
            with self.subTest(lang=lang):
                self.assertIn("プロジェクトの規約を優先する", read(path))

    def test_rule_names_reference_for_both_hosts(self):
        for lang, path in RULES.items():
            name = REFERENCES[lang].name
            with self.subTest(lang=lang):
                text = read(path)
                self.assertIn(f"~/.claude/skills/code-learning/references/{name}", text)
                self.assertIn(f"~/.agents/skills/code-learning/references/{name}", text)

    def test_rule_stays_short(self):
        for lang, path in RULES.items():
            with self.subTest(lang=lang):
                lines = rule_body(read(path)).strip().splitlines()
                self.assertLessEqual(len(lines), MAX_RULE_BODY_LINES)

    def test_rule_avoids_library_choices(self):
        for lang, path in RULES.items():
            text = read(path)
            for library in LIBRARY_CHOICES:
                with self.subTest(lang=lang, library=library):
                    self.assertNotIn(library, text)

    def test_rule_ids_match_reference(self):
        for lang, path in RULES.items():
            with self.subTest(lang=lang):
                rule_ids = set(ID_IN_RULE.findall(read(path)))
                ref_ids = set(ID_IN_REFERENCE.findall(read(REFERENCES[lang])))
                self.assertGreaterEqual(len(rule_ids), 1)
                self.assertEqual(rule_ids, ref_ids)

    def test_reference_items_have_fields(self):
        for lang, path in REFERENCES.items():
            items = read(path).split("\n### ")[1:]
            with self.subTest(lang=lang):
                self.assertGreaterEqual(len(items), 1)
            for item in items:
                with self.subTest(lang=lang, item=item.splitlines()[0]):
                    for field in ("- 書き方: ", "- 理由: ", "- 出典: ", "- 対象: ", "- 確認: "):
                        self.assertIn(field, item)
                    self.assertIn("https://", item)
                    confirmation = item.split("- 確認: ", 1)[1]
                    self.assertTrue(confirmation.startswith(CONFIRMATIONS), confirmation[:30])

    def test_reference_pins_versions(self):
        for lang, path in REFERENCES.items():
            text = read(path)
            for version in VERSIONS[lang]:
                with self.subTest(lang=lang, version=version):
                    self.assertIn(version, text)

    def test_required_topics_are_handled(self):
        for lang, path in REFERENCES.items():
            text = read(path)
            for topic in REQUIRED_TOPICS[lang]:
                with self.subTest(lang=lang, topic=topic):
                    self.assertIn(topic, text)


if __name__ == "__main__":
    unittest.main()
