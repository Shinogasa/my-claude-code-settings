# pstack を自動更新のまま使い、コードを動かす部品が増えたら警告する

## 背景

`settings.json.template` の `extraKnownMarketplaces.cursor-plugins` は `autoUpdate: true` で、ref を固定していない。
このマーケットプレイス（GitHub の `cursor/plugins`）から入れている pstack は、上流の変更が審査なしに入る。
`cursor/plugins` には複数のプラグインが同居し、多くの人が変更を入れている（計測と出典の4）。

プラグインは skills と agents のほかに、フック・モニタ・MCP サーバー・LSP サーバー・`bin/`・mod・workflow を持てる。
前の5つは、このマシンで利用者の権限のままシェルのコマンドや常駐のプロセスを動かす。mod は Claude Code の中で利用者の権限のまま JavaScript を動かし、
workflow は Claude Code が実行する JavaScript のスクリプトで、サブエージェントを起動する（計測と出典の1・6）。
この設計書では、この7つを「コードを動かす部品」と呼ぶ。
自動更新でこれらが足されたときに、確認を挟むという記載は、公式ドキュメントに見当たらなかった（計測と出典の1。見つからなかっただけで、無いとは確かめていない）。
導入（2026-12-09）の時点の pstack は skills と agents だけで、2026-12-11 の版（0.15.51）も同じである（計測と出典の3）。

制約: 更新はできるだけ早く入れたい。更新の大半は良くなる方向だと見ているためである（設計判断1）。

## 利用ケース

- Claude Code のセッションを始めるたびに、pstack などの `cursor-plugins` のプラグインが、コードを動かす部品を持っていないかを見張りが確かめる。持っていなければ何も出ない
- 持つようになったら、セッションの開始時に警告が出る。Shinogasa はその版の差分を見て、受け入れるか、自動更新を止めるかを決める

## 成功の条件

1. `cursor-plugins` のプラグインのどれかに、設計判断3の部品が1つでもあれば、セッションの開始時（`source` が `startup`）に警告が出る。警告には、プラグインと版と部品の名前が入る
2. どのプラグインも部品を持っていなければ、何も出ない。今の pstack 0.15.51 で何も出ない
3. 見張る場所が見つからないとき、読めないとき、見る版（設計判断2-2）が1つも無いときは、問題なしに含めず、「確かめられなかった」と警告する
4. 警告してもセッションは止めない。終了コードは常に0
5. `extraKnownMarketplaces.cursor-plugins` の `autoUpdate: true` は変えない

## やらないこと

- skills と agents の文面の変化は見張らない。指示の変化は黙って入ることを受け入れる（設計判断1）
- ref の固定はしない
- 失敗とみなすこと: 部品を持たないプラグインで警告が出ること

## 設計判断

### 1. 自動更新を続け、コードを動かす部品が増えたときだけ警告する

- 決定: `autoUpdate: true` のまま、コードを動かす部品が増えたらセッションの開始時に警告する見張りを足す
- 比べた案:
  - `ref` にコミット SHA を書いて固定し、進めるときは差分を見て PR を出す案。ドキュメントによれば、40桁の SHA を `ref` に書けば固定できる（計測と出典の2）。最新を早く入れたいので退けた
  - 今のまま受け入れる案。コードを動かす部品が足されても気づけないので退けた
- 失敗するケース:
  - 警告はセッションの開始時に出るので、気づいた時点で、その部品が1セッション分動いた後のことがある。気づくのが後になることは受け入れる
  - skills と agents の文面に、利用者の規約とぶつかる指示や悪い指示が入っても気づけない。受け入れる
- 決めた人と日付: AI が提案し、Shinogasa が了承、2026-12-11、Claude Code のセッション。Shinogasa の理由は「基本的に良い方向にアップデートされると思うから、常に最新を入れたい」

### 2. 見張りは SessionStart の新しいフックにし、`cursor-plugins` のキャッシュの全プラグインの、今入っている版を見る

- 決定:
  - 2-1. `hooks/check-plugin-exec-parts.py` を足し、SessionStart の `startup` に登録する。見る場所は `~/.claude/plugins/cache/cursor-plugins/<プラグイン>/<版>/` である。読み込まれるのはこのキャッシュの写しで、マーケットプレイスの clone ではないため（計測と出典の3）
  - 2-2. 版のディレクトリのうち、`.orphaned_at` の印が付いたもの（更新で置き換えられた古い版）は飛ばす（計測と出典の7）
- 比べた案:
  - 2-1. pstack だけを見る案。同じマーケットプレイスの別のプラグインを後で有効にすると、見張りから漏れるので退けた
  - 2-1. rtk の見張り（`hooks/check-rtk-exclusions.py`）に混ぜる案。見張る対象が違うので、1つのフックに1つの責務にする
  - 2-2. 全版を見る案。新しい版で部品が消えても、古い版が消えるまで最長14日、警告が出続けるので退けた
  - 2-2. `installed_plugins.json` が記録する入れ先の版だけを見る案。このファイルの欄の形に頼ることになり、ドキュメントに書かれた印だけで決まる案より壊れやすいので退けた
- 失敗するケース:
  - Claude Code の更新でキャッシュの置き場所が変わると、見張る場所が見つからない。成功の条件3のとおり「確かめられなかった」と警告するので、黙らない
  - 2-2. Claude Code が印の名前や付け方を変えると、古い版も見るようになり、余計な警告が出る。黙る方向には倒れない
  - 2-2. すべての版に印が付いたプラグインは、外されたものとして飛ばす。マーケットプレイス全体で見る版が1つも無ければ、「確かめられなかった」と警告する（成功の条件3）。pstack を外したときは毎回警告が出るので、そのときはこのフックも外す
- 決めた人と日付:
  - 2-1: AI が提案し、Shinogasa が了承、2026-12-11、設計書の承認の問い
  - 2-2: AI が提案し、Shinogasa が了承、2026-12-11、設計書の読み手確認の後の問い

### 3. 「コードを動かす部品」は、公式ドキュメントの標準の配置と `plugin.json` の欄で数える

- 決定: 版のディレクトリに次のどれかがあれば、部品があるとみなす（計測と出典の1・5・6）
  - ファイルやディレクトリ: `hooks/`、`.mcp.json`、`.lsp.json`、`monitors/`、`bin/`、`workflows/`。mod は `hooks/hooks.json` の `modules` で置き場所を示すので、`hooks/` で拾える
  - `plugin.json`（版の直下と `.claude-plugin/` の下の両方）の欄: `hooks`、`mcpServers`、`lspServers`、`monitors`、`experimental` の下の `monitors`
- 比べた案: 版が変わるたびに、前の版との差分（増えたファイル）で警告する案。前の版の記録を持つ必要があり、今の基準（部品が1つも無い）なら「あるかどうか」で同じことが分かるので退けた
- 失敗するケース:
  - Claude Code が新しい種類の部品を足すと、この一覧から漏れる。ドキュメントを読み直すまで気づけない
  - 部品を持つプラグインを受け入れると決めたら、警告が毎回出る。そのときは、受け入れる部品を除く仕組みを足すか、見張りを外す
- 決めた人と日付: AI が提案し、Shinogasa が了承、2026-12-11、設計書の承認の問い

## 未決のこと

- 警告の文面の細部は、作る人に任せる

## 計測と出典

1. Claude Code の公式ドキュメント https://code.claude.com/docs/en/plugins/security の「Understand what a plugin can do」。フック・モニタ・MCP サーバー・LSP サーバー・`bin/` がシェルのコマンドやプロセスを動かすこと、自動更新で確かめたファイルがディスク上で変わりうることが書いてある。自動更新で部品が増えたときに確認を挟む記載は無かった。2026-12-11 に Context7 経由で読んだ。探した範囲はこのページと「When auto-update runs」の節だけで、確認を挟む仕組みが本当に無いかは未確認
2. 同じく https://code.claude.com/docs/en/plugins/marketplace-reference 。`github` か `git` のマーケットプレイスは、`ref` に40桁のコミット SHA を書くと更新でも動かなくなる（Claude Code v2.1.324 以降）。手元は 2.1.345
3. 2026-12-11 の手元: `~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/` に `.claude-plugin/`・`agents/`・`docs/`・`skills/`・`plugin.json`・`README.md`・`LICENSE` がある。2つの `plugin.json` の欄は `$schema`・`name`・`version`・`description`・`author`・`homepage`・`repository`・`license`・`keywords` だけだった。マーケットプレイスの clone は 2026-12-10 のコミット 8b41f68 まで自動で進んでいた
4. `cursor/plugins` の 2026-12-10 のコミットは、別のプラグインを足す PR #1500 のマージだった
5. 同じく https://code.claude.com/docs/en/plugins/manifest-reference の「Standard layout」と `plugin.json` の例。部品ごとの標準の置き場所（`hooks/hooks.json`、`.mcp.json`、`.lsp.json`、`monitors/monitors.json`、`bin/`、`workflows/`）と、`plugin.json` の `hooks`・`mcpServers`・`lspServers`・`experimental.monitors` の欄
6. 同じく https://code.claude.com/docs/en/workflows と https://code.claude.com/docs/en/plugins/components の `workflows/` の節。workflow は、Claude Code が実行する JavaScript のスクリプトで、サブエージェントを起動してまとめる。プラグインの workflow は `/<プラグイン>:<名前>` のコマンドとして動く。mod は https://code.claude.com/docs/en/plugins/mods/reference のとおり、`hooks/hooks.json` の `modules` が JavaScript の入口を指す。2026-12-11 に Context7 経由で読んだ
7. 同じく https://code.claude.com/docs/en/plugins/loading の「Cleanup of previous versions」。更新すると、前の版のディレクトリに `.orphaned_at` の印を書き、14日後に消す。古い版を読み込んだセッションが動き続けられるようにするため。手元のキャッシュでも、別のマーケットプレイスのプラグインに11版が残っていた
