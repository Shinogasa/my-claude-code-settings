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
KOTLIN_CATALOG = REFS / "kotlin-patterns.md"
CATALOGS = sorted(REFS.glob("*-patterns.md"))
CAPABILITY_ID_LINE = re.compile(r"^- 能力ID: `([a-z0-9]+(?:-[a-z0-9]+)+)`$", re.MULTILINE)


class LanguageCatalogContract(unittest.TestCase):

    def test_every_catalog_uses_reading_fields_and_cites_sources(self):
        # 選定と主張の根拠を項目ごとに辿れるようにする（ADR 0052、ADR 0060）
        self.assertGreaterEqual(len(CATALOGS), 2)
        for catalog in CATALOGS:
            text = catalog.read_text(encoding="utf-8")
            items = text.split("\n### ")[1:]
            with self.subTest(catalog=catalog.name):
                self.assertIn("## 選定の基準", text)
                # 採点は ADR 0073 で退役した。採点の材料に見える語を、欄名と説明に残さない
                for removed in ("採点", "本人に見せない", "出題", "問う範囲"):
                    with self.subTest(catalog=catalog.name, removed=removed):
                        self.assertNotIn(removed, text)
                self.assertGreaterEqual(len(items), 1)
                # 「読む」の場面では、具体的な1か所を変えた結果を聞く（ADR 0086）
                self.assertIn("変えたら何が起きるか", text)
            for item in items:
                with self.subTest(catalog=catalog.name, item=item.splitlines()[0]):
                    for field in ("- 能力ID: ", "- 検出: ", "- 変えて確かめる例: ", "- 読むときの観点: ",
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
