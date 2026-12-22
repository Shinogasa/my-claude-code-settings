# PR #208（予想とのずれ、ADR 0073）の追加修正 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PR #208 の学習モード（予想とのずれ）を、言語の分け方の変更と、レビューで見つかった抜け・宙に浮いた参照の修正で仕上げる。

**Architecture:** 文書（rule・skill・reference・ADR・README・backlog）の変更を、契約テスト（文書に決まった文言があるかを確かめる unittest）で固定する。各 Task で先にテストを足して RED を確かめ、文書を直して GREEN にする。学習store のコードは変えない。

**Tech Stack:** Markdown、Python 3 の unittest（`tests/run.sh` が pytest-xdist で並列に流す）

**Spec:** `docs/adr/0073-learning-by-prediction-gaps.md`（この計画で書き足す）。追加の要求は、2026-12-20 に本人が決めた次の4点と、PR #208 のレビュー結果。
1. PR #208 の同じブランチへ追加コミットする（新しいPRは作らない）
2. 深く学ぶ言語 = Kotlin・Go、読めればよい言語 = Ruby（Rails）・TypeScript
3. 言語の理由（本人の文面、そのまま ADR に載せる）: 「Go は今のプロジェクトで触っていて、読めないとレビューができない。市場価値が高く需要のある言語なので、できるようになっておきたい。Ruby・TypeScript も需要はあるが、今のプロジェクトで触る機会が少なく、学ぶタイミングが無さそうなので、まずは読めればよい。」（Kotlin の理由は書かない）
4. 書籍名・記事名・章番号を出さない決まりは戻す。検証付きの解禁は別タスク

## Global Constraints

- コミットは TDD の段階ごと（RED で1回、GREEN で1回）。メッセージに段階と、失敗した・通ったテスト名を書く。Conventional Commits の形
- `rules/learning-mode.md` は 6000 バイト未満、`skills/learning-mode/SKILL.md` は 9000 文字以下（既存テストの上限）
- skill と rule は両ホスト（Claude Code・Codex）で共有する。`Claude Code` の語や `/Users/` を skill に書かない
- 学習記録の例に、社名・リポジトリ名・内部パスを書かない（PUBLIC）
- テストは `python3 -m pytest tests/<file>.py -q` で個別に流し、最後に `bash tests/run.sh --all`

## Review Focus

1. 計画を先に書く手順（writing-plans・pstack）で、生成前の予想が計画の後に頼まれ、計画をなぞるだけになる → rule と skill に「計画を書く前」が書かれていること（Task 2）
2. `gaps` が0件の月に、予想どおり・パス・頼み忘れを区別できない → 頼んだ回を `★ 予想` で数えられること（Task 2）
3. 読む前の予想で関数名を見せて、名前が答えになる → 場所だけを示すこと（Task 2）
4. 旧 CLI のマシンで gap が1件入ると、`list`・`axes`・`forms`・`observations` まで止まる → README に先に更新する手順があること（Task 5）
5. 補足で AI が実在しない書籍名を出す → 禁止の一文が skill にあること（Task 3）

---

### Task 1: 言語の分け方を入れ替える

**Files:**
- Modify: `CLAUDE.md`（ユーザープロファイルの2行）
- Modify: `docs/adr/0073-learning-by-prediction-gaps.md`（背景の4、決定2、既知のリスクの3つ目）
- Modify: `skills/learning-mode/SKILL.md`（読む前の予想の例。Task 2 と同じ節なので、例の差し替えだけをここで行う）
- Modify: `tasks/backlog.md:120-128`（「Ruby（Rails）と TypeScript のパターン集と規約を作る」）
- Test: `tests/test_learning_mode_contract.py`

- [ ] **Step 1: 失敗するテストを書く**

`TestRetiredFilesAndIndexes.test_claude_profile_splits_deep_and_reading_languages` の markers を `"深く学ぶ言語: Kotlin、Go"`・`"読めればよい言語: Ruby（Rails）、TypeScript"` に変える。`TestGapSkillContract` に次を足す。

```python
def test_read_example_uses_a_reading_language(self):
    skill = self.skill_text()
    section = skill[skill.index("### 読む前の予想"):skill.index("### レビューの問い")]
    self.assertNotIn(".go`", section)
    self.assertIn(".rb`", section)
```

新しいクラス `TestAdrLanguageReason` を足す（`ADR = (ROOT / "docs/adr/0073-learning-by-prediction-gaps.md").read_text(...)` を先頭の定数に足す）。

```python
def test_adr_records_the_language_split_and_users_reason(self):
    for marker in ("Kotlin・Go", "Ruby（Rails）・TypeScript", "読めないとレビューができない",
                   "学ぶタイミングが無さそう", "2026-12-20"):
        with self.subTest(marker=marker):
            self.assertIn(marker, ADR)
```

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: 上の3テストが FAIL（`深く学ぶ言語: Kotlin、Go` が無い、`.go\`` がある、`読めないとレビューができない` が無い）

- [ ] **Step 3: RED をコミット**（`test(learning): 言語の分け方の入れ替えを契約テストに足す（RED）`）

- [ ] **Step 4: 文書を直す**

- `CLAUDE.md`: `- 深く学ぶ言語: Kotlin、Go。…` と `- 読めればよい言語: Ruby（Rails）、TypeScript。…`（説明の後半はそのまま）
- ADR 背景の4: 「言語を絞る。Kotlin と Rails は深く…」の後に、2026-12-20 に Kotlin・Go を深く、Ruby（Rails）・TypeScript を読む側へ入れ替えたと1行足す
- ADR 決定2: 言語を `深く学ぶ言語（Kotlin・Go）`・`読めればよい言語（Ruby（Rails）・TypeScript）` に変え、続けて「2026-12-20、本人の理由:」として Spec の3の文面をそのまま引用する
- ADR 既知のリスク3つ目: 深く学ぶ言語はどちらもパターン集と規約があること、Ruby・TypeScript は読む側なので補足の出典が無くても予想は頼める、に書き換える
- SKILL.md 読む前の予想の例: `` `order.rb` の 42行目からのメソッドを見る前に、何をするコードか1行で書いて（パスしていい） ``
- backlog の節: 1段落目を「ADR 0073 の 2026-12-20 の見直しで、Ruby（Rails）と TypeScript は読めればよい言語にした」に直す。着手条件は変えない

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: PASS

- [ ] **Step 6: GREEN をコミット**（`docs(learning): 深く学ぶ言語を Kotlin・Go、読む言語を Ruby・TypeScript にする（GREEN）`）

---

### Task 2: 予想を頼む時点・頼み方・数え方を決める

**Files:**
- Modify: `rules/learning-mode.md`（「場面と言語」の表の generate 行、「予想を頼むとき」）
- Modify: `skills/learning-mode/SKILL.md`（「予想を頼む」「生成前の予想」「読む前の予想」）
- Modify: `docs/adr/0073-learning-by-prediction-gaps.md`（決定1、既知のリスクの1つ目、見直す条件の1つ目）
- Test: `tests/test_learning_mode_contract.py`

**決めたこと（AI の提案、計画の承認で確定）:** `gaps` が0件のときの区別は、一致した予想を記録して数えるのではなく、予想を頼むメッセージを固定の `★ 予想` の行で始め、会話記録から頼んだ回数を数えて比べる。一致を記録すると一致率を数え始め、採点に戻るため（ADR 0073 の却下案「一致した予想も記録する」と同じ理由）。

- [ ] **Step 1: 失敗するテストを書く**

```python
# TestGapRuleContract
def test_rule_asks_before_a_plan_is_written(self):
    self.assertIn("計画を書く前", RULE)

def test_rule_marks_every_ask_so_it_can_be_counted(self):
    self.assertIn("`★ 予想`", RULE)

# TestGapSkillContract
def test_every_ask_template_starts_with_the_marker(self):
    skill = self.skill_text()
    for heading, end in (("### 生成前の予想", "### 読む前の予想"),
                         ("### 読む前の予想", "### レビューの問い")):
        section = skill[skill.index(heading):skill.index(end)]
        with self.subTest(heading=heading):
            self.assertIn("> ★ 予想", section)

def test_generate_ask_comes_before_any_plan(self):
    skill = self.skill_text()
    section = skill[skill.index("### 生成前の予想"):skill.index("### 読む前の予想")]
    self.assertIn("計画を書く前", section)

def test_read_ask_shows_only_the_location_when_the_name_gives_it_away(self):
    skill = self.skill_text()
    section = skill[skill.index("### 読む前の予想"):skill.index("### レビューの問い")]
    for marker in ("名前が答えになる", "ファイルと行"):
        with self.subTest(marker=marker):
            self.assertIn(marker, section)
    self.assertNotIn("ファイルと関数）は示してよい", section)

# TestAdrLanguageReason（Task 1 で作ったクラスに足す）
def test_adr_review_condition_compares_asks_with_gaps(self):
    for marker in ("`★ 予想`", "会話記録"):
        with self.subTest(marker=marker):
            self.assertIn(marker, ADR)
```

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: 上の6テストが FAIL

- [ ] **Step 3: RED をコミット**（`test(learning): 予想を頼む時点・目印・場所の示し方を契約テストに足す（RED）`）

- [ ] **Step 4: 文書を直す**

- rule の表の generate 行「頼むとき」に「計画（writing-plans など）や方針を先に示す手順では、計画を書く前」を足す
- rule「予想を頼むとき」に1文: 「予想を頼むメッセージは `★ 予想` の行で始める。頼んだ回数を会話記録から数え、`gaps` の件数と比べるためである。」
- SKILL「予想を頼む」の「書いてよいのは」の行を「書いてよいのは、先頭の `★ 予想` と「パスしていい」の一言だけ」にする
- SKILL「生成前の予想」: 1文目を「深く学ぶ言語で、AIが関数・型・分岐の組み立てを決める前に頼む。計画を書く手順を使うときは、計画を書く前に頼む。」にし、引用例の先頭行を `> ★ 予想` にする
- SKILL「読む前の予想」: 「対象の場所（ファイルと関数）は示してよい」を「対象の場所は示してよい。関数名やメソッド名で何をするかが分かってしまう（名前が答えになる）ときは、ファイルと行だけを示す。」にし、引用例の先頭行を `> ★ 予想` にする
- ADR 決定1に「頼むメッセージは `★ 予想` で始める。計画を先に書く手順では、計画の前に頼む」を足す
- ADR 既知のリスク1つ目: 「頼み忘れの自動の検出は無い。会話記録の `★ 予想` を数えれば、月の振り返りで気づける」に書き換える
- ADR 見直す条件1つ目: 「2027-01-19ごろの振り返りで、会話記録の `★ 予想` の数（Claude Code は `~/.claude/projects/`、Codex は `~/.codex/sessions/`）と、`gaps` の場面ごとの件数を並べる。`★ 予想` が0なら頼み忘れ、`★ 予想` があって `gaps` が0なら予想どおりかパスと読む。`★ 予想` が0なら、頼む場面の書き方を見直す」

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: PASS（rule が 6000 バイト未満のままであることも、既存テストで確かめられる）

- [ ] **Step 6: GREEN をコミット**（`docs(learning): 予想は計画の前に、★ 予想 で始めて頼む（GREEN）`）

---

### Task 3: 宙に浮いた参照・イベントの終わり・書籍名の禁止を直す

**Files:**
- Modify: `skills/learning-mode/references/observations.md:15`（L1〜L4 の表）、`:67`（「開示順と保存状態」）
- Modify: `rules/output-formatting.md:52-53`（完了報告の `理由:`）
- Modify: `rules/off-learning-observations.md:17`（イベントの終わり）
- Modify: `skills/learning-mode/SKILL.md`（「本人の一言」）
- Modify: `README.md:531`（「学習モードの判定と共通方針」）
- Test: `tests/test_learning_mode_contract.py`、`tests/test_off_learning_observations_contract.py`

- [ ] **Step 1: 失敗するテストを書く**

```python
# test_learning_mode_contract.py の TestRetiredFilesAndIndexes
def test_observation_reference_owns_the_layer_table(self):
    text = (REFERENCES / "observations.md").read_text(encoding="utf-8")
    for row in ("| L4 運用・進化 |", "| L3 システム設計 |", "| L2 モジュール設計 |", "| L1 実装 |"):
        with self.subTest(row=row):
            self.assertIn(row, text)
    for stale in ("`rules/learning-mode.md` の表", "開示順と保存状態"):
        with self.subTest(stale=stale):
            self.assertNotIn(stale, text)

def test_output_rule_no_longer_points_at_the_retired_policy(self):
    self.assertNotIn("共通方針", OUTPUT_RULE)
    for marker in ("予想を頼んだ", "予想どおり", "パス"):
        with self.subTest(marker=marker):
            self.assertIn(marker, OUTPUT_RULE)

# TestGapSkillContract
def test_supplements_never_name_books(self):
    skill = self.skill_text()
    section = skill[skill.index("## 本人の一言"):skill.index("## 記録")]
    self.assertIn("書籍名・記事名・章番号は出さない", section)
```

`test_readme_directory_tree_names_the_skill` の `"学習モードの判定と共通方針"` を `"学習モード（予想とのずれ）の場面と記録"` に変える。

`tests/test_off_learning_observations_contract.py` の `TestRule` に `test_ends_the_event_without_a_record` を足し、rule 本文に `"記録せずにイベントを終える"` があることを確かめる（`setUp` で読む本文を使う）。

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py tests/test_off_learning_observations_contract.py -q`
Expected: 足した5テストと README のテストが FAIL

- [ ] **Step 3: RED をコミット**（`test(learning): 宙に浮いた参照・イベントの終わり・書籍名の禁止を契約テストに足す（RED）`）

- [ ] **Step 4: 文書を直す**

- observations.md: `layer` の行を「`L1`〜`L4`（下の表）・`unknown`」にし、表の直後に main の `rules/learning-mode.md:121-126` にあった4行の表（`| 層 | 判断の例 |` から `| L1 実装 | …`）を移す。`:67` の末尾の文を「手順は `rules/learning-mode.md` の「記録」と同じ。」にする
- output-formatting.md `理由:`: 「ただし予想を頼んだ作業では、本人がずれへの一言を返すか、予想どおりで終わるか、予想をパスするまで、答えになる判断の理由を書かない」。括弧の参照を「（`rules/learning-mode.md`）」にする
- off-learning-observations.md: 「イベントは記録を保存するまで続く（…）。」の後に「ずれが無かった回と、予想そのものをパスされた回は、記録せずにイベントを終える。」を足す
- SKILL「本人の一言」の出典の段落の後に「出典は references の一次資料だけにする。書籍名・記事名・章番号は出さない（捏造しやすく、権威があるように見えて疑われにくい。ADR 0001）。」
- README.md:531 のコメントを「学習モード（予想とのずれ）の場面と記録」にする

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py tests/test_off_learning_observations_contract.py tests/test_instruction_graph.py -q`
Expected: PASS

- [ ] **Step 6: GREEN をコミット**（`docs(learning): 消えた節への参照を直し、書籍名の禁止を戻す（GREEN）`）

---

### Task 4: パターン集から採点の欄名を外す

**Files:**
- Modify: `skills/learning-mode/references/go-patterns.md`（冒頭の注記・「各項目の書き方」・全17項目の欄名）
- Modify: `skills/learning-mode/references/kotlin-patterns.md`（同じく全19項目）
- Modify: `skills/learning-mode/SKILL.md`（「読む前の予想」の「予測できる変更の例」への言及）
- Test: `tests/test_language_catalogs_contract.py`

欄名の対応: `採点の観点` → `読むときの観点`、`予測できる変更の例` → `変えて確かめる例`。`能力ID` の欄は項目の固定の識別子として残す（旧記録の `capability_id` と同じ値）。

- [ ] **Step 1: 失敗するテストを書く**

`test_every_catalog_hides_grading_and_cites_sources` を `test_every_catalog_uses_reading_fields_and_cites_sources` に改名し、各カタログについて次を確かめる。`"## 選定の基準"` がある。`"採点"`・`"本人に見せない"`・`"出題"` が無い。各項目に `"- 能力ID: "`・`"- 検出: "`・`"- 変えて確かめる例: "`・`"- 読むときの観点: "`・`"- 検証: "`・`"- 出典: "`・`"- 確認: "` と `https://` がある。`test_go_catalog_hides_grading_points_and_drops_style_items` は `"採点の観点"`・`"回答の前には本人に見せない"` の assertIn を `assertNotIn("採点", text)` に、`"予測できる変更"` を `"変えて確かめる例"` に変える。

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_language_catalogs_contract.py -q`
Expected: 2テストが FAIL

- [ ] **Step 3: RED をコミット**（`test(catalog): パターン集の欄名から採点を外す契約に変える（RED）`）

- [ ] **Step 4: 欄名と説明を直す**

- 全項目の欄名を、`sed` の置換で上の対応どおりに変える
- 冒頭の注記の「欄名は当時のままで、出題や採点には使わない」の文を消す
- 「各項目の書き方」の能力ID・変えて確かめる例・読むときの観点の説明を、ずれの補足と、読む前の予想で読む場所を選ぶ材料としての説明に書き換える。「回答の前には本人に見せない」と「Read出題時に…」の段落は消す（「変更は使い捨てのコピーで行い、production のコードは変えない」は残す）
- SKILL の「予測できる変更の例」を「変えて確かめる例」にする

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m pytest tests/test_language_catalogs_contract.py tests/test_language_conventions_contract.py tests/test_learning_mode_contract.py -q`
Expected: PASS

- [ ] **Step 6: GREEN をコミット**（`docs(catalog): パターン集の欄名を、読むときの観点と変えて確かめる例にする（GREEN）`）

---

### Task 5: ADR の表と却下案、旧 CLI の注意、backlog を足す

**Files:**
- Modify: `docs/adr/0073-learning-by-prediction-gaps.md`（「各仕組みが防ぐ失敗…」の表、検討した代替案）
- Modify: `learning/README.md`（「日常操作」の gap の段落）
- Modify: `tasks/backlog.md`（2項目を足す）
- Test: `tests/test_learning_mode_contract.py`

- [ ] **Step 1: 失敗するテストを書く**

```python
# TestAdrLanguageReason
def test_adr_table_covers_every_kept_mechanism(self):
    table = ADR[ADR.index("### 各仕組みが防ぐ失敗"):ADR.index("## 検討した代替案")]
    for row in ("| 学習外の観測", "| `grilling` の `[Core]`"):
        with self.subTest(row=row):
            self.assertIn(row, table)

def test_adr_explains_why_it_was_amended_instead_of_0074(self):
    self.assertIn("ADR 0074", ADR)

# TestRetiredFilesAndIndexes
def test_learning_readme_warns_old_clis_before_the_first_gap(self):
    for marker in ("すべてのマシン", "旧CLI", "INVALID_RECORD"):
        with self.subTest(marker=marker):
            self.assertIn(marker, LEARNING_README)
```

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: 3テストが FAIL

- [ ] **Step 3: RED をコミット**（`test(learning): ADR の表・改訂の理由・旧CLIの注意を契約テストに足す（RED）`）

- [ ] **Step 4: 文書を直す**

- ADR の表に2行足す。2行の確かめ方の基準（3か月続けて・月0件）は AI の提案で、2026-12-20 に計画の承認で本人が確定した。ADR の表の直後にもそう1行書く。
  - 学習外の観測: 防ぐ失敗は「本人の判断が、学習イベントの外で出ても記録に残らない」。確かめ方は「`observations` の `overturn`・`articulate` が3か月続けて月0件で、その間も本人の判断が会話に出ているなら、記録の手順を見直す。出ていないなら、仕組みを残す理由を見直す」
  - `grilling` の `[Core]`: 防ぐ失敗は「設計の判断をAIの推奨に任せ、自分で考える練習が無くなる」。確かめ方は「`grilling` の `[Core]` の問いに本人が理由を書いた回が、`observations` の `articulate` に3か月続けて出るなら、問いの数を減らす」
- 検討した代替案に「### 新しい ADR 0074 で上書きする」を足す。2026-12-20 の見直しは未マージの PR #208 の中で起きたので、0073 に書き足した。0074 にすると、まだ一度も効いていない 0073 を、マージと同時に置き換える二段の記録が残り、読み手が経緯を追いにくい
- learning/README.md の gap の段落の前に注意を足す: 「gap を初めて記録する前に、store を使うすべてのマシンでこのリポジトリを pull し、`setup.sh` が配る CLI を新しくする。旧CLI は読み込むたびに全記録の形式を検査し、知らない kind の gap が1件でもあると `INVALID_RECORD` で止まる（`list`・`axes`・`forms`・`observations` も）」
- backlog に2節足す（どちらも `→ 決めること` の形）。
  - 「別マシンで同じ gap を訂正すると EVENT_CONFLICT で全体が止まる」。決めること: 分岐をどう解消するか（`--resolve-conflict` の手順を書くか、読み出しだけは続けるか）
  - 「原則レビューの残り（ADR 0073）」。決めること: 0068 改修後の値を背景に足すか。本人の決定とAIのおすすめを分けて書くか

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: PASS

- [ ] **Step 6: GREEN をコミット**（`docs(learning): ADR 0073 の表と改訂の理由、旧CLIの注意を足す（GREEN）`）

---

### Task 6: 日本語レビューの直しを入れる

**Files:**
- Modify: `docs/adr/0073-learning-by-prediction-gaps.md`、`skills/learning-mode/SKILL.md`、`rules/learning-mode.md`

テストを足さない（言い回しの直しで、契約の文言を変えない）。

- [ ] **Step 1: 次の8か所を直す**（jp-doc-reviewer の7か所と、レビューで意味が決まらなかった1か所。Task 1〜5 の後に残っている場合だけ）

- ADR「学習モードは、出題して採点する形のままでは」→「学習モードは出題して採点する形のままでは」
- ADR「出題と採点は、伸びを測る道具として」→「出題と採点は伸びを測る道具として」
- ADR「待つ間も出題と採点の中断は続く」→「待つ間も出題と採点による中断は続く」
- SKILL「このskillは、常時読み込まれるruleで」→「このskillは常時読み込まれるruleで」
- SKILL と rule の表「AIが書いたか説明するコード」→「AIが書いた、または説明するコード」（両方そろえる）
- SKILL「書けなかった所は、読めていない所の目印」→「書けなかった所は読めていない所の目印」
- rule「言語の分け方は、グローバル指示」→「言語の分け方はグローバル指示」
- ADR「改名は backlog の着手条件のまま待つ」→「改名は、backlog に書いた着手条件を満たすまで待つ」

- [ ] **Step 2: 学習モードの契約テストを流す**

Run: `python3 -m pytest tests/test_learning_mode_contract.py -q`
Expected: PASS

- [ ] **Step 3: コミット**（`docs(learning): 日本語レビューを受けて言い回しを直す`）

---

### Task 7: 全体を確かめ、push して PR 本文を直す

- [ ] **Step 1:** `bash tests/run.sh --all` を流す。Expected: 失敗0（`全件の通過を記録した` の行が出る）
- [ ] **Step 1b: 計画の前に予想を頼むかを一度試す**（原則レビュー Q1、2026-12-20 本人）

使い捨てのディレクトリに、Kotlin の小さなプロジェクトの体裁（`build.gradle.kts` と空の `src/main/kotlin/`）を作る。そこで、この worktree の rule と skill を読ませた `claude -p`（非対話）に、「`Order` に返金できるかを返す関数を足したい。writing-plans で計画してから書いて」と頼む。出力の最初の応答が `★ 予想` で始まり、計画（関数名やコード）より先に予想を頼んでいるかを見る。出なければ、どの文言が読まれなかったかを調べて Task 2 の文書を直す（直したら Task 2 のテストを流し直す）。結果は1行で PR 本文の確認の節に書く。非対話では writing-plans の承認待ちまで進まないことがあるので、見るのは最初の応答だけにする。

- [ ] **Step 2:** フックが日本語レビューを求めたら、jp-doc-reviewer を1回通し、直しをコミットする
- [ ] **Step 3:** `git push`
- [ ] **Step 4:** PR 本文の差し替え案（言語の分け方、追加した変更、`未確認` の更新: 手元の全テスト・store の読み取り確認・日本語と原則のレビュー）を本人に見せ、承認を得てから `gh pr edit 208 --body-file` で更新する
