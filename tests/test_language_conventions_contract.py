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


def rule_line(lang, item_id):
    for line in read(RULES[lang]).splitlines():
        if f"[{item_id}]" in line:
            return line
    raise AssertionError(item_id)


def reference_item(lang, item_id):
    return read(REFERENCES[lang]).split(f"\n### {item_id} ", 1)[1].split("\n### ", 1)[0]


class ReviewedItemsContract(unittest.TestCase):
    """最終レビューで、版や原文と食い違っていた項目を固定する（ADR 0061）。"""

    def test_reason_field_does_not_invent_reasons(self):
        # 理由欄は出典が挙げた理由だけを書く。学習では verified_fact として本人に届くので、AIの推測を混ぜない
        for path in REFERENCES.values():
            with self.subTest(path=path.name):
                self.assertIn("出典が理由を挙げていなければ「出典は理由を挙げていない」と書く", read(path))
        for lang, item_id in (("kotlin", "K05"), ("kotlin", "K08"), ("go", "G15")):
            with self.subTest(item=item_id):
                reason = reference_item(lang, item_id).split("- 理由: ", 1)[1]
                self.assertTrue(reason.startswith("出典は理由を挙げていない"), reason[:30])

    def test_k13_warns_config_loaded_modules_need_defaults_in_ktor2(self):
        # Ktor 2.3.12 は設定ファイルで読み込むモジュールに、Application 以外の既定値の無い引数を渡せず、起動時に失敗する
        for text in (rule_line("kotlin", "K13"), reference_item("kotlin", "K13")):
            with self.subTest(text=text[:20]):
                self.assertIn("既定値", text)
        self.assertIn("原文（source jar）", reference_item("kotlin", "K13"))

    def test_k14_is_conditional_on_engine_main(self):
        # ktor.io は embeddedServer とコードでの設定も対等に書いている。選び方に踏み込まない
        self.assertIn("EngineMain", rule_line("kotlin", "K14"))

    def test_k11_cites_a_source_that_mentions_global_scope(self):
        # coroutines-basics の原文に GlobalScope は出てこない
        self.assertIn("GlobalScope", reference_item("kotlin", "K11"))
        self.assertIn("-global-scope", reference_item("kotlin", "K11"))

    def test_items_added_by_final_review_are_in_rules(self):
        # 4基準を満たすのに入っていなかった項目。利用者が追加を決めた（2026-12-04）
        for lang, item_id, word in (
            ("go", "G20", "any"),
            ("go", "G21", "errors.Is"),
            ("go", "G22", "slices.Sorted"),
            ("kotlin", "K16", "runBlocking"),
            ("kotlin", "K17", "CancellationException"),
        ):
            with self.subTest(item=item_id):
                self.assertIn(word, rule_line(lang, item_id))

    def test_items_state_the_exceptions_from_pr_review(self):
        # PR のレビューで、例外の場面で誤ったコードを書かせると分かった項目。条件を rule と参照資料の両方に書く
        for lang, item_id, word in (
            ("go", "G16", "既存の変数"),  # 1.22 で新しくなるのは、ループが宣言した変数だけ
            ("go", "G22", "SortedFunc"),  # Sorted は cmp.Ordered のキーにしか使えない
            ("go", "G17", "Cleanup"),  # t.Context() は Cleanup の関数が呼ばれる直前に取り消される
            ("go", "G19", "error を実装"),  # AsType[E error] は error を実装する型だけ
            ("kotlin", "K04", "Java"),  # Java の関数には名前付き引数を使えない
            ("kotlin", "K10", "enum"),  # メンバーを持つ enum には区切りのセミコロンが要る
        ):
            for text in (rule_line(lang, item_id), reference_item(lang, item_id)):
                with self.subTest(item=item_id, text=text[:15]):
                    self.assertIn(word, text)

    def test_g15_does_not_forbid_loops(self):
        # リリースノートは新しい関数を告げているだけで、ループより優先せよとは言っていない
        for text in (rule_line("go", "G15"), reference_item("go", "G15")):
            with self.subTest(text=text[:20]):
                self.assertNotIn("ループを書かない", text)
                self.assertNotIn("ループより優先", text)


if __name__ == "__main__":
    unittest.main()
