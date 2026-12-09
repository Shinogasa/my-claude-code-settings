# 依頼の種類に応じた作業手順の提案（superpowers / pstack）

- 日付: 2026-12-09
- 状態: 設計（未承認）
- 引き継ぎ資料: `tasks/handoff/skill-routing-and-suggest.md`

## 意図

解く問題: 会話の途中で依頼の種類が変わったときに、エージェントが手順を切り替える区切りを見逃さず、合う手順をユーザーに提案して選んでもらう。

別のセッションで、会話が「止まっている → 原因は？ → どう直す？ → 設計書にしよう → PRにしよう」と少しずつ広がった。
エージェントは設計に入った区切りに気づかず、brainstorming も Planモードも完了条件ファイルも使わなかった。
設計書の goals / non-goals を決めないまま別モデルのレビューを全部反映しようとし、ユーザーに止められて書き直した（287行 → 186行）。

ユーザーが「hogeやりたい」と依頼したら、エージェントがタスクの内容を分析し、superpowers と pstack のどちらが合うかを判断して
「こっちで進める？」と提案する。判断に要る情報が足りなければ、提案より先にユーザーに確認する（ユーザーの言葉）。

## 前提になる事実

| 事実 | 確かめ方 |
|---|---|
| pstack 0.15.51 の skill は58個すべて `disable-model-invocation: true`。エージェントは起動できず、ユーザーが `/pstack:<name>` を打つしかない | 各 `SKILL.md` の frontmatter を走査 |
| pstack が入っているのは Claude Code だけ（`settings.json.template` の `enabledPlugins`）。Codex には superpowers だけ | `codex/` と `setup.sh` に pstack の記述が無い |
| superpowers の `using-superpowers` は SessionStart で会話の先頭に一度注入される。事例では届いていたのに、途中の依頼の変化で守られなかった | 引き継ぎ資料 |
| poteto-mode は「Never Block on the Human」「最初の応答で目標を言い直して進める」を持ち、brainstorming と `rules/output-formatting.md` の確認の決まりとぶつかる | `poteto-mode/SKILL.md` |
| pstack の Feature は実装を `arena` へ回すのが必須だが、Claude Code では別ベンダーの判定役を選べず、実質動かない | 引き継ぎ資料、`docs/harness/claude-code.md` |
| UserPromptSubmit は発言のたびに発火し、matcher を持たない。`hookSpecificOutput.additionalContext` は送信された発言の隣に置かれ、画面には出ない。上限は10,000文字。ユーザーが打ったスラッシュコマンドでも、展開前の1行を `prompt` に入れて発火する。Claude Code が自分で始めるターン（バックグラウンドのサブエージェントの報告など）でも発火する | 公式 hooks リファレンス（2026-12-09 取得） |
| UserPromptExpansion は、ユーザーが打ったコマンドが展開されるときに発火し、`command_name` で matcher を使える。`additionalContext` は展開後のプロンプトの隣に置かれる | 同上 |

## goals

1. 依頼の種類ごとに、どちらの手順を提案するかの基準が rule に書かれている
2. 依頼を受けたとき（会話の途中で依頼の種類が変わったときを含む）、エージェントが基準に照らして提案するか、情報が足りなければ先に確認する仕組みがある
3. `/pstack:*` を打ったときに、このリポジトリの確認の決まりと pstack の「聞かずに進める」のどちらを優先するかが決まっていて、その場で伝わる。
   これが無いと、pstack を選んだ後は「聞かずに進める」が働き、次に依頼の種類が変わったときの提案（解く問題そのもの）が出なくなる
4. 事例（調査 → 設計へ広がった会話）で効くと説明できる

## non-goals

- 別モデルによる設計レビューの仕組み化（引き継ぎの「決めること4」）。backlog へ積む
- Codex への UserPromptSubmit フックの追加。rule は両ホスト共通にするが、フックは Claude Code だけ。backlog へ積む
- 提案が出たかを数える測定スクリプト。提案の書式を固定して、後から数えられる形だけ作る。スクリプトは効果を測る時期に作る（backlog）
- superpowers・pstack のプラグイン本体の変更
- rtk の出力加工、学習外の観測の記録漏れ（引き継ぎ資料の「摩擦」）

## anti-goals（動いても失敗とみなすもの）

- 同じ種類の作業の続きでも、発言のたびに提案が出る
- フックが発言を止める（`decision: block`）。促すだけにする
- 提案を待たずに、エージェントが手順を決めて走り出す

## 基準表（ユーザーと合意済み）

| 依頼 | 提案 | 理由 |
|---|---|---|
| 不具合の修正（症状がある） | pstack bug-fix（`/pstack:poteto-mode`） | 本物の画面で再現し、直した後も同じ画面で確かめる |
| 性能の問題 | pstack perf-issue（`/pstack:poteto-mode`） | 測ってから数字を説明する手順がある |
| 前提を詰める設計・新しい仕組み | superpowers brainstorming | 1問ずつ聞いて設計書にし、承認を取る |
| 設計済みの機能の実装 | superpowers writing-plans → 実装 | arena が Claude Code で実質動かない。TDD の段階コミットと噛み合う |
| 調査・説明だけ | 提案しない | 手順の重さが見合わない |
| 症状のある不具合の原因調査 | 提案しない。superpowers `systematic-debugging` の1〜3段階（調査・比較・仮説）を自動で使ってよい | どの手順が合うかは、原因が分かって初めて決まることが多い（ユーザー決定。下記） |

- 原因調査を終えて修正（`systematic-debugging` の4段階目）に入る前に止まり、分かった原因を踏まえて上の表で提案する。
  不具合の修正なら pstack bug-fix、作り直しが要るなら brainstorming になる（ユーザー決定。事例では、原因が分かって初めて作り直しの設計だと分かった）
- 1つのタスクの中で両方の手順を混ぜない（引き継ぎ時に合意した仮説）。原因調査の `systematic-debugging` は手順の選択前の調査として扱い、混ぜたことに数えない
- pstack が入っていないホストでは、pstack の行は superpowers の該当手順（bug-fix なら `systematic-debugging`）に読み替える（AIの判断）

## 方式（ユーザーが選んだもの）

検討した4案と選択（2026-12-09、学習モードの予測として出題）。

| 案 | 起きること | 採否 |
|---|---|---|
| rule の文面だけ | 会話の先頭に置かれる。SessionStart の注入と同じ位置で、事例ではこの位置の指示が途中で効かなかった | 却下 |
| **UserPromptSubmit フック** | 発言のたびに、最新の発言の隣へ短い指示を差し込む | **採用**（ユーザー） |
| PostToolUse フック（ADR 0053 型） | 初回編集・ブランチ作成の後に促す。brainstorming の問いより後になる | 却下 |
| Stop フック（ADR 0065 型） | 宣言行が無ければ差し戻す。宣言行と会話記録の形式に依存する | 却下 |

ユーザーの理由: 確実性を優先し、文脈が増えることを捨てた。最もありそうな破綻は、発火しすぎ・範囲が広すぎること。検知はユーザーが気づくこと。

採用案の限界: 確実なのは「指示が届くこと」までで、「従うこと」は保証しない。従わなかった回は画面に跡が残らない。
そのため、提案は決まった書式の1行で出させ、後から会話記録で数えられるようにする（測定は non-goals）。

## 作るもの

### 1. `rules/skill-routing.md`（新規。`paths:` 無しで常時読み込み）

- 基準表と、表の行に当てはまらないときの扱い（提案しない）
- 提案するのは、依頼の種類が直前までと変わったときだけ。同じ種類の続きでは何も出さない
- 提案の書式（固定）: `進め方の提案: <手順> — <理由>`。続けて、応答を待つ対話ツールで採否を聞き、回答まで手順を始めない
- 種類を決める情報が足りなければ、提案の前に1問だけ確認する（例: 「どう直す？」が不具合の修正か作り直しか分からない）
- pstack の手順はエージェントが起動できないので、ユーザーに打ってもらうコマンド（`/pstack:poteto-mode`）を示す
- 決めた手順はそのタスクの間は混ぜない。途中で依頼の種類が変わったら、改めて提案する
- superpowers の `using-superpowers` の「応答の前に skill を起動する」より、この提案を優先すると上書きを明記する（前例: `rules/learning-mode.md` の上書き宣言）。
  例外は原因調査の `systematic-debugging` の1〜3段階だけ（ユーザー決定）
- 提案を断られたら、ユーザーが言う手順に従う。指定が無ければ手順を使わずに進める。同じ種類の作業が続く間は再提案しない（AIの判断）
- タスク用ファイル（`tasks/todo/<タスク名>.md`）があれば、決めた手順を1行残す。compact・resume の後に同じ種類の続きで再提案が出るのは許す（ユーザー決定。状態をフックに持たせないため）。
  再提案は compact・resume のたびに高々1回なので、anti-goals の「発言のたびに提案が出る」には当たらない
- 会話の最初の依頼は「種類が変わった」とみなす（AIの判断）
- pstack で進めている間も、このリポジトリの rule（`output-formatting.md` の確認、`fix-completion-criteria.md`、学習モード）は pstack の「聞かずに進める」より優先する
- 特定ホストのツール名に依存させない（両ホストにリンクされるため。ホスト別の手段は表で併記）

### 2. `hooks/suggest-skill-routing.py`（新規）

1つのスクリプトで2つのイベントを扱う（引数でイベントを受け取る）。

- `user-prompt-submit`: 発言のたびに、次の趣旨の3行以内を `additionalContext` で差し込む。
  「この発言で依頼の種類が変わったなら、`rules/skill-routing.md` の表で進め方を提案する。同じ種類の続き・調査・雑談なら何も出さない」
- `user-prompt-expansion`（matcher `pstack:.*`）: `/pstack:*` が展開されたときに、優先順位を差し込む。
  「pstack で進める間も、`rules/skill-routing.md` の優先順位に従い、確認の決まりと完了条件ファイルを守る」
- 入力が読めないときは何も出さない（fail-open。止める役割を持たないため。ADR 0053 と同じ）
- Claude Code が自分で始めるターン（バックグラウンドのサブエージェントの報告など）では差し込まない（ユーザー決定）。
  ユーザーの依頼ではないので、種類の変化も起きない。見分け方は実装時に実機の入力で確かめ（候補: `prompt` が `<task-notification>` で始まる）、
  その判定をテストに残す。入力で見分けられなければ、省けないことを ADR に書き、差し込みの文面で「ユーザーの発言でなければ何もしない」と補う
- 非対話（`claude -p`）では差し込まない。見分け方は `hooks/report-evidence-check.py` の前例（`CLAUDE_CODE_ENTRYPOINT` が `sdk` で始まるか）に合わせる（AIの判断）
- `pstack:.*` の matcher で `/pstack:*` を拾える見込み（公式資料の例で、プラグインの skill の `command_name` が `"my-plugin:example-skill"` の形）。
  実機で効かなければ、UserPromptSubmit で発言が `/pstack:` で始まるかを見る方法に切り替える。これは決まった形との先頭一致で、
  下のキーワード判定の却下とは区別して ADR に書く（AIの判断）
- 発言の内容は判定しない（キーワード判定はしない。取りこぼしと誤検知を持ち込むため、判断はエージェントに任せる）

### 3. 配線

- `settings.json.template` の `hooks` に `UserPromptSubmit` と `UserPromptExpansion`（matcher `pstack:.*`）を足す。
  既存のフックと同じく「ファイルが無ければ `systemMessage` で知らせる」形にする
- `CLAUDE.md` の「セッション開始時の必須読み込み」（Codex 向けの一覧）に `rules/skill-routing.md` を足す
- 実機の確認はマージ前に行う。本体のブランチのまま `setup.sh` を実行してフックを登録する（ユーザーが本体での作業を選んだ理由がこれ）。
  実行前に並列セッションの有無を `bin/detect-parallel-sessions` で確かめる。PRをやめたら main で `setup.sh` を実行し直して登録を外す（ADR 0041）（AIの判断）

### 4. テスト

- フックの単体テスト（`tests/test_suggest_skill_routing.py`）: 2つのイベントで出力の形（`hookEventName` と `additionalContext`）、壊れた入力で何も出さないこと
- rule の契約テスト: 基準表の行、提案の書式、優先順位の文があること（`test_fix_completion_criteria_contract.py` と同じ型）
- 配線のテスト: `settings.json.template` に2つのフックが登録されていること
- 実機の確認: 本体のブランチで新しいセッションを開き、(a) 設計の依頼で提案が1行出る (b) 同じ種類の続きでは出ない (c) `/pstack:poteto-mode` で優先順位が届く
  (d) 不具合の原因調査では提案せずに調べ、修正に入る前に止まって提案する、の4つを見る

### 5. ADR

`docs/adr/0070-skill-routing-suggest-hook.md`。却下した案（rule だけ・PostToolUse・Stop・キーワード判定・常に提案する）と理由を残す。

## 事例での動き方

| 発言 | 期待する動き |
|---|---|
| 止まっている、原因は？ | 原因調査なので提案しない。`systematic-debugging` の1〜3段階で原因を突き止める |
| どう直す？ | 修正に入る前に止まる。原因から作り直しが要ると分かっているので `進め方の提案: superpowers brainstorming — 原因が基盤側にあり、作り直しの前提を詰める必要があるため`。承認されれば brainstorming で goals / non-goals を決める |
| 設計書にしよう | brainstorming の続き（種類が変わらない）なので提案しない。設計書は上の goals / non-goals で書くので、レビュー指摘をどこまで反映するかを non-goals で判断できる |
| PRにしよう | 種類が変わらないので提案しない |

情報が足りない例: 原因が分からないまま「とりあえず直して」と言われたら、不具合の修正か作り直しか決められないので、提案の前に1問確認する。

## 作り手に任せること

- 差し込む文面の言い回し（3行以内、上の趣旨を満たすこと）
- テストの細かい分け方

## 残るリスク

- エージェントが差し込みを読んでも従わない回は、見えないまま残る（測定は後日）
- 発言ごとに数百文字が文脈に積まれる。長い会話ではその分だけ増える
- UserPromptSubmit と UserPromptExpansion の発火順は公式資料に書かれていない（未確認）。2つの差し込みが同じターンに並んでも矛盾しない文面にする
