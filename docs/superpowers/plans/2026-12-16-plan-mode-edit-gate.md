# plan mode を、編集を止めたい段階で使う任意の道具にする Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `CLAUDE.md` の「必ずPlanモードで始める」をやめ、plan mode の使いどころを `rules/skill-routing.md` に一本化する。

**Architecture:** plan mode は手順ではなく、ファイルツールでの編集を Claude Code 本体が止める権限モードとして扱う。使うかどうかは「編集を止めておきたい段階か」で決め、手順の種類では決めない。`CLAUDE.md` には参照の1行だけを置き、中身は rule に書く。判断の理由と却下した案は ADR 0072 に残す。

**Tech Stack:** Markdown の rule と ADR。テストは Python unittest の文字列の契約（`bash tests/run.sh`）。

**Spec:** 設計書は無い。要件は次の Global Constraints がすべてで、2026-12-16 の会話でユーザーが決めた（完了条件は未追跡の `tasks/todo/plan-mode-edit-gate.md`）。

## Global Constraints

- plan mode は必須にしない。使ってよいのは「編集を止めておきたい段階」で、手順の種類では決めない（2026-12-16 ユーザー決定。原則レビュー Q1 で、1つの場面に限らず基準で広げると決めた）
- 「編集を止めておきたい段階」は、依頼が編集を含まない段階（調査・説明だけ、変更しないレビュー、知らないコードの探索）と、編集を含む依頼の編集の前の段階（原因が未特定の不具合の調査、手順の採否待ち）（2026-12-16 ユーザー決定）
- plan mode には、ユーザーが切り替えて入っても、エージェントが入ってもよい（2026-12-16 ユーザー決定）
- 原因が分かったり手順を提案したりしても、採否が決まるまで plan mode を抜けない（2026-12-16 ユーザー決定）
- ファイルを書く段階に入るときは、plan mode を抜けてから始める。採用した手順（brainstorming・writing-plans・pstack）、完了条件のファイル（`tasks/todo/`）、手順を使わない修正のどれも、plan mode の中では書けないため。抜けるときは、次にやることを計画として承認に出す（2026-12-16 ユーザー決定）
- この用途で plan mode に入るときは、superpowers 7.0.2 の `using-superpowers` にある「Before entering plan mode: if you haven't already brainstormed, invoke the brainstorming skill first.」より rule を優先する（2026-12-16 ユーザー決定）
- Codex では plan mode を使わず、基準表の行のとおり読み取りだけで調べる。Codex に plan mode に当たる機能があるかは確かめていない（2026-12-16 ユーザー決定）
- `CLAUDE.md:114` の `/rename` の例外（plan 承認時の自動タイトル）は変えない。plan mode は任意の道具として残るため
- ADR 0070 と `docs/superpowers/specs/2026-12-09-skill-routing-suggest-design.md` は書き換えない。ADR 0072 から参照するだけ
- 見直す条件: plan mode の表示や設計が合わなければ、排除を検討する（2026-12-16 ユーザー決定）
- `rules/skill-routing.md` は200行未満のまま（既存の `test_rule_is_always_on_and_under_official_size_target`）
- テストは対象のファイルの既存のテストクラスに足す（`rules/design-docs.md`）。指摘ごとのクラスは作らない
- コミットは TDD の段階ごとに、メッセージへ段階と証拠を書く。Conventional Commits の形式

## Review Focus

1. 原因が未特定の不具合で plan mode に入ろうとすると、`using-superpowers` が brainstorming に寄せる。rule の優先の一文が無いと、調査が設計の手順に変わってしまう → Task 1 `test_rule_overrides_brainstorm_before_plan_mode`
2. Codex も同じ rule を読む。plan mode は Claude Code の機能なので、Codex で何をするかが書いていないと、無い機能を探す → Task 1 `test_rule_keeps_codex_on_read_only_investigation`
3. ファイルを書く段階（採用した手順、完了条件のファイル）に入っても plan mode に居続けると、書けずに止まる → Task 1 `test_rule_exits_plan_mode_before_writing`
4. `CLAUDE.md` の古い行が残ると、基準表と「最初にやること」がまたぶつかる → Task 2 `test_planning_defers_to_skill_routing`
5. 並列セッションが先に ADR 0072 を使うと、番号が重なる → Task 3 Step 1 で origin/main の最新の番号を確かめる

---

### Task 1: rule に plan mode の使いどころを足す

**Files:**
- Modify: `rules/skill-routing.md`（「提案の出し方と受け方」の節の前に、新しい節を足す）
- Test: `tests/test_skill_routing_contract.py`（`TestSkillRoutingRule` に足す）

**Interfaces:**
- Produces: 見出し `## plan mode の使いどころ（Claude Code）`。Task 2 の `CLAUDE.md` がこの rule を参照する

- [ ] **Step 1: 失敗するテストを書く**

```python
    def test_rule_scopes_plan_mode_to_edit_gate(self):
        # ADR 0072: plan mode は手順ではなく、編集を止める権限モード。必須にせず、編集を止めておきたい段階で使う
        self.assertIn("## plan mode の使いどころ（Claude Code）", self.rule)
        self.assertIn("編集を止めておきたい段階で使ってよい", self.rule)
        self.assertIn("必須ではない", self.rule)
        self.assertIn("ADR 0072", self.rule)
        for stage in ("調査・説明だけ", "変更しないレビュー", "知らないコードの探索",
                      "原因が未特定の不具合の調査", "手順の採否待ち"):
            with self.subTest(stage=stage):
                self.assertIn(stage, self.rule)

    def test_rule_exits_plan_mode_before_writing(self):
        # plan mode の中では、設計書・計画・完了条件のファイル・コードを書けない
        self.assertIn("plan mode を抜けてから始める", self.rule)
        self.assertIn("`tasks/todo/`", self.rule)
        self.assertIn("採否が決まるまで plan mode を抜けない", self.rule)

    def test_rule_overrides_brainstorm_before_plan_mode(self):
        # using-superpowers 7.0.2 は plan mode の前に brainstorming を求める
        self.assertIn("「plan mode の前に brainstorming」", self.rule)
        self.assertIn("この節を優先する", self.rule)

    def test_rule_keeps_codex_on_read_only_investigation(self):
        self.assertIn("Codex では使わない", self.rule)
```

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract -v`
Expected: 新しい4件が FAIL（`AssertionError: '## plan mode の使いどころ（Claude Code）' not found` など）、既存の15件は PASS

- [ ] **Step 3: RED をコミットする**

```bash
git add tests/test_skill_routing_contract.py
git commit -m "test(rules): plan mode を編集を止める任意の道具として書く契約を足す（RED）"
```

本文に、失敗した4件のテスト名を書く。

- [ ] **Step 4: rule に節を足す**

「## 提案の出し方と受け方」の直前に、次をそのまま足す。

```markdown
## plan mode の使いどころ（Claude Code）

plan mode は手順ではなく、ファイルツールでの編集を Claude Code 本体が止める権限モードである。
編集を止めておきたい段階で使ってよい。必須ではなく、手順の種類では決めない。設計の経緯は ADR 0072。

- 編集を止めておきたい段階は、依頼が編集を含まない段階（調査・説明だけ、変更しないレビュー、知らないコードの探索）と、
  編集を含む依頼の編集の前の段階（原因が未特定の不具合の調査、手順の採否待ち）である。ユーザーが切り替えても、エージェントが入ってもよい
- 原因が分かったり手順を提案したりしても、採否が決まるまで plan mode を抜けない
- ファイルを書く段階は、plan mode を抜けてから始める。採用した手順（brainstorming・writing-plans・pstack）、完了条件のファイル（`tasks/todo/`）、
  手順を使わない修正のどれも、plan mode の中では書けない。抜けるときは、次にやることを計画として承認に出す
- この用途で plan mode に入るときは、`using-superpowers` の「plan mode の前に brainstorming」より、この節を優先する
- Codex では使わない（plan mode に当たる機能の有無は確かめていない）。基準表の行のとおり、読み取りだけで調べる
```

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract -v`
Expected: 19件すべて PASS

- [ ] **Step 6: GREEN をコミットする**

```bash
git add rules/skill-routing.md
git commit -m "feat(rules): plan mode を、編集を止めたい段階で使う任意の道具として書く（GREEN）"
```

本文に、通った4件のテスト名と全19件の結果を書く。

### Task 2: CLAUDE.md の「必ずPlanモード」を参照の1行に置き換える

**Files:**
- Modify: `CLAUDE.md:159`
- Test: `tests/test_instruction_graph.py`（`TestSharedInstructionIndex` に足す）

**Interfaces:**
- Consumes: Task 1 の `rules/skill-routing.md` の節

- [ ] **Step 1: 失敗するテストを書く**

```python
    def test_planning_defers_to_skill_routing(self):
        # ADR 0072: 「必ずPlanモードで始める」は rules/skill-routing.md の基準表とぶつかっていた
        section = self.text.split("## ワークフロー設計", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("必ずPlanモード", section)
        self.assertIn("rules/skill-routing.md", section)
        self.assertIn("plan mode は必須ではない", section)
```

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_instruction_graph -v`
Expected: `test_planning_defers_to_skill_routing` が FAIL（`'必ずPlanモード' unexpectedly found`）、ほかは PASS

- [ ] **Step 3: RED をコミットする**

```bash
git add tests/test_instruction_graph.py
git commit -m "test(claude-md): 計画の手順を skill-routing に任せる契約を足す（RED）"
```

- [ ] **Step 4: `CLAUDE.md:159` を置き換える**

置き換え後の行（そのまま）:

```markdown
- **計画**: 依頼の種類に応じた進め方（brainstorming・writing-plans・pstack）と plan mode の使いどころは `rules/skill-routing.md` に従う。plan mode は必須ではない
```

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_instruction_graph -v`
Expected: すべて PASS

- [ ] **Step 6: GREEN をコミットする**

```bash
git add CLAUDE.md
git commit -m "docs(claude-md): 「必ずPlanモードで始める」をやめ、計画の手順を skill-routing に任せる（GREEN）"
```

### Task 3: ADR 0072 を書く

**Files:**
- Create: `docs/adr/0072-plan-mode-as-edit-gate.md`
- Modify: `docs/adr/README.md`（一覧の末尾に1行）

- [ ] **Step 1: 番号を確かめる**

Run: `git fetch -q origin main && git ls-tree --name-only origin/main docs/adr/ | sort | tail -2`
Expected: 最大が `0071-spec-outside-reader.md`。0072 以上があれば、空いている次の番号を使い、Task 1・2 の `ADR 0072` の文字列もその番号に直す

- [ ] **Step 2: ADR を書く**

`docs/adr/README.md` の書式で書く。各節に入れるもの:
- 背景: `CLAUDE.md:159` と `rules/skill-routing.md` の基準表が同じ依頼に当たり、順番が決まっていなかった。plan mode の中では設計書・計画・`tasks/todo` の完了条件を書けない。`using-superpowers` の一文。公式 permission-modes の記述（ファイルツールの編集は通常止まるが、シェルコマンドはファイルを変えうる。auto mode では分類器が審査する）。公式 best-practices（2026-12-15 取得）は plan mode を勧めておらず、インタビュー → `SPEC.md` → 新しいセッションで実装、を勧めている。測定値は無い
- 決定: Global Constraints の1〜7行目と、`CLAUDE.md` は参照の1行だけにすること。各項目にユーザー決定の印を付ける（2026-12-16。原則レビューの Q1・Q2 の回答を含む）
- 検討した代替案: 必須のまま残す / 使ってよい場面を原因が未特定の不具合の調査の1つに限る（原則レビュー Q1 で、ユーザーが基準で広げると決めた）/ 採用した手順の種類で区切る（会話でユーザーが区分を問い、AI が撤回した。pstack は計画の手順ではなく、plan mode とは層が違う）/ 完全にやめる（ユーザーがまず運用してから判断するとした）/ superpowers v4.3.0 のように plan mode を迂回させる / 基準表を `CLAUDE.md` に写す（182行で200行の目安に近く、二重管理になる）
- 結果: 運用で確かめる点（原因の調査で再現にビルドやテストを回すとき、分類器がどこまで通すか。承認画面の手間）。見直す条件。Codex では使わない
- 根拠: 公式 permission-modes・best-practices・tools-reference（2026-12-15〜16 取得）、superpowers 7.0.2 の `using-superpowers/SKILL.md` と `RELEASE-NOTES.md`（v4.3.0）、pstack 0.15.51 の `README.md`、ADR 0070

- [ ] **Step 3: 一覧に1行足す**

```markdown
| [0072](0072-plan-mode-as-edit-gate.md) | plan mode を、編集を止めたい段階で使う任意の道具にする | 2026-12-16 | accepted |
```

- [ ] **Step 4: コミットする**

```bash
git add docs/adr/0072-plan-mode-as-edit-gate.md docs/adr/README.md
git commit -m "docs(adr): plan mode を編集を止めたい段階で使う任意の道具にする判断を残す"
```

原則レビューのフック（`hooks/principle-review.py`）がコミットを1回止めたら、案内どおり `principle-reviewer` を起動し、返った問いをユーザーに聞いてからコミットし直す。

### Task 4: 全体を確かめて PR を作る

- [ ] **Step 1: 全テストを回す**

Run: `bash tests/run.sh`
Expected: 失敗0件（main の件数に、Task 1・2 の5件を足した数が通る）

- [ ] **Step 2: push と PR 作成を、1件ずつユーザーに確かめる**

`rules/output-formatting.md` に従い、push と `gh pr create` を別々に確認してから実行する。PR の本文には、マージ後に本体で `git pull` して効きを確かめることを書く。

- [ ] **Step 3: tasks/todo にレビューの節を足す**

`tasks/todo/plan-mode-edit-gate.md` に、何を変えたか、確かめたこと、残ったリスクを書く。
