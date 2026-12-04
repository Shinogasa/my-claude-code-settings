# T4: コード学習を形式で数える 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** コード学習で本人の力が伸びているかを数えられるようにする。そのために、code record に言語とヒント数を持たせ、言語×形式ごとの独立した成功とヒント数の推移を CLI で引けるようにし、Go 重点学習の目安を形式の数に変える。

**Architecture:** code record の schema を版2にし、frontmatter に `language`（列挙値か `null`）と `hints`（0以上の整数）を足す。読み込みは版1も受け付け、新規保存は版2だけを受け付ける（decision の版2と同じ扱い）。
新しいサブコマンド `forms` が、event ごとの有効な record から言語×形式の集計を返す。既存の code record は、マージ後に一回限りのスクリプトで訂正 record を作ってまとめ直す。

**Tech Stack:** Python 3 標準ライブラリ（`unittest`）、Markdown

**Spec:** `docs/adr/0062-code-learning-count-by-form.md` の「決定」節（以下の Global Constraints に要点を写した）

## Global Constraints

- 形式（mode）の順: `investigate`・`review`・`modify`・`write`・`read`
- `language` の値: `go`・`kotlin`・`swift`・`other` のどれか、または `null`
- `hints`: 0以上の整数（bool は不可）。event 全体の合計
- 版2の code record の frontmatter の並び: 版1の先頭11キー（`schema_version`〜`transfer_result`）＋`language`＋`hints`＋`supersedes`。decision の版2（`axes`）とはキーが違う
- code record の新規保存は `schema_version: 2` だけ。版1は読み込みと、保存済みと同じ内容の再送だけ受け付ける
- 独立した成功 = 同じ言語・同じ形式で、`initial_result == "pass"` かつ `hints == 0` かつ `transfer_result == "pass"` の有効な版2 record が、別の event に2件以上
- ヒント1つ = 対象の能力の答えに近づく支援（反例・観測差・場所の示唆・値を示すトレース）。前提知識の補足とツールの代行は数えない。答えを含む前提知識は数え、本文に1行書く
- 記録を保存する前に、ヒント数と、数えなかった支援とその理由を ★ Code Delta でユーザーに見せる
- トレースのヒント = AI が最初の1〜2ステップの値を示し、続きを本人が追う。AI から申し出てよいが、申し出では変数・行を名指ししない。申し出は数えない
- Go の目安: 「Go で、Read を含めた3つ以上の形式で独立した成功がある」。`cap_reached` の補助の目安は残す
- 共有の skill・rule にマシン固有のパスを書かない。`rules/learning-mode.md` は6000字未満、`rules/code-learning.md` は3000字未満（既存の契約テスト）

## Review Focus

1. 版1の code と版2の code が混ざった store で `forms` を呼ぶ → 落ちずに版1を `unassessed` に数える（Task 2 のテスト）
2. `language: null` の record → `language` が `null` のグループに入り、`go` には数えない（Task 2 のテスト）
3. 同じ event の初版と訂正版 → 有効な末尾だけを数え、成功を二重に数えない（Task 2 のテスト）
4. 訂正 record の `observed_at` は保存した日になる → `recent` の日付は event の最初の record の日付（Task 2 のテスト）
5. `hints: true`・`hints: -1`・`language: "golang"`・`language` 欠落 → `INVALID_RECORD`（Task 1 のテスト）

---

### Task 1: code record の schema 版2

**Files:**
- Modify: `bin/learning_store/schema.py`（版とkindごとのキーの並び、`_validate_code_v2`）
- Modify: `bin/learning_store/store.py`（`save_record`: 新規の code も版2に限る）
- Test: `tests/test_learning_store.py`（`record_payload` の既定を版2に変える。版1が要るテストは `schema_version=1` を明示し、fixture で置く）

**Interfaces:**
- Produces: `LANGUAGES = {"go", "kotlin", "swift", "other"}`、`CODE_MODES = ("investigate", "review", "modify", "write", "read")`（`schema.py`）。
  `frontmatter_keys(version: int, kind: str) -> Tuple[str, ...]` で並びを引く（`serialize_record` と `validate_input` が使う）。
  版2の code の dict は `language`（`str` か `None`）と `hints`（`int`）を持つ。版1の dict には両キーが無い

- [ ] **Step 1: 失敗するテストを書く**
  - `test_code_v2_round_trips_language_and_hints`: `language="go"`・`hints=2` の版2 code を `record` → `list --capability` で返る値が一致し、ファイルに `language: "go"` と `hints: 2` の行がある（`transfer_result` の後、`supersedes` の前）
  - `test_code_v2_accepts_null_language`: `language=None` → 保存でき、ファイルに `language: null`
  - `test_new_code_requires_schema_v2`: 版1 code の新規 `record` → `INVALID_RECORD`
  - `test_v1_code_fixture_is_still_readable`: 版1 code を fixture で置く → `list` が成功する
  - `test_v1_code_exact_replay_stays_idempotent`: 置いた版1と同じ内容の再送 → `created: false`
  - `test_code_v2_rejects_invalid_language_and_hints`: `language="golang"`、`language` 欠落、`hints=-1`、`hints=True`、`hints="1"`、`hints` 欠落、版2 code に `axes` → どれも `INVALID_RECORD`
- [ ] **Step 2: RED を確かめる** `python3 -m unittest tests.test_learning_store` → 新しいテストが FAIL（既存テストは `record_payload` を版2にしたので、schema が版2の code を拒否して FAIL するものも出る。名前を控える）
- [ ] **Step 3: RED をコミット**（`test(learning-store): ...（RED）`、失敗したテスト名を書く）
- [ ] **Step 4: 実装** 版2は kind で並びを分ける（decision は `axes`、code は `language`・`hints`）。版2の decision に `language` を付けた入力、版2の code に `axes` を付けた入力は、キー集合の不一致で拒否する。`save_record` の版の検査を「decision と code は版2」に広げる（メッセージに kind ごとの必須キーを書く）
- [ ] **Step 5: GREEN を確かめる** `python3 -m unittest tests.test_learning_store` → 全件 OK
- [ ] **Step 6: GREEN をコミット**

### Task 2: `forms` サブコマンド

**Files:**
- Modify: `bin/learning_store/store.py`（`list_forms(env) -> Dict[str, object]` を足す。event の最初の日付を引く処理は `list_axes` と共有する小関数 `_first_seen(records) -> Dict[str, str]` に切り出す）
- Modify: `bin/learning-store.py`（サブコマンド `forms`、引数なし。help: 「コード学習の言語×形式ごとの独立した成功とヒント数を返す」）
- Test: `tests/test_learning_store.py`

**Interfaces:**
- Consumes: Task 1 の `LANGUAGES`・`CODE_MODES`・版2の `language`・`hints`
- Produces: 出力の形

```json
{"ok": true, "unassessed": 0, "languages": [
  {"language": "go", "forms": [
    {"mode": "investigate", "independent_success": false, "success_count": 1, "count": 3,
     "recent": [{"id": "...", "date": "2026-11-25", "hints": 2,
                 "initial_result": "partial", "transfer_result": "not_attempted"}]}
  ]}
]}
```

  - `languages` は record に現れた言語だけ。`go`・`kotlin`・`swift`・`other` の順、`null` は最後
  - 各言語の `forms` は `CODE_MODES` の5つすべて（0件の形式も `count: 0` で出す）
  - `success_count` は成功条件（初回 pass・ヒント0・転移 pass）を満たす event の数、`independent_success` は `success_count >= 2`
  - `recent` は新しい順に5件。`date` は event のすべての record のうち最も古い `observed_at` の日付部分
  - `unassessed` は、有効な末尾が版1の code の件数。`EVENT_CONFLICT` は `list` と同じく失敗にする

- [ ] **Step 1: 失敗するテストを書く**
  - `test_forms_counts_independent_success_per_language_and_mode`: go の write を3件（成功条件を満たす2件と、`hints=1` の1件）→ go の write は `success_count == 2`・`independent_success` が真・`count == 3`。go の read は `count == 0`・偽
  - `test_forms_success_requires_pass_zero_hints_and_transfer`: 初回 partial・転移 pass／初回 pass・転移 not_attempted／初回 pass・ヒント1 → どれも `success_count == 0`
  - `test_forms_groups_null_language_separately`: `language=None` の成功2件 → `null` のグループに入り、`go` のグループは無い
  - `test_forms_counts_only_effective_heads_and_unassessed_v1`: 版1 code を版2で訂正（`observed_at` 2026-12-01）、別の版1を1件 → `unassessed == 1`、訂正した event は1件だけ数え、`recent[0].date == "2026-09-23"`
  - `test_forms_orders_languages_and_ignores_decisions`: swift・go・null の record と版2 decision → `languages` の順が go・swift・null、decision は数えない
  - `test_forms_on_empty_store`: 空の store → `languages == []`、`unassessed == 0`
- [ ] **Step 2: RED を確かめる**（`forms` は未知のサブコマンドで FAIL）→ RED をコミット
- [ ] **Step 3: 実装** `list_axes` と同じく `scan_records` → `analyze_history` → `conflicting_events` を使う
- [ ] **Step 4: GREEN を確かめる** `python3 -m unittest tests.test_learning_store` → 全件 OK → GREEN をコミット

### Task 3: skill・rule・README・CLAUDE.md（文面）

**Files:**
- Create: `skills/code-learning/references/forms.md`（独立した成功の条件、ヒントの数え方と前提知識の線引き、トレースのヒントと申し出、`language`・`hints` の書き方、`forms` CLI の使い方）
- Modify: `skills/code-learning/SKILL.md`（Read の「ヒント」節にトレースのヒントの入口、「学習記録」節に版2と `references/forms.md` の入口）
- Modify: `rules/learning-mode.md`（「能力と成長の判定」に、コード学習は言語×形式で数える、の一文）
- Modify: `CLAUDE.md`（ユーザープロファイルの目安の文言）
- Modify: `learning/code/README.md`（schema の表に `language`・`hints`、`schema_version` を `2` に）
- Modify: `learning/README.md`（`forms` の CLI 入口）
- Modify: `tests/test_code_learning_contract.py`

- [ ] **Step 1: 失敗する契約テストを書く**（`TestFormsContract`）
  - `references/forms.md` に「独立した成功」・「前提知識」・「トレース」・「申し出」・「数えなかった支援」・`learning-store.py forms`・`schema_version: 2`・`language`・`hints` がある
  - SKILL.md に `references/forms.md` がある
  - `rules/learning-mode.md` に「言語×形式で数える」がある
  - `CLAUDE.md` に「Read を含めた3つ以上の形式で独立した成功」があり、「Review・Investigate で独立した成功が記録された能力が3つ以上」が無い
  - `learning/code/README.md` に `language` と `hints` の行がある
  - SKILL.md・forms.md に `/Users/` と `~/garage` が無い
- [ ] **Step 2: RED を確かめてコミット** `python3 -m unittest tests.test_code_learning_contract`
- [ ] **Step 3: 文面を書く**（writing-for-agents に従う。Global Constraints の定義を forms.md に写す）
- [ ] **Step 4: GREEN を確かめてコミット**。`tests.test_learning_mode_contract` のサイズの契約テストも通ること

### Task 4: ADR・backlog・PR

- [ ] ADR 0062 を確定する（計画の前に書いた版を、実装で変わった点があれば直す）
- [ ] `tasks/backlog.md` から T4 を消す。「`other` の record が出たら言語の一覧を見直す」を着手条件つきで積む
- [ ] 全件テスト `bash tests/run.sh --all` → OK（未コミットの変更が無い作業ツリーで）
- [ ] verification-before-completion → push → PR

### Task 5: 既存の code record のまとめ直し（マージして本体を pull した後）

目的は、過去の回のヒント数の推移を `forms` で見られるようにすること。今の15件は成功の条件を満たさないので、まとめ直しても `success_count` は0のままになる（ADR 0062 の決定2）。

**Files:**
- Create（git 管理外）: `tasks/todo/t4-code-learning-forms/judgments.json`、`migrate.py`、`verify.py`

- **始める前に**: `~/.claude/bin`・`~/.codex/bin`・`~/.codex-personal/bin` は、どれも本体の `bin` を指している（2026-12-03 に確認）。本体を pull すれば、Codex 側の CLI も一緒に版2を読めるようになる。始める前に、本体が版2の CLI を含む `main` になっていることを `learning-store.py forms` が動くかで確かめる
- **途中で止まったとき**: 訂正 record は追記式で、保存済みの event は有効な末尾が版2になる。`migrate.py` は、有効な末尾がまだ版1の event だけを対象にする。だから、流し直せば続きから入り、二重には保存しない。戻すときは、store の git で、まとめ直しのコミット（未コミットなら追加したファイル）を取り消す。
  ただし取り消せるのは、まとめ直した record を `supersedes` する後の訂正がまだ無いときだけである。後の訂正があると、親を消した時点で履歴の検査が store 全体を拒否する。その場合は戻さず、訂正 record で前へ直す
- [ ] **Step 1:** 有効な末尾が版1の code を全件書き出し、本文から `language` と `hints` を判定して `judgments.json` に置く（id・language・hints・根拠の1行）。前提知識として数えなかった支援も根拠に書く
- [ ] **Step 2:** 判定表をユーザーに見せて確かめてもらう
- [ ] **Step 3:** `verify.py` で全件が1回ずつ入っているかを検算する
- [ ] **Step 4:** `migrate.py` で訂正 record を作り、`record` で保存する（`supersedes` は旧版の id、`observed_at` は省略、本文は旧本文＋`## まとめ直し（日付）` に判定の根拠を1行）
- [ ] **Step 5:** `learning-store.py forms` を実際の store に対して実行し、`unassessed == 0` と、件数が `judgments.json` と一致することを確かめる。store のコミットはユーザーに確かめてから
