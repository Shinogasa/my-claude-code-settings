---
adr: 59
date: 2026-12-03
status: accepted
---

# Claude Code の mod を設定リポジトリに置き、手元のフォルダのマーケットプレイスとして入れる

## 背景

解く問題: ほかの AI に貼る依頼文が1つの返答に複数並ぶと、どれをどこへいつ貼るかを見分けにくく、2026-12-02 に1つ貼り漏らした。
これを、ターミナルの描画を変える mod（`mods/paste-blocks`）で解く（設計は `docs/superpowers/specs/2026-12-03-paste-blocks-mod-design.md`）。
このリポジトリに mod を置くのは初めてなので、置き場所と入れ方を決める。原則レビューの表示も、今後 mod にする候補がある。

試作（2026-12-03、Claude Code 2.1.334）で、`CodeBlock` と `AssistantMessage` の描画の書き換えが動き、`/copy` に見出しが混ざらないことを確かめた。

## 決定

- mod は `mods/<mod名>/` に置き、リポジトリ直下の `.claude-plugin/marketplace.json` に相対パスの `source`（`./mods/<mod名>`）で並べる
- ユーザーが一度だけ `/plugin marketplace add <本体のパス>` と `/plugin install <mod名>` を打つ。
  `source` が相対パスのフォルダのマーケットプレイスでは、install で作られたコピーではなく、フォルダそのものが読まれる。直したら `/reload-plugins` で反映する
- `mods/` と `.claude-plugin/` は、`rules/parallel-worktree.md` の「本体で作業するパス」に入れる

## 検討した代替案

- **`CLAUDE_CODE_PLUGIN_DIRS` にフォルダを書く**: 設定1行で済む。採らなかった。ドキュメントがこれを開発中の mod を動かす方法と位置づけていて、ふだん使いの入れ方としては案内していないため
- **mod 専用の GitHub リポジトリを作る**: 人に配る経路。採らなかった。使うのは自分だけで、設定リポジトリと別に管理する理由が無いため
- **`setup.sh` のリンクで `~/.claude/` の下に置く**: mod の入れ方として案内があるのは `--plugin-dir`、環境変数、マーケットプレイスで、リンクで毎回読み込ませる経路は確かめられなかった。採らなかった

## 結果

- 良くなること: mod を git で管理できる。原則レビューの mod なども、同じマーケットプレイスに足せる
- 諦めること: ふだんのセッションに効くのは本体の作業ツリーだけになる（`rules/` や `hooks/` と同じ扱い）。worktree で直したときは `--plugin-dir` で読み込んで確かめる
- 入れる手間: ユーザーが一度だけ2つのコマンドを打つ。`setup.sh` は入れない。入れ忘れを検出する仕組みも無い
- 既知のリスク: `CodeBlock` は型定義にだけあり、ドキュメントの描画先の一覧には無い。版を上げて効かなくなっても、元のブロックとその上の `▶` の行がそのまま出る。見出しの行が枠の外に見えたら、mod が効いていない合図である

## 根拠

- https://code.claude.com/docs/en/plugins/mods/create.md （`--plugin-dir`、`plugin validate`）
- https://code.claude.com/docs/en/plugins/mods/test.md （`plugin test` はセッション・サインイン・ネットワーク無しで動く）
- Claude Code 2.1.334 の plugin-authoring skill の reference.md（フォルダのマーケットプレイスは、相対パスの `source` をフォルダから直接読む。`CLAUDE_CODE_PLUGIN_DIRS` は開発中の mod 向け）
- Claude Code 2.1.334 の型定義 `claude-code.d.ts`（`CodeBlock`、`AssistantMessage` の書き換えは描画だけを変え、保存された本文は変えない）
