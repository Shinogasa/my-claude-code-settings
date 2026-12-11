# rtk が黙って消す git log と git branch を外す 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude Code の rtk の書き換えから `git log` と `git branch` を外し、Codex 向けの指示にも同じ例外を書く。

**Architecture:** 除外は dotfiles が管理する rtk の設定ファイルに書き、そのリンク先を Mac の rtk が読む場所へ直す。Codex は書き換えのフックを持たないので、このリポジトリの `codex/RTK.md` に例外を書き、契約テストで消えないようにする。

**Tech Stack:** rtk 1.3.0（TOML の設定）、bash（dotfiles の `setup.sh`）、Python の unittest（契約テスト）

**Spec:** `docs/superpowers/specs/2026-12-11-rtk-silent-elision-design.md`

## Global Constraints

- 除外の値は `exclude_commands = ["git log", "git branch"]`（設計判断2）
- リンク先は `$HOME/Library/Application Support/rtk/config.toml`。古いリンク `~/.config/rtk/config.toml` は手で消す（設計判断3-1）
- 設定ファイルの `[tee]` 節は消す。`[retriever]` は書かず、rtk の既定（`sqlite`）のままにする（設計判断3-2）
- 案内付きで縮むほかのコマンドは外さない。`rtk hook check "git status"` は `rtk git status` を返し続ける（成功の条件3）
- dotfiles の変更は、dotfiles の新しいブランチ `fix/rtk-exclude-silent-commands`（main から切る）で行う。既存のブランチ `docs/fix-tasks-todo-rule-ref` には混ぜない

## Review Focus

1. `git -C <dir> log` と `git --no-pager log`: `git` の後にオプションが入る形。`"git log"` のサブコマンド照合で外れるかは、ドキュメントに書かれていない。外れなければ、黙って消す経路が残る
2. `GIT_PAGER=cat git log -5`: 環境変数の前置き。ドキュメントは「前置きを除いて照合する」としている
3. `cd /tmp && git log -3`: つないだコマンドの後ろの段
4. `git branch -a`・`git branch --list`・`git branch -vv`: `git branch` の打ち方の違い
5. `git status`・`git diff`・`ls -la`: 外さないものが、引き続き書き換わること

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

- `config/rtk/config.toml`: `[hooks]` に `exclude_commands = ["git log", "git branch"]` を書き、黙って消すために外すことを日本語のコメントで1行書く。`[tee]` 節は消す
- `setup.sh` の `TARGETS`: `"config/rtk/config.toml:$HOME/Library/Application Support/rtk/config.toml"`
- `README.md` の表: リンク先の列を `~/Library/Application Support/rtk/config.toml` にする

- [ ] **Step 3: リンクを張り直す**

Run: `ls -la ~/.config/rtk/config.toml` で dotfiles を指すリンクであることを確かめてから、`rm ~/.config/rtk/config.toml` と `bash ~/garage/dotfiles/setup.sh`
Expected: setup.sh が `config/rtk/config.toml → /Users/<user>/Library/Application Support/rtk/config.toml` を作成したと出す。`~/.config/rtk/config.toml` は無い

- [ ] **Step 4: 成功の条件1〜4と Review Focus を確かめる（GREEN）**

Run と Expected:
- `rtk config | head -3` → `Config:` の行の次が `(default config, file not created)` ではなく、`exclude_commands` に2つが入っている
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

`self.rule_section` は、`## Rule` の見出しから次の `## ` の見出しの手前までの文字列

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

`tasks/backlog.md` の「### rtk の出力の加工で、確かめた結果を取り違える」から次の `## ` の手前までを消す。`codex/RTK.md`・テスト・backlog を1つのコミットにし、Step 5 の結果を書く

### Task 3: 全件テストを流す

- [ ] **Step 1:** Run: `bash tests/run.sh --all` / Expected: すべて passed（前回の基準は 1696 passed。今回は新しいテストの分だけ増える）
