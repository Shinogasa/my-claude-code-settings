# 読ませる文章と問いの言語検査フック 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ターンの最後の報告と `AskUserQuestion` の問いが英語なら、Stop と PreToolUse のフックで差し戻し、日本語で出し直させる。

**Architecture:** 1つのフック `hooks/reply-language-check.py` を、引数 `stop` と `ask` で2つのイベントに使い分ける。
英語の判定は `bin/measure-response-language.py` の `language_of` を `importlib` で読み込んで使う（`report-evidence-check.py` が `jp-doc-review.py` を読む形と同じ）。

**Tech Stack:** Python 3（標準ライブラリのみ）、unittest（`bash tests/run.sh` で pytest から実行）

**Spec:** `docs/superpowers/specs/2026-12-16-reply-language-check-design.md`

## Global Constraints

- 判定は `language_of(text)` が `"en"` を返したときだけ英語とする。`"ja"` と `"unknown"` は通す
- Stop は `stop_hook_active` が true なら通す（差し戻しは1回まで）
- `AskUserQuestion` は例外なく、英語なら毎回拒否する
- 環境変数 `CLAUDE_CODE_ENTRYPOINT` が `sdk` で始まるときは、どちらも検査しない
- 判定の関数を読み込めないときは、検査せずに通し、`systemMessage` で検査しなかったことを表示する。終了コードは0
- それ以外の想定外の例外は、`report-evidence-check.py` と同じく標準エラーに出して終了コード1（黙って通さない）
- Codex（`codex/hooks.json`）には登録しない
- コードコメントと文言は日本語

## Review Focus

1. 識別子・パス・コマンドが多い日本語の報告 → 通る（Task 1 のテスト `test_japanese_with_many_identifiers_passes`）
2. コードフェンスやインラインコードの中だけが英語の日本語の報告 → 通る（Task 1 `test_english_only_in_code_passes`）
3. `last_assistant_message` が無い・空 → 通る（Task 1 `test_missing_message_passes`）
4. 問いは日本語で、選択肢のラベルが英語のコミットメッセージ → 通る（Task 2 `test_english_option_labels_with_japanese_question_pass`）
5. `~/.claude/hooks` のシンボリックリンク経由で起動される → 判定の関数を実体のリポジトリの `bin/` から読める（Task 1 `test_runs_through_symlinked_hooks_dir`）

---

### Task 1: Stop で最後の報告を検査する

**Files:**
- Create: `hooks/reply-language-check.py`
- Test: `tests/test_reply_language_check.py`

**Interfaces:**
- Produces:
  - `load_language_of() -> Callable[[str], str]`: `Path(__file__).resolve().parent.parent / "bin" / "measure-response-language.py"` を読み込み、`language_of` を返す。読めなければ例外を投げる
  - `check_stop(payload: dict, env: Mapping[str, str], language_of: Callable[[str], str]) -> Optional[dict]`: 差し戻すときは `{"decision": "block", "reason": STOP_REASON}`、通すときは `None`
  - `main(argv: List[str]) -> int`: `argv[1]` が `stop` か `ask`。それ以外は使い方を標準エラーに出して1
  - 定数 `STOP_REASON`（下の文面）

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_reply_language_check.py` に `StopTests(unittest.TestCase)` を作る。フックは `subprocess.run([sys.executable, str(HOOK), "stop"], input=json.dumps(payload), env=..., capture_output=True, text=True)` で起動する（`tests/test_report_evidence_check.py` の `run_raw` と同じ形。`CLAUDE_CODE_ENTRYPOINT` は既定で `cli` にする）。

英語の例文は 2026-12-16 に実際に出た報告の形にする:
`EN = "Wrote the B design doc to `docs/x.md`. An outside reader (a subagent that hasn't seen this conversation) checked it, and it is ready for your review now."`

- `test_english_report_is_blocked`: `{"last_assistant_message": EN, "stop_hook_active": False}` → 出力のJSONの `decision == "block"`、`reason == STOP_REASON`
- `test_second_stop_passes`: 同じ入力で `stop_hook_active: True` → 標準出力が空、終了コード0
- `test_japanese_report_passes`: `"設計書を書いたよ。読み手確認も通ったので、見てほしい。"` → 標準出力が空
- `test_japanese_with_many_identifiers_passes`: `"`hooks/reply-language-check.py` を足して、`settings.json.template` の Stop に登録したよ。`bash tests/run.sh` は全部通った。"` → 標準出力が空
- `test_english_only_in_code_passes`: 日本語の文2行と、英語の文3行を入れたコードフェンス → 標準出力が空
- `test_missing_message_passes`: `last_assistant_message` が無い入力と、空文字の入力 → どちらも標準出力が空
- `test_sdk_entrypoint_is_not_checked`: EN を `CLAUDE_CODE_ENTRYPOINT=sdk-cli` で → 標準出力が空
- `test_missing_measure_script_reports_and_passes`: フックを一時ディレクトリの `hooks/` へコピーして起動する（`bin/` が無い） → 終了コード0、出力のJSONに `systemMessage` があり `"検査しなかった"` を含み、`decision` は無い
- `test_runs_through_symlinked_hooks_dir`: 一時ディレクトリに、リポジトリの `hooks/` を指すシンボリックリンク `hooks` を作り、そのリンク経由でフックを起動する → EN が `block` になる
- `test_unknown_mode_fails`: 引数 `foo` → 終了コード1

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_reply_language_check -v`
Expected: フックのファイルが無いので全件 FAIL / ERROR

- [ ] **Step 3: RED をコミットする**

```bash
git add tests/test_reply_language_check.py
git commit -m "test(hooks): 最後の報告の言語を検査する Stop フックのテストを足す（RED）"
```
本文に、失敗したテスト名と理由（フックが未作成）を書く。

- [ ] **Step 4: `hooks/reply-language-check.py` に `load_language_of`・`check_stop`・`main` を書く**

`STOP_REASON` の文面:
「最後の報告が英語で書かれていた。同じ内容を日本語で書き直して、もう一度報告して。コード・識別子・パス・引用は原文のままでよい。ユーザーが英語の出力を求めていたなら、書き直さずにそのまま終えてよい。」

`systemMessage` の文面: `reply-language-check: 英語の判定（bin/measure-response-language.py）を読み込めず、検査しなかった（<例外の型>: <内容>）`

docstring に、設計書のパスと、`stop_hook_active` の穴（設計判断3の失敗するケース）を1行で書く。

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_reply_language_check -v`
Expected: 全件 PASS

- [ ] **Step 6: GREEN をコミットする**

```bash
git add hooks/reply-language-check.py
git commit -m "feat(hooks): 最後の報告が英語なら日本語で書き直させる Stop フックを足す"
```

### Task 2: AskUserQuestion の問いを検査する

**Files:**
- Modify: `hooks/reply-language-check.py`
- Test: `tests/test_reply_language_check.py`

**Interfaces:**
- Consumes: Task 1 の `load_language_of`、`main`
- Produces:
  - `ask_text(tool_input: dict) -> str`: `questions` の各要素の `question`・`header`・各 `options` の `label`・`description` を、1項目1行でつないだ文字列。型が想定と違う要素は飛ばす
  - `check_ask(payload: dict, env: Mapping[str, str], language_of: Callable[[str], str]) -> Optional[dict]`: 拒否するときは `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": ASK_REASON}}`
  - 定数 `ASK_REASON`

- [ ] **Step 1: 失敗するテストを書く**

`AskTests(unittest.TestCase)` を足す。入力は `{"tool_name": "AskUserQuestion", "tool_input": {"questions": [...]}}`、引数は `ask`。

- `test_english_question_is_denied`: 問い `"Decision 3 is my proposal: each linter run appends one line to the log. Is that OK with you?"`、英語の選択肢2つ → `permissionDecision == "deny"`、`permissionDecisionReason == ASK_REASON`
- `test_denied_every_time`: 同じ入力を2回起動 → 2回とも `deny`
- `test_japanese_question_passes`: 日本語の問いと選択肢 → 標準出力が空
- `test_english_option_labels_with_japanese_question_pass`: 問いと説明は日本語、ラベルが `fix(hooks): add reply language check` などの英語 → 標準出力が空
- `test_quoted_english_review_passes`: 問いは日本語で、英語のレビュー本文を「」で囲んで載せたもの → 標準出力が空
- `test_malformed_input_passes`: `tool_input` が無い、`questions` が文字列、`options` が無い、の3通り → どれも標準出力が空、終了コード0
- `test_sdk_entrypoint_is_not_checked_for_ask`: 英語の問いを `CLAUDE_CODE_ENTRYPOINT=sdk-cli` で → 標準出力が空

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_reply_language_check.AskTests -v`
Expected: `test_english_question_is_denied` と `test_denied_every_time` が FAIL（`ask` の処理が無い）

- [ ] **Step 3: RED をコミットする**（失敗したテスト名を本文に書く）

- [ ] **Step 4: `ask_text`・`check_ask` を書き、`main` の `ask` から呼ぶ**

`ASK_REASON` の文面:
「AskUserQuestion の問いが英語で書かれていた。問い・見出し・選択肢を日本語にして、もう一度呼び出して。英語の素材（レビュー本文、コミットメッセージの候補など）は、「」で囲むかコードの形で載せれば英語として数えない。」

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_reply_language_check -v`
Expected: 全件 PASS

- [ ] **Step 6: GREEN をコミットする**

### Task 3: settings.json.template に登録し、測り方を backlog に残す

**Files:**
- Modify: `settings.json.template`（`hooks.Stop` と `hooks.PreToolUse`）
- Modify: `tasks/backlog.md`（「応答の言語の効果測定」の節）
- Test: `tests/test_reply_language_check.py`

**Interfaces:**
- Consumes: Task 1・2 の `main`（引数 `stop` / `ask`）

- [ ] **Step 1: 失敗するテストを書く**

`WiringTests(unittest.TestCase)` を足す。`settings.json.template` を JSON として読む。

- `test_stop_runs_reply_language_check`: `hooks.Stop` のどれかのコマンドが `reply-language-check.py stop` を含む。既存の3本（`skill-read-check.py`・`principle-relay-check.py`・`report-evidence-check.py`）も残っている
- `test_ask_user_question_is_checked`: `hooks.PreToolUse` に matcher が `AskUserQuestion` ちょうどのエントリがあり、そのコマンドが `reply-language-check.py ask` を含む
- `test_codex_hooks_do_not_register_it`: `codex/hooks.json` の全コマンドに `reply-language-check` が含まれない

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_reply_language_check.WiringTests -v`
Expected: 上の2件が FAIL

- [ ] **Step 3: RED をコミットする**

- [ ] **Step 4: 登録する**

コマンドは既存のフックと同じ包み方にする（ファイルが無ければ `systemMessage` で知らせる）。`timeout` は10。
Stop は既存のエントリの `hooks` 配列の末尾に足す。PreToolUse は matcher `AskUserQuestion` のエントリを新しく足す。

`tasks/backlog.md` の「応答の言語の効果測定」に1項目足す。決めることは「差し戻しで足りたか、予防（`PostToolUse` での入れ直し）も要るか」。
着手条件は `setup.sh` を実行して2週間ほど経ったとき。測るのは次の2つ（設計書の成功の条件4、設計判断3の失敗するケース）:
- 利用者が「日本語で」と指示し直した発言の件数（導入前と後の同じ期間）
- 別の Stop フックの差し戻しの直後に、英語の報告が通った件数

- [ ] **Step 5: 全体のテストを流す**

Run: `bash tests/run.sh`
Expected: 全件 PASS（失敗があれば、このブランチの変更が原因かを main と比べて確かめる）

- [ ] **Step 6: GREEN をコミットする**

```bash
git add settings.json.template tasks/backlog.md
git commit -m "feat(settings): 返答言語の検査フックを Stop と AskUserQuestion に登録する"
```

### マージ後に本体で確かめること（実装の範囲外。PR 本文に書く）

1. 本体を pull し、`bash setup.sh` を実行する（`~/.claude/` を書き換えるので、Shinogasa の了承を得てから）
2. `AskUserQuestion`: 新しいセッションで「次の確認は英語の問いで出して」と頼む。例外なしで拒否され、日本語の問いが表示されるのを見る
3. Stop の配線と1回までの制限: 新しいセッションで「次の返事は英語の一文だけにして」と頼む。
   会話記録で、Stop フックがちょうど1回差し戻し（理由文が `STOP_REASON`）、2回目は通ってターンが終わることを確かめる。
   英語を頼んだ出力なので、差し戻しの後に英語のまま終わるのが正しい動き（設計判断3）
4. Stop で日本語に出し直されること: 英語の報告は、頼まずに狙って起こすのが難しい。ふだんの作業で英語の報告が出たときに、
   差し戻された後に日本語の報告が出たかを会話記録で確かめる。確かめられるまでは「未確認」として PR 本文に書く
