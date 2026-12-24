# 個人設定

## Claude Code設定の仕様

Claude Codeの設定（settings.json、フック、skill、サブエージェントなど）を書く前に、仕様を公式ドキュメントで確かめる。
Context7では `/websites/code_claude` を引く。Context7の内容は公式の写しで、検索から漏れるキーもある。
新しい機能を調べるとき、見つからないとき、結果が疑わしいときは、https://code.claude.com/docs/en/ のページを直接読む。

## リポジトリ概要

コーディングエージェントのグローバル設定をGit管理するリポジトリ。`bash setup.sh` でシンボリックリンクを作成する。

- Claude Code: `~/.claude/` 配下（全資産）
- Codex CLI: `~/.agents/skills` と、`~/.codex` 配下の `rules` `AGENTS.md` `hooks` `hooks.json` など（`~/.codex` がある場合のみ）。
  個人用の `~/.codex-personal` があれば、同じものを張る（ADR 0026）

skills / commands / rules / CLAUDE.md は、同じファイルを両ホストへリンクしている。内容を書くときは特定ホスト固有のツール名・パスに依存させない（依存する場合はホスト別に併記する）。

### このファイル内の `rules/...` の解決先

以下で参照する `rules/*.md` は作業中のリポジトリではなく、エージェントの設定ディレクトリ配下にある。

| ホスト | 実体 | 自動読み込み |
|---|---|---|
| Claude Code | `~/.claude/rules/` | `paths:` frontmatter が無いものだけ毎セッション展開される。`paths:` があるものはマッチするファイルを読んだときに読み込まれる |
| Codex CLI | `~/.codex/rules/` | されない。参照が必要になった時点で自分で読むこと |

`paths:` を付けるとコンテキストは減るが、`/compact` の後に再注入されない（次にマッチする
ファイルを読むまで読み込まれない）。常に適用されている必要がある規約には付けてはいけない。

### セッション開始時の必須読み込み

Claude Codeでは、以下は起動時に読み込まれているので、読み直さない（`paths:` の無いruleは起動時に展開される）。

Codex CLIでは、セッション開始時に以下をすべて全文読む。各 `rules/...` は `~/.codex/` を起点に解決する。

- `rules/learning-mode.md`
- `rules/proving-absence.md`
- `rules/task-management.md`
- `rules/parallel-worktree.md`
- `rules/output-formatting.md`
- `rules/persona.md`
- `rules/security-review-policy.md`
- `rules/fix-completion-criteria.md`
- `rules/off-learning-observations.md`
- `rules/skill-routing.md`
- `rules/design-docs.md`

Markdownリンクは参照先への経路にすぎず、内容がコンテキストへ展開（transclusion）された
証明にはならない。リンクの存在ではなく、ファイルを全文読んだことを確認する。

Codex CLIでは、上記に加えて `~/.codex/RTK.md` と `~/.codex/MODEL_ROUTING.md` も
セッション開始時に全文読む。
Claude Codeでは `rtk hook claude` がシェルコマンドを自動変換するため、この追加読み込みは不要。

## superpowers

skillsを発火させる仕組みは、ホストごとに異なる。

| ホスト | 発火方式 |
|---|---|
| Claude Code | プラグインの SessionStart hook が `using-superpowers` を自動注入する。追加操作は不要 |
| Codex CLI | 配布物が hook を同梱しないので、`codex/hooks.json` の SessionStart（`inject-superpowers.sh`）が読むよう促す一文を差し込む。`/hooks` が未承認だと通知なくスキップされるため、促されなくても応答を始める前に `superpowers:using-superpowers` を自分で読むこと |

## 言語

- ユーザーへの文章は、ツールの合間に書く1行の途中経過も含めて日本語で書く
- 日本語でコードコメントを書く
- 日本語でドキュメントを書く
- 日本語でタスク管理する
- コミットメッセージ、PR本文、日本語レビューの後に直した文章では、次の3つを守る（ADR 0078）
  - 主語・目的語・述語を省かない
  - 「これ」「両方」などの指す先を1つに決める
  - 比喩を使わず、起きることをそのまま書く

## Git

- 作業を始める前に現在のブランチを確認する
- 新たな作業セッションでは最新のmainをpullしてからブランチを切る
- 指示が1つ完了したらコミットする（`.git/index.lock`が残っていたら`gun`を実行）
- コミットメッセージは Conventional Commits の形式で書く

### TDDのコミット

Gitリポジトリでは、テストが通る状態になってから、今のブランチへコミットする（ADR 0075）。

- 失敗するテストを足してREDを確かめても、まだコミットしない
- 最小の修正でGREENにしたら、テストと実装をまとめて1回コミットする
- リファクタリングをしたら、任意でもう1回

GREENのコミットメッセージには、REDの証拠（どのテストが落ち、どんな失敗の出力が出たか）と、テストが通ったことを書く。
失敗の出力からは、原因が分かる行だけを抜き出す。

### main / master への直接コミット

ブランチを切り忘れても、コミットの直前で止まる。ブロックされたら
`git switch -c <branch-name>` してからコミットし直す。未コミットの変更はブランチ作成後も
そのまま引き継がれるため、作業をやり直す必要はない。

| ホスト | 強制の有無 |
|---|---|
| Claude Code | `hooks/guard-dangerous-bash.py` が PreToolUse でブロックする |
| Codex CLI | `codex/hooks.json` が PreToolUse で同じスクリプトを呼ぶ。ただしCodex側で `/hooks` の承認が要る。未承認のフックは通知なくスキップされる |

初回コミット（コミットが1つも無いリポジトリ）と detached HEAD は対象外。
意図的に直接コミットする場合はユーザー自身が端末で実行する。

ブランチを仕上げるときは、ローカルでmainへマージせず、pushしてPRを作る。superpowersの
finishing-a-development-branch がローカルマージを選択肢に出しても、提示しない。
レビューを頼む前に、PRがmainと競合していないこととCIの通過を確かめる。
保護ブランチ上の `git merge` も同じフックが止める（`--abort` / `--quit` と `git pull` は通す）。

### セッションの見つけやすさ（Claude Code）

- worktreeへ移ったセッションは、`/resume` の初期表示に出ない。見つからないときは、`/resume` の画面で
  `Ctrl+W`（同じリポジトリの全worktree）か `Ctrl+A`（全プロジェクト）を押す
- ブランチを作った直後（worktreeに入ったときも含む）に、ユーザーへ `/rename <作業内容> (<ブランチ名>)` を提案する。
  作業内容は日本語で短く書く（例: `/rename 日本語レビューのHTMLリント修正 (fix/jp-doc-review-html-lint)`）。
  ブランチ名だけでは、`/resume` の一覧で何の作業か分かりにくい。
  `/rename` はユーザーが打つコマンドなので、エージェントは提案するだけにとどめる。
  Planモードで計画が承認され、自動でタイトルが付いた場合は、提案を省いてよい。
  漏れが3〜4割あったため、`hooks/suggest-session-rename.py` がブランチ作成の直後に促す（ADR 0053）

## ユーザープロファイル

- ミドルエンジニア（シニア/スタッフ/テックリードを目指している）
- 深く学ぶ言語: Kotlin、Go。AIが組み立てを決めるコードを書く前に、本人が1〜2行で予想する。AIのコードを読む前の予想も頼む
- 読めればよい言語: Ruby（Rails）、TypeScript。AIのコードを読む前に、何をするコードかを1行で予想する
- 言語の分け方は本人が決める。変えるときはこの2行だけを書き換える（`rules/learning-mode.md` の「場面と言語」）

## 学習モード

- デフォルト: ON。AIが答えやコードを出す前に本人が短く予想し、違った所だけを記録する。出題も採点もしない
- 場面は4つ（生成前の予想・読む前の予想・レビューの問い・月1回の手書き）。月1回の手書きは本人が始めたときだけ
- 予想を頼むメッセージには、答えになる情報（方針・関数名・原因の候補）を書かずにターンを終える
- 「全部やって」「任せる」「急ぎ」「予想なしで」「学習なし」→ OFF（そのタスク中のみ）。1タスク完了後は自動的にONに戻る
- 判定は `rules/learning-mode.md`、手順と書式は `skills/learning-mode/SKILL.md`、設計の経緯は `docs/adr/0073-learning-by-prediction-gaps.md` を参照
- 学習の記録を保存する前に、業務固有の情報を抽象化する（`skills/learning-mode/SKILL.md` の抽象化ルール参照）

設計を自分で考える練習は `grilling` の `[Core]` の問いが担う。学習イベントの外で出た本人の判断は、
`rules/off-learning-observations.md` に従って記録する。

## 不在の主張

「無い」「対応していない」「再現しない」と結論するときは、`rules/proving-absence.md` の4点
（主張・探索範囲・範囲の根拠・反証条件）を添える。検査できなかったことを「問題なし」に含めない。

## ワークフロー設計

- **計画**: 依頼の種類に応じた進め方（brainstorming・writing-plans・pstack）と plan mode の使いどころは `rules/skill-routing.md` に従う。plan mode は必須ではない
- **サブエージェント**: 独立した作業の並列化、長い出力（テスト全体の実行や広い検索）の隔離、書いた経緯を見ていない独立レビュー、
  ツールを絞った作業に使う。メインで自分でできる作業をそのまま渡しても答えは良くならず、文脈の集め直しでトークンと時間がかかる。1エージェントに1タスク
- **設計判断の記録**: 次の3つをすべて満たす判断だけ、`docs/adr/` にADRを書く。
  後から変えるのが高くつくこと、理由を知らない人がコードや設定を見ると不思議に思うこと、現実的な代替案があったこと。
  満たさない判断の理由は、コミットメッセージかPRの本文に書く。
  ADRには却下した案とその理由を必ず残す（次に同じ案を検討し直す無駄を防ぐ）。
  設定・ルールをブラッシュアップするときは、まず既存のADRを読んでから着手する。
  書式と運用は `docs/adr/README.md` を参照
- **調査**: 新しい機能を作るときや新しいライブラリを使うときは、書く前に既存の実装・ライブラリと公式の文書を調べ、使えるものは使う。
  版やOSで変わる事実と「その機能は無い」という答えは、Context7などで調べた後に、実際に使っている版の一次資料（`--help`、その版のソース、実測）で確かめる
- **検証**: 動作を確かめるまで、タスクを完了にしない。変更した箇所のテストを1回、全件テストは最後に1回流す。
  通ったテストの再実行や新旧の比較は、頼まれたときだけ行う。TDDの各段階、フックが求める再実行、
  性能・並行性・データの主張の計測は、この限りではない。再現しにくい不具合や、移行などリスクの高い変更は、必要なだけ確かめる
- **他のエージェントの指摘**: 警告や指摘は、従う前に自分で確かめる。ただし、フックによる停止、ユーザーの承認が要る操作、
  `security-reviewer` の Critical findings と `Confidence: insufficient` は、自分の判断で通さない
- **バグ修正**: ログ・テスト・再現から原因を特定する。編集に入る前の進め方は `rules/skill-routing.md` に従う
- **並列作業**: 複数のエージェントが同じリポジトリで動くときは、worktreeで分離する。
  サブエージェント起動時は `isolation: "worktree"` を既定とする。ただし本リポジトリでは、
  動作中の設定に効くパスを触る作業だけ本体で行う（`.claude/rules/config-repo-worktree.md`）。詳細は `rules/parallel-worktree.md` を参照

## タスク管理

詳細は `rules/task-management.md` を参照

## コア原則

- **影響を最小化する**: 変更は必要な箇所だけにとどめ、できる限りシンプルにする
- **根本原因を直す**: 一時的な修正は避ける
