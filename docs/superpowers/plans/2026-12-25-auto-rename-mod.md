# セッション名を自動で付ける mod 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ブランチを作ったターンの終わりに、mod がセッションへ `<作業内容> (<ブランチ名>)` の名前を付ける。`/rename` の提案を促すフックと、提案を求める決まりは外す。

**Architecture:** mod `auto-rename` が `tool.call` でブランチ作成を検知し、`turn.complete` の後に `$.model.fork` で日本語の作業内容を作り、`$.command.run` で `/rename` を実行する。試作では、Claude Code 2.1.358 の実セッションに名前を付けられた（2026-12-25）。

**Tech Stack:** Claude Code の mod（TypeScript、`claude plugin test`）、Python 3 の unittest

**Spec:** 設計書は無い。決めたことは次の節に書く。

## 決めたこと

- 提案を目立たせる（入力欄の上の帯とボタン）のではなく、自動で名前を付ける（ユーザー決定、2026-12-25）。目立たせても、打つ手間と打ち忘れが残るため
- 人が付けた名前は上書きしない。mod が付けた名前は、同じセッションで次のブランチを作ったら付け直す（AI の提案を、ユーザーが計画の承認で認めた、2026-12-25）
- `--resume` で再開した後も、mod が付けた名前なら次のブランチを作ったときに変え、新しい名前をトーストで知らせる（ユーザー決定、2026-12-25）。
  前の名前も並べると、実機のトーストで新しい名前が切れたので、新しい名前だけを出す。
  再開後は人が付けた名前とみなして残す案は、`/resume` の一覧で会話の中身と名前が食い違うので採らない
- モデルが答えなかったときは、手で `/rename` するようトーストで知らせる（ユーザー決定、2026-12-25）。この場面では、打つ手間と打ち忘れが残る
- `bin/measure-rename-proposals.py` は、測る対象の提案が無くなるので消す（AI の提案を、ユーザーが計画の承認で認めた、2026-12-25）

## Global Constraints

- 作業場所は本体の作業ツリー、ブランチは `feat/auto-rename-mod`。`mods/`、`hooks/`、`CLAUDE.md`、`bin/` は動作中の設定に効くパスである
- ブランチを切る直前に `bin/detect-parallel-sessions` を実行する。並列セッションがいたら止まってユーザーに聞く
- コミットはテストが通ってから行い、RED で落ちたテスト名と失敗の出力を GREEN のコミットメッセージに書く（ADR 0075）
- `$` を受け取る関数は、ファイルの最上位に置く（内側の関数に渡すと `claude plugin validate` が失敗する）
- コメントと文書は日本語で書く

## Review Focus

1. `EnterWorktree` でブランチを作った: `result.worktreeBranch` の名前が付く（Task 1）
2. ブランチ作成が失敗した、またはサブエージェントが作った: 名前を付けない（Task 1）
3. 名前を作っている間に、人が `/rename` した: 人が付けた名前を残す（Task 1）
4. モデルが答えなかった: `/rename` は実行せず、手で付けるようトーストで知らせる（Task 1）
5. `claude -p` などの非対話実行でブランチを作った: モデルを呼ばず、名前も付けない（Task 1）

## ファイルの一覧

| ファイル | 変更 |
|---|---|
| `mods/auto-rename/.claude-plugin/plugin.json`、`hooks/hooks.json`、`hooks/branch.ts`、`hooks/register.ts`、`hooks/register.test.ts` | 作る（試作を移して直す） |
| `.claude-plugin/marketplace.json`、`settings.json.template` の `enabledPlugins` | `auto-rename` を足す |
| `settings.json.template` の `PostToolUse` | `suggest-session-rename.py` の項目を消す |
| `hooks/suggest-session-rename.py`、`bin/measure-rename-proposals.py`、`tests/test_suggest_session_rename.py`、`tests/test_measure_rename_proposals.py` | 消す |
| `CLAUDE.md`、`README.md`、`tasks/backlog.md`、`docs/adr/0053-*.md`、`docs/adr/README.md` | 直す |
| `docs/adr/0079-auto-rename-mod.md` | 作る |

---

### Task 1: mod を `mods/` に置く

**Interfaces:**
- Produces: `createdBranch(command: string): string | undefined`、`cleanSummary(text: string): string | undefined`（`branch.ts`）、`register: Register`（`register.ts`）

- [ ] **Step 1:** 試作（`~/.claude/dev-mods/<セッションID>/auto-rename`）と同じ内容の5ファイルを `mods/auto-rename/` に作る
- [ ] **Step 2:** `register.test.ts` に次のテストを足す。`setUp` は `$.session.start` を `isInteractive: true` で呼び、モデルの返答を差し替えられるようにする

| テスト名 | 期待 |
|---|---|
| `EnterWorktree で作ったブランチの名前を付ける` | `result: { worktreePath: '/r/w', worktreeBranch: 'feat/w', message: '' }` のとき `renamed` が `['名前の自動化 (feat/w)']` |
| `失敗したコマンドでは名前を付けない` | `isError: true` のとき `[]`。続けて成功させると名前が付く |
| `サブエージェントのブランチでは名前を付けない` | `agentId: 'a1'` のとき `[]`。続けてメインで作ると名前が付く |
| `名前を作っている間に人が付けた名前を残す` | `model.fork` の途中で `/rename 手動` を実行すると、mod からの `/rename` は0回 |
| `モデルが答えなければ知らせる` | `isAnswered: false` のとき `renamed` は `[]`、トーストに `/rename で付けてください` を含む |
| `非対話実行では名前を付けない` | `isInteractive: false` のとき `[]` で、`model.fork` の呼び出しも0回 |

  再開後の見分けのテストも足す: 保存した名前と今の名前が同じなら変えて、新しい名前をトーストに出す。違えば変えない。
  `/clear` で保存した値が消えても、mod の変数で見分ける。名前は `$.state.set` の `lasts: 'transcript'` で保存する

- [ ] **Step 3:** `claude plugin test mods/auto-rename` を実行し、非対話実行のテストが落ちることを確かめる（試作に判定が無いため）。ほかのテストが落ちたら、原因を確かめて直す
- [ ] **Step 4:** `register.ts` に `session.start` のフックを足し、`e.isInteractive` を最上位の変数に持つ。`turn.complete` は、対話のセッションでなければ名前を付けない
- [ ] **Step 5:** `claude plugin test mods/auto-rename` が全件通り、`claude plugin validate mods/auto-rename` が `Validation passed` になることを確かめる
- [ ] **Step 6:** `.claude-plugin/marketplace.json` に `auto-rename`（`source` は `./mods/auto-rename`）、`settings.json.template` の `enabledPlugins` に `"auto-rename@my-claude-code-settings": true`、`README.md` の mod の表に1行を足す
- [ ] **Step 7:** `python3 -m unittest tests.test_mods` が通ることを確かめ、`feat(auto-rename): ブランチを作ったターンの後にセッション名を付ける mod を足す（GREEN）` でコミットする

### Task 2: 提案の仕組みを外す

**Interfaces:**
- Consumes: Task 1 の mod（代わりに名前を付ける）

- [ ] **Step 1:** `settings.json.template` の `PostToolUse` から matcher `Bash|EnterWorktree` の項目を消す。フック、測定スクリプト、それぞれのテストの4ファイルを `git rm` で消す
- [ ] **Step 2:** `CLAUDE.md` の「セッションの見つけやすさ」から、提案を求める項目を消し、次の1項目に替える

```markdown
- ブランチを作ると、mod `auto-rename` がターンの終わりに `<作業内容> (<ブランチ名>)` の名前を付ける（ADR 0079）。
  エージェントは `/rename` を提案しない。名前を付けられなかったときは、mod がトーストで知らせる
```

- [ ] **Step 3:** `docs/adr/0079-auto-rename-mod.md` を40行以内で書く。却下した案は、帯とボタンで目立たせる案、`UserPromptSubmit` の `sessionTitle` で付ける案（ユーザーの次の発言が無いと名前が付かず、作業内容をAIに書かせるので、AIが書き忘れても名前が付かない）、提案フックを続ける案の3つ。ADR 0053 の `status` と `docs/adr/README.md` の行を `superseded by 0079` に変え、0079 の行を足す
- [ ] **Step 4:** `tasks/backlog.md` の `bin/measure-rename-proposals.py` への参照（2か所）を、消えたスクリプトだと分かる書き方に直す（最後にあるコミットのハッシュを添える）
- [ ] **Step 5:** `git grep -n -E "suggest-session-rename|measure-rename-proposals"` の結果が、ADR・過去の計画書・調査記録・backlog だけになることを確かめる
- [ ] **Step 6:** `python3 -m unittest discover -s tests` で全件を1回流し、`refactor(hooks): /rename の提案フックを外し、mod の自動命名に任せる` でコミットする

### Task 3: 動作中の設定へ反映して確かめる

- [ ] **Step 1:** ユーザーの了承を得て、本体で `bash setup.sh --claude` を実行する。`hooks` はテンプレートの内容で丸ごと置き換わるので、提案フックの配線も `~/.claude/settings.json` から消える。Task 2 のコミットからこの実行までの間は、動作中のセッションで「フックが見つからない」の知らせが出る
- [ ] **Step 2:** ユーザーに、試作のフォルダ `~/.claude/dev-mods/<セッションID>/auto-rename` を消してもらう（残すと、試作を書いたセッションで名前を2回付ける）
- [ ] **Step 3:** ユーザーに新しいセッションで次を試してもらう。使い捨てリポジトリでブランチを作ると名前が付く。`/rename 手動` の後にブランチを作っても名前が変わらない。`EnterWorktree` で入ると名前が付く。
  `--resume` と `/clear` の後にそれぞれブランチを作ると、mod が付けた名前が変わる（`/clear` だけでは前の名前が残る）
- [ ] **Step 4:** push して PR を作る。マージまで本体は `feat/auto-rename-mod` のままにする（`main` へ戻すと `mods/auto-rename` が消え、有効にした mod が読めなくなる）。マージ後に `main` へ戻して pull する
