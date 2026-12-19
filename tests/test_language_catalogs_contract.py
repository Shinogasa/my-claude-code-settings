#!/usr/bin/env python3
"""言語のパターンカタログの構造を検査する。

コード学習のskillは ADR 0073 で退役した。カタログは、予想とのずれを補足するときの材料として
skills/learning-mode/references/ に残す。内容の正しさは一次資料と tools/catalog-verify で確かめる。
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REFS = ROOT / "skills" / "learning-mode" / "references"
GO_CATALOG = REFS / "go-patterns.md"
KOTLIN_CATALOG = REFS / "kotlin-patterns.md"
CATALOGS = sorted(REFS.glob("*-patterns.md"))
CAPABILITY_ID_LINE = re.compile(r"^- 能力ID: `([a-z0-9]+(?:-[a-z0-9]+)+)`$", re.MULTILINE)


class LanguageCatalogContract(unittest.TestCase):
    def test_go_catalog_hides_grading_points_and_drops_style_items(self):
        text = GO_CATALOG.read_text(encoding="utf-8")
        self.assertIn("採点の観点", text)
        self.assertIn("回答の前には本人に見せない", text)
        self.assertNotIn("問う範囲", text)
        for removed in ("早期 return", "レシーバと命名", "interface の置き場所"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, text)
        for added in ("予測できる変更", "goleak", "WithContext", "Go 1.22"):
            with self.subTest(added=added):
                self.assertIn(added, text)

    def test_every_catalog_hides_grading_and_cites_sources(self):
        # 選定と主張の根拠を項目ごとに辿れるようにする（ADR 0052、ADR 0060）
        self.assertGreaterEqual(len(CATALOGS), 2)
        for catalog in CATALOGS:
            text = catalog.read_text(encoding="utf-8")
            items = text.split("\n### ")[1:]
            with self.subTest(catalog=catalog.name):
                self.assertIn("## 選定の基準", text)
                self.assertIn("採点の観点", text)
                self.assertIn("本人に見せない", text)
                self.assertNotIn("問う範囲", text)
                # 予測できる変更の例は、出題時にAIが変更を指定するために使う
                self.assertNotIn("「予測できる変更の例」と「採点の観点」は本人に見せない", text)
                self.assertIn("具体的な変更箇所・変更内容を1つ指定するために使う", text)
                self.assertGreaterEqual(len(items), 1)
            for item in items:
                with self.subTest(catalog=catalog.name, item=item.splitlines()[0]):
                    for field in ("- 能力ID: ", "- 検出: ", "- 予測できる変更の例: ", "- 採点の観点: ",
                                  "- 検証: ", "- 出典: ", "- 確認: "):
                        self.assertIn(field, item)
                    self.assertIn("https://", item)

    def test_every_catalog_item_has_a_unique_fixed_capability_id(self):
        # 能力IDは `<言語>-<話題>` の固定slugで、カタログをまたいで重複しない
        seen = {}
        for catalog in CATALOGS:
            text = catalog.read_text(encoding="utf-8")
            prefix = catalog.name.split("-patterns.md")[0] + "-"
            for item in text.split("\n### ")[1:]:
                heading = item.splitlines()[0]
                ids = CAPABILITY_ID_LINE.findall(item)
                with self.subTest(catalog=catalog.name, item=heading):
                    self.assertEqual(len(ids), 1, ids)
                    self.assertTrue(ids[0].startswith(prefix), ids[0])
                    self.assertNotIn(ids[0], seen, f"{ids[0]} は {seen.get(ids[0])} と重複")
                    seen[ids[0]] = heading
        for example in ("go-goroutine-lifetime", "go-channel-close-buffer", "go-error-wrap",
                        "kotlin-cancellation-swallow"):
            with self.subTest(example=example):
                self.assertIn(example, seen)

    def test_go_catalog_points_style_items_to_rules_not_linter(self):
        # 慣例寄りの書き方は lint ではなく言語の規約 rule で扱う（ADR 0060、ADR 0061）
        text = GO_CATALOG.read_text(encoding="utf-8")
        self.assertNotIn("linter の指摘で扱う", text)
        self.assertIn("go-conventions", text)

    def test_kotlin_catalog_pins_versions_and_excludes_out_of_scope_libraries(self):
        text = KOTLIN_CATALOG.read_text(encoding="utf-8")
        for marker in ("Kotlin 2.1.0", "Ktor 2.3.12"):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        headings = [line for line in text.splitlines() if line.startswith("#")]
        for excluded in ("Arrow", "Koin", "Exposed"):
            with self.subTest(excluded=excluded):
                self.assertFalse(any(excluded in h for h in headings))

    def test_kotlin_catalog_items_name_existing_verification_tests(self):
        # 「実行」の裏付けを再現できるようにする（原則レビュー P07a）
        text = KOTLIN_CATALOG.read_text(encoding="utf-8")
        for item in text.split("\n### ")[1:]:
            verify = next(l for l in item.splitlines() if l.startswith("- 検証: "))
            paths = re.findall(r"`(tools/catalog-verify/kotlin/[^`]+Test\.kt)`", verify)
            with self.subTest(item=item.splitlines()[0]):
                self.assertTrue(paths)
                for path in paths:
                    self.assertTrue((ROOT / path).is_file(), path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
