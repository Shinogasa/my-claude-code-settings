# 日本語レビューのリンターが走ったかを確かめる 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** リンターが走らないまま2回目の PR 作成か Confluence への投稿が通ったとき、端末と AI の両方に知らせる。

**Architecture:** `hooks/jp-doc-lint.py` が、走ったときに `<セッション>.lint-runs.jsonl` へ1行を追記する。`hooks/jp-doc-review.py` は1回目に止めた時刻を状態に残し、2回目にその時刻より後の記録を対象の文書と照らす。足りなければ通したうえで `systemMessage` と `additionalContext` を出す。

**Tech Stack:** Python 3 の標準ライブラリ、unittest（`bash tests/run.sh`）

**Spec:** `docs/superpowers/specs/2026-12-16-jp-doc-lint-run-check-design.md`

## Global Constraints

- 記録の置き場所: 状態ディレクトリ（`JP_DOC_REVIEW_STATE_DIR`、既定は `~/.claude/state/jp-doc-review/`）の `<セッション>.lint-runs.jsonl`
- 1行の形: `{"path": <os.path.realpath の結果>, "at": <time.time() の値>}`
- 「走った」は終了コード0のときだけ。終了コード2（検査できなかった）では記録しない
- 投稿は止めない。permissionDecision は付けない（Confluence の既存の ask と、PR の既存の deny はそのまま）
- 確かめられなかったとき（記録が読めない、止めた時刻が状態に無い）は、走らなかったときと同じく知らせる
- 古い記録の削除: `cleanup_old_state` が状態ディレクトリ直下のファイルを mtime で消すので、追加の処理は要らない
- TDD の段階ごとにコミットする（RED → GREEN）。テストは `bash tests/run.sh`

## Review Focus

1. レビュワーがシンボリックリンク越しや相対パスで文書を渡した → 実パスにそろえて照らすので、走ったとみなす
2. 止める前に走った古い記録しかない → 数えずに知らせる
3. jsonl の途中に壊れた行がある → その行だけ読み飛ばし、ほかの行は数える
4. 状態の項目に止めた時刻が無い（この変更の前に止めた状態が残っている） → 確かめられないので知らせる
5. PR の対象が複数で、一部だけ走った → 走っていない文書の名前だけを出す

---

### Task 1: ラッパーが走った記録を書く

**Files:**
- Modify: `hooks/jp-doc-lint.py`（`main` と新しい関数）
- Test: `tests/test_jp_doc_lint.py`（既存の `WrapperCase` を継ぐテストクラスに足す）

**Interfaces:**
- Produces: `record_run(session: str, path: Path) -> None`。`<state_dir>/<session>.lint-runs.jsonl` に1行を追記する。ファイルは 0600。書けなければ標準エラーに1行出し、例外は外へ出さない（終了コードを変えない）

- [ ] **Step 1: 失敗するテストを書く**

```python
def lint_runs(self, session="t"):
    path = self.base / "state" / f"{session}.lint-runs.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

def test_records_run_on_success(self):
    path = self.write("a.md", SLOP_SENTENCE)   # 指摘が出ても終了コードは0
    before = time.time()
    self.assertEqual(self.run_wrapper(path).returncode, 0)
    runs = self.lint_runs()
    self.assertEqual([run["path"] for run in runs], [os.path.realpath(path)])
    self.assertGreaterEqual(runs[0]["at"], before)

def test_records_real_path_through_symlink(self):
    path = self.write("a.md", SLOP_SENTENCE)
    link = self.base / "link.md"; link.symlink_to(path)
    self.run_wrapper(link)
    self.assertEqual([run["path"] for run in self.lint_runs()], [os.path.realpath(path)])

def test_does_not_record_when_diff_check_cannot_run(self):
    path = self.write("a.md", SLOP_SENTENCE)
    self.assertEqual(self.run_wrapper(path, with_snapshot=False).returncode, 2)
    self.assertEqual(self.lint_runs(), [])

def test_does_not_record_without_session(self):
    path = self.write("a.md", SLOP_SENTENCE)
    self.run_wrapper(path, session=None)
    self.assertEqual(list((self.base / "state").glob("*.lint-runs.jsonl")) if (self.base / "state").exists() else [], [])

def test_appends_one_line_per_run(self):
    path = self.write("a.md", SLOP_SENTENCE)
    self.run_wrapper(path); self.run_wrapper(path)
    self.assertEqual(len(self.lint_runs()), 2)
```

- [ ] **Step 2: RED を確かめる**

Run: `bash tests/run.sh tests.test_jp_doc_lint`
Expected: 上の記録を見るテストが FAIL（記録のファイルが無い）

- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: `record_run` を足し、`main` の最後で `status == 0 and session is not None` のときに呼ぶ**

置き場所は `_sources().state_dir()`。追記は `os.open(..., O_WRONLY | O_CREAT | O_APPEND, 0o600)` で1回の write にする。

- [ ] **Step 5: GREEN を確かめる**

Run: `bash tests/run.sh tests.test_jp_doc_lint`
Expected: PASS

- [ ] **Step 6: コミット（GREEN）**

### Task 2: フックが止めた時刻を残し、2回目に記録と照らす

**Files:**
- Modify: `hooks/jp-doc-review.py`（PR の1回目の状態 772行付近、`_retry_after_jp_stop`、Confluence の1回目 `_handle_confluence`、新しい関数）
- Test: `tests/test_jp_doc_review_hook.py`（`HookCase` に補助を足し、`PrReviewTests` と `ConfluenceTests` にテストを足す）

**Interfaces:**
- Consumes: Task 1 の記録の形（`path` と `at`）
- Produces:
  - `unlinted_paths(key: str, paths: List[str], since: object) -> List[str]`。`since` が数でない、または記録が読めない（`OSError`）ときは `paths` をそのまま返す。記録のファイルが無いときも同じ。壊れた行は読み飛ばす。`at >= since` の行の `path` を集め、`os.path.realpath(p)` が含まれない `p` を返す
  - `lint_notice(paths: List[str]) -> dict`。`{"systemMessage": "...リンターが走らなかった...: <ファイル名>", "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "..."}}` を返す。additionalContext には「jp-doc-reviewer を起動し直してリンターを通し、PR はコミットを足して push、Confluence は確認を取ってから更新して投稿し直す」を書く
- 状態の項目に `"blocked_at": time.time()` を足す（PR は `paths` がある項目、Confluence は1回目の項目）

- [ ] **Step 1: `HookCase` に補助を足す**

```python
def record_lint(self, path, at=None, key="s1"):
    """jp-doc-lint.py が走ったときの記録を置く。"""
    self.state.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"path": os.path.realpath(path), "at": time.time() if at is None else at})
    with open(self.state / f"{key}.lint-runs.jsonl", "a", encoding="utf-8") as file:
        file.write(line + "\n")
```

既存の「レビュー後は黙って通す」テスト（`test_second_pr_create_after_review_passes_silently`、`test_second_post_passes_silently_after_*`、`test_unchanged_body_passes_silently_when_review_completed`、再送のテスト）では、2回目の前に対象の文書（PR はコミットしたファイル、Confluence は状態の `draft`）に `record_lint` を呼ぶ。期待値は変えない。

- [ ] **Step 2: 失敗するテストを書く**

PR（`PrReviewTests`）:
- `test_second_pr_create_reports_unlinted_docs`: `docs/a.md` と `docs/b.md` を足し、止めた後にレビュワーを起動し、`a.md` だけ記録する。2回目は permissionDecision なし、`systemMessage` に `b.md` を含み `a.md` を含まない、`additionalContext` に `jp-doc-reviewer` を含む
- `test_lint_before_the_block_does_not_count`: 止める前に `record_lint(path)` を置く。2回目は知らせる
- `test_broken_line_in_lint_runs_is_skipped`: 壊れた行と正しい行を置く。2回目は `(0, {}, "")`
- `test_missing_blocked_at_reports`: 1回目の後で状態ファイルの項目から `blocked_at` を消す。2回目は知らせる
- `test_unlinted_notice_is_reported_once`: 知らせた後の3回目は `(0, {}, "")`（既存の `reported` の印に合わせる）

Confluence（`ConfluenceTests`）:
- `test_second_post_reports_when_lint_did_not_run`: レビュワーは完了、記録なし。2回目は permissionDecision なし、`systemMessage` と `additionalContext` がある
- `test_second_post_passes_silently_when_draft_was_linted`: 状態の `draft` を記録して2回目は `(0, {}, "")`

- [ ] **Step 3: RED を確かめる**

Run: `bash tests/run.sh tests.test_jp_doc_review_hook`
Expected: 新しいテストが FAIL（知らせが出ない）。補助を足した既存テストは PASS のまま

- [ ] **Step 4: コミット（RED）**

- [ ] **Step 5: 実装する**

- PR: `_retry_after_jp_stop` で、`_pr_dispatch_message` が None（レビュワーを起動した）とき、同じ `reported` の分岐の中で `unlinted_paths(key, entry["paths"], entry.get("blocked_at"))` を見る。空でなければ `lint_notice` を出力に合わせる（`systemMessage` は既存の `messages` と改行でつなぐ）
- Confluence: `_review_problem` が None の後、`sent_digest` を書いてから `unlinted_paths(key, [entry["draft"]], entry.get("blocked_at"))` を見て、空でなければ `lint_notice` を emit する

- [ ] **Step 6: GREEN を確かめる**

Run: `bash tests/run.sh tests.test_jp_doc_review_hook`
Expected: PASS

- [ ] **Step 7: コミット（GREEN）**

### Task 3: 実機で確かめ、片付ける

**Files:**
- Modify: `tasks/backlog.md`（P2「auto mode ではレビュワーがリンターを呼べず…」を消す。決めること(2)は不要になった）

- [ ] **Step 1: 全件テスト** — Run: `bash tests/run.sh --all`、Expected: failures 0
- [ ] **Step 2: 実機** — このセッションで jp-doc-reviewer を起動してリンターを呼ばせ、`~/.claude/state/jp-doc-review/<セッション>.lint-runs.jsonl` に行が増えたことを `cat` で確かめる
- [ ] **Step 2b: 実機で知らせ** — 日本語の文書を足したブランチで `gh pr create` を止めさせ、レビュワーを起動してもリンターを呼ばせずに（リンターの記録を消すか、別の文書だけ検査させて）2回目を実行する。端末に走らなかった文書の名前が出ること、AI の文脈に投稿し直しの指示が入ること（会話記録の `additionalContext`）を確かめる。PR は作らずに済むよう、`gh pr create --dry-run` 相当が無ければ、フックを `python3 hooks/jp-doc-review.py pre-tool-use-bash` に実物の会話記録と状態で直接渡して確かめる
- [ ] **Step 3: backlog を更新してコミット**
- [ ] **Step 4: security-reviewer** — レビュワーの Bash の許可範囲と状態ファイルに触るので、完了前に通す。指摘は ADR 0044 の2条件で仕分ける
