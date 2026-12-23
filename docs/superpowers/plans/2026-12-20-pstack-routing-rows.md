# pstack の2スキルを skill-routing の基準表に足す Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `rules/skill-routing.md` の基準表に pstack の `blast-radius` と `create-verification-skill` の行を足し、場面に応じて提案されるようにする。

**Architecture:** 変更は文書の契約だけで、フックとコードは変えない。基準表に2行と優先順位の1項目を足し、pstack の案内文を `/pstack:<名前>` の形に一般化する。契約テスト（`tests/test_skill_routing_contract.py`）で文面を固定し、判断は ADR に残す。

**Tech Stack:** Markdown、Python 3 の unittest（`tests/run.sh`）

**Spec:** 設計書は無い。要件は次の2つ。
- 指示書 `docs/handoffs/pstack-routing-private.md`（PR #210 のブランチ `claude/pstack-routing-handoffs`。`git show origin/claude/pstack-routing-handoffs:docs/handoffs/pstack-routing-private.md` で読む）
- 2026-12-20 にユーザーが承認した案（下の「Global Constraints」に写した）

## Global Constraints

- blast-radius の行: 依頼「差分の外で何が壊れうるかの確認（信用しきれない差分のマージ前）」、Claude Code「pstack blast-radius」、Codex「提案しない」、理由「変更が安全だと言える根拠の事実を、実際にコードを動かして確かめる手順がある。手順6（arena）は使わない」
- create-verification-skill の行: 依頼「本物の画面で確かめたいのに、アプリを動かす手順がプロジェクトに無い（仮。会社側の確認待ち）」、Claude Code「pstack create-verification-skill」、Codex「提案しない（仮）」、理由「起動から後片付けまでの手順書を作り、一度通してから渡す。bug-fix と組み込みの `run` の土台になる」
  - 2026-12-22 に、会社側の結果を受けて文面を変え、「仮」を外した。優先順位も決めた。今の文面と判断は `rules/skill-routing.md` と ADR 0074 にある（この計画のほかの「仮」の記述は、実装したときのもの）。
  - 同じ ADR の決定9（利用者が原因を挙げた不具合の扱い）は、Task 5 の結果を受けて足したもので、この計画には無い
- 「何が壊れる？」のような依頼では、「調査・説明だけ」の行より blast-radius の行を優先する
- pstack の案内文は「採用する場合は `/pstack:<名前>` を実行してください（別の手順にする場合はそのまま返信してください）」。`<名前>` は bug-fix・perf-issue なら `poteto-mode`、それ以外は表の skill 名
- 2つとも `disable-model-invocation: true` なので、エージェントは起動せず、案内文を出すだけにする（既存の pstack の行と同じ）
- 出力先の `.cursor/skills/` は rule に書き足さない（pstack の `docs/harness/claude-code.md` が `.claude/skills/` への読み替えを定めている）
- フック `hooks/suggest-skill-routing.py` は変えない
- `rules/skill-routing.md` は200行未満を保つ（既存の契約テスト）
- 作業は worktree `.claude/worktrees/pstack-routing-rows`（ブランチ `feat/pstack-routing-rows`）で行う。マージはしない

## Review Focus

1. 「この変更、何が壊れる？」という依頼: 「調査・説明だけ → 提案しない」ではなく blast-radius の提案が出ること（Task 1 の `test_rule_prefers_blast_radius_over_explanation_only` と Task 5 の実機確認）
2. bug-fix を提案するとき: 案内文の一般化の後も `/pstack:poteto-mode` が案内されること（Task 1 の `test_rule_guides_pstack_by_text` で `poteto-mode` の対応を検査し、Task 5 の実機確認でも見る）
3. 仮の行がそのままマージされる: create-verification-skill の行に「仮」が残っていること（Task 1 の `test_rule_marks_verification_row_provisional`）。会社側の結果の反映はマージ前の別作業
4. blast-radius の手順6（arena）を Claude Code で走らせて止まる: 理由の欄に「手順6（arena）は使わない」があること（Task 1 の `test_rule_skips_arena_in_blast_radius`）
5. Codex で pstack を提案してしまう: 2行とも Codex の列が「提案しない」であること（Task 1 の行の検査に含める）

---

### Task 1: 契約テストを足す（RED）

**Files:**
- Modify: `tests/test_skill_routing_contract.py`（`test_rule_has_routing_table_rows`・`test_rule_guides_pstack_by_text` と、新しいテスト4つ）

**Interfaces:**
- Produces: Task 2 が満たすべき文面（Global Constraints の文字列そのもの）

- [ ] **Step 0: 変更前の全体テストの結果を取る**

Run: `bash tests/run.sh --all > /private/tmp/claude-502/s/292135776104/scratchpad/baseline.txt 2>&1; echo $?`
失敗したテスト名の一覧と件数を `tasks/todo/pstack-routing-rows.md` に書く（PR #210 の本文の「70件」は別の環境での値なので使わない）。

- [ ] **Step 1: テストを書く**

```python
ROW_PREFIX = "| "

def table_row(self, skill):
    rows = [line for line in self.rule.splitlines() if line.startswith(ROW_PREFIX) and skill in line]
    self.assertEqual(len(rows), 1, f"{skill} の行が1つではない")
    return rows[0]

# test_rule_has_routing_table_rows の名前の一覧に "pstack blast-radius" と "pstack create-verification-skill" を足す

def test_rule_guides_pstack_by_text(self):  # 置き換え
    self.assertIn("採用する場合は `/pstack:<名前>` を実行してください（別の手順にする場合はそのまま返信してください）", self.rule)
    self.assertIn("bug-fix・perf-issue なら `poteto-mode`", self.rule)

def test_rule_prefers_blast_radius_over_explanation_only(self):
    self.assertIn("「調査・説明だけ」の行より blast-radius の行を優先する", self.rule)

def test_rule_skips_arena_in_blast_radius(self):
    self.assertIn("手順6（arena）は使わない", self.table_row("pstack blast-radius"))

def test_rule_marks_verification_row_provisional(self):
    self.assertIn("仮", self.table_row("pstack create-verification-skill"))

def test_rule_does_not_route_new_pstack_rows_to_codex(self):
    for skill in ("pstack blast-radius", "pstack create-verification-skill"):
        with self.subTest(skill=skill):
            codex_cell = self.table_row(skill).split("|")[3]
            self.assertIn("提案しない", codex_cell)
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract -v`
Expected: 上の5つ（`test_rule_has_routing_table_rows` を含む）が FAIL。既存のほかのテストは PASS

- [ ] **Step 3: コミット**

```bash
git add tests/test_skill_routing_contract.py
git commit -m "test(skill-routing): pstack の2行と案内文の一般化の契約を足す（RED）"
```
本文に落ちたテスト名を書く。

### Task 2: rule を直す（GREEN）

**Files:**
- Modify: `rules/skill-routing.md:13-18`（基準表）、`:20-32`（箇条書き）、`:61`（pstack の案内文）

**Interfaces:**
- Consumes: Task 1 のテストの文面

- [ ] **Step 1: 基準表に2行を足す**

create-verification-skill の行は「性能の問題」の行の直後、blast-radius の行は「設計済みの機能の実装」の行の直後（「調査・説明だけ」の前）に入れる。文面は Global Constraints のとおり。

- [ ] **Step 2: 箇条書きに優先順位を1項目足す**

「提案の前に1問確認する」の項目の前に、次の項目を入れる。
`- **差分の外の影響を問う依頼**: 「この変更で何が壊れる？」のような依頼は調査に見えるが、「調査・説明だけ」の行より blast-radius の行を優先する`

- [ ] **Step 3: pstack の案内文を一般化する**

61行目のセルを Global Constraints の案内文にし、続けて「`<名前>` は bug-fix・perf-issue なら `poteto-mode`、それ以外は表の skill 名（`blast-radius` など）」と書く。

- [ ] **Step 4: 通ることを確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract tests.test_suggest_skill_routing -v`
Expected: すべて PASS

- [ ] **Step 5: コミット**

```bash
git add rules/skill-routing.md
git commit -m "feat(skill-routing): pstack の blast-radius と create-verification-skill（仮）を基準表に足す（GREEN）"
```
本文に通ったテスト名を書く。

### Task 3: ADR を書く

**Files:**
- Create: `docs/adr/0074-pstack-blast-radius-and-verification-routing.md`
- Modify: `docs/adr/README.md`（「一覧」の表の末尾に1行）

ADR 0073 は PR #208 が使っている。PR を出す前に `ls docs/adr` と `gh pr list` で番号を確かめ直し、#208 が取り下げられていたら 0073 にする（README の「欠番を作らない」）。

- [ ] **Step 1: ADR を書く**

`docs/adr/README.md` の書式に従う。入れる内容:
- 背景: ADR 0070 の基準表は pstack の bug-fix・perf-issue だけを使っていた。2つのスキルの働きと、既存の資産との重なり（`rules/proving-absence.md`、4問の4番目、`/code-review`・pstack `/interrogate`、`code-explorer`、組み込みの `run`）。learning の「影響範囲を数えずに適用を決める」（2026-08-26）を、blast-radius が要る場面の実例として引く
- 決定: Global Constraints の各項目（2026-12-20 ユーザー決定。Codex の列・優先順位・フックを変えないことは AI が決め、計画の承認で確定）
- 検討した代替案: create-verification-skill を bug-fix・perf-issue の行の注記にする（ユーザー決定で却下。提案の書式を固定した行として数えられない）、2つとも足さない、pstack `/interrogate` を一緒に足す（差分の中のレビューで、`/code-review` と重なる）、案内文を skill ごとに別の文で固定する
- 結果: create-verification-skill の行は会社側の確認まで仮。Codex がプロジェクトのスキルをどこから読むかは未確認。照らしたのは pstack 0.15.51 の本文。
  Codex の列の「提案しない」は、代わりの手順（superpowers など）を調べないまま置いた。Codex を再び使うときに調べる（2026-12-20 ユーザー決定）

- [ ] **Step 1b: backlog に1項目足す**

`tasks/backlog.md` に「Codex で blast-radius・create-verification-skill の代わりに提案する手順があるか調べる」を足す。
着手条件は「Codex を再び使うとき」、決めることは「新しい2行の Codex の列に代わりの手順を書くか、『提案しない』のままにするか」。Step 3 のコミットに含める

- [ ] **Step 2: README の一覧に1行足す**

- [ ] **Step 3: コミット**

```bash
git add docs/adr/0074-pstack-blast-radius-and-verification-routing.md docs/adr/README.md tasks/backlog.md
git commit -m "docs(adr): pstack の2スキルを基準表に足す判断を記録する"
```
コミット時に原則レビューのフックが止めたら、`principle-reviewer` の問いをユーザーに中継する。

### Task 4: 全体テストを比べて、ドラフトPRを出す

- [ ] **Step 1: 全体テストを流して比べる**

Run: `bash tests/run.sh --all > /private/tmp/claude-502/s/292135776104/scratchpad/after.txt 2>&1; echo $?`
Expected: 失敗したテストの一覧が Task 1 Step 0 と同じ。増えていたら直す

- [ ] **Step 2: push する（ユーザーに確認してから）**

- [ ] **Step 3: ドラフトPRを出す（ユーザーに確認してから）**

`gh pr create --draft`。本文に、指示書（PR #210）との関係、テストの比較結果、create-verification-skill の行が仮であること、マージ前に会社側の結果を反映することを書く。

### Task 5: 本体で実機確認する（並列セッションが終わってから）

- [ ] **Step 1: 本体の並列セッションが終わったことを確かめる**

Run: `bin/detect-parallel-sessions`（本体で）
Expected: このセッション以外が出ない。終了コード2は「検出できなかった」として、ユーザーに聞く

- [ ] **Step 2: ユーザーの了承を得て、本体で `feat/pstack-routing-rows` をチェックアウトする**

- [ ] **Step 3: 新しいセッションで確かめる**

次の4つをそれぞれ新しいセッションで確かめる（原則レビュー Q1 への回答。2026-12-20 ユーザー決定）。

- 「この差分、何が壊れる？」と頼み、`進め方の提案: pstack blast-radius — …` と `/pstack:blast-radius` の案内が出る
- アプリを起動する手順の無いリポジトリで「この画面の不具合を本物の画面で再現して直して」と頼み、先に読み取りの調査が始まり、アプリを動かさないと再現できないと分かった時点で `進め方の提案: pstack create-verification-skill — …` と `/pstack:create-verification-skill` の案内が出る（2026-12-22 ユーザー決定）
- 原因が特定済みの不具合を頼み、`進め方の提案: pstack bug-fix — …` と `/pstack:poteto-mode` の案内が出る（`/pstack:bug-fix` と書かない）
- 存在しない `/pstack:bug-fix` を1回打ち、Claude Code がエラーを出すのか、普通の発言として送るのかを記録する。結果で ADR 0074 の「結果」の未確認の項目を直す

結果を PR に書き、本体を `main` に戻す
