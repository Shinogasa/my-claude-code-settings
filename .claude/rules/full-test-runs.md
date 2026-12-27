# 全件テストを流す時機

全件テスト（`bash tests/run.sh --all`）は、PR を作るまでに1回で済ませる。経緯は ADR 0081。

- 作業の途中では、変えた箇所のテストだけを流す
- PR は次の順で作る。先に全件テストを流すと、レビューの直しで流し直しになる。
  `gh pr create` をフックが止めるのは Claude Code だけなので、日本語の文書を含むブランチでは、順番がホストで違う
  - 日本語の文書を含むブランチ（Claude Code）: `gh pr create`（フックが止める）→ 読み手確認と日本語レビューの直しをすべてコミットする
    → 全件テスト → push → `gh pr create`
  - 日本語の文書を含むブランチ（Codex CLI）: 文書の直しをすべてコミットする → 全件テスト → push → `gh pr create`。
    先に `gh pr create` を実行すると、止まらずに PR ができる
  - 日本語の文書を含まないブランチ（両ホスト）: 全件テスト → push → `gh pr create`
- 全件テストが通った後の変更が、`docs/`・`tasks/` の中の、テストが読まないファイルだけなら、流し直さない。
  Claude Code では、フックがこの条件を確かめて前の通過記録を認める。Codex CLI では、
  `git diff --name-only --no-renames "$(cat "$(git rev-parse --git-path tests-all-passed)")" HEAD` の結果を
  `tests/full-run-scope.json` と照らして、自分で判断する
- PR を作った後は、テストの結果に影響する変更をしたときだけ、最後の push の前に1回流す
- `docs/`・`tasks/` の文書を読むか、有無を確かめるテストを足したら、全件テストの前に、その文書を `tests/full-run-scope.json` の `read_by_tests` に書く
