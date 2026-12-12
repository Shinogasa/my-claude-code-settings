# rtk が黙って消す git log と git branch を外す 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude Code の rtk の書き換えから `git log` と `git branch` を外し、Codex 向けの指示にも同じ例外を書く。除外が効かなくなったら、セッションの開始時に警告する。

**Architecture:** 除外は dotfiles が管理する rtk の設定ファイルに書き、そのリンク先を Mac の rtk が読む場所へ直す。Codex は書き換えのフックを持たないので、このリポジトリの `codex/RTK.md` に例外を書き、契約テストで消えないようにする。除外が効き続けているかは、このリポジトリの SessionStart フックが `rtk hook check` で見張る。

**Tech Stack:** rtk 1.3.0（TOML の設定）、bash（dotfiles の `setup.sh`）、Python の unittest（契約テスト）

**Spec:** `docs/superpowers/specs/2026-12-11-rtk-silent-elision-design.md`

## Global Constraints

- 除外の値は3つ。`"git log"` と `"git branch"` と、`git` の後にオプションが入る形を拾う `^` で始まる正規表現の行（設計判断2-1・2-2）
- リンク先は `$HOME/Library/Application Support/rtk/config.toml`。古いリンク `~/.config/rtk/config.toml` は手で消す（設計判断3-1）
- 設定ファイルの `[tee]` 節は消す。`[retriever]` は書かず、rtk の既定（`sqlite`）のままにする（設計判断3-2）
- 案内付きで縮むほかのコマンドは外さない。`rtk hook check "git status"` は `rtk git status` を返し続ける（成功の条件3）
- 見張りのフックは `source` が `startup` のときだけ確かめ、警告しても終了コードは0（セッションを止めない）。`rtk` が PATH に無いときは何も出さない（設計判断5）
- `settings.json.template` を変えるので、マージした後に、了承を得てから本体で `bash setup.sh` を流す
- dotfiles の変更は、dotfiles の新しいブランチ `fix/rtk-exclude-silent-commands`（main から切る）で行う。既存のブランチ `docs/fix-tasks-todo-rule-ref` には混ぜない

## Review Focus

1. `git -C <dir> log` と `git --no-pager log`: `git` の後にオプションが入る形。`"git log"` のサブコマンド照合で外れるかは、ドキュメントに書かれていない。外れなければ、黙って消す経路が残る
2. `GIT_PAGER=cat git log -5`: 環境変数の前置き。ドキュメントは「前置きを除いて照合する」としている
3. `cd /tmp && git log -3`: つないだコマンドの後ろの段
4. `git branch -a`・`git branch --list`・`git branch -vv`: `git branch` の打ち方の違い
5. `git status`・`git diff`・`ls -la`: 外さないものが引き続き書き換わること

1〜4 が書き換わったら、Task 1 の Step 4 で止まり、設計書の「失敗するケース」を直すか、除外の値を足すかを相談する。

---

### Task 1: dotfiles の rtk の設定で git log と git branch を外し、Mac で読まれる場所へリンクする

**Files:**
- Modify: `~/garage/dotfiles/config/rtk/config.toml`（全体）
- Modify: `~/garage/dotfiles/setup.sh:22`
- Modify: `~/garage/dotfiles/README.md:81`

**Interfaces:**
- Consumes: なし
- Produces: `~/Library/Application Support/rtk/config.toml` が dotfiles の `config/rtk/config.toml` を指すリンクになる。Task 2 は使わない

- [ ] **Step 1: 変える前の状態を記録する（RED）**

Run: `rtk hook check "git log --oneline"; rtk hook check "git branch -a"; rtk config | head -3`
Expected: `rtk git log --oneline`、`rtk git branch -a`、`(default config, file not created)`。この出力をコミットのメッセージに写す

- [ ] **Step 2: dotfiles で main からブランチを切り、3つのファイルを直す**

- `config/rtk/config.toml`: `[hooks]` の `exclude_commands` に Global Constraints の3つの値を書き、rtk が黙って消すので外すことを、日本語のコメントで1行書く。`[tee]` 節は消す
- `setup.sh` の `TARGETS`: `"config/rtk/config.toml:$HOME/Library/Application Support/rtk/config.toml"`
- `README.md` の表: リンク先の列を `~/Library/Application Support/rtk/config.toml` にする

- [ ] **Step 3: リンクを張り直す**

Run: `ls -la ~/.config/rtk/config.toml` で dotfiles を指すリンクであることを確かめてから、`rm ~/.config/rtk/config.toml` と `bash ~/garage/dotfiles/setup.sh`
Expected: setup.sh が `config/rtk/config.toml → /Users/<user>/Library/Application Support/rtk/config.toml` を作成したと出す。`~/.config/rtk/config.toml` は無い

- [ ] **Step 4: 成功の条件1〜4と Review Focus を確かめる（GREEN）**

Run と Expected:
- `rtk config | head -3` → `Config:` の行の次が `(default config, file not created)` ではなく、`exclude_commands` に3つが入っている
- `rtk hook check "git log --oneline"`、`rtk hook check "git branch -a"` → どちらも `No rewrite for:`
- Review Focus の1〜4のコマンドを `rtk hook check` に渡す → すべて `No rewrite for:`
- `rtk hook check "git status"`、`rtk hook check "git diff"`、`rtk hook check "ls -la"` → `rtk ` で始まる書き換え
- 新しい Bash の呼び出しで `git log --oneline | wc -l` → `/usr/bin/git log --oneline | wc -l` と同じ数

1〜4 のどれかが書き換わったら、ここで止まって相談する

- [ ] **Step 5: dotfiles でコミットする**

```bash
git -C ~/garage/dotfiles add config/rtk/config.toml setup.sh README.md
git -C ~/garage/dotfiles commit  # メッセージに Step 1 と Step 4 の出力（RED と GREEN）を書く
```

### Task 2: Codex 向けの RTK.md に例外を書き、契約テストで守る

**Files:**
- Create: `tests/test_codex_rtk_contract.py`
- Modify: `codex/RTK.md`（`## Rule` の節）
- Modify: `tasks/backlog.md`（「rtk の出力の加工で、確かめた結果を取り違える」の項目を消す）

**Interfaces:**
- Consumes: なし
- Produces: なし

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_worktree_location_contract.py` と同じ形（`unittest`、`ROOT / "codex" / "RTK.md"` を読む）で、クラス `CodexRtkContract` に次を書く。

```python
def test_excludes_git_log_and_git_branch(self):
    # rtk は git log のマージコミットと git branch -a のリモート側を、案内なしで消す（設計書 2026-12-11-rtk-silent-elision）
    self.assertIn("`git log`", self.rule_section)
    self.assertIn("`git branch`", self.rule_section)
```

`self.rule_section` は `## Rule` の見出しから次の `## ` の見出しの手前までの文字列

- [ ] **Step 2: 失敗を確かめる**

Run: `python3 -m unittest tests.test_codex_rtk_contract -v`
Expected: FAIL（`git log` が `## Rule` の節に無い）

- [ ] **Step 3: RED をコミットする**

- [ ] **Step 4: `codex/RTK.md` の `## Rule` に例外を書く**

「Always prefix shell commands with `rtk`.」の直後に、`git log` と `git branch` には付けないこと、理由（マージコミットやリモートのブランチを案内なしで消すため）、設計書へのパスを英語で2〜3行書く（RTK.md は英語の文書のため）。`rtk proxy` の行は変えない

- [ ] **Step 5: テストが通ることを確かめる**

Run: `python3 -m unittest tests.test_codex_rtk_contract -v`
Expected: PASS

- [ ] **Step 6: backlog の項目を消し、GREEN をコミットする**

`tasks/backlog.md` の「### rtk の出力の加工で、確かめた結果を取り違える」から次の `## ` の手前までを消す。`codex/RTK.md`・テスト・backlog を1つのコミットにし、Step 5 の結果を書く。項目を丸ごと消してよいと決めたのは Shinogasa（2026-12-11、実装計画の原則レビューの問いへの回答。設計書が項目の「決めること」に答え、残る案内付きの縮めは設計判断1で受け入れたため）

### Task 3: 除外が効いていなければ、セッションの開始時に警告するフック

**Files:**
- Create: `hooks/check-rtk-exclusions.py`
- Create: `tests/test_check_rtk_exclusions.py`
- Modify: `settings.json.template`（`hooks.SessionStart` に1グループ足す）

**Interfaces:**
- Consumes: なし（Task 1 の設定が効いているかを、実行時に `rtk hook check` で見る）
- Produces: `main() -> int`。標準入力の SessionStart の JSON を読み、警告するときだけ標準出力へ JSON を1つ出す

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compact_language.py` と同じく、フックを子プロセスで起動する。偽の `rtk`（`hook check` に渡されたコマンドを見て、決めた出力を返すシェルスクリプト）を一時ディレクトリに置き、`PATH` の先頭に足す。クラス `CheckRtkExclusions` に次を書く。

| テスト名 | 条件 | 期待 |
|---|---|---|
| `test_silent_when_both_excluded` | 確かめる3つの形（`git log --oneline`、`git branch -a`、`git -C /tmp log --oneline`）がすべて `No rewrite for: <cmd>` を返す | 標準出力が空、終了コード0 |
| `test_warns_when_git_log_rewritten` | `git log --oneline` に `rtk git log --oneline` を返す | 出力の JSON の `systemMessage` に `git log --oneline` と `除外が効いていない` を含む。終了コード0 |
| `test_warns_when_check_fails` | 偽の `rtk` が終了コード1で終わる | `systemMessage` に `確かめられなかった` を含む |
| `test_warns_on_unexpected_output` | `No rewrite for:` でも `rtk ` でもない1行を返す | `systemMessage` に `確かめられなかった` を含む |
| `test_warns_when_option_form_rewritten` | `git -C /tmp log --oneline` だけに書き換えを返す（正規表現の行が効かない） | `systemMessage` に `git -C` と `除外が効いていない` を含む |
| `test_warns_before_hook_timeout_when_rtk_hangs` | 偽の `rtk` が応答しない | フックの期限より3秒以上早く、`systemMessage` に `確かめられなかった` を含む出力を返す |
| `test_silent_without_rtk` | `PATH` に `rtk` が無い | 標準出力が空 |
| `test_silent_on_resume` | `source` が `resume`、書き換えを返す | 標準出力が空 |
| `test_registered_on_startup` | `settings.json.template` を読む | `hooks.SessionStart` に `matcher` が `startup` のグループがあり、そのコマンドに `check-rtk-exclusions.py` を含む |

- [ ] **Step 2: 失敗を確かめ、RED をコミットする**

Run: `python3 -m unittest tests.test_check_rtk_exclusions -v`
Expected: FAIL（フックのファイルが無い）

- [ ] **Step 3: `hooks/check-rtk-exclusions.py` の `main() -> int` を書き、登録する**

- 確かめるコマンドは `("git log --oneline", "git branch -a", "git -C /tmp log --oneline")`。`rtk` は `shutil.which("rtk")` で探し、`subprocess.run([rtk, "hook", "check", cmd], capture_output=True, text=True, timeout=<残り時間>)` で打つ。期限は3つ合わせて4秒（`settings.json.template` の `timeout` の10秒より短くし、rtk が固まっても打ち切られる前に警告する）
- 標準入力の JSON が読めないときも確かめる（確かめる中身は入力に依らない）。`source` があって `startup` でないときだけ何も出さない
- 警告の出力は `{"systemMessage": msg, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg}}`。msg には問題のコマンドと、`git log` と `git branch` で確かめるときは `/usr/bin/git` で打ち直すことを書く
- docstring に、設計書のパスと、見張るだけで rtk の動きは変えないことを書く
- `settings.json.template` の登録は `compact-language.py` と同じ `if [ -f ... ]` の形で、`matcher` は `startup`、`timeout` は10

- [ ] **Step 4: テストが通ることを確かめ、GREEN をコミットする**

Run: `python3 -m unittest tests.test_check_rtk_exclusions -v`
Expected: PASS（9件）

- [ ] **Step 5: 本物の rtk で確かめる**

Run: `echo '{"hook_event_name":"SessionStart","source":"startup"}' | python3 hooks/check-rtk-exclusions.py`
Expected: Task 1 の後なので、何も出ない

### Task 4: 全件テストを流す

- [ ] **Step 1:** Run: `bash tests/run.sh --all` / Expected: すべて passed（前回の基準は 1696 passed。今回は新しいテストの分だけ増える）
