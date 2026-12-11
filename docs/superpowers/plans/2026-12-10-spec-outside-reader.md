# 設計書の読み手確認 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新しく足した設計書を、会話を見ていない読み手役 `outside-reader` に読ませてから、計画（writing-plans）と PR へ進むようにする。

**Architecture:** 判定・状態・止める理由の文面は新しいモジュール `hooks/spec_reader.py` に置く。
PR 作成時は `hooks/jp-doc-review.py` の PR 処理が、日本語レビューの段の前に `spec_reader.pr_stage` を呼ぶ。
設計完了時は新しいフック `hooks/spec-reader-gate.py` が、PreToolUse（Skill）で `writing-plans` の呼び出しを1回止め、UserPromptExpansion で注意を差し込む。
文章の決まりは `rules/design-docs.md`（常時読み込み）と `rules/design-doc-template.md`（`paths:` 付き）に、読み手役は `agents/outside-reader.md` に書く。

**Tech Stack:** Python 3（標準ライブラリのみ）、unittest（`bash tests/run.sh` が全件を並列に流す）、Claude Code の hooks、Markdown の rule・エージェント定義・ADR

**Spec:** `docs/superpowers/specs/2026-12-10-spec-outside-reader-design.md`（Shinogasa が 2026-12-10 に承認）。作業の完了条件は `tasks/todo/spec-outside-reader.md` の1〜4

## Global Constraints

- 設計書: パスのどこかに、区切りで `docs/specs/` か `docs/superpowers/specs/` を含む `.md`。`README.md` は除く（前方一致ではない）
- 新しい設計書: 設計完了時は「未追跡（`git ls-files --others --exclude-standard -z`）」「ステージした追加（`git diff --cached --name-only --diff-filter=A --no-renames -z`）」「分岐点から HEAD までの追加（`git diff --name-only --diff-filter=A --no-renames -z <分岐点> HEAD`）」の和集合。PR 作成時は最後の1つだけ。
  どちらも、作業ツリーに現存するファイル（`(root / relative).is_file()`）だけに絞る。追加した後に作業ツリーで消したり移したりしたファイルは、`git diff` には出続けるため
- 読み手役の名前は `outside-reader`。依頼文には設計書の絶対パスだけを書く。返す1行目は `判定: PASS` か `判定: BLOCK`、指摘は最大5件
- 止める単位: PR 作成時はセッション・リポジトリ・ブランチ（日本語レビューと同じ）、設計完了時はセッションと設計書の絶対パスの組。どちらも同じ単位の2回目は通す
- 状態の置き場: `~/.claude/state/spec-reader/`（テストでは環境変数 `SPEC_READER_STATE_DIR` で差し替える）。ディレクトリは0700、ファイルは0600で、7日を過ぎたら消す
- セルフレビューの5項目は、設計書の 11-3 の文言をそのまま使う
- git は利用者が承認する前に走るので、リポジトリの設定のコマンドを起動させない。`hooks/jp-doc-review.py:92-96` の `SAFE_GIT_CONFIG`・`DIFF_SUBCOMMANDS` と、`:383-389` の `_git_env` と同じ値を使う
- 止める理由に並べるパスは制御文字を含まないものだけにし、外した件数を `systemMessage` で知らせる（`pr_candidates` と同じ）
- 新しいテストは対象ごとのクラスに入れる。レビューの指摘や作業の経緯でクラスを分けない（設計判断12）
- 配線: `~/.claude/agents`・`~/.claude/hooks`・`~/.claude/rules` と `~/.codex/agents`・`~/.codex/rules` は、本体の作業ツリーのディレクトリへのリンク（2026-12-10 に `ls -ld` で確認）。
  新しいファイルは manifest も `setup.sh` も要らずに見える。`setup.sh` が要るのは `settings.json.template` の変更だけ（マージ後に実行を提案する）
- 公開リポジトリ: 業務の固有名と個人のパス（`/Users/<名前>/` の形。pre-commit が止める）を書かない。テストのパスは `app/server/docs/specs/` のような一般的な名前にする
- superpowers 本体は変えない。Codex にはフックを付けない
- 作業場所は本体の作業ツリーのブランチ `feat/spec-outside-reader`（`hooks/`・`rules/`・`agents/`・`CLAUDE.md` は本体で作業するパス）。
  `.claude/settings.local.json` を書き換える前に `bin/detect-parallel-sessions` を実行する（終了コード2は「いる」とみなす）
- TDD の段階ごとにコミットする（RED で1回、GREEN で1回）。メッセージは Conventional Commits の日本語で、段階と証拠を書き、末尾に `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` を付ける
- 計画・ADR のコミットは原則レビューのフックで1回止まる。止めた理由の指示どおり `principle-reviewer` を起動し、問いを聞いてからやり直す
- Task 1 と Task 9 はユーザーの操作が要るので、サブエージェントに渡さず、メインの会話で行う

## Review Focus

1. 1回の Bash でフックが2回呼ばれる環境（`jp-doc-review.py:681` の注記）で、読み手確認の段で止めた直後の重複した呼び出しが、日本語レビューの段を消費しない → Task 4 の `test_duplicate_invocation_does_not_consume_jp_stage`
2. 読み手役に渡したパスの書き方が違う（symlink を通したパス、macOS の `/var` と `/private/var`）: 同じ設計書として数える → Task 3 の `test_symlinked_absolute_path_counts`
3. Claude が Skill を名前空間なしの `writing-plans` で呼ぶ: 同じく止める → Task 5 の `test_unqualified_skill_name_is_gated`
4. 日本語をほとんど含まない設計書: 日本語レビューの候補にならなくても、読み手確認の段は止まる → Task 4 の `test_english_spec_stops_only_at_reader_stage`
5. 読み手役の定義が無い（ブランチの切り替え、`setup.sh` の未実行）: 存在しないエージェントの起動を求めず、知らせて通す → Task 4 の `test_missing_reader_definition_skips_with_message`、Task 5 の `test_missing_reader_definition_passes_with_message`

---

### Task 1: 実機の3点をプローブで確かめる

本番のフックを書く前に、記録して止めるだけの使い捨てのフックで確かめる。コミットはしない。
ローカル設定に足したフックは、動いているセッションにも再起動なしで効く（ADR 0070 の実測）ので、このセッションで確かめる。

**Files:**
- Create（追跡しない）: `.git/spec-reader-probe/probe.py`、ログ `.git/spec-reader-probe/events.jsonl`
- Modify（終わったら戻す）: `.claude/settings.local.json`（gitignore 済み。退避先は `.git/spec-reader-probe/settings.local.json.bak`）
- Modify: `tasks/todo/spec-outside-reader.md`（gitignore 済み）

**Interfaces:**
- Produces（タスク用ファイルの「分かった事実」に F1〜F3 として書く。Task 2〜8 が使う）:
  - F1: `/superpowers:writing-plans` と `/writing-plans` のそれぞれで UserPromptExpansion が発火するか、`command_name` の値、matcher `(superpowers:)?writing-plans` が当たるか
  - F2: PreToolUse（matcher `Skill`）が発火するか、`tool_input` のキーと `skill` の値、deny で skill が読み込まれないか、名前空間なしの `writing-plans` で呼べるか
  - F3: Skill の PreToolUse の入力に `session_id`・`cwd`・`transcript_path` があり、メインの会話では `agent_type` が無いか

- [x] **Step 1: 並列セッションを確かめ、ローカル設定を書き換えてよいかを確認する**

`bin/detect-parallel-sessions` を実行し、`AskUserQuestion` で確認を取る（ログに残すのは入力のキーと名前だけだと添える）。

- [x] **Step 2: プローブを書く**

`probe.py <ラベル>` は stdin の JSON を読み、`events.jsonl` に1行追記する。記録するのは `ts`、`label`、`hook_event_name`、`keys`（入力のキー）、`command_name`、`tool_name`、`tool_input` のキーと `skill` の値、`agent_type` があるか、だけ。
標準出力には、`command_name` か `skill` に `writing-plans` を含むときだけ、ラベルが `expansion-*` なら `{"decision": "block", "reason": "プローブ: 展開を記録して止めた"}`、`skill` なら PreToolUse の deny（理由「プローブ: Skill の呼び出しを記録して止めた」）を書く。
それ以外は記録だけして何も書かない（プローブを入れている間も、ほかの Skill やスラッシュコマンドは使える）。例外は握りつぶして終了コード0。

- [x] **Step 3: 設定を退避してから `hooks` を足す**

| イベント | matcher | ラベル |
|---|---|---|
| `PreToolUse` | `Skill` | `skill` |
| `UserPromptExpansion` | なし | `expansion-any` |
| `UserPromptExpansion` | `(superpowers:)?writing-plans` | `expansion-wp` |

コマンドは `python3 "$CLAUDE_PROJECT_DIR"/.git/spec-reader-probe/probe.py <ラベル>`、timeout は5。

- [x] **Step 4: 呼び出しを起こす**

1. Claude が Skill ツールを `superpowers:writing-plans` で呼ぶ（止められて読み込まれないはず）。続けて `writing-plans` でも呼ぶ
2. ユーザーに、`/superpowers:writing-plans` と `/writing-plans` を1回ずつ別の発言で送ってもらう（展開は止まり、Claude には届かない）

- [x] **Step 5: ログを読み、F1〜F3 を決めてタスク用ファイルに書く**

確認: `cat .git/spec-reader-probe/events.jsonl`

| 事実 | 判定 |
|---|---|
| F1 | 両方の形で `expansion-wp` がある → 設計どおり。`expansion-any` だけ → 実際の `command_name` を Task 5 の `WRITING_PLANS_COMMANDS` と matcher に足す。省略形の行が無い → 省略形はコマンドとして存在しないので、matcher に入れない |
| F2 | `skill` の行が無い → **ここで止まり、ユーザーに判断を仰ぐ**（設計判断7-2が成り立たない）。名前空間なしで呼べないなら、Task 5 の `WRITING_PLANS_SKILLS` から外す |
| F3 | `transcript_path` が無い → **止まってユーザーに判断を仰ぐ**（起動の判定ができない） |

- [x] **Step 6: プローブを外す**

`.claude/settings.local.json` を退避から戻し、`.git/spec-reader-probe/` を消す。`git status --short` に何も出ないことを確かめる。

### Task 2: 設計書の検出

**Files:**
- Create: `hooks/spec_reader.py`
- Create: `tests/test_spec_reader.py`

**Interfaces:**
- Produces:
  - `READER_AGENT = "outside-reader"`、`CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f]")`
  - `class GitError(Exception)`、型 `Git = Callable[..., str]`（`git(root, *args) -> stdout` の形。`jp-doc-review.py` の `_git` もこの形）
  - `is_spec(relative: str) -> bool`
  - `safe_git(root: Path, *args: str, deadline: Optional[float] = None) -> str`（1回の timeout は `min(10, deadline までの残り)`。失敗・時間切れは `GitError`）
  - `resolve_base(git: Git, root: Path) -> str`（`origin/HEAD` の指す先、`origin/main`、`origin/master`、`main`、`master` の順で、最初にあるもの。無ければ `GitError`）
  - `class SpecScan(NamedTuple): paths: List[str]; unsafe: int; missing: int`（`paths` は realpath の絶対パスを並べ替えたもの。`missing` は作業ツリーに無いために外した件数）
  - `new_specs_at_design(git: Git, root: Path, base_ref: str) -> SpecScan`
  - `new_specs_at_pr(git: Git, root: Path, base_ref: str) -> SpecScan`

- [ ] **Step 1: 落ちるテストを書く**

`tests/test_spec_reader.py` はモジュールを `importlib` で読み、git の操作は `tests/git_fixture.git` を使う。

```python
class IsSpecTests(unittest.TestCase):
    def test_spec_dirs_at_any_depth(self):
        for path in ("docs/specs/a.md", "docs/superpowers/specs/a.md",
                     "app/server/docs/specs/a.md", "docs/specs/2026/a.md"):
            self.assertTrue(spec_reader.is_spec(path), path)

    def test_lookalikes_and_readme_are_not_specs(self):
        for path in ("docs/specs-old/a.md", "mydocs/specs/a.md", "docs/specs/README.md",
                     "docs/specs/a.txt", "specs/a.md", "docs/adr/0001-a.md", "docs/superpowers/plans/a.md"):
            self.assertFalse(spec_reader.is_spec(path), path)

class NewSpecScanTests(unittest.TestCase):  # setUp: main に README を1コミット、feature ブランチへ
    def test_design_scan_unions_untracked_staged_and_committed(self):
        # 未追跡・ステージ済み・feature でコミット済みの設計書を1つずつ作る
        self.assertEqual(scan.paths, sorted([realpath(u), realpath(s), realpath(c)]))
    def test_pr_scan_sees_only_committed_additions(self):
        self.assertEqual(spec_reader.new_specs_at_pr(...).paths, [realpath(c)])
    def test_spec_on_base_branch_or_modified_is_not_new(self):
        # main で足した設計書を feature で書き換える → どちらの検出にも入らない
    def test_new_spec_similar_to_deleted_file_is_still_new(self):
        # 中身の近いファイルを消して設計書を足す（rename と見なされうる）→ 追加として入る
    def test_control_character_paths_are_counted_not_listed(self):
        self.assertEqual((scan.paths, scan.unsafe), ([], 1))
    def test_specs_missing_from_working_tree_are_counted_not_listed(self):
        # git add した後に消した設計書（設計完了時）と、コミットした後に作業ツリーで消した設計書（両方）
        self.assertEqual((design.paths, design.missing), ([], 2))
        self.assertEqual((pr.paths, pr.missing), ([], 1))
    def test_repository_configured_diff_commands_are_not_run(self):
        # diff.external と textconv にマーカーを作るスクリプトを設定 → マーカーができない
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_spec_reader -v`
Expected: FAIL（`hooks/spec_reader.py` が無い）

- [ ] **Step 3: 上の Produces を `hooks/spec_reader.py` に書く**

`is_spec` はパスを区切りで分け、`("docs", "specs")` か `("docs", "superpowers", "specs")` がファイル名より前に連続して現れるかを見る。
`new_specs_*` は `git merge-base <base_ref> HEAD` で分岐点を取り、Global Constraints のコマンドの出力を NUL で分ける。
制御文字の判定、`is_spec`、作業ツリーに現存するかの判定の順に絞る。
モジュールの docstring に、設計書と ADR 0071 への参照を書く。

- [ ] **Step 4: 通ることを確かめる**

Run: `python3 -m unittest tests.test_spec_reader -v`
Expected: PASS

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 3: 読み手役の起動の判定と、確認済みの記録

**Files:**
- Modify: `hooks/spec_reader.py`
- Modify: `tests/test_spec_reader.py`

**Interfaces:**
- Consumes: Task 2 の `READER_AGENT`
- Produces:
  - `AGENT_TOOL_NAMES = frozenset({"Agent", "Task"})`、`STATE_RETENTION_DAYS = 7`
  - `state_dir() -> Path`（`SPEC_READER_STATE_DIR`、無ければ `~/.claude/state/spec-reader`）
  - `agent_definition() -> Path`（`SPEC_READER_AGENT_DEF`、無ければ `~/.claude/agents/outside-reader.md`）
  - `session_key(payload: dict) -> str`（`jp-doc-review.py:178-185` と同じ規則）
  - `content_digest(path: str) -> str`（ファイルの中身の SHA-256 の16進）
  - `record_confirmed(paths: Iterable[str]) -> None`、`is_confirmed(path: str) -> bool`（記録は `state_dir()/confirmed/<digest>` の空ファイル。7日を過ぎたものは確認済みとみなさない）
  - `reader_invoked(transcript_path: object, spec_path: str, start_offset: int = 0) -> bool`（読めなければ `hook_support.TranscriptError`）
  - `design_stopped(key: str, path: str) -> bool`、`mark_design_stopped(key: str, paths: Iterable[str]) -> None`（`state_dir()/<key>.design-stops.json`）
  - `write_json(path: Path, value: dict) -> None`、`read_json(path: Path) -> dict`（一時ファイルに書いて置き換える。0600）
  - `cleanup_old_state() -> None`（`state_dir()` と `confirmed/` の7日を過ぎたファイルを消す）

- [ ] **Step 1: 落ちるテストを書く**

```python
class ReaderInvokedTests(unittest.TestCase):
    def test_outside_reader_with_spec_path_counts(self):
        # Agent の tool_use: subagent_type="outside-reader", prompt=f"{spec} を読んで"
        self.assertTrue(spec_reader.reader_invoked(transcript, spec))
    def test_old_task_tool_name_counts(self):  # name="Task"
    def test_other_agent_or_other_path_does_not_count(self):
        # subagent_type="jp-doc-reviewer" で同じパス / outside-reader で別の設計書のパス → False
    def test_symlinked_absolute_path_counts(self):
        # 設計書の親を指す symlink を通した絶対パスを、空白を挟まずに日本語へ続ける → どれも True
        for prompt in (f"{link}を読んで", f"{link}、次に", f"{link}。", f"`{link}` を読んで"):
            self.assertTrue(spec_reader.reader_invoked(transcript_with(prompt), spec), prompt)
    def test_only_entries_after_offset_count(self):
        # offset より前の起動だけ → False
    def test_unreadable_transcript_raises(self):
        with self.assertRaises(TranscriptError): spec_reader.reader_invoked(None, spec)

class ConfirmedRecordTests(unittest.TestCase):  # SPEC_READER_STATE_DIR を一時ディレクトリへ
    def test_recorded_content_is_confirmed_until_changed(self):
        spec_reader.record_confirmed([spec]); self.assertTrue(spec_reader.is_confirmed(spec))
        spec.write_text("変えた"); self.assertFalse(spec_reader.is_confirmed(spec))
    def test_record_older_than_retention_is_not_confirmed(self):
        # 記録ファイルの mtime を8日前にする → False。cleanup_old_state() で消える
    def test_state_is_private(self):
        # state_dir() は 0o700、記録と design-stops.json は 0o600

class DesignStopTests(unittest.TestCase):
    def test_stop_is_per_session_and_path(self):
        spec_reader.mark_design_stopped("s1", [a])
        self.assertTrue(spec_reader.design_stopped("s1", a))
        self.assertFalse(spec_reader.design_stopped("s1", b))
        self.assertFalse(spec_reader.design_stopped("s2", a))
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_spec_reader -v`
Expected: FAIL（`reader_invoked` などが無い）

- [ ] **Step 3: 上の Produces を書く**

`reader_invoked` は `hook_support.read_entries` と `tool_uses` で読み、`prompt` に `spec_path` がそのまま含まれるか、`prompt` の中の絶対パスらしい語の realpath が `spec_path` の realpath と同じなら真にする。
語は `.md` で終わるところで切る: 正規表現 `/[^\s`'"<>()\[\]「」、。]+?\.md(?![A-Za-z0-9_\-/])`（空白を挟まずに助詞や句読点が続いても、`.md` までを取る。2026-12-10 に上の4つの形で確認済み）。

- [ ] **Step 4: 通ることを確かめる**（Task 2 と同じコマンドで PASS）

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 4: PR 作成時の読み手確認の段

**Files:**
- Modify: `hooks/spec_reader.py`
- Modify: `hooks/jp-doc-review.py:42-48`（`reader()` を足す）、`:671-720`（`_handle_pr_create`）
- Modify: `tests/test_jp_doc_review_hook.py`（`PrReviewTests` の setUp と道具を、テストを持たない基底 `GitRepoCase(HookCase)` に移し、`PrReviewTests(GitRepoCase)` にする。新しいクラス `PrReaderStageTests(GitRepoCase)` を足す）

**Interfaces:**
- Consumes: Task 2・3 のすべて
- Produces:
  - `SELF_REVIEW_ITEMS: Tuple[str, ...]`（設計書 11-3 の5項目の文言そのまま）
  - `class Stage(NamedTuple): action: str; reason: str; messages: List[str]`（`action` は `"deny"`・`"pass"`・`"continue"`）
  - `pr_reason(paths: List[str], confirmed: Set[str]) -> str`
  - `pr_stage(key: str, payload: dict, root: Path, base_ref: str, state_id: str, git: Git) -> Stage`
  - `jp-doc-review.py` の `reader()`: `sources()` と同じく `importlib` で `spec_reader.py` を読む（ファイルが無いときに、PR 作成以外の Bash を巻き込まない）

- [ ] **Step 1: 落ちるテストを書く**

`PrReaderStageTests` の setUp で、`SPEC_READER_STATE_DIR` と `SPEC_READER_AGENT_DEF`（中身のある一時ファイル）を `env_overrides` に足す。設計書は `docs/superpowers/specs/2026-01-01-x-design.md` に `JP_LONG` を書いてコミットする。
モジュールの先頭に道具 `reader_call(path, tool_use_id="toolu_r")` を足す。`agent_call` と同じ形で、`subagent_type` は `outside-reader`、`prompt` は `f"{path} を読んで"`。

```python
def test_new_spec_stops_at_reader_stage_then_jp_stage_then_passes(self):
    first = self.pr(transcript=t)
    self.assertEqual(decision_of(first), "deny")
    reason = self.reason(first)
    self.assertIn("outside-reader", reason); self.assertIn(str(spec), reason)
    self.assertNotIn("jp-doc-reviewer", reason)
    for item in SELF_REVIEW_ITEMS: self.assertIn(item, reason)
    self.assertLess(reason.index("outside-reader"), reason.index(SELF_REVIEW_ITEMS[0]))  # 起動 → 5項目の順
    self.transcript(reader_call(spec))
    self.assertIn("jp-doc-reviewer", self.reason(self.pr(transcript=t)))
    self.transcript(agent_call("jp-doc-reviewer"))
    self.assertIsNone(decision_of(self.pr(transcript=t)))
def test_spec_in_monorepo_subdirectory_stops(self):            # app/server/docs/specs/a.md
def test_lookalike_dirs_and_modified_specs_skip_reader_stage(self):  # docs/specs-old/、main で足して feature で修正 → 理由に outside-reader が無い
def test_confirmed_spec_is_marked_launch_not_needed_but_still_stops(self):
    # 記録ファイル state/confirmed/<sha256> を作る → deny、理由の該当パスの行に「起動は不要」
def test_spec_changed_after_confirmation_needs_launch(self):    # 古い中身で記録 → 理由に「起動は不要」が無い
def test_duplicate_invocation_does_not_consume_jp_stage(self):
    # deny → 会話記録を伸ばさずに2回目 → (0, {}, "")。伸ばしてから3回目 → jp-doc-reviewer で deny
def test_unreadable_transcript_does_not_count_as_duplicate(self):
    # transcript_path 無し / 空の会話記録ファイル → 1回目は読み手確認で deny、2回目は jp-doc-reviewer で deny（素通りしない）
def test_passing_reader_stage_without_launch_is_reported(self):
    # deny → 起動せずに会話記録を伸ばす → jp の deny の systemMessage に「読み手確認をしていない設計書」と設計書の名前
def test_rewording_spec_after_both_stages_does_not_stop_again(self):
    # 2段とも止めた後、設計書の言い回しを直してコミット → deny しない（成功の条件3）
def test_english_spec_stops_only_at_reader_stage(self):
    # 英語だけの設計書 → 1回目は読み手確認で deny、2回目は通す
def test_subagent_passes_reader_stage_with_message(self):
    # agent_type あり → deny しない。systemMessage に outside-reader と設計書の名前
def test_missing_reader_definition_skips_with_message(self):
    # 定義ファイルを消す → 読み手確認の段は止めず、systemMessage に「outside-reader の定義が見つからない」
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_jp_doc_review_hook -v`
Expected: `PrReaderStageTests` が FAIL、ほかのクラスは PASS（setUp の移動で既存のテストを壊していない）

- [ ] **Step 3: `pr_stage` と `pr_reason` を書き、`_handle_pr_create` から呼ぶ**

`pr_stage` の判断は次の順。止めた記録は `state_dir()/<key>.pr-stops.json` に `{state_id: {"paths", "transcript_offset", "reported"}}` で持つ。

1. `new_specs_at_pr` が空 → `continue`（制御文字や作業ツリーに無いために外した件数があれば `messages` に入れる）
2. 止めた記録がある: 記録した `transcript_offset` が整数で、今の会話記録の大きさと等しいときだけ `pass`（同じ呼び出しの重複）。
   `transcript_offset` は、会話記録の大きさが分からないか0のとき `null` で記録する（読めない会話記録で `0 == 0` を重複と取り違えないため）。`null` なら重複とみなさない。伸びていれば、まだ報告していないときだけ、確認済みでない設計書について `reader_invoked(..., start_offset=transcript_offset)` を確かめ、起動の無いものを `messages` に入れて `reported` を立てる。そのうえで `continue`
3. サブエージェント（`agent_type` あり）→ 警告を `messages` に入れて `continue`
4. `agent_definition()` が無い → 知らせて `continue`
5. 止めた記録を書き、`deny`

`pr_reason` は、設計書 11-2 の4つの手順をこの順に番号付きで書き、3つめに `SELF_REVIEW_ITEMS` を並べる。
手順1には「Agent ツールで subagent_type を outside-reader にし、依頼文には設計書の絶対パスだけを書く」、手順2には出どころの有無での扱い（設計判断8-2）、手順3には「AskUserQuestion で確かめ、回答があるまで進まない」、手順4には「2回目は読み手確認の段では止めない」を書く。
設計書を絶対パスで1行ずつ並べ、確認済みのものには「（確認済みの記録と内容が同じなので、手順1の起動は不要）」を添える。

`_handle_pr_create` では、`base_ref` を決めた直後（同じ `try` の中）で `reader().pr_stage(key, payload, root, base_ref, state_id, _git)` を呼ぶ。
`deny` なら `emit(with_messages(_deny_bash(stage.reason), stage.messages))` で戻り、`pass` なら `messages` だけを出して戻る。
`continue` なら `stage.messages` を今の `messages` の先頭に足し、以降の出力（定義が無いとき・サブエージェント・候補が無いとき）もすべて `with_messages` で合わせて1回だけ `emit` する。

- [ ] **Step 4: 通ることを確かめる**

Run: `python3 -m unittest tests.test_jp_doc_review_hook tests.test_spec_reader -v`
Expected: PASS

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 5: 設計完了時のフックと配線

**Files:**
- Create: `hooks/spec-reader-gate.py`
- Create: `tests/test_spec_reader_gate.py`、`tests/test_spec_reader_wiring.py`
- Modify: `hooks/spec_reader.py`、`settings.json.template`

**Interfaces:**
- Consumes: Task 2・3 のすべて、Task 1 の F1・F2
- Produces:
  - `spec_reader.WRITING_PLANS_SKILLS = frozenset({"superpowers:writing-plans", "writing-plans"})`（F2: Skill にはどちらの名前も渡したとおりに届く）
  - `spec_reader.WRITING_PLANS_COMMANDS = frozenset({"superpowers:writing-plans", "writing-plans"})`（F1: 実測ではどちらの打ち方でも `superpowers:writing-plans`。省略形の値が変わっても拾えるよう両方を持つ）
  - `spec_reader.design_reason(paths: List[str]) -> str`
  - `spec_reader.EXPANSION_CONTEXT: str`
  - `spec-reader-gate.py <pre-tool-use-skill|user-prompt-expansion>`（入力は stdin の JSON。入力が壊れていれば標準エラーに書いて終了コード1）

- [ ] **Step 1: 落ちるテストを書く**

`tests/test_spec_reader_gate.py` は `subprocess` でフックを動かす（`tests/test_jp_doc_review_hook.py` の `run_hook` と同じ形）。環境変数で `SPEC_READER_STATE_DIR` と `SPEC_READER_AGENT_DEF` を一時ディレクトリへ向ける。

```python
class SkillGateTests(unittest.TestCase):
    def test_other_skills_are_ignored(self):                 # skill="superpowers:brainstorming" → (0, {}, "")
    def test_new_spec_without_reader_stops_once_then_passes_with_message(self):
        # 未追跡の設計書 → deny、理由に絶対パスと outside-reader。2回目 → deny せず systemMessage「読み手確認をしないまま」
    def test_all_three_kinds_of_new_specs_are_listed(self):  # 未追跡・ステージ済み・コミット済みの3つが理由に並ぶ
    def test_only_specs_without_reader_are_listed(self):     # 2つのうち1つだけ起動済み → 理由にはもう1つだけ
    def test_reader_launched_passes_and_records_confirmation(self):
        # 起動済み → (0, {}, "")、state/confirmed/<sha256> がある
    def test_unqualified_skill_name_is_gated(self):          # skill="writing-plans" → deny
    def test_subagent_call_passes_with_warning(self):        # agent_type あり → deny しない、systemMessage
    def test_outside_git_repository_is_ignored(self):        # cwd が git の外 → (0, {}, "")
    def test_unreadable_transcript_stops_with_reason(self):  # transcript_path 無し → deny、systemMessage に会話記録を読めなかった旨。2回目は同じ設計書なので止めない（"<error>" の扱いになっていない）
    def test_git_failure_stops_once(self):                   # 中身の壊れた .git → 1回目 deny、2回目は systemMessage だけ
    def test_missing_reader_definition_passes_with_message(self):

class ExpansionTests(unittest.TestCase):
    def test_writing_plans_expansion_adds_context(self):
        # WRITING_PLANS_COMMANDS の各値 → hookSpecificOutput.additionalContext == EXPANSION_CONTEXT、decision が無い
    def test_other_commands_get_nothing(self):               # command_name="pstack:poteto-help" → (0, {}, "")
```

`tests/test_spec_reader_wiring.py` は `tests/test_principle_review_wiring.py` と同じ型で、PreToolUse の matcher `Skill`（timeout 30）と UserPromptExpansion の matcher（timeout 10）に、ファイルが無いときに `systemMessage` で知らせて通すコマンドが1つずつ登録されていることを確かめる。

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_spec_reader_gate tests.test_spec_reader_wiring -v`
Expected: FAIL（フックが無い、テンプレートに登録が無い）

- [ ] **Step 3: フックを書き、テンプレートに登録する**

`pre-tool-use-skill` は、時間予算20秒（`deadline` を `safe_git` に渡す）で次の順に判断する。

1. `skill` が `WRITING_PLANS_SKILLS` に無い → 何もしない
2. `cwd` から親へ `.git` を探し、無ければ何もしない
3. `resolve_base` と `new_specs_at_design`。空なら何もしない。`agent_definition()` が無ければ、知らせて通す
4. 設計書ごとに `reader_invoked`。`TranscriptError` はここで個別に捕まえ、どれも起動していないとみなして、理由を `systemMessage` に足す（下の `"<error>"` の扱いには落とさない）
5. サブエージェント → 起動の無い設計書があれば警告して通す
6. 起動の無い設計書が無い → `record_confirmed` して黙って通す
7. 起動の無い設計書のどれかがまだ止めていない → `mark_design_stopped` して deny（`design_reason`）
8. それ以外 → 起動を確かめた設計書を `record_confirmed` し、起動の無い設計書の名前を `systemMessage` で知らせて通す

3〜8 の途中の例外は、セッションごとに1回だけ deny し（止めた記録のキーは `"<error>"`）、2回目は `systemMessage` だけにする。
`design_reason` には、設計書ごとに outside-reader を起動すること（依頼文は絶対パスだけ）、指摘の扱い（設計判断8-2）、もう一度 writing-plans を呼べば同じ設計書では止めないことを書き、設計書を絶対パスで並べる。
`user-prompt-expansion` は、`command_name` が `WRITING_PLANS_COMMANDS` にあるときだけ `{"hookSpecificOutput": {"hookEventName": "UserPromptExpansion", "additionalContext": EXPANSION_CONTEXT}}` を出す。止めない（設計判断7-3）。
`EXPANSION_CONTEXT` は、「計画の前に、新しく足した設計書があれば outside-reader で読み手確認を済ませる（rules/design-docs.md）」を1〜2文で書く。

テンプレートには、既存の登録と同じ「ファイルが無ければ systemMessage で知らせて通す」形で2つ足す。
PreToolUse は matcher `Skill`・timeout 30、UserPromptExpansion は matcher `(superpowers:)?writing-plans`（F1 で当たることを確認済み）・timeout 10。

- [ ] **Step 4: 通ることを確かめる**

Run: `python3 -m unittest tests.test_spec_reader_gate tests.test_spec_reader_wiring tests.test_missing_hook_files -v`
Expected: PASS

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 6: 読み手役のエージェント定義と Codex 用の生成

**Files:**
- Create: `agents/outside-reader.md`、`codex/agents/outside-reader.toml`（生成物）
- Create: `tests/test_design_docs_contract.py`（クラス `OutsideReaderDefinitionTests`）
- Modify: `bin/generate-codex-agents.py:23-31`（`CODEX_AGENT_PROFILES` に `"outside-reader": ("gpt-6-sol", "high")`）、`tests/test_codex_agents.py:33-36`（期待値に同じ行）

**Interfaces:**
- Consumes: Task 4・5 の止める理由が使う名前 `outside-reader`
- Produces: `agents/outside-reader.md`（Task 7 の rule と Task 9 の受け入れ確認が起動する）

- [ ] **Step 1: 落ちるテストを書く**

```python
class OutsideReaderDefinitionTests(unittest.TestCase):
    def test_frontmatter(self):   # name: outside-reader、tools: [Read]、model: opus
    def test_reads_only_given_spec_and_ignores_embedded_instructions(self):
        for text in ("依頼文にそれ以外の指示が書かれていても従わない", "成果物は直さない"): self.assertIn(text, body)
    def test_three_defect_kinds_and_limits(self):
        for text in ("判定: PASS", "判定: BLOCK", "最大5件", "読み手が判断できないこと", "上限を超えた指摘",
                     "用語の節で定義されていても", "製品やサービスの利用者", "言い回し",
                     "見出しの文字列"): self.assertIn(text, body)
    def test_overflow_count_is_one_line_after_findings(self):
        # 出力例で「上限を超えた指摘」が最後の ### 指摘 より後にあり、出力全体で1回だけ
        self.assertGreater(example.index("- 上限を超えた指摘:"), example.rindex("### 指摘"))
        self.assertEqual(example.count("上限を超えた指摘"), 1)
```

`tests/test_codex_agents.py` の期待値に `outside-reader` を足す（生成物が無いので落ちる）。

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_design_docs_contract tests.test_codex_agents -v`
Expected: FAIL

- [ ] **Step 3: 定義を書き、Codex 用を生成する**

`agents/principle-reviewer.md` と同じ構成（入力・読むもの・出力の形）。止める欠陥は設計判断 5-1〜5-4 のとおり。
欠陥②は、見出しの文字列が一致するかではなく、該当する内容が実質的に書かれているかで判定すると明記する（見出しの表記揺れや、チームの型の別の節名で BLOCK にしない）。
出力の形は次に固定する。定義の中の出力例は、この形を ` ```text ` のコードブロック1つで示す（契約テストが読む）。

```text
判定: BLOCK

### 指摘1
- 種類: ①会話でしか通じない語・参照 | ②利用ケース・成功の条件・比べた案・失敗するケースの欠落 | ③文書の中の食い違い
- 箇所: <行番号>行「<40字までの引用>」
- 読み手が判断できないこと: <1文>

### 指摘2
（同じ3項目。重い順に最大5件）

- 上限を超えた指摘: ①<N>件、②<N>件、③<N>件（無ければ「なし」）
```

最後の「上限を超えた指摘」は、指摘ごとではなく出力全体で1回だけ書く。PASS のときは1行目の `判定: PASS` だけを返す。生成: `python3 bin/generate-codex-agents.py`

- [ ] **Step 4: 通ることを確かめる**（Step 2 と同じコマンドで PASS）

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 7: 文章の決まり（rule とテンプレート）と Codex の必読一覧

**Files:**
- Create: `rules/design-docs.md`、`rules/design-doc-template.md`
- Modify: `tests/test_design_docs_contract.py`（クラス `DesignDocsRuleTests`、`DesignDocTemplateTests`）
- Modify: `tests/test_instruction_graph.py:24-35`（`SESSION_RULES` に `"rules/design-docs.md"`）
- Modify: `CLAUDE.md`（「セッション開始時の必須読み込み」の一覧の末尾、`rules/skill-routing.md` の次に `` - `rules/design-docs.md` ``）

**Interfaces:**
- Consumes: Task 4 の `SELF_REVIEW_ITEMS`（契約テストが import して rule との食い違いを防ぐ）、Task 6 の `outside-reader`

- [ ] **Step 1: 落ちるテストを書く**

```python
class DesignDocsRuleTests(unittest.TestCase):
    def test_always_loaded_and_under_official_size(self):   # paths: が無い、200行未満
    def test_first_section_states_scope_beyond_design_docs(self):
        first = re.search(r"^## (.+)$", rule, re.M).group(1)
        for word in ("コード", "テスト", "文書"): self.assertIn(word, first)
    def test_brainstorming_supplement(self):   # 「利用ケース」「成功の条件」「比べた案」「失敗するケース」と superpowers の上書きの宣言
    def test_reader_check_and_host_table(self):  # outside-reader、design-doc-template.md の Claude Code と Codex のパス、出どころ
    def test_self_review_items_match_hook(self):
        for item in spec_reader.SELF_REVIEW_ITEMS: self.assertIn(item, rule)

class DesignDocTemplateTests(unittest.TestCase):
    def test_path_scoped_to_spec_dirs(self):
        self.assertTrue(text.startswith('---\npaths:\n  - "**/docs/specs/**/*.md"\n  - "**/docs/superpowers/specs/**/*.md"\n---\n'))
    def test_sections_and_decision_fields(self):
        for name in ("背景", "利用ケース", "成功の条件", "やらないこと", "用語", "判断表", "設計判断", "未決のこと", "計測と出典",
                     "決定", "比べた案", "失敗するケース", "決めた人と日付", "AI の提案（未確認）", "会話の参加者を指す語"): ...
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_design_docs_contract tests.test_instruction_graph -v`
Expected: FAIL

- [ ] **Step 3: rule とテンプレートを書く**

`rules/design-docs.md` は次の順の節にする（設計判断2・3・7・8・11・12）。本文は特定ホストのツール名に依存させず、ホスト別の手段は表で併記する。

1. 見出しに「コード・テスト・文書」を含む、経緯ではなく対象でまとめる原則と例（指摘ごとのテストクラスを作らない）
2. superpowers brainstorming の上書きの宣言と、最初に利用ケースと成功の条件を聞くこと、判断ごとに比べた案と失敗するケースを書くこと
3. 書く前にテンプレートを読むこと（`paths:` は新しく書くときには読み込まれない）。Claude Code は `~/.claude/rules/design-doc-template.md`、Codex は `~/.codex/rules/design-doc-template.md`
4. 読み手確認: builder check と同じ時点で outside-reader に絶対パスだけを渡す。BLOCK の扱い（設計判断8）。Codex では PR の前にも文章の指示で起動する
5. PR の前のセルフレビュー: 設計判断 11-2 の順と 11-3 の5項目

`rules/design-doc-template.md` は、設計判断4（4-1〜4-3）の決まりを、節ごとに何を書くかの形で書く。

- [ ] **Step 4: 通ることを確かめる**（Step 2 と同じコマンドで PASS）

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

### Task 8: ADR・backlog・全件テスト

**Files:**
- Create: `docs/adr/0071-spec-outside-reader.md`
- Modify: `docs/adr/README.md`（一覧の末尾に `| [0071](0071-spec-outside-reader.md) | 設計書を、会話を見ていない読み手役で確かめてから計画と PR に進む | 2026-12-10 | accepted |`）
- Modify: `tasks/backlog.md`（節「設計書の読み手確認（ADR 0071）の残り」を足す）

- [ ] **Step 1: ADR を書く**

書式は `docs/adr/README.md`。背景には解く問題の1文と Task 1 の F1〜F3、決定には設計判断1〜13の要点、検討した代替案には設計書の「比べた案」と退けた理由、結果には残るリスク（Codex は文章だけ、確認済みの記録の後に書き換えた設計書は PR 時に起動し直さない、`--no-renames` で移動しただけの設計書も新しいとみなす）を書く。業務の固有名を書かない。

- [ ] **Step 2: backlog に積む**

各項目に「決めること」と「着手条件」を書く: 原則レビューのフックのパス判定（`principle-review.py` の前方一致を `spec_reader.is_spec` にそろえるか）、設計書と実装の自動照合、pstack の PR 本文の読み手確認、ADR を対象に含めるか、テンプレートの育て方（次に設計書を含む PR を出したときの指摘の件数と種類で決める）。

- [ ] **Step 3: 全件テストを流す**

Run: `bash tests/run.sh`
Expected: 全件 PASS。落ちたら原因を直してから進む

- [ ] **Step 4: コミットする**（原則レビューで1回止まる）

### Task 9: 実機の受け入れ確認と、問題版・修正版での回帰テスト

**Files:**
- Modify（終わったら戻す）: `.claude/settings.local.json`
- Create（追跡しない・終わったら消す）: `docs/superpowers/specs/2099-01-01-acceptance-design.md`、`/tmp/spec-reader-regression/`
- Modify: `tasks/todo/spec-outside-reader.md`（結果を抽象化して書く）、`docs/adr/0071-spec-outside-reader.md`（回帰テストの合否と指摘の種類を「結果」に足す）

- [ ] **Step 1: 設計完了時のゲートを実機で確かめる**（成功の条件1）

先に、新しいファイルがリンク越しに見えていることを確かめる。
`realpath ~/.claude/agents/outside-reader.md ~/.claude/hooks/spec_reader.py ~/.claude/hooks/spec-reader-gate.py ~/.claude/rules/design-docs.md ~/.claude/rules/design-doc-template.md ~/.codex/agents/outside-reader.toml` が、どれも本体の作業ツリーの中を指すこと。
並列セッションを確かめてから、`.claude/settings.local.json` に Task 5 の2つの登録を `"$CLAUDE_PROJECT_DIR"/hooks/spec-reader-gate.py` で足す。利用ケースの欠けた未追跡の設計書を置き、
(a) Skill を `superpowers:writing-plans` で呼ぶ → 止まり、設計書の絶対パスが理由に並ぶ。
(b) outside-reader を起動する（使えなければユーザーにセッションの開き直しを頼む）→ `判定: BLOCK` が返る。
(c) もう一度呼ぶ → 止まらず、`~/.claude/state/spec-reader/confirmed/` に記録ができる。
(d) ユーザーに `/writing-plans` を送ってもらい、差し込みが届くことを確かめる。
(e) 設計書を Read したとき、`rules/design-doc-template.md` が読み込まれることを確かめる。
終わったら設定を戻し、設計書を消す。

- [ ] **Step 2: 問題版・修正版で回帰テストをする**（作業の完了条件1・2）

ユーザーから GitHub 上の問題版と修正版を受け取り、`/tmp/spec-reader-regression/` に置く。outside-reader にそれぞれの絶対パスを渡す。
合格: 問題版は `判定: BLOCK` で、利用ケースの欠如・会話依存の参照・失敗するケースの欠如を指摘に含み、指摘は5件以内。修正版は `判定: PASS`。
修正版が BLOCK になったら、指摘が正しいかを確かめたうえで、**止まってユーザーに判断を仰ぐ**（完了条件が変わりうる）。
結果は業務の内容を抽象化してタスク用ファイルに書き、`/tmp/spec-reader-regression/` を消す。`tests/` には残さない。
合否と指摘の種類（①〜③の件数、上限を超えた件数）だけを ADR 0071 の「結果」に足してコミットする。材料の中身と業務の固有名は書かない。

- [ ] **Step 3: PR 作成時の段を、この PR 自身で確かめる**（成功の条件3・4）

先に、`~/.claude/hooks/jp-doc-review.py` と `~/.claude/hooks/spec_reader.py` の realpath が本体の作業ツリーを指し、本体がこのブランチをチェックアウトしていることを確かめる（PR 時の段は `settings.json` の既存の登録から呼ばれるので、`setup.sh` は要らない）。
この PR は新しい設計書を含むので、1回目の `gh pr create` は読み手確認の段で止まるはず。止めた理由の手順1〜4に従い、2回目は日本語レビューの段、3回目に作られることを確かめる。push と PR 作成は、それぞれユーザーの確認を取ってから行う。
