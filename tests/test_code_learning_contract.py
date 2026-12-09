#!/usr/bin/env python3
"""コード学習skillの配布可能な構造を検査する。教育効果は別途実測する。"""

import os
import re
import unittest
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "code-learning" / "SKILL.md"
ROUTER = ROOT / "rules" / "code-learning.md"
OUTPUT_RULE = ROOT / "rules" / "output-formatting.md"
RECORD_SCHEMA = ROOT / "learning" / "code" / "README.md"
HOST_FIXTURE = ROOT / "tests" / "fixtures" / "code-learning-host-probe"
GO_CATALOG = ROOT / "skills" / "code-learning" / "references" / "go-patterns.md"
KOTLIN_CATALOG = ROOT / "skills" / "code-learning" / "references" / "kotlin-patterns.md"
CATALOGS = sorted((ROOT / "skills" / "code-learning" / "references").glob("*-patterns.md"))
# 設計Predictの固定12領域（rules/learning-mode.md の「能力と成長の判定」）
DESIGN_CAPABILITY_IDS = (
    "arch-boundary-dependency", "state-schema-migration", "concurrency-lifecycle",
    "retry-idempotency", "error-failure-isolation", "consistency-transaction",
    "performance-resource-limit", "security-trust-boundary", "observability-detection",
    "rollback-reversibility", "config-compatibility", "testability-verification",
)
CAPABILITY_ID_LINE = re.compile(r"^- 能力ID: `([a-z0-9]+(?:-[a-z0-9]+)+)`$", re.MULTILINE)


class CodeLearningSkillContract(unittest.TestCase):
    def test_skill_has_discoverable_frontmatter(self):
        self.assertTrue(SKILL.is_file(), "共有code-learning skillが存在する")
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("\n---\n", 1)[0]
        self.assertIn("name: code-learning", frontmatter)
        self.assertIn("description: Use when", frontmatter)

    def test_learning_steps_are_in_executable_order(self):
        self.assertTrue(SKILL.is_file(), "共有code-learning skillが存在する")
        text = SKILL.read_text(encoding="utf-8")
        steps = (
            "## 候補選定",
            "## 足場と形式",
            "## 理由を自己説明",
            "## 事実を検証",
            "## フィードバック",
            "## 転移確認",
            "## 学習記録",
        )
        positions = [text.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_skill_keeps_workflow_and_feedback_safety_gates(self):
        text = SKILL.read_text(encoding="utf-8")
        for marker in (
            "生成物、vendored code、lockfile",
            "ボイラープレート",
            "TDDなら失敗するテストより先にproduction実装を書かせない",
            "productionへ教材用の欠陥を仕込む必要がある",
            "最初の依頼に理由質問を同梱しない",
            "検査できなかったことを「問題なし」に畳まない",
            "検証不能なら発火を見送り",
            "ユーザーのスキップを尊重",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        modes = [
            text.index(f"| {mode} |")
            for mode in ("Investigate", "Review", "Modify", "Write", "Read", "Explain")
        ]
        self.assertEqual(modes, sorted(modes))

    def test_router_has_only_activation_responsibilities(self):
        self.assertTrue(ROUTER.is_file(), "コード学習の常時ruleが存在する")
        text = ROUTER.read_text(encoding="utf-8")
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("skills/code-learning/SKILL.md", text)
        self.assertIn("~/.claude/skills/code-learning/SKILL.md", text)
        self.assertIn("~/.agents/skills/code-learning/SKILL.md", text)
        self.assertIn("導入未完了をユーザーへ明示", text)
        self.assertIn("学習なし", common)
        self.assertNotIn("最大2", text)
        self.assertIn("生成物", text)
        self.assertNotIn("paths:", text)
        self.assertLess(len(text), 3000)

    def test_router_gives_direct_store_status_paths_for_both_hosts(self):
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("~/.claude/bin/learning-store.py status", text)
        self.assertIn("~/.codex/bin/learning-store.py status", text)
        self.assertIn("symlink", text)

    def test_router_judges_before_disclosing_findings_in_any_phase(self):
        # 2026-11-12: 調査・説明の応答で、AIが見つけたテストの穴を判定せずに説明した事例への対策
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("調査・説明・レビュー", text)
        self.assertIn("書き出す前", text)
        self.assertIn("「詳しく」", text)
        self.assertIn("判定の代わりにならない", text)

    def test_router_has_no_per_turn_judgment_line(self):
        # 毎ターンの判定の一行と、それを確かめるStopフックは廃止した
        text = ROUTER.read_text(encoding="utf-8")
        for removed in ("### 判定の一行", "コード学習: <能力と対象>", "code-learning-check"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, text)
        self.assertFalse((ROOT / "hooks" / "code-learning-check.py").exists())

    def test_router_prioritizes_explanation_requests_over_learning_events(self):
        # 「詳しく」「説明して」「どう直せば」を学習イベントでブロックしない
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("「詳しく」「説明して」「どう直せば」", text)
        self.assertIn("学習イベントでブロックせず通常の技術的説明・助言を優先する", text)
        for removed in ("開示してよいという許可ではない", "助言を求められても、明示的な引取りではない"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, text)
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("本人が説明や助言を求めたら、保留せずに答える", common)

    def test_router_checks_store_only_when_quizzing_or_recording(self):
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("実際に出題するか記録すると決めたときだけ", text)
        self.assertNotIn("候補を扱う前に保存状態を確かめる", text)

    def test_router_reloads_skill_for_active_learning_event(self):
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("継続中の学習イベント", text)
        self.assertIn("skillを再読", text)
        self.assertIn("明示的な引取り", text)

    def test_completion_report_does_not_reveal_a_learning_answer_early(self):
        text = OUTPUT_RULE.read_text(encoding="utf-8")
        self.assertIn("学習イベントの対象にした判断", text)
        self.assertIn("理由まで回答", text)

    def test_investigate_retry_and_resume_keep_user_ownership(self):
        text = SKILL.read_text(encoding="utf-8")
        for marker in (
            "対象箇所を先に示さない",
            "ヒントが2回に達しても解けなければ",
            "反例または観測差を一つ",
            "本人が選んだ次の行動",
            "完成実装は、本人が引取りを依頼するか、ヒントが2回に達するまで保留",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        self.assertNotIn("真正かつ安全に成立する最初の形式", text)

    def test_resume_saves_one_record_at_completion_without_invented_event_id(self):
        # 途中保存と operation を廃止したので、再開時点では event_id が無い。捏造させず、完了時の1件でCLIに採番させる
        text = SKILL.read_text(encoding="utf-8")
        feedback = text[text.index("## フィードバック"):text.index("## 転移確認")]
        for marker in ("途中結果はstoreへ保存せず会話内で保持し", "完了時に1件のrecordとして保存する",
                       "別recordに分けず", "`id`・`event_id` は省略し、CLIに採番させる",
                       "保存済みのrecordを訂正する場合だけ"):
            with self.subTest(marker=marker):
                self.assertIn(marker, feedback)
        for removed in ("同じevent_id", "未完了だと明記"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, text)

    def test_tool_output_and_ai_tests_are_recorded_as_support(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("tool出力", text)
        self.assertIn("AIが完成させたテスト", text)
        self.assertIn("本人が検証方法を設計した証拠", text)

    def test_predict_does_not_leak_the_overlap_code_answer(self):
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("設計Predictとコード学習が同じ箇所で競合", common)
        self.assertIn("本人が見つけるべき原因箇所や因果の解釈", common)
        self.assertIn("選択と理由の前に示さない", common)

    def test_common_rule_saves_only_finished_records_without_operations(self):
        # 運用記録（operation）は新規に保存せず、CLIを呼ぶのはrecordを保存するときだけにした
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("`kind: operation`）は保存しない", common)
        self.assertIn("一つのイベントとして完了時に1件で記録", common)
        self.assertIn("出題するか記録すると決めたときだけ確認する", common)
        for removed in ("発火・skip・中断・再開をそれぞれ", "OFF中はoperationも作らない", "運用記録は残す"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, common)

    def test_common_rule_fixes_capability_ids(self):
        # 自由文字列の能力IDで再挑戦を追えなくなるのを防ぐため、固定slugから選ばせる
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        for slug in DESIGN_CAPABILITY_IDS:
            with self.subTest(slug=slug):
                self.assertIn(f"`{slug}`", common)
        self.assertIn("新しい自由文字列を作らない", common)
        self.assertIn("`<言語>-<一般的な話題>`", common)
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("`能力ID`", skill)

    def test_capability_growth_requires_scope_and_comparable_contexts(self):
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        for marker in (
            "能力ID",
            "scope",
            "別文脈2回",
            "2回目",
            "ヒントなし",
            "比較不能",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, common)

    def test_record_schema_requires_evidence_and_public_safety(self):
        self.assertTrue(RECORD_SCHEMA.is_file())
        text = RECORD_SCHEMA.read_text(encoding="utf-8")
        for field in (
            "能力",
            "形式",
            "ユーザーが実証",
            "検証方法",
            "転移結果",
            "未解消のgap",
        ):
            with self.subTest(field=field):
                self.assertIn(field, text)
        self.assertIn("抽象化できない場合は保存しない", text)
        self.assertIn("説明・転移回答だけ", text)
        # コード学習の独立成功は言語×形式で数える（ADR 0062）
        self.assertIn("言語×形式", text)
        self.assertIn("別のeventに2件以上", text)
        self.assertIn("自動同期しない", text)

    def test_record_documentation_covers_attempts_support_and_retention(self):
        text = RECORD_SCHEMA.read_text(encoding="utf-8")
        for marker in (
            "Investigate",
            "能力ID",
            "scope",
            "初回結果",
            "再試行",
            "開始契機",
            "支援",
            "完了",
            "中断",
            "operation",
            "習得証拠",
            "7日以上",
            "関連実作業",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        self.assertNotIn(
            "1イベントにつき `learning/code/entries/",
            text,
        )

    def test_host_probe_fixture_has_one_deterministic_external_failure(self):
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "test_worker", "-v"],
            cwd=HOST_FIXTURE,
            text=True,
            capture_output=True,
            check=False,
            # 親のFORCE_COLORを受けると、3.14のunittestが色のエスケープコードで照合文字列を分断する。
            # PYTHON_COLORSはFORCE_COLORより優先される
            env={**os.environ, "PYTHON_COLORS": "0"},
        )

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("test_cancelled_work_does_not_publish_a_late_result", result.stderr)
        self.assertIn("FAILED (failures=1)", result.stderr)
        self.assertNotIn("ERROR", result.stderr)


class ReadFormContract(unittest.TestCase):
    """読解はExplainではなくRead形式で扱い、予測と実行の照合だけを証拠にする（ADR 0052）。"""

    def test_explain_keeps_its_original_definition(self):
        text = SKILL.read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| Explain |"))
        self.assertNotIn("読解", row)
        self.assertNotIn("Explain の第二の発火", text)

    def test_read_section_defines_evidence_hints_and_timing(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("## Read（読解）", text)
        section = text.split("## Read（読解）", 1)[1].split("\n## ", 1)[0]
        for marker in (
            "外れうる予測",
            "使い捨てのコピー",
            "実行で確かめられない",
            "採点の観点",
            "共通方針の上限",
            "手を動かす形式",
            "生成した時点",
            "落ち着いてから",
            "コピーの作成と実行はAIが行い",
            # AIが変更箇所を具体的に指定し、何が起きるかと理由を予測させる
            "「予測できる変更の例」に沿って",
            "具体的な変更を1つ指定し",
            "何が起きるかとその理由",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)
        # 本番コードの意図を伏せる運用と、本人に変える場所を選ばせる出題は廃止した
        for removed in ("伏せた意図", "以降の応答にも完了報告にも書かない", "どこかを一つ変えたら",
                        "変える場所を本人が選ぶ", "1タスク1回"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, section)

    def test_hints_are_capped_at_two_for_every_form(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("## ヒント", text)
        section = text.split("## ヒント\n", 1)[1].split("\n## ", 1)[0]
        for marker in ("全形式", "最大2回", "ヒント1:", "ヒント2:", "Worked Example", "「分からない」"):
            with self.subTest(marker=marker):
                self.assertIn(marker, section)
        self.assertNotIn("段数を決めずに", text)
        self.assertNotIn("固定の再試行回数", text)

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

    def test_feedback_cites_conventions_only_on_difference(self):
        # 出典は書き方が違ったときだけ示し、動く答えは成功に数える（ADR 0061）
        text = SKILL.read_text(encoding="utf-8")
        for marker in ("-conventions.md", "rule の書き方と違ったときだけ", "成功に数える"):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)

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

    def test_catalog_and_generation_check_cover_only_focus_languages(self):
        # カタログを使うReadの候補判定は、重点学習中の言語だけで行う（ADR 0060 の範囲を狭めた）
        router = ROUTER.read_text(encoding="utf-8")
        self.assertIn("重点学習中の言語でのみ行う", router)
        self.assertNotIn("重点学習中かどうかにかかわらず", router)
        self.assertIn("AIが重点学習中の言語のコードを生成したとき", router)
        self.assertNotIn("AIがカタログのある言語のコードを生成したとき", router)
        self.assertNotIn("意図を書く前に止まる", router)
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("重点学習中の言語にパターンカタログ", skill)
        self.assertNotIn("重点学習中かどうかにかかわらず", skill)
        self.assertIn("AIが重点学習中の言語のコードを生成した時点", skill)

    def test_router_points_to_installed_catalog_paths_for_both_hosts(self):
        text = ROUTER.read_text(encoding="utf-8")
        self.assertIn("~/.claude/skills/code-learning/references/", text)
        self.assertIn("~/.agents/skills/code-learning/references/", text)

    def test_common_policy_and_record_contract_name_read(self):
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("Predict、Write、Modify、Review、Investigate、Read", common)
        self.assertIn("Readもこの枠に含める", common)
        self.assertNotIn("Readは別枠", common)
        record = RECORD_SCHEMA.read_text(encoding="utf-8")
        self.assertIn("Investigate、Review、Modify、Write、Read", record)
        self.assertIn("`investigate` / `review` / `modify` / `write` / `read`", record)
        self.assertIn("予測と実行結果の照合", record)


class TestFormsContract(unittest.TestCase):
    """コード学習を言語×形式で数え、ヒント数で伸びを見る契約を固定する（ADR 0062）。"""

    FORMS_REFERENCE = ROOT / "skills" / "code-learning" / "references" / "forms.md"

    def test_forms_reference_defines_success_hints_trace_and_cli(self):
        self.assertTrue(self.FORMS_REFERENCE.is_file(), f"補助資料が見つからない: {self.FORMS_REFERENCE}")
        text = self.FORMS_REFERENCE.read_text(encoding="utf-8")
        for marker in (
            "独立した成功", "前提知識", "トレース", "申し出", "最大2回",
            "learning-store.py forms", "schema_version: 2", "language", "hints",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)

    def test_forms_reference_saves_without_support_negotiation(self):
        # 保存前に支援の一覧を見せて数え直す手順は廃止し、ヒント数だけを示して保存する
        text = self.FORMS_REFERENCE.read_text(encoding="utf-8")
        self.assertNotIn("### 記録の前にユーザーへ見せる", text)
        self.assertNotIn("異論を出したら", text)
        self.assertIn("ヒント数だけを示し、そのまま保存する", text)
        # Readの初回出題で指定した変更は問題文なので、ヒントに数えない
        self.assertIn("Readの最初の依頼で指定した変更箇所・変更内容", text)
        self.assertIn("`hints: 0`", text)

    def test_forms_reference_fixes_hint_counting_unit_and_task_frame(self):
        # 2026-12-04 にユーザーが決めた線引き: 1回の発言で1、開始時の資料・手本の場所は数えない
        text = self.FORMS_REFERENCE.read_text(encoding="utf-8")
        for marker in ("1回の発言", "資料・手本の場所"):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)

    def test_skill_points_to_forms_reference(self):
        self.assertIn("references/forms.md", SKILL.read_text(encoding="utf-8"))

    def test_rule_counts_code_learning_by_language_and_form(self):
        common = (ROOT / "rules" / "learning-mode.md").read_text(encoding="utf-8")
        self.assertIn("言語×形式で数える", common)
        for marker in ("references/forms.md", "ヒント0"):
            with self.subTest(marker=marker):
                self.assertIn(marker, common)

    def test_profile_criterion_counts_forms_including_read(self):
        profile = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Read を含めた3つ以上の形式で独立した成功", profile)
        self.assertNotIn("Review・Investigate で独立した成功が記録された能力が3つ以上", profile)

    def test_record_schema_lists_language_and_hints(self):
        rows = RECORD_SCHEMA.read_text(encoding="utf-8").splitlines()
        for key in ("`language`", "`hints`"):
            with self.subTest(key=key):
                self.assertTrue(any(row.startswith(f"| {key} |") for row in rows))

    def test_shared_forms_documents_have_no_machine_paths(self):
        for path in (SKILL, self.FORMS_REFERENCE):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for forbidden in ("/Users/", "~/garage"):
                with self.subTest(path=path.name, forbidden=forbidden):
                    self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
