# 各言語の公式資料からベストプラクティスを導入する 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Go・Kotlin を書くAIに一次資料に基づく短い rule を読み込ませ、出典つきの参照資料とコード学習の答え合わせをそれに揃え、`rules/ecc-coding-style.md` を削除する。

**Architecture:** `rules/<言語>-conventions.md`（`paths:` 付き、1項目1行、項目IDつき）と `skills/code-learning/references/<言語>-conventions.md`（項目IDごとの出典・対象・理由・確認）を対にし、契約テストでIDの対応と必須欄を固定する。Codex 向けには CLAUDE.md の一行で読ませる。

**Tech Stack:** Markdown、Python 3 の unittest（`bash tests/run.sh --all` で pytest 経由で実行）、Claude Code CLI（`claude -p`）

**Spec:** `docs/superpowers/specs/2026-12-04-language-conventions-design.md`

## Global Constraints

- この repo は public。業務 repo の名前・パス・コード断片を書かない
- 対象のバージョン: Go 1.27。Kotlin 2.1.0、JVM 21、Ktor 2.3.12、Kotest 5.9.1、kotlinx.coroutines 1.10.1
- Ktor は ktor.io の現行版（3.x）を読み、2.3.12 で違いうる主張は source jar の KDoc か実行で確かめる
- 項目を選ぶ基準: 1. 設計書の一次資料に書かれている 2. AIが書く Go・Kotlin によく現れる 3. ライブラリの選び方に踏み込まない 4. 対象のバージョンで成り立つ。必須の項目でも基準1を満たさなければ入れず、参照資料の「## 外した項目」に理由を書く
- rule 本文は1ファイル60行程度を目安にする（契約テストの上限は80行）
- 「確認」は原文を読んだ・実行したものだけを書く。読んでいないものは「未確認」
- 下書きはすべてこの worktree のブランチ `worktree-feat-p3-best-practices` 1本で書き、push する。仕上げ（Task 7）は並列セッションが終わってから本体で checkout して行う
- コード学習の候補判定: このタスクで読み書きするのは Markdown と Python のテストだけで、Python は学習の題材から外している（memory）。重点学習中の Go のコードは書かない

## Review Focus

1. **rule が読み込まれない場面**: `.go` を読まずに新しいファイルを Write で作るとき → Task 1 の関門で確かめ、読み込まれなければ Task 5 で CLAUDE.md に Claude Code 向けの一行も足す
2. **`/compact` の後**: 次に `.go` を読むまで rule が消える → 受け入れて ADR 0061 の「諦めること」に書く（Task 6）
3. **プロジェクトの規約とぶつかる**: 周りのコードや CLAUDE.md が別の書き方をしている → rule の冒頭の優先順位の一文を契約テストで固定する（Task 2・3）
4. **Codex のセッションで Go を書く** → CLAUDE.md の一行を契約テストで固定する（Task 5）
5. **動くが書き方が違う答え** → 成功に数え、★ Code Delta の差分に出典を添える一文を契約テストで固定する（Task 5）

---

### Task 1: 関門（`paths:` の rule が Write でも読み込まれるかを確かめる）

**Files:**
- Modify: `tasks/todo/p3-best-practices.md`（結果を書く。追跡対象外）

**Interfaces:**
- Produces: 結果 `WRITE_LOADS = yes | no | 判定不能`。Task 5 と Task 6 が使う

この確認は一度だけ手で行う。本物の `claude -p` を使うので、利用者のClaudeの利用枠を少し使う。

- [ ] **Step 1: 一時ディレクトリに仮のプロジェクトを作る**

scratchpad の下に `rule-probe/` を作り、`git init` する。`.claude/rules/probe.md` を次の内容で置く。

```markdown
---
paths:
  - "**/*.go"
---

Every Go file you create or edit must begin with the line `// PROBE-7f3a`.
```

`go.mod`（`module probe` と `go 1.27`）も置く。ユーザー階層（`~/.claude/rules/`）ではなくプロジェクト階層で確かめるのは、動作中の設定を汚さないため。ここではユーザー階層でも同じ仕組みだと仮定して進め、本番のユーザー階層での読み込みは Task 7 の Step 4 で直接確かめる（原則レビュー P07a を受けた）。

- [ ] **Step 2: 対照として、既存の `.go` を Read させてから編集させる**

`existing.go`（`package main` と空の `main`）を置き、`claude -p "existing.go を読んで、main で hi を出力するように直して" --allowedTools Read,Edit` を `rule-probe/` で実行する。
期待: `existing.go` の先頭が `// PROBE-7f3a`。**ここで目印が出なければ、仕組み自体が働いていないので、Step 3 の結果は「判定不能」とする。**

- [ ] **Step 3: 本題として、`.go` を一つも読まずに新しいファイルを書かせる**

`existing.go` を消して、`claude -p "hello.go を新しく作り、main で hi を出力して" --allowedTools Write` を実行する。
期待: `hello.go` の先頭に目印があれば `WRITE_LOADS=yes`、無ければ `no`。

- [ ] **Step 4: 結果をタスク用ファイルに書く**

`tasks/todo/p3-best-practices.md` に、実行日・Claude Code のバージョン（`claude --version`）・Step 2 と 3 の結果を書く。コミットはしない（追跡対象外）。

---

### Task 2: Go の rule と参照資料

**Files:**
- Create: `tests/test_language_conventions_contract.py`
- Create: `rules/go-conventions.md`
- Create: `skills/code-learning/references/go-conventions.md`

**Interfaces:**
- Produces: 項目ID `G01`〜（2桁）。rule の各項目は行末に `[G01]` の形でIDを書き、参照資料は `### G01 <見出し>` で受ける
- Produces: テストファイルの定数 `RULES = {"go": ROOT/"rules/go-conventions.md", ...}`・`REFERENCES = {...}`。Task 3 が `kotlin` を足す

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_language_conventions_contract.py`（unittest。`ROOT = Path(__file__).resolve().parents[1]`）に次を書く。言語ごとに `subTest` で回す。

- `test_rule_is_path_scoped`: 本文が `"---\npaths:\n"` で始まり、go は `"**/*.go"` を含む
- `test_rule_defers_to_project`: `"プロジェクトの規約を優先する"` を含む
- `test_rule_names_reference_for_both_hosts`: `~/.claude/skills/code-learning/references/go-conventions.md` と `~/.agents/skills/code-learning/references/go-conventions.md` を含む
- `test_rule_stays_short`: frontmatter を除いた行数が 80 以下
- `test_rule_avoids_library_choices`: `Arrow`・`cockroachdb`・`testify`・`Koin`・`Exposed` を含まない
- `test_rule_ids_match_reference`: rule の `re.findall(r"\[([GK]\d{2})\]")` の集合と、参照資料の `re.findall(r"^### ([GK]\d{2}) ", flags=re.M)` の集合が等しく、1件以上
- `test_reference_items_have_fields`: 参照資料を `"\n### "` で分けた各項目に `"- 書き方: "`・`"- 理由: "`・`"- 出典: "`・`"- 対象: "`・`"- 確認: "` があり、`https://` を含む。`確認:` の値は `原文`・`原文（source jar）`・`実行`・`未確認` のどれかで始まる
- `test_reference_pins_versions`: go は `"Go 1.27"` を含む
- `test_required_topics_are_handled`: go の参照資料が `"早期 return"`・`"レシーバ"`・`"interface"` を含む（項目か「## 外した項目」のどちらかにある）

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_language_conventions_contract -v`
Expected: FAIL（ファイルが無い `FileNotFoundError`）

- [ ] **Step 3: 一次資料を原文で読み、参照資料を書く**

設計書の「3. 資料の範囲」の Go の4資料を読む。Global Constraints の基準で項目を選び、`skills/code-learning/references/go-conventions.md` に書く。冒頭には次を書く。
- 役割: AIが Go を書くときに守る書き方の根拠。演習用カタログ（`go-patterns.md`）とは別の資料で、本人に見せてよい
- 対象: `Go 1.27`
- 項目の書式（上の5欄）と、「確認」の値の意味
- `## 外した項目`: 基準を満たさず外したものと、その理由

- [ ] **Step 4: rule を書く**

`rules/go-conventions.md`。frontmatter は `paths:` に `"**/*.go"`。本文の順番は次のとおり。
1. 一文目に「プロジェクトの CLAUDE.md・docs・lint 設定・周りの既存コードとぶつかったら、プロジェクトの規約を優先する」。言語の一般的な慣例だけを扱い、ライブラリの選び方は扱わない
2. 根拠の場所: Claude Code では `~/.claude/skills/code-learning/references/go-conventions.md`、Codex CLI では `~/.agents/skills/code-learning/references/go-conventions.md`。コードを書くときに出典を出さないこと
3. 項目: 1行1項目、行末に `[Gnn]`

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m unittest tests.test_language_conventions_contract -v`
Expected: PASS

- [ ] **Step 6: コミット**（TDD の段階ごと。RED と GREEN で分ける。メッセージに段階と通ったテスト名を書く）

---

### Task 3: Kotlin の rule と参照資料

**Files:**
- Modify: `tests/test_language_conventions_contract.py`（`RULES`・`REFERENCES` に `kotlin` を足す）
- Create: `rules/kotlin-conventions.md`
- Create: `skills/code-learning/references/kotlin-conventions.md`

**Interfaces:**
- Consumes: Task 2 のテストの形とID規則
- Produces: 項目ID `K01`〜

- [ ] **Step 1: テストに kotlin を足す**: `paths` は `"**/*.{kt,kts}"`。対象の固定は `"Kotlin 2.1.0"`・`"Ktor 2.3.12"`・`"Kotest 5.9.1"`。必須の話題は `"ルーティング"`・`"モジュール"`・`"設定ファイル"`
- [ ] **Step 2: RED を確かめる**（Task 2 と同じコマンド。kotlin の subTest だけ FAIL）
- [ ] **Step 3: 参照資料を書く**: Kotlin・コルーチン・Ktor・Kotest の節に分ける。Ktor の項目は ktor.io の 3.x を読む。2.3.12 で違いうるものは、source jar の KDoc（`確認: 原文（source jar）`）か `tools/catalog-verify/kotlin/` での実行（`確認: 実行`）で確かめる
- [ ] **Step 4: rule を書く**（Task 2 の Step 4 と同じ構成。節の見出しは Kotlin・コルーチン・Ktor・Kotest）
- [ ] **Step 5: GREEN を確かめる**
- [ ] **Step 6: コミット**（RED と GREEN で分ける）

---

### Task 4: `ecc-coding-style.md` を削除する

**Files:**
- Delete: `rules/ecc-coding-style.md`
- Modify: `tests/test_instruction_graph.py:93-95`
- Modify: `README.md:539`
- Modify: `tasks/backlog.md`（「rules を `paths:` で遅延読み込みにするか」の候補から外す。「ECC由来の資産を棚卸しする」の「作り変えたもの」の行に、削除済みと書く）

`docs/codex-compatibility-audit.md` は監査した時点の記録なので直さない。この文書は、すでに削除した `ecc-testing.md` も残している。設計書の「制約」も同じ扱いに直した（2026-12-04、利用者了承）。ADR 0040 も経緯なので直さない。

- [ ] **Step 1: テストを書き換える**: `test_code_only_rule_is_path_scoped` の対象を `rules/go-conventions.md` と `rules/kotlin-conventions.md` にする。`test_ecc_coding_style_is_removed` を足す: `rules/ecc-coding-style.md` が無く、`README.md` に `ecc-coding-style` が無い
- [ ] **Step 2: RED を確かめる**: `python3 -m unittest tests.test_instruction_graph -v` → `test_ecc_coding_style_is_removed` が FAIL
- [ ] **Step 3: 削除と参照の修正**（`git rm`、README・backlog の修正）
- [ ] **Step 4: GREEN を確かめる**: 同じコマンドで PASS
- [ ] **Step 5: コミット**（RED と GREEN で分ける）

---

### Task 5: コード学習・カタログ・CLAUDE.md を rule に揃える

**Files:**
- Modify: `skills/code-learning/SKILL.md`（「## フィードバック」の節。114行目付近）
- Modify: `skills/code-learning/references/go-patterns.md:16`
- Modify: `CLAUDE.md`（「### セッション開始時の必須読み込み」の末尾、48行目付近）
- Modify: `tests/test_code_learning_contract.py`、`tests/test_instruction_graph.py`

**Interfaces:**
- Consumes: Task 1 の `WRITE_LOADS`

- [ ] **Step 1: 失敗するテストを書く**
  - `test_code_learning_contract.py` に `test_feedback_cites_conventions_only_on_difference`: SKILL.md が `"-conventions.md"` と `"rule の書き方と違ったときだけ"` と `"成功に数える"` を含む
  - 同ファイルの `test_go_catalog_points_style_items_to_rules_not_linter`: `assertIn("P3", text)` を `assertIn("go-conventions", text)` に変える。`test_go_catalog_hides_grading_points_and_drops_style_items` の「`早期 return` を含まない」は残す（16行目の書き換えでこの語を使わない）
  - `test_instruction_graph.py` に `test_codex_reads_language_conventions`: CLAUDE.md が `rules/go-conventions.md` と `rules/kotlin-conventions.md` を含む
- [ ] **Step 2: RED を確かめる**: `python3 -m unittest tests.test_code_learning_contract tests.test_instruction_graph -v`
- [ ] **Step 3: SKILL.md**: フィードバックの節に次を足す。模範解は `references/<言語>-conventions.md` の書き方に合わせる。本人の答えが rule の書き方と違ったときだけ、「最も重要な差分」に書き方の差と出典を1つ添え、根拠は `verified_fact` とする。課題の対象の能力を満たしていれば、書き方の差があっても成功に数える。本人が理由を尋ねたら出典を示す。プロジェクトの規約が違えば `repo_convention` として従う
- [ ] **Step 4: go-patterns.md の16行目**: 「慣例寄りの書き方は、基準3を満たさないので載せない。AIが書くときの規約は `rules/go-conventions.md`、根拠は `references/go-conventions.md` にある（ADR 0061）」
- [ ] **Step 5: CLAUDE.md**: 「Codex CLIでは、Go・Kotlin のファイルを書く・直す前に `rules/go-conventions.md`・`rules/kotlin-conventions.md` の該当するほうを全文読む」。`WRITE_LOADS` が `no` か `判定不能` なら、Claude Code にも同じ一行を当てる書き方にする（ホスト別の表に併記）
- [ ] **Step 6: GREEN を確かめる**（Step 2 と同じコマンド）
- [ ] **Step 7: コミット**（RED と GREEN で分ける）

---

### Task 6: ADR 0061 を書く

**Files:**
- Create: `docs/adr/0061-language-conventions-from-primary-sources.md`
- Modify: `tasks/backlog.md`（P3「各言語の公式資料から…」の項目を消す）

- [ ] **Step 0: Codex の代わりの手段を比べる**: Codex のフック（`codex/hooks.json` が使っている PreToolUse など）で、Go・Kotlin のファイルを読み書きする前に rule を差し込めるかを、Codex の hooks の公式ドキュメント（`codex-cli-best-practice` submodule と OpenAI の一次資料）で確かめる。差し込めても今回は CLAUDE.md の一行で始め、フック化は backlog に積む。差し込めなければ、その根拠を ADR の代替案に書く
- [ ] **Step 1: ADR を書く**（`docs/adr/README.md` の書式）。決定: 方式C、グローバルに置きプロジェクトを優先、`ecc-coding-style.md` の削除、出典の出し方と成功の数え方、Codex 向けの一行。ADR 0052（Read から外した慣例の行き先）と ADR 0060 の決定6を、この ADR で受けたと書く。却下した代替案: A（rule だけ）・B（skill だけ）・lint・`ecc-coding-style.md` を残す2案・Codex のフック（Step 0 の結果）。諦めること: `/compact` 後に次の `.go` を読むまで rule が消える、TS・Python の一般論が消える。Task 1 の結果と、プロジェクト階層で確かめた前提を根拠に書く
- [ ] **Step 2: backlog から P3 の項目を消す**
- [ ] **Step 3: コミット**（原則レビューのフックが走る。返った問いは利用者へそのまま出す）

---

### Task 7: 本体で仕上げる

並列セッションが終わってから行う。終わったかは `bin/detect-parallel-sessions`（本体で実行）で確かめる。

- [ ] **Step 1: push する**: `git push -u origin worktree-feat-p3-best-practices`
- [ ] **Step 2: 本体へ移る**: 利用者の了承を得て `ExitWorktree`（`keep`）。本体で `bin/detect-parallel-sessions` を実行し、ほかにいなければ `git switch worktree-feat-p3-best-practices`
- [ ] **Step 3: 合否の線を先に書く**: 実行する前に、`rules/go-conventions.md`・`rules/kotlin-conventions.md` から、出力で一意に観測できる項目を言語ごとに1つ選ぶ（例: Go のレシーバ名を1〜2文字にする）。その項目に反する入力ファイルと、合格とみなす出力（例: レシーバ名が1〜2文字に変わる）を、タスク用ファイル（`tasks/todo/p3-best-practices.md`）に書く。rule は出典を出さないと定めているので、応答に rule が引用されるかは合否に使わない
- [ ] **Step 4: ユーザー階層で効くことを確かめる**: 本体のブランチを checkout した状態（`~/.claude/rules/` に新しい rule が載っている）で、scratchpad に Step 3 の入力ファイルを置き、`claude -p` に Read させてから直させる。続けて、`.go` を読まずに新しいファイルを Write で作らせる（Task 1 の Step 3 と同じ形）。結果を Step 3 の合否の線と照らす。Task 1 の結果と食い違えば、タスク用ファイルに書いて利用者に伝える。Kotlin も同じ
- [ ] **Step 5: 全テスト**: `bash tests/run.sh --all` → 全件 PASS
- [ ] **Step 6: PR を作る**（日本語レビューのフックが走る）。作ったら本体を `main` に戻す
