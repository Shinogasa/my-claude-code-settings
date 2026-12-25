# 報告の裏付けを確かめる Stop フックの撤去 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `hooks/report-evidence-check.py` と、それだけが使っていたものを消し、外した理由を ADR 0080 に残す。

**Architecture:** 先に、登録が残っていると落ちるテストへ直し、失敗を確かめてから消す。ADR は撤去と同じブランチの別コミットにする。

**Tech Stack:** Python 3 の標準ライブラリ、unittest、`bash tests/run.sh`

**Spec:** `docs/superpowers/specs/2026-12-25-remove-report-evidence-hook-design.md`

## Global Constraints

- ほかの Stop フック（`skill-read-check.py`・`principle-relay-check.py`・`reply-language-check.py`）の登録と順番を変えない
- 過去の計画書・設計書・調査記録（`docs/superpowers/`・`docs/research/`）と、ADR 0065・0070 の本文は書き換えない
- 失敗するテストだけのコミットを作らない（ADR 0075）
- リポジトリは公開なので、業務固有の情報を書かない

## Review Focus

- 登録だけが残り、応答のたびに「フックが見つからない」と出る: Task 1 の配線のテストで、登録が残っていないことを確かめる
- `tool_results` を別のフックが使っている: Task 1 の検索と全件テストで確かめる
- 適用済みの `~/.claude/settings.json` に登録が残る: `setup.sh` はテンプレートの `hooks` で丸ごと上書きするので消える。マージ後に実物で確かめる

---

### Task 1: フックと登録を消す

**Files:**
- Delete: `hooks/report-evidence-check.py`、`tests/test_report_evidence_check.py`
- Modify: `settings.json.template`（`hooks.Stop` の1件）、`hooks/hook_support.py`、`hooks/suggest-skill-routing.py`（docstring）、`tasks/backlog.md`
- Test: `tests/test_jp_doc_review_wiring.py`、`tests/test_reply_language_check.py`

- [ ] **Step 1: テストを、撤去後の姿に直す**

`test_stop_runs_read_check_without_per_turn_learning_lines` の `removed` に `"report-evidence-check"` を足し、期待する一覧から `guarded("report-evidence-check.py", " stop")` とそのコメントを消す。
外した理由は ADR 0080 にあると、既存のコメントに1行足す。
`test_stop_runs_reply_language_check` の `existing` は `("skill-read-check.py", "principle-relay-check.py")` にする。

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_jp_doc_review_wiring tests.test_reply_language_check`
Expected: `test_stop_runs_read_check_without_per_turn_learning_lines` だけが FAIL

- [ ] **Step 3: 消す**

- フック本体、専用のテスト、`settings.json.template` の登録
- `hook_support.py` の `tool_results` と、それだけが使う `_result_text`・`Dict` の import
- `suggest-skill-routing.py` の docstring は、「判定は hooks/report-evidence-check.py（ADR 0065）に合わせた」を、実測の内容（2026-12-05 の実測で `claude -p` は `sdk-cli`、対話の CLI は `cli`）に置き換える
- `tasks/backlog.md` の `strip_heredocs` の利用者の一覧から、このフックを外す

- [ ] **Step 4: 通ることと、参照が残っていないことを確かめる**

Run: `python3 -m unittest tests.test_jp_doc_review_wiring tests.test_reply_language_check tests.test_hook_support`
Expected: OK

Run: `git grep -n "report-evidence\|tool_results(" -- hooks tests settings.json.template tasks bin setup.sh`
Expected: `tests/test_jp_doc_review_wiring.py` の `removed` の1件だけ

- [ ] **Step 5: コミットする**

`refactor(hooks): 報告の裏付けを確かめる Stop フックを外す（GREEN）`。本文に、Step 2 の失敗の出力と、テストが通ったことを書く。

### Task 2: 外した理由を ADR に残す

**Files:**
- Create: `docs/adr/0080-remove-report-evidence-hook.md`
- Modify: `docs/adr/0065-report-evidence-stop-hook.md`（`status` だけ）、`docs/adr/README.md`（一覧の表）

- [ ] **Step 1: ADR 0080 を書く**

書式は `docs/adr/README.md` に従い、40行以内を目安にする。設計書の次の内容を入れる。

- 差し戻し28回の内訳（1・12・15）と、数えた範囲・数えていないもの
- 決定: フックを外す。誤った報告が1か月に2件以上見つかったら、文の拾い方を直し、報告した操作と同じ種類のコマンドの、直近の実行が失敗したときだけ差し戻す形で、入れ直すかを検討する
- 退けた案2つと、当て直した結果（17回・7回）

- [ ] **Step 2: ADR 0065 を置き換え済みにする**

`status: superseded by 0080`。README の表は、0065 の状態を `superseded by 0080` にし、0080 の行を足す。

- [ ] **Step 3: 全件テストを流す**

Run: `bash tests/run.sh --all`
Expected: 失敗が0件

- [ ] **Step 4: コミットする**

`docs(adr): 報告の裏付けフックを外した判断を ADR 0080 に残す`

## マージ後

本体を pull し、了承を得てから `setup.sh` を実行する。`~/.claude/bin/show-config-structure` などで、登録が消えたことを確かめる。
登録が消えればフックは走らないので、設計書の成功の条件の1つ目（「pushした後に確認するよ」と書いても差し戻されない）も満たしたとみなす。
