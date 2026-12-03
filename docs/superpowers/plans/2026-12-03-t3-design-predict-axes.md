# T3: 設計Predictを固定3軸で数える 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 設計Predict の decision record に固定3軸の結果を持たせ、CLI で軸ごとの再挑戦待ちを引けるようにし、追加の問いの手順と手引きを足す。

**Architecture:** decision record の schema を版2にし、frontmatter の `axes` に軸ごとの列挙値を持たせる。読み込みは版1（軸なし）も受け付け、新規保存は版2だけを受け付ける。
新しいサブコマンド `axes` が、event ごとの有効な record から軸ごとの集計を返す。既存の decision record は、一回限りのスクリプトで訂正 record を作ってまとめ直す。

**Tech Stack:** Python 3 標準ライブラリ（`unittest`）、Markdown

**Spec:** `docs/adr/0058-design-predict-fixed-axes.md` の「決定」節（以下の Global Constraints に要点を写した）

## Global Constraints

- 軸のキー: `tradeoff`・`failure_mode`・`assumption_check`。値: `met`（充足）・`partial`（部分）・`missing`（欠落）・`not_applicable`（該当なし）
- `not_applicable` は `tradeoff` と `failure_mode` だけで使える。`assumption_check` では使えない
- decision record の新規保存は `schema_version: 2` で、`axes` は3キーちょうど。code record は版1のまま。版2の code record は拒否する
- 独立した成功 = 有効な版2の record のうち、その軸が `met` の event が2件以上。満たした後に欠落しても待ちへ戻さない
- 追加の問いの後に書けた軸の値は、問う前の値にする（だから成功に数えられない）。問われて書けたことは本文の `## 支援と再試行` に書く
- 追加の問いは、`tradeoff` か `failure_mode` が `missing` のときだけ。欠けた軸を名指しして一つ問う
- 事実の主張が無い理由は、`assumption_check: missing`
- `axes` の出力（過去の次の問い）は、予測の前にユーザーへ見せない
- 共有の skill・rule にマシン固有のパスを書かない
- `rules/learning-mode.md` は6000字未満、`skills/learning-mode/SKILL.md` は8000字以下を保つ（既存の契約テスト）

## Review Focus

1. 軸なしの版1 decision record が混ざった store で `axes` を呼ぶ → 落ちずに `unassessed` に数える（Task 2 のテスト）
2. 訂正前と訂正後の両方が残っている event → 有効な末尾だけを数え、二重に数えない（Task 2 のテスト）
3. 訂正 record の `observed_at` は保存した日になる → `recent` の日付は event の最初の record の日付を使う（Task 2 のテスト）
4. 本文に「次の問い」の見出しが無い record → `next_question` は `null` で、落ちない（Task 2 のテスト）
5. `assumption_check: not_applicable` や未知のキー・値 → `INVALID_RECORD` で拒否（Task 1 のテスト）

---

### Task 1: decision record の schema 版2

**Files:**
- Modify: `bin/learning_store/schema.py`（`validate_input`・`parse_record`・`serialize_record`）
- Modify: `bin/learning_store/store.py`（`save_record`: 新規の decision は版2に限る）
- Test: `tests/test_learning_store.py`

**Interfaces:**
- Produces: `AXES = ("tradeoff", "failure_mode", "assumption_check")`、`AXIS_VALUES = {"met", "partial", "missing", "not_applicable"}`（`schema.py`）。
  版2の record は frontmatter に `axes`（`transfer_result` の後、`supersedes` の前）を持つ。`validate_input` は版1・版2の両方を返す（版1の dict には `axes` キーが無い）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_decision_v2_round_trips_axes`: 版2 decision が `record` → `list --capability` で返り、`axes` が入力と一致し、ファイルの frontmatter に `axes: {...}` の1行がある
  - `test_new_decision_requires_schema_v2`: 版1 decision の `record` → `INVALID_RECORD`
  - `test_v1_decision_fixture_is_still_readable`: 版1 decision を fixture で置く → `list` が成功する
  - `test_axes_reject_invalid_values`: `assumption_check: not_applicable`、キー不足、未知のキー、未知の値、版2の code → それぞれ `INVALID_RECORD`
- [ ] **Step 2: RED を確かめる** `python3 -m unittest tests.test_learning_store -k axes -k schema_v2 -k v1_decision` → 新しいテストが FAIL
- [ ] **Step 3: RED をコミット**（`test(learning-store): ...` に失敗したテスト名を書く）
- [ ] **Step 4: 実装** 版ごとに frontmatter キーの並びを持つ（版1は今の `FRONTMATTER_KEYS`、版2は `axes` を足したもの）。`save_record` で `kind == "decision"` かつ版1なら `INVALID_RECORD`（読み込み経路の `parse_record` では拒否しない）
- [ ] **Step 5: GREEN を確かめる** `python3 -m unittest tests.test_learning_store` → 全件 OK
- [ ] **Step 6: GREEN をコミット**

### Task 2: `axes` サブコマンド

**Files:**
- Modify: `bin/learning_store/store.py`（`list_axes(env) -> Dict[str, object]` を足す）
- Modify: `bin/learning-store.py`（サブコマンド `axes`、引数なし）
- Test: `tests/test_learning_store.py`

**Interfaces:**
- Consumes: Task 1 の `AXES`・版2の `axes`
- Produces: 出力の形

```json
{"ok": true, "unassessed": 0, "axes": [
  {"axis": "failure_mode", "independent_success": false, "waiting": true,
   "met_count": 0, "not_applicable_count": 0,
   "recent": [{"id": "...", "date": "2026-10-27", "value": "missing"}],
   "missing": [{"id": "...", "date": "2026-10-27", "next_question": "..."}]}
]}
```

  - `axes` は `AXES` の順。`recent` は新しい順に5件、`missing` は値が `missing` の record の新しい順に5件
  - `date` は、その event のすべての record（訂正前を含む）のうち最も古い `observed_at` の日付部分
  - `next_question` は、本文の `## 次に同種の判断で確認する問い` か `## 次の問い` の直後の、最初の空でない行。無ければ `null`
  - `unassessed` は、有効な末尾が版1の decision の件数。`EVENT_CONFLICT` は `list` と同じく失敗にする

- [ ] **Step 1: 失敗するテストを書く**
  - `test_axes_counts_independent_success_per_axis`: 版2 decision 3件（`failure_mode` が met・missing・met）→ `failure_mode` の `independent_success` が真、`waiting` が偽、`met_count` が2
  - `test_axes_counts_only_effective_heads_and_unassessed_v1`: 版1 decision 1件と、それを訂正した版2 1件、別の版1 1件 → `unassessed` が1、各軸の件数は1件分だけ
  - `test_axes_dates_use_first_record_of_event`: 版1（`observed_at` 2026-09-23）を版2で訂正（`observed_at` は2026-12-01）→ `recent[0].date == "2026-09-23"`
  - `test_axes_extracts_next_question_or_null`: 見出しのある本文 → その行、見出しの無い本文 → `null`
  - `test_axes_on_empty_store`: 空の store → 3軸とも `waiting` が真、件数0
- [ ] **Step 2: RED を確かめる**（`axes` は未知のサブコマンドで FAIL）→ RED をコミット
- [ ] **Step 3: 実装** `list_records` と同じく `scan_records` → `analyze_history` → `conflicting_events` を使う
- [ ] **Step 4: GREEN を確かめる** `python3 -m unittest tests.test_learning_store` → 全件 OK → GREEN をコミット

### Task 3: skill・rule・手引き（文面）

**Files:**
- Create: `skills/learning-mode/references/axes.md`（値の定義、判定の境目、追加の問い、記録の `axes`、`axes` CLI の使い方）
- Modify: `skills/learning-mode/SKILL.md`（理由フェーズの後に「追加の問い」への入口、★ Delta の評価、記録の版2、`axes` を引く時機）
- Modify: `rules/learning-mode.md`（共通方針「能力と成長の判定」に、設計Predict は固定3軸で数える、の一文）
- Modify: `learning/README.md`（版2と `axes` の CLI 入口）
- Modify: `tests/test_learning_mode_contract.py`
- 学習store の `README.md` に手引きを足す（store 側のファイル。このリポジトリのコミットには含めない）

- [ ] **Step 1: 失敗する契約テストを書く**（`TestAxesContract`）
  - `references/axes.md` に `met`・`partial`・`missing`・`not_applicable`・「事実の主張」・「追加の問い」・「支援と再試行」・`learning-store.py axes` がある
  - SKILL.md に `references/axes.md` と「追加の問い」がある。`## 理由フェーズ` < `### 追加の問い` < `## ★ Delta` の順
  - rule に「固定3軸で数える」がある
  - SKILL.md・axes.md に `/Users/` と `~/garage` が無い
- [ ] **Step 2: RED を確かめてコミット** `python3 -m unittest tests.test_learning_mode_contract`
- [ ] **Step 3: 文面を書く**（writing-for-agents に従う）。追加の問いの文面例: 「選んだ案はどう失敗する？」「選んだことで何を手放した？」。問いの後は理由フェーズと同じ停止の決まり
- [ ] **Step 4: GREEN を確かめてコミット**。サイズの契約テストも通ること
- [ ] **Step 5: 手引きを store の README に書き、ユーザーに読んでもらう**（短く: 追加の問いが来たら何を書けばよいか、軸の意味、成功の数え方）

### Task 4: 既存の decision record のまとめ直し

**Files:**
- Create（git 管理外）: `tasks/todo/t3-design-predict-axes/migrate.py`、`judgments.json`、`verify.py`

**Interfaces:**
- Consumes: Task 1 の版2、Task 2 の `axes`

- [ ] **Step 1:** 有効な末尾が版1の decision を全件書き出す。本文に軸の評価があるものは、判定の語から値を写す（欠けていた/欠落→missing、充足/埋まっていた/言えている→met、部分的/一部→partial、判定保留/判定しない→missing）。評価の無いものは、原文の理由から判定する。どちらも `judgments.json` に id・3軸・出どころ（`copied` / `judged`）を置く
- [ ] **Step 2:** `verify.py` で検算する。`copied` の各値が本文の判定の語と対応しているか、全件が1回ずつ入っているか。ずれは手で直す
- [ ] **Step 3:** `migrate.py` で訂正 record を作り、`record` で保存する（`supersedes` は旧版の id、`observed_at` は省略、本文は旧本文＋`## まとめ直し（2026-12-03）` に出どころを1行）。保存済みの 57f7add2 も、前提の検証を missing にした版2で訂正する
- [ ] **Step 4:** `learning-store.py axes` を実際の store に対して実行し、`unassessed` が0であることと、軸ごとの件数が `judgments.json` と一致することを確かめる

### Task 5: ADR・backlog・仕上げ

- [ ] ADR 0058 を書く（決定、却下した案: 本文を読む・軸ごとの record・store 外の集計表・A5、既知のリスク: 該当なしの閉ループ・部分のときは問わない、見直す条件）
- [ ] `tasks/backlog.md` から T3 を消し、「部分が続く軸」の見直しと「該当なしの件数の見直し」を着手条件つきで積む。「軸そのものが妥当か」に、ADR 0058 の後の版2の記録が10件たまったときという着手条件を足す
- [ ] 全テスト `python3 -m unittest discover tests` → OK
- [ ] verification-before-completion → push → PR。store 側のコミットはユーザーに確かめてから
