# 学習外の観測の記録（T5）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Value:** 本人の判断力が実際に表れる学習イベントの外の場面を、強みと弱みの両面で後から数えて振り返れるようにする（自己評価の補正、推移の追跡、学習の題材、評価面談の資料）。各タスクは、この記録が欠けずに残り、後で読めることに役立つ。ただし Codex CLI には一行を確かめるフックが無いので、Codex での書き忘れは年1回の棚卸しまで見つからず、記録が欠けることがある。

**Goal:** 学習イベントの外で出た overturn・articulate・critiqued を、学習store に kind `observation` として1件ずつ保存・集計でき、AI が毎回の応答で一行を出すよう rule とフックで促す。

**Architecture:** `bin/learning_store/schema.py` に observation の検証を足し、`records/observation/` へ既存の保存・訂正の仕組みで書く。CLI に `observations` サブコマンド（一覧と集計）を足す。拾い方は `rules/off-learning-observations.md`（毎セッション読まれる）に短く書き、手順と手がかりの一覧は `skills/learning-mode/references/observations.md` に置く。Claude Code の Stop フックが一行の有無を確かめる。

**Tech Stack:** Python 3（標準ライブラリのみ）、unittest、bash（setup.sh）

**Spec:** `docs/adr/0063-off-learning-observations.md` の「決定」節

## Global Constraints

- kind は `observation`、mode は `overturn`・`articulate`・`critiqued`、`schema_version` は 2 だけ
- frontmatter のキーと順序: `schema_version, id, event_id, observed_at, kind, mode, verdict, work_type, layer, project, session_id, supersedes`
- `verdict`: `valid`・`invalid`・`undetermined`
- `work_type`: `design`・`implementation`・`review`・`investigation`・`operation`・`other`
- `layer`: `L1`・`L2`・`L3`・`L4`・`unknown`
- `project`: 空でない文字列。`session_id`: 空でない文字列か `null`
- 本文は4つの見出しを持つ: `## 本人の発言`・`## 覆されたAIの案`・`## 本人の基準`・`## AIの穴`（当てはまらない見出しの中身は `なし`）
- 一行の書式: `学習外の観測: <mode> — <抽象化した要約>` か `学習外の観測: なし`
- 既存の decision・code・operation の挙動は変えない
- コメントと文書は日本語。ADR の番号は 0063
- Codex CLI には一行を確かめるフックを付けない（rule の文面だけで守る。原則レビュー P07a でユーザーが選択、2026-12-05）。rule に、Codex では確かめる仕組みが無く、書き忘れは年1回の棚卸しまで分からないことを書く

## Review Focus

1. observation が1件でもある store で `list`（`capability_id` 前提）・`axes`・`forms` が落ちないこと → Task 2 にテスト
2. 本文の見出しが欠けた record、`session_id` に空文字を渡した record が保存されないこと → Task 1 にテスト
3. 非対話の起動（`claude -p`、`bin/claude-headless`）でフックが差し戻さないこと（スクリプトの出力に一行が混ざる・止まるのを防ぐ）→ Task 3 にテスト
4. 推敲で起きやすい揺れ（全角コロン、`—` の代わりに `-`）の一行を受け付けること → Task 3 にテスト
5. 訂正 record（当否を後で直す）が一覧で末尾だけ出て、集計で二重に数えないこと → Task 2 にテスト

---

### Task 1: schema に observation を足す

**Files:**
- Modify: `bin/learning_store/schema.py`
- Modify: `bin/learning_store/store.py`（`save_record` の版の確認に observation を足す）
- Test: `tests/test_learning_store.py`（新しいクラス `ObservationSchemaTests`）

**Interfaces:**
- Produces: `schema.OBSERVATION_KEYS: Tuple[str, ...]`、`schema.OBSERVATION_MODES = ("overturn", "articulate", "critiqued")`、`schema.VERDICTS`、`schema.WORK_TYPES`、`schema.LAYERS`、`schema.OBSERVATION_HEADINGS`。`frontmatter_keys(2, "observation")` が `OBSERVATION_KEYS` を返す。`MODES["observation"]`

- [ ] **Step 1: 失敗するテストを書く**

`StoreFixture` に `observation_payload(**overrides)` を足す（Global Constraints の全キー、`mode="overturn"`、`verdict="valid"`、`work_type="design"`、`layer="L2"`、`project="my-claude-code-settings"`、`session_id=str(uuid.uuid4())`、4見出しの本文、`supersedes=[]`）。テスト:
- `test_observation_round_trips_fields`: 保存して成功し、ファイルの frontmatter のキー順が `OBSERVATION_KEYS` と一致し、`records/observation/<年>/` の下にある
- `test_observation_accepts_null_session_id`: `session_id=None` で保存でき、`session_id: null` が書かれる
- `test_observation_rejects_invalid_fields`: 次の各 subTest で `INVALID_RECORD`。未知の mode（`defer`）、`verdict="maybe"`、`work_type="coding"`、`layer="L5"`、`project=""`、`session_id=""`、`schema_version=1`、見出し `## AIの穴` が無い本文、`capability_id` を余分に持つ
- `test_observation_correction_replaces_head`: 同じ event に `supersedes=[最初のid]`・`verdict="invalid"` の訂正を保存でき、2件目を末尾以外に向けると `INVALID_SUPERSEDES`

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m pytest tests/test_learning_store.py -k Observation -q`
Expected: FAIL（`kindまたはmodeが不正です` など）

- [ ] **Step 3: 実装する**

`validate_input` で `kind == "observation"` を先に分岐し、`_validate_observation(value: dict) -> Record` で検証する（キー集合、各値の集合、`project` の空でない文字列、`session_id` の文字列か null、本文の4見出し、id・event_id・observed_at・supersedes は既存の検証を使う）。`version == 2` の kind の許可に `observation` を足す。`save_record` の「版1は再送だけ」の確認はそのままでよい（observation は版2しか通らない）

- [ ] **Step 4: 通過を確かめる**

Run: `python3 -m pytest tests/test_learning_store.py -q`
Expected: PASS（既存のテストも含めて全部）

- [ ] **Step 5: コミット**（TDD の RED と GREEN で分ける。CLAUDE.md の決まり）

### Task 2: `observations` サブコマンドと、既存の一覧から observation を外す

**Files:**
- Modify: `bin/learning_store/store.py`（`list_observations` を足す。`list_records` から observation を除く）
- Modify: `bin/learning-store.py`（サブコマンド `observations`）
- Test: `tests/test_learning_store.py`（新しいクラス `ObservationsListTests`）

**Interfaces:**
- Consumes: Task 1 の `OBSERVATION_MODES`・`VERDICTS`・`LAYERS`・`observation_payload`
- Produces: `list_observations(env, mode: Optional[str], since: Optional[str], until: Optional[str]) -> Dict`。CLI は `learning-store.py observations [--mode M] [--since YYYY-MM-DD] [--until YYYY-MM-DD]`。返り値:
  `{"ok": True, "records": [末尾のrecord（observed_at は event の最初の日）...], "count": n, "by_month": {"YYYY-MM": {"overturn": n, "articulate": n, "critiqued": n}}, "by_verdict": {"valid": n, "invalid": n, "undetermined": n}, "by_layer": {"L1": n, ..., "unknown": n}}`。集計は絞り込んだ後の records で数える

- [ ] **Step 1: 失敗するテストを書く**
- `test_observations_lists_heads_and_counts`: 2つの月・3つの mode の fixture で、`count`・`by_month`・`by_verdict`・`by_layer` が期待どおり
- `test_observations_filters_by_mode_and_period`: `--mode critiqued` と `--since`/`--until`（両端を含む）で絞れる
- `test_observations_counts_correction_once`: 訂正 record があっても1件で、`verdict` は訂正後、月は最初の record の日（`_first_seen`）
- `test_list_axes_forms_ignore_observations`: observation がある store で `list`・`axes`・`forms` が成功し、observation を含めない
- `test_observations_rejects_bad_arguments`: `--mode defer`、`--since 2026-13-01` は終了コード 2 と `INVALID_INPUT`

- [ ] **Step 2: 失敗を確かめる**（`-k "Observations or ignore_observations"`、`invalid choice` や KeyError で FAIL）

- [ ] **Step 3: 実装する**。`list_axes` と同じく `analyze_history`・`conflicting_events`・`_first_seen` を使う。`list_records` は `kind == "observation"` の末尾を除いてから数える

- [ ] **Step 4: 通過を確かめる**（`python3 -m pytest tests/test_learning_store.py -q` が PASS）

- [ ] **Step 5: コミット**（RED・GREEN）

### Task 3: 一行を確かめる Stop フック

**Files:**
- Create: `hooks/off-learning-observation-check.py`
- Modify: `settings.json.template`（Stop に登録。既存の `code-learning-check.py` と同じ `if [ -f ... ]` の形）
- Test: `tests/test_off_learning_observation_check.py`

**Interfaces:**
- Consumes: `hooks/hook_support.py` の `read_entries`・`after_last_compact`・`since_last_prompt`・`emit`、`TranscriptError`
- Produces: `OBSERVATION_LINE`（正規表現）と `check(payload: dict, env: Mapping[str, str]) -> Optional[dict]`

- [ ] **Step 1: 非対話の見分け方を調べる**

`claude -p` と対話の起動で、フックが見られる手がかり（環境変数 `CLAUDE_CODE_ENTRYPOINT` の値、Stop の入力 JSON のキー）がどう違うかを一次資料（`claude-code-best-practice/` と公式の hooks のドキュメント）で確かめる。資料で決まらなければ、`bin/claude-headless` で短い実行をして、フックの入力をファイルに書き出して見る。決めた手がかりをフックの docstring に出典つきで書く。見分けられなければ、差し戻さず systemMessage で「確認していない」と出す（③を①に畳まない）

- [ ] **Step 2: 失敗するテストを書く**（`tests/test_code_learning_check.py` と同じく、一時の会話記録を作ってフックを subprocess で呼ぶ）
- `test_blocks_when_line_missing`: 人のプロンプトの後に一行の無い本文 → `decision: block`。reason に書式2つを含む
- `test_accepts_observation_and_none_lines`: `学習外の観測: overturn — 案が変わった`・`学習外の観測: なし`・`学習外の観測：articulate - 基準`（全角コロンと `-`）→ 何も出さない
- `test_uses_last_assistant_message`: 会話記録に無くても入力の `last_assistant_message` に一行があれば通す
- `test_reports_only_on_second_stop`: `stop_hook_active: true` で一行が無い → block せず systemMessage
- `test_skips_non_interactive`: Step 1 で決めた手がかりのとき → 何も出さない
- `test_reports_unreadable_transcript`: 会話記録のパスが無い → systemMessage（「確認していない」）
- `test_registered_in_settings_template`: `settings.json.template` の Stop に `off-learning-observation-check.py stop` がある

- [ ] **Step 3: 失敗を確かめる**（`python3 -m pytest tests/test_off_learning_observation_check.py -q` が FAIL）

- [ ] **Step 4: 実装する**。`code-learning-check.py` の `check`・`main` の形にそろえる（例外は終了コード1で画面に出す）。block の reason は「毎回の応答の末尾に、`rules/off-learning-observations.md` の一行を書く」と書式2つ

- [ ] **Step 5: 通過を確かめる**（同じコマンドが PASS）

- [ ] **Step 6: コミット**（RED・GREEN）

### Task 4: rule・手順・運用文書

**Files:**
- Create: `rules/off-learning-observations.md`（`paths:` を付けない）
- Create: `skills/learning-mode/references/observations.md`
- Modify: `CLAUDE.md`（Codex の必須読み込みの一覧に足す）、`tests/test_instruction_graph.py` の `SESSION_RULES`
- Modify: `learning/README.md`（observation の節、会話を入れない決まりの例外、`observations` の使い方、棚卸しでの突き合わせ手順）
- Test: `tests/test_off_learning_observations_contract.py`

**Interfaces:**
- Consumes: Task 1〜3 の書式・CLI・フック名

- [ ] **Step 1: 失敗する契約テストを書く**。rule について: 一行の書式2つ、3種の基準の要点（「案が結果として変わった」「問われずに」「学習イベントの中は対象外」「harness が生成した」）、`references/observations.md` へのパス、「store を引き、過去の回数を確かめてから指摘」、学習OFF でも拾う旨、`hooks/off-learning-observation-check.py`、Codex には確かめるフックが無い旨を含む。行数は40行以下（毎回読まれるため）。reference について: 4見出し、frontmatter の欄、`learning-store.py observations --mode critiqued`、抽象化ルール（`SKILL.md` の「抽象化ルール」）への参照、手がかりの一覧（研究ノートの H3「AI のおすすめに理由を書かずに乗る」など）、業務か個人かの判定（remote の持ち主、判定できなければ聞く）、`session_id` の取り方（Claude Code は `CLAUDE_CODE_SESSION_ID`、取れなければ null）。`learning/README.md` に「observation」と「棚卸し」と「元の jsonl」

- [ ] **Step 2: 失敗を確かめる**（`python3 -m pytest tests/test_off_learning_observations_contract.py tests/test_instruction_graph.py -q` が FAIL）

- [ ] **Step 3: 文面を書く**。`writing-for-agents` skill に従う。保存の手順は既存の学習記録と同じ（`learning-store.py status` で確かめ、`record --input`、失敗したら未保存と明示）

- [ ] **Step 4: 通過を確かめる**（同じコマンドが PASS）

- [ ] **Step 5: コミット**（RED・GREEN）

### Task 5: 仕上げ

- [ ] ADR 0063 の `status` を `accepted` にし、実装で変わった点があれば決定を直す。一覧の状態も直す
- [ ] `bash tests/run.sh --all` を、未コミットの変更が無い作業ツリーで流して PASS
- [ ] `superpowers:requesting-code-review` でブランチ全体をレビューする
- [ ] push して PR を作る。PR 本文に、マージ後の手順を書く: 本体を pull → `setup.sh` を実行（`settings.json.template` を変えたため）→ その後に observation を書き始める
