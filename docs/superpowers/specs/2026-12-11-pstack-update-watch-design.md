# pstack を自動更新のまま使い、コードを動かす部品が増えたら警告する

## 背景

pstack などのプラグインを常に最新のまま使いたいが、自動更新では、このマシンでコードを動かす部品が足されても気づけない。
この設計は最新を入れ続けたまま、その部品が増えたときだけ気づけるようにする。

`settings.json.template` の `extraKnownMarketplaces.cursor-plugins` は `autoUpdate: true` で、ref を固定していない。
このマーケットプレイス（GitHub の `cursor/plugins`）から入れている pstack は、上流の変更が審査なしに入る。
`cursor/plugins` には複数のプラグインが同居し、多くの人が変更を入れている（計測と出典の4）。

プラグインは skills と agents のほかに、コードを動かす部品（用語の節）を持てる。
自動更新で部品が足されたときに確認を挟むという記載は、公式ドキュメントに見当たらなかった（計測と出典の1。見つからなかっただけで、無いとは確かめていない）。
導入（2026-12-09）の時点の pstack は skills と agents だけで、2026-12-11 の版（0.15.51）も同じである（計測と出典の3）。

制約: 更新はできるだけ早く入れたい。更新の大半は良くなる方向だと見ているためである（設計判断1）。

## 利用ケース

- Claude Code のセッションを始めるたびに、見張りが `cursor-plugins` の各プラグインの部品を、確かめ済みの記録と比べる。記録に無い部品が無ければ何も出ない
- 記録に無い部品が足されたら、セッションの開始時に警告が出る。Shinogasa はその版の中身を見て、受け入れるなら確かめた印を付けるコマンドを打つ（エージェントに頼んでもよい）。受け入れないなら、プラグインを外す。自動更新を止めるだけでは、今入っている版に部品が残るので、警告は続く。プラグインを外すと見る版が無くなり、毎回「確かめられなかった」と出るので、このフックも外す（設計判断2-2）
- 印を付けるまでは、セッションを始めるたびに同じ警告が出る

## 成功の条件

1. `cursor-plugins` のプラグインの今入っている版（設計判断2）に、確かめ済みの記録に無い部品が1つでもあれば、セッションの開始時（`source` が `startup`）に警告が出る。警告にはプラグインと版と部品の名前、版のディレクトリのパス、確かめた印を付けるコマンドが入る
2. 確かめた印を付けた後は、記録した部品では警告が出ない。別の種類の部品が足されたら、また警告が出る
3. どのプラグインも部品を持っていなければ、記録が無くても何も出ない。今の pstack 0.15.51 で何も出ない
4. 見張る場所が見つからないとき（設計判断2-3）、読めないとき、見る版（設計判断2-2）が1つも無いとき、確かめ済みの記録が読めないときは、問題なしに含めず、「確かめられなかった」と警告する。`cursor-plugins` が入っていないと見分けられたとき（設計判断2-3）は、何も出さない
5. 警告してもセッションは止めない。終了コードは常に0
6. `extraKnownMarketplaces.cursor-plugins` の `autoUpdate: true` は変えない

## やらないこと

- skills と agents の文面の変化は見張らない。指示の変化が知らないうちに入ることを受け入れる（設計判断1）
- 確かめた部品の中身の変化は見張らない（設計判断4）
- ref の固定はしない
- 失敗とみなすこと: 部品を持たないプラグインや、確かめ済みの部品で警告が出ること

## 用語

- コードを動かす部品: プラグインが持つ次の7つ。フック・モニタ・MCP サーバー・LSP サーバー・`bin/` は、このマシンで利用者の権限のままシェルのコマンドや常駐のプロセスを動かす。mod は Claude Code の中で利用者の権限のまま JavaScript を動かす。workflow は Claude Code が実行する JavaScript のスクリプトで、サブエージェントを起動する（計測と出典の1・6）。見分け方は設計判断3
- 部品の種類: 記録と警告で使う6つの名前。`hooks`・`mcpServers`・`lspServers`・`monitors`・`bin`・`workflows`。mod は `hooks` に含める（設計判断3）
- 確かめ済みの記録: Shinogasa が中身を確かめて受け入れた部品の一覧。このマシンだけに置く（設計判断4）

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
  - 2-3. `~/.claude/plugins/cache/` はあるのに、`cache/cursor-plugins/` とマーケットプレイスの clone `~/.claude/plugins/marketplaces/cursor-plugins/` がどちらも無ければ、`cursor-plugins` が入っていないとみなして何も出さない（計測と出典の8）。clone はあるのにキャッシュが無いときと、`~/.claude/plugins/cache/` そのものが無いときは、「確かめられなかった」と警告する
- 比べた案:
  - 2-1. pstack だけを見る案。同じマーケットプレイスの別のプラグインを後で有効にすると、見張りから漏れるので退けた
  - 2-1. rtk の見張り（`hooks/check-rtk-exclusions.py`）に混ぜる案。見張る対象が違うので、1つのフックに1つの責務にする
  - 2-2. 全版を見る案。新しい版で部品が消えても、古い版が消えるまで最長14日、警告が出続けるので退けた
  - 2-2. `installed_plugins.json` が記録する入れ先の版だけを見る案。このファイルの欄の形に頼ることになり、ドキュメントに書かれた印だけで決まる案より使えなくなりやすいので退けた
  - 2-3. `cursor-plugins` が入っていない環境でも、そのキャッシュが無ければ毎回「確かめられなかった」と警告する案。`--accept` でも止められず、`cursor-plugins` を入れていない環境で警告が出続けるので退けた
  - 2-3. `known_marketplaces.json` に `cursor-plugins` があるかで見分ける案。2-2 の `installed_plugins.json` と同じく、ファイルの欄の形に頼るので退けた
- 失敗するケース:
  - Claude Code の更新でキャッシュの置き場所が変わると、見張る場所が見つからない。成功の条件4のとおり「確かめられなかった」と警告するので、黙らない
  - 2-2. Claude Code が印の名前や付け方を変えると、古い版も見るようになり、余計な警告が出る。何も出さなくなることはない
  - 2-2. すべての版に印が付いたプラグインは、外されたものとして飛ばす。マーケットプレイス全体で見る版が1つも無ければ、「確かめられなかった」と警告する（成功の条件4）。pstack を外したときは毎回警告が出るので、そのときはこのフックも外す
  - 2-3. Claude Code が `cache/` を残したまま、マーケットプレイスの置き場所を2か所とも変えると、入っていないとみなして黙る。誤って黙るのはこの経路だけで、受け入れる。`cache/` そのものが動いたときは警告する
  - 2-3. `~/.claude/plugins/cache/` が無いマシン（プラグインを1つも入れていない）では、毎回「確かめられなかった」と出て、`--accept` でも止められない。このリポジトリの `settings.json.template` は `claude-plugins-official` のプラグインを有効にするので、`cache/` が無いのは最初のプラグインが入るまでの間だけである。受け入れる
- 決めた人と日付:
  - 2-1: AI が提案し、Shinogasa が了承、2026-12-11、設計書の承認の問い
  - 2-2: AI が提案し、Shinogasa が了承、2026-12-11、設計書の読み手確認（会話を見ていない読み手役が設計書を読む工程。ADR 0071）の後の問い
  - 2-3 の入っていないときは黙ること: Shinogasa、2026-12-12、実装計画のコミットの前のレビュー（`hooks/principle-review.py` が起動する、仕事の原則と照らすレビュー）の問い
  - 2-3 の見分け方（`cache/` と clone の有無）: AI が提案し、Shinogasa が了承、2026-12-12、実装計画の承認の問い
  - 2-3 の `cache/` が無いマシンで警告が出続けること: AI が提案し、Shinogasa が了承、2026-12-12、PR を作る前の読み手確認（ADR 0071）の後の問い

### 3. コードを動かす部品は、公式ドキュメントの標準の配置と `plugin.json` の欄で見分ける

- 決定: 版のディレクトリに次のどれかがあれば、その種類の部品があるとみなす（計測と出典の1・5・6）
  - ファイルやディレクトリ: `hooks/`、`.mcp.json`、`.lsp.json`、`monitors/`、`bin/`、`workflows/`。mod は `hooks/hooks.json` の `modules` で置き場所を示すので、`hooks/` で拾える
  - `plugin.json`（版の直下と `.claude-plugin/` の下の両方）の欄: `hooks`、`mcpServers`、`lspServers`、`monitors`、`experimental` の下の `monitors`、`workflows`（既定の `workflows/` の代わりに別の置き場所を指す欄）
- 比べた案: 版ごとのファイルの一覧を前の版と比べ、増えたファイルで警告する案。skills の文面の更新でもファイルは増えるので、部品の増加と見分けられず退けた
- 失敗するケース: Claude Code が新しい種類の部品を足すと、この一覧から漏れる。ドキュメントを読み直すまで気づけない
- 決めた人と日付:
  - 決定: AI が提案し、Shinogasa が了承、2026-12-11、設計書の承認の問い
  - 比べた案: AI が提案し、Shinogasa が了承、2026-12-12、設計書のコミットの前のレビュー（`hooks/principle-review.py`）の回答を反映した後の確認の問い

### 4. 「増えた」は確かめ済みの記録と比べて決め、確かめた印を付けるまで毎回警告する

- 決定:
  - 4-1. 見張りは今入っている版の部品を、確かめ済みの記録 `~/.claude/state/plugin-exec-parts/accepted.json` と比べる。記録の単位は「プラグインの名前と部品の種類（用語の節の6つ）」（例: pstack の `hooks`）で、版は含めない。記録に有って今は無い部品については警告しない
  - 4-2. 記録に無い部品があれば、確かめた印を付けるまで、セッションを始めるたびに警告する。印は `python3 ~/.claude/hooks/check-plugin-exec-parts.py --accept` で付け、そのときの部品をすべて記録に書く
- 比べた案:
  - 4-2. 記録に無い部品を見つけたセッションで1回だけ警告し、すぐ記録を更新する案。その1回を見逃すと二度と出ないので退けた
  - 4-2. 古い版のキャッシュ（`.orphaned_at` の付いた版）と今の版を比べる案。古い版は14日で消えて比べられなくなり、設計判断2-2とぶつかるので退けた
  - 4-2. 記録を持たず、部品があれば毎回警告する案。受け入れた部品でも毎回警告が出続けるので退けた
  - 4-1. 記録の単位に版を含める案。pstack は数日おきに版が上がるので、同じ部品でも版が上がるたびに警告が出て、受け入れの手間が増える。そのため退けた
- 失敗するケース:
  - 4-1. 受け入れた部品の中身が後で変わっても、気づけない（例: 受け入れた pstack のフックの中身が変わる）。設計判断1で文面の変化を受け入れたのと同じ扱いにする
  - 4-1. `hooks` を受け入れ済みのプラグインに mod が足されても、mod は `hooks` として数えるので警告しない。受け入れた種類の中身の変化と同じ扱いにする
  - 記録が消えたときや、別のマシンで使うときは、受け入れ済みの部品でもまた警告が出る。もう一度印を付ける。何も出さなくなることはない
  - 記録が壊れて読めないときは、「確かめられなかった」と警告する（成功の条件4）
  - 4-2. 中身を見ずに印を付けると、見張りの意味が無くなる。警告の文面に、確かめる先（版のディレクトリのパス）を入れる
- 決めた人と日付:
  - 確かめ済みの記録と比べ、確かめるまで毎回警告する: Shinogasa、2026-12-11、設計書のコミットの前のレビュー（`hooks/principle-review.py`）の問いと、比べる基準の問い
  - 4-1 の記録の単位と置き場所: AI が提案し、Shinogasa が了承、2026-12-12、設計書のコミットの前のレビューの回答を反映した後の確認の問い
  - 4-1 の mod を `hooks` として数え、警告しないこと: AI が提案し、Shinogasa が了承、2026-12-12、PR を作る前の読み手確認（ADR 0071）の後の問い

## 未決のこと

- 警告の文面の細部は作る人に任せる

## 計測と出典

1. Claude Code の公式ドキュメント https://code.claude.com/docs/en/plugins/security の「Understand what a plugin can do」。フック・モニタ・MCP サーバー・LSP サーバー・`bin/` がシェルのコマンドやプロセスを動かすこと、mod が Claude Code の中で利用者の権限のまま JavaScript を動かすこと、自動更新で確かめたファイルがディスク上で変わりうることが書いてある。自動更新で部品が増えたときに確認を挟む記載は無かった。2026-12-11 に Context7 経由で読んだ。探した範囲はこのページと「When auto-update runs」の節だけで、確認を挟む仕組みが本当に無いかは未確認
2. 同じく https://code.claude.com/docs/en/plugins/marketplace-reference 。`github` か `git` のマーケットプレイスは、`ref` に40桁のコミット SHA を書くと、更新してもそのコミットに固定される（Claude Code v2.1.324 以降）。手元は 2.1.345
3. 2026-12-11 の手元: `~/.claude/plugins/cache/cursor-plugins/pstack/0.15.51/` に `.claude-plugin/`・`agents/`・`docs/`・`skills/`・`plugin.json`・`README.md`・`LICENSE` がある。2つの `plugin.json` の欄は `$schema`・`name`・`version`・`description`・`author`・`homepage`・`repository`・`license`・`keywords` だけだった。マーケットプレイスの clone は 2026-12-10 のコミット 8b41f68 まで自動で進んでいた
4. `cursor/plugins` の 2026-12-10 のコミットは、別のプラグインを足す PR #1500 のマージだった
5. 同じく https://code.claude.com/docs/en/plugins/manifest-reference の「Standard layout」と `plugin.json` の例。部品ごとの標準の置き場所（`hooks/hooks.json`、`.mcp.json`、`.lsp.json`、`monitors/monitors.json`、`bin/`、`workflows/`）と、`plugin.json` の `hooks`・`mcpServers`・`lspServers`・`experimental.monitors`・`workflows` の欄。`workflows` の欄は「Path-only fields」の節にあり、既定の `workflows/` を読む代わりに指した置き場所を読む
6. 同じく https://code.claude.com/docs/en/workflows と https://code.claude.com/docs/en/plugins/components の `workflows/` の節。workflow は Claude Code が実行する JavaScript のスクリプトで、サブエージェントを起動してまとめる。プラグインの workflow は `/<プラグイン>:<名前>` のコマンドとして動く。mod は https://code.claude.com/docs/en/plugins/mods/reference のとおり、`hooks/hooks.json` の `modules` が JavaScript の入口を指す。2026-12-11 に Context7 経由で読んだ
7. 同じく https://code.claude.com/docs/en/plugins/loading の「Cleanup of previous versions」。更新すると、前の版のディレクトリに `.orphaned_at` の印を書き、14日後に消す。古い版を読み込んだセッションが動き続けられるようにするため。手元のキャッシュでも、別のマーケットプレイスのプラグインに版が11個残っていた
8. 同じく https://code.claude.com/docs/en/plugins/loading の「Find plugins on disk」。`cache/<マーケットプレイス>/<プラグイン>/<版>/` が入れた版の写しで、`marketplaces/<名前>/` が GitHub などから足したマーケットプレイスの clone である。手元には `~/.claude/plugins/marketplaces/cursor-plugins/` と `~/.claude/plugins/cache/cursor-plugins/` の両方があった
