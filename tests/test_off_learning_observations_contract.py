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
README = ROOT / "learning" / "README.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class TestRule(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RULE.is_file(), f"{RULE} がありません")
        self.text = read(RULE)

    def test_ends_the_event_without_a_record(self):
        # ずれが無かった回とパスされた回は記録しないので、イベントの終わりを決めておく
        self.assertIn("記録せずにイベントを終える", self.text)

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

    def test_has_criteria(self):
        for phrase in ("案が結果として変わった", "問われずに", "学習イベントの中", "harness が生成した"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_points_to_reference_and_store(self):
        self.assertIn("skills/learning-mode/references/observations.md", self.text)
        self.assertIn("store を引き", self.text)
        self.assertIn("過去の回数を確かめてから指摘", self.text)

    def test_covers_off_mode_without_a_line_check_hook(self):
        # 一行の有無を確かめるStopフックは撤去した。ruleからも参照しない
        self.assertIn("OFF", self.text)
        self.assertNotIn("off-learning-observation-check", self.text)
        self.assertFalse((ROOT / "hooks" / "off-learning-observation-check.py").exists())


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
        # H1（ヒント後に正解）は曖昧なRead出題が生んだ測定ノイズなので手がかりから外した
        self.assertNotIn("H1:", self.text)
        self.assertIn("remote", self.text)
        # project が判定できなくても会話を止めず、汎用ラベルへ寄せる
        self.assertIn('`"work-project"`', self.text)
        self.assertIn("自動フォールバック", self.text)
        self.assertNotIn("本人に聞く。", self.text)
        self.assertIn("CLAUDE_CODE_SESSION_ID", self.text)
        self.assertIn("null", self.text)

    def test_monthly_review_uses_overturn_and_articulate(self):
        self.assertIn("月1回の棚卸し", self.text)
        self.assertIn("`observations --mode overturn` / `articulate`", self.text)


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
