---
paths:
  - "**/.claude/worktrees/**"
---

# 並列セッションと作業ツリーの分離

同じリポジトリで複数のエージェントが動くと、同じ作業ツリーを共有するので
ブランチが衝突する。片方がブランチを切り替えると、もう片方はチェックアウト中の
ブランチが変わったことに気づかないまま作業を続ける。

## worktreeの置き場所

すべてのリポジトリで、worktreeはホストごとに次の場所に作る。`<repo>` はそのブランチを持つrepoの本体の作業ツリー。
`git worktree list --porcelain` の先頭の `worktree` 行が指すパスで、worktreeの中にいても本体を指す
（worktreeの中を `<repo>` にすると入れ子になり、親を消したときに子の未コミットの変更も消える）。
子repoのブランチなら子repoの本体で、親の作業ディレクトリには集めない。
Claude Codeで子repoのブランチを扱うときは、子repoでセッションを起動する。親の作業ディレクトリのセッションで
`EnterWorktree` を使って新しいworktreeを作ると、親の側に作られる。

| ホスト | 置き場所 | 作り方 |
|---|---|---|
| Claude Code | `<repo>/.claude/worktrees/<名前>` | `EnterWorktree`（`claude -w` も同じ場所に作る） |
| Codex CLI | `<repo>/.codex/worktrees/<名前>` | `git worktree add <repo>/.codex/worktrees/<名前> -b <branch>` |

Codexでは上の `git worktree add` で作る。ネイティブ機能（`codex --worktree`、`create_worktree`）は
repoの外の `$CODEX_HOME/worktrees/` に作るので使わない。superpowers `using-git-worktrees` がネイティブ機能を
優先するよう求めても、この指示を優先する。

作る前に、`<repo>` で自分のホストの置き場所が無視されているかを確かめる。Claude Codeは `git check-ignore -q .claude/worktrees/`、
Codexは `git check-ignore -q .codex/worktrees/`。末尾の `/` が要る（無いと、まだ無いディレクトリは常に「無視されていない」になる）。
ふだんはグローバルignore（dotfiles）が無視している。無視されていなければ、`git rev-parse --git-path info/exclude` が指すファイル
（通常は `.git/info/exclude`）に、自分のホストの `/.claude/worktrees/` か `/.codex/worktrees/` を足す。repoの `.gitignore` は変えない。
経緯はADR 0051。

## サブエージェントを起動するとき（既定）

`Agent` ツールでサブエージェントを起動し、**そのエージェントがコミットを作る場合は
`isolation: "worktree"` を指定する。** 読み取りや調査だけのエージェントには不要。

起動するのはエージェント自身なので、ここでは検出も通知も要らない。
並列作業の大半はこの経路で起きるので、これを既定にすれば衝突のほとんどは起きなくなる。

## セッション開始時に通知を受けたとき

`hooks/detect-parallel-sessions.sh` が「別のセッションが動いている」と通知したら、
**編集を始める前に**分離する。

| ホスト | 分離の手段 |
|---|---|
| Claude Code | `EnterWorktree` ツールを呼ぶ |
| Codex CLI など | 「worktreeの置き場所」の `git worktree add` を実行し、以降そのパスで作業する |

通知が届くのは後から起動した側だけ。先に動いているセッションは作業中で
中断のコストが高いので、**通知を受けた側が移動する**。

読み取りや調査だけで終わるセッションなら分離は不要。ただし途中で編集を始めることになったら、
その時点で分離を検討する（通知はセッション開始時にしか出ない）。

## 分離した後にやること

`git worktree` は**追跡されていないファイルを持ってこない**。
次のものは新しい作業ツリーに無いので、必要なものを復元する。

- サブモジュール → `git submodule update --init --recursive`
- `.env` などのgitignoreされた設定ファイル → 元の作業ツリーからコピー
- 依存パッケージ・仮想環境・ビルドキャッシュ → 各エコシステムの手順で作り直す
- 会話履歴と永続メモリ（`~/.claude/projects/<作業ディレクトリ由来の名前>/`）は
  作業ディレクトリごとに分かれる。worktreeでは**メモリが空の状態から始まる**

## worktreeでは解決しないこと

worktreeは**ファイルシステムを分けるだけで、実行環境は分けない**。
次のものはリポジトリの外にある共有資源なので、分離しても衝突は続く。

- 開発サーバのポート
- ローカルDB（別ブランチのマイグレーションが互いに干渉する）
- コンテナ名・ボリューム名

これらは並列作業そのものの制約であり、worktreeを使うかどうかとは別に扱う。

ローカルDBやコンテナを初期化・再作成・削除する前に、別のworktreeやセッションが使っていないかを本人に確かめる。
`docker ps` などで動いていることが分かっても、使っているのが誰かまでは分からない。

## エージェント設定リポジトリ（範囲を限って使う）

エージェント設定リポジトリ（Claude Codeは `~/.claude/rules`、Codexは `~/.codex/rules` の実体があるリポジトリ）では、動作中の設定に効くパスを触る作業だけを本体で行う。
作業を始める前に、そのリポジトリの `.claude/rules/config-repo-worktree.md` を全文読む（そのリポジトリで起動したClaude Codeには、自動で読み込まれている）。
