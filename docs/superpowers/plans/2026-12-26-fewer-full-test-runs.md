# 全件テストを流す回数を減らす 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 全件テストが通った後の変更が、テストの読まない文書だけなら `gh pr create` を止めず、日本語レビューの直しは全件テストより先に済ませるよう案内する。

**Architecture:** 流し直しの対象から外すフォルダと、その中の例外（テストが読むファイル）を `tests/full-run-scope.json` に置き、PR 作成時のフックが通過記録と HEAD の差分を照らす。`tests/run.sh --all` は Python の audit hook で文書の読み取りを記録し、例外に無い読み取りがあれば失敗にする。

**Tech Stack:** Python 標準ライブラリ、bash 3.2、git、unittest（pytest-xdist で並列実行）

**Spec:** `docs/superpowers/specs/2026-12-26-fewer-full-test-runs-design.md`

## Global Constraints

- フックと見張りは Python の標準ライブラリだけで書く。`tests/run.sh` は macOS の bash 3.2 で動かす
- 確かめられなかったときは、フックは `gh pr create` を止め、`tests/run.sh --all` は失敗にする
- 範囲ファイルの無いリポジトリでは、フックも `tests/run.sh` も今と同じに動く
- 本体の作業ツリーで作業する。`hooks/` は保存した時点から動作中の設定に効くので、フックの変更は1回の編集で構文の通る形にする
- 作業の途中は変えた箇所のテストだけを流す。全件テストは、最後のタスクで1回流す
- コミットは GREEN になってから1回。メッセージに RED の証拠（落ちたテストと失敗の出力）を書く

## Review Focus

- 日本語や空白を含むファイル名だけの変更: 正しく判定して通す（タスク1）
- `docs/` の外から中へ移したファイル: 元の場所での削除として止める（タスク1）
- `diff.ignoreSubmodules=all` を設定した環境での submodule の更新: 見落とさずに止める（タスク1）
- 手元で書き換えただけでコミットしていない範囲ファイル: 判定に使わない（タスク1）
- 見張りが読み込まれないまま全件が通った場合: 「読み取りなし」とせずに失敗にする（タスク2）

## ファイルの分担

| ファイル | 役割 |
|---|---|
| `tests/full-run-scope.json`（新規） | 対象から外すフォルダと例外 |
| `hooks/require-full-tests-before-pr.py` | 通過記録と HEAD の差分を範囲ファイルに照らす |
| `tests/read_watch/sitecustomize.py`（新規） | 文書の読み取りを記録する。`PYTHONPATH` 経由で Python の起動時に読み込まれる |
| `tests/read_watch/report.py`（新規） | 範囲ファイルを読み、記録を調べて結果を出す |
| `tests/run.sh` | `--all` のときに見張りを付ける |
| `hooks/jp-doc-review.py` | 止める文に、全件テストの順番を足す |
| `.claude/rules/full-test-runs.md`（新規）、`README.md` | PR を作るまでの順番 |
| `docs/adr/0081-full-test-record-survives-doc-changes.md`（新規） | ADR 0029 の決定5を改める理由 |

---

### Task 1: 文書だけの変更なら、前の通過記録を認める

**Files:**
- Create: `tests/full-run-scope.json`
- Modify: `hooks/require-full-tests-before-pr.py`（先頭の説明、`check`）
- Test: `tests/test_require_full_tests_hook.py`（`RequireFullTestsHookTests` に足す）

**Interfaces:**
- Produces: 範囲ファイルの書式 `{"skip_dirs": ["docs", "tasks"], "read_by_tests": ["docs/adr/0073-learning-by-prediction-gaps.md", "docs/codex-compatibility-audit.md"]}`。
  `skip_dirs` はリポジトリからの相対パスで、末尾に `/` を付けない。`skip_dirs` と `read_by_tests` はどちらも必須で、値は文字列のリストにする。リストに空の文字列は入れられない。
  `read_by_tests` にはファイルとフォルダを書ける。フォルダを書くと、その中のすべてのファイルが例外になる（テストがフォルダの一覧を取る場合に使う）

- [ ] **Step 1: 失敗するテストを書く**

テスト用の補助関数を、同じファイルのモジュール直下に足す。

```python
SCOPE = {"skip_dirs": ["docs", "tasks"], "read_by_tests": ["docs/read.md"]}

def commit_files(repository: Path, files: dict[str, str | None]) -> None:
    """files を書いてコミットする。値が None のファイルは消す。"""

def make_recorded_repository(base: Path, scope: object = SCOPE) -> Path:
    """範囲ファイル、docs/read.md、docs/note.md、src.py をコミットし、その HEAD を通過記録に書いたリポジトリ。scope が文字列なら、そのまま書く。"""
```

`RequireFullTestsHookTests` に、次のテストを足す。どれも `make_recorded_repository` で作り、`run_hook("gh pr create --fill", repository)` の結果を見る。

| テスト名 | 通過記録の後の変更 | 期待 |
|---|---|---|
| `test_doc_only_change_after_record_is_allowed` | `docs/note.md` を変え、`tasks/メモ 1.md` を足す | `decision` が `None` |
| `test_change_to_doc_read_by_tests_is_denied` | `docs/read.md` を変える | `deny`。出力に `docs/read.md` を含む |
| `test_change_under_directory_read_by_tests_is_denied` | 範囲ファイルの `read_by_tests` を `["docs/adr"]` にして作り、`docs/adr/a.md` を足す。別の subTest で `docs/adr-x.md` を足す | 前者は `deny`、後者は `None` |
| `test_change_outside_skip_dirs_is_denied` | `docs/note.md` と `src.py` を変える。別の subTest で `docsx/a.md` を足す | `deny` |
| `test_file_moved_into_docs_is_denied` | `src.py` を同じ中身のまま `docs/src.py` へ移す | `deny`。出力に `src.py` を含む |
| `test_submodule_change_is_denied_even_if_diff_ignores_submodules` | `git config diff.ignoreSubmodules all` の後、`git update-index --add --cacheinfo 160000,<HEADのsha>,vendor/x` でコミットする | `deny` |
| `test_broken_scope_file_is_denied` | subTest で範囲ファイルを `{`、`[]`、`{"skip_dirs": "docs", "read_by_tests": []}`、`{"skip_dirs": [""], "read_by_tests": []}` にして作り、`docs/note.md` を変える | `deny`。出力に `full-run-scope.json` を含む |
| `test_uncommitted_scope_change_is_ignored` | `src.py` を変えてコミットし、範囲ファイルの `skip_dirs` に `src.py` を足してコミットしない。続けて範囲ファイルを消した場合も見る | `deny` |
| `test_malformed_record_is_denied` | 通過記録を `--output=x` にし、`docs/note.md` を変える | `deny`。リポジトリに `x` ができない |

本物の範囲ファイルを確かめるテストも足す。

```python
def test_scope_file_lists_existing_documents(self):
    scope = json.loads((ROOT / "tests" / "full-run-scope.json").read_text(encoding="utf-8"))
    self.assertEqual(scope["skip_dirs"], ["docs", "tasks"])
    for path in scope["read_by_tests"]:
        self.assertTrue((ROOT / path).exists(), path)
```

既存の `test_pr_creation_with_record_for_older_commit_is_denied`（範囲ファイルが無く、記録のコミットも無い）は変えない。

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_require_full_tests_hook`
Expected: `test_doc_only_change_after_record_is_allowed` が `'deny' is not None` で落ち、範囲ファイルのテストが `FileNotFoundError` で落ちる

- [ ] **Step 3: 範囲ファイルとフックを書く**

`hooks/require-full-tests-before-pr.py` に次の2つを足し、`check` から呼ぶ。

```python
SCOPE_FILE = "tests/full-run-scope.json"

def _load_scope(root: Path) -> Optional[Tuple[List[str], List[str]]]:
    """HEAD に入っている範囲ファイルの (skip_dirs, read_by_tests)。HEAD に無ければ None、書式が違えば CheckError。"""

def _changes_needing_rerun(root: Path, recorded: str, scope: Tuple[List[str], List[str]]) -> List[str]:
    """recorded から HEAD までに変わったファイルのうち、全件テストの流し直しが要るもの。"""
```

- HEAD に範囲ファイルがあるかは `git ls-tree --name-only HEAD -- tests/full-run-scope.json` の出力が空かで決める。中身は `git show HEAD:tests/full-run-scope.json` で読む
- 差分は `git diff-tree -r --name-only --no-renames --ignore-submodules=none -z <recorded> HEAD` で取る。`git diff` は利用者の設定で結果が変わるので使わない
- 記録が `[0-9a-f]{40,64}` に全体一致しなければ、git に渡さずに `CheckError` にする
- `check` は、記録があって HEAD と違い、範囲ファイルがあるときだけ差分を調べる。流し直しの要るファイルが無ければ `None` を返す。
  あれば、今の文に「流し直しが要る変更: 」と先頭の5件（残りは「ほか N 件」）を足す
- 先頭の説明の「挙動」に、範囲ファイルによる判定を足す

- [ ] **Step 4: 通ることを確かめる**

Run: `python3 -m unittest tests.test_require_full_tests_hook`
Expected: `OK`

- [ ] **Step 5: コミットする**

`feat: 文書だけの変更なら、全件テストの前の通過記録を認める`

---

### Task 2: 例外に無い文書をテストが読んだら、全件テストを失敗にする

**Files:**
- Create: `tests/read_watch/sitecustomize.py`、`tests/read_watch/report.py`
- Modify: `tests/run.sh`（`--all` の実行部分）
- Test: `tests/test_require_full_tests_hook.py`（`RunScriptStampTests` に足す）

**Interfaces:**
- Consumes: タスク1の範囲ファイルの書式
- Produces:
  - 環境変数 `DOC_READ_WATCH_DIRS`（見張るフォルダの絶対パスを `:` でつないだもの）、`DOC_READ_WATCH_LOG`（記録先の絶対パス）
  - `python3 tests/read_watch/report.py dirs <リポジトリ>`: `DOC_READ_WATCH_DIRS` に入れる値を出力する
  - `python3 tests/read_watch/report.py check <リポジトリ> <記録>`: 例外に無い読み取りがあれば標準エラーに並べて終了コード1、無ければ0

- [ ] **Step 1: 失敗するテストを書く**

`make_repository` に `docs: bool = False` を足す。真なら、範囲ファイル（`SCOPE`）、`docs/read.md`、`docs/note.md`、`tests/read_watch/` の写しもコミットする。
`RunScriptStampTests` に次を足す。どれも `run_all_without_uv` で流す。

| テスト名 | `test_sample` の本体 | 期待 |
|---|---|---|
| `test_reading_unlisted_document_fails_and_does_not_record` | `open('docs/note.md').read()`。subTest で `__import__('os').listdir('docs')` も見る | 終了コードが0でない。標準エラーに `docs/note.md`（一覧取得は `docs`）と `test_sample.py` を含む。通過記録が無い |
| `test_child_python_reading_unlisted_document_fails` | `__import__('subprocess').run(['python3', '-c', "open('docs/note.md').read()"], check=True)` | 同上（`test_sample.py` は求めない） |
| `test_reading_listed_document_records_head` | `open('docs/read.md').read()` | 終了コード0。通過記録が HEAD と一致する |
| `test_failure_prints_scope_list_to_paste` | `open('docs/note.md').read()` | 標準エラーの `"read_by_tests": ` で始まる行の値を JSON として読むと `["docs/note.md", "docs/read.md"]` になる |
| `test_watch_that_never_started_fails` | `pass`。`sitecustomize.py` を空にしてコミットする | 終了コードが0でない。標準エラーに `見張り` を含む。通過記録が無い |

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_require_full_tests_hook.RunScriptStampTests`
Expected: 新しいテストが、`tests/read_watch` が無いためにエラーになる。空の `read_watch` を置いて流し直すと、`test_reading_unlisted_document_fails_and_does_not_record` が `0 == 0` で落ちる

- [ ] **Step 3: 見張りを書く**

`sitecustomize.py`:
- 2つの環境変数がそろっているときだけ、記録に `started` の行を1つ足し、`sys.addaudithook` で見張りを付ける
- 見張りの最初の行で、`open`・`os.listdir`・`os.scandir` 以外のイベントを返す（すべての Python の動作で呼ばれるため）
- パスが文字列か bytes のときだけ絶対パスに直し、見張るフォルダの中（フォルダ自身を含む）なら記録する。
  `open` は実在する通常のファイルだけを対象にする（`shutil.rmtree` は、フォルダの名前だけを相対パスで開くため）
- 記録は1行を `<種類>\t<絶対パス>\t<読んだ場所>` とし、`O_APPEND` で1回の `os.write` で書く。
  読んだ場所は環境変数 `PYTEST_CURRENT_TEST`、無ければ呼び出し元をたどって最初に見つかる `test_*.py` のパスと行番号、どちらも無ければ `不明`
- 見張りの中の例外は、テストへ伝えずに `error` の行として記録する。見張りの中で起きたイベントは記録しない

`report.py check` は、`started` の行が無いか `error` の行があれば「見張りが動かなかった」として終了コード1にする。
例外に無い読み取りは重複を除いて並べる。続けて、今の例外に見つかったパスを足して並べ替えた一覧を `"read_by_tests": [...]` の1行で出し、
「`tests/full-run-scope.json` のこの行を置き換えてコミットし、全件テストを流し直す」と添える。範囲ファイルは自動では書き換えない
（文書を読んだことが意図どおりかを、テストを書いた人が見て決めるため）。

`tests/run.sh` は、`tests/full-run-scope.json` があるときだけ、記録用の一時ファイルを作って終了時に消し、
`PYTHONPATH` の先頭に `$ROOT/tests/read_watch` を足して実行する。テストが通った後、通過記録を書く前に `report.py check` を呼び、失敗ならその終了コードで終わる。
見張りで失敗すると全件テストの流し直しが1回増えるが、`docs/`・`tasks/` を読むテストを新しく足したときに限るので受け入れる（Shinogasa が決定、2026-12-27、Claude Code での対話）。

- [ ] **Step 4: 通ることと、かかる時間を確かめる**

Run: `python3 -m unittest tests.test_require_full_tests_hook tests.test_run_script`
Expected: `OK`

見張りの有無で `bash tests/run.sh`（既定の組）と同じテストの時間を交互に3回ずつ測り、中央値の差を PR の本文に書く。
差が5秒を超えたら、子プロセスへの見張りをやめるかどうかを Shinogasa に確かめる（設計判断の 5 が変わるため）。

- [ ] **Step 5: コミットする**

`feat: 例外に無い文書をテストが読んだら、全件テストを失敗にする`

---

### Task 3: 全件テストを流す順番を伝える

**Files:**
- Create: `.claude/rules/full-test-runs.md`、`docs/adr/0081-full-test-record-survives-doc-changes.md`
- Modify: `hooks/require-full-tests-before-pr.py`（`check` の文）、`hooks/jp-doc-review.py:658`（`_pr_reason`）、`README.md`（「未コミットの変更が無い状態で `--all` が通ると」の段落）
- Test: `tests/test_require_full_tests_hook.py`、`tests/test_jp_doc_review_hook.py`

- [ ] **Step 1: 失敗するテストを書く**

- `RequireFullTestsHookTests.test_denial_tells_to_finish_review_fixes_first`: 通過記録の無いリポジトリで止めた文に「直しをすべてコミットした後に1回だけ流す」を含む
- `tests/test_jp_doc_review_hook.py` の、日本語の文書を含む1回目の `gh pr create` が止まることを確かめている既存のテストに、止めた文が「全件テスト」と「直しをコミットした後」を含む確認を足す

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_require_full_tests_hook tests.test_jp_doc_review_hook`
Expected: 足した2つの確認だけが `not found in` で落ちる

- [ ] **Step 3: 文と文書を書く**

- 全件テストのフックの文: 「同じ gh pr create が日本語レビューや設計書の読み手確認でも止まったなら、その直しをすべてコミットした後に1回だけ流す。」
- 日本語レビューのフックの文: 「PRの前に全件テストが要るリポジトリでは、直しをコミットした後に流す（先に流すと、流し直しになる）。」
- `.claude/rules/full-test-runs.md`: 設計判断の 1 の順番（日本語の文書を含む場合と含まない場合）、途中は変えた箇所のテストだけを流すこと、
  PR 作成後はテストの結果に影響する変更をしたときだけ最後の push の前に1回流すこと、`docs/`・`tasks/` を読むテストを足したら、全件テストの前に範囲ファイルへ書くこと。20行以内
- `README.md`: 範囲ファイルによる判定と、見張りで失敗したときの直し方を2〜3行で足す
- ADR 0081: `docs/adr/README.md` の書式で40行以内。ADR 0029 の決定5のうち「記録と HEAD が一致しなければ止める」を改めることと、
  設計書の「設計判断」にある退けた案（順番だけを変える、`.md` ならどこでも認める、見張らない、レビューを先に始めるコマンドを作る）と理由、見直す条件（1か月後の集計）を書く

- [ ] **Step 4: 通ることを確かめる**

Run: Step 2 と同じコマンド
Expected: `OK`

- [ ] **Step 5: コミットする**

`feat: 日本語レビューの直しを終えてから全件テストを流すよう伝える`

---

### Task 4: 新しい順番で PR を作り、動作を確かめる

- [ ] **Step 1: 全件テストを流さずに `gh pr create` を実行する**

Expected: 日本語レビュー、設計書の読み手確認、全件テストのフックが止める。PR はできない

- [ ] **Step 2: 読み手確認と日本語レビューを済ませ、直しをまとめてコミットする**

- [ ] **Step 3: 全件テストを1回流す**

Run: `bash tests/run.sh --all`
Expected: 失敗0件。「全件の通過を記録した」が出る

- [ ] **Step 4: push してよいかを Shinogasa に確かめ、push して `gh pr create` を実行する**

Expected: PR ができる。ここまでの全件テストが1回で済んだかを、PR の本文に書く
