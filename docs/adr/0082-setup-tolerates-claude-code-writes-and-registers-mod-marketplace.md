---
adr: 82
date: 2026-12-28
status: accepted
---

# setup の後に Claude Code が書いた settings.json を衝突にせず、mod のマーケットプレイスを setup が登録する

## 背景

`setup.sh` は `~/.claude/settings.json` のハッシュを記録し、次の実行でファイルが記録と1バイトでも違えば `conflict` として止まっていた。
一方で、setup はテンプレートを重ねるときにテンプレートに無いキーを残す作り（ADR 0041）なので、Claude Code が後から書くキーの多く（出力スタイルなど）は消えない。
止まったときに先へ進むには、`--replace-conflicts` で置き換えるしか無かった。2026-12-28 に、`settings.json` へ `outputStyle` と mod のマーケットプレイスの登録が書き足された後で、`bash setup.sh --claude` が止まった。

また、`extraKnownMarketplaces` はテンプレートのキーなので、setup のたびにテンプレートの値で丸ごと置き換わる。
ADR 0059 が手で足すと決めた mod のマーケットプレイスの登録は、`conflict` で止めずに通しても、setup のたびに消える。

## 決定

決めたのはユーザー（2026-12-28）。Claude が下の案を並べ、ユーザーが選んだ。

- 既存の中身にテンプレートを重ねて作る生成物（`settings.json`）は、前回の記録があり普通のファイルなら、中身が変わっていても `managed-update` にする
- 中身が前回の記録から変わっていたら、置き換える前に `<設定ディレクトリ>/backups/<実行日時>/` へ写しを残して知らせる。
  テンプレートのキー（`hooks`・`enabledPlugins` など）は重ねるときにトップレベルごと置き換わるので、それらのキーへ `/plugin` や `/hooks` が足した中身と、壊れた JSON のファイルは、写しが無いと消えるため（security-reviewer の指摘）
- 毎回作り直す `settings.personal.json` は、今までどおり変わっていれば `conflict` にする。作り直すと編集が退避なしで消えるため
- setup が、このリポジトリのフォルダを指す登録（`source: directory`）を `extraKnownMarketplaces` に足し、mod を入れる前に `claude plugin marketplace add` する。ADR 0059 の「手で登録する」を置き換える

## 検討した代替案

- **テンプレートのキーが変わったときだけ止める**: テンプレートのキーを手で変えた人に、上書きの前に知らせられる。採らなかった。
  今回書き足された登録は `extraKnownMarketplaces`（テンプレートのキー）の中にあるので setup は結局止まり、キーごとに比べる実装も大きくなる
- **`extraKnownMarketplaces` と `enabledPlugins` だけ、既存の中身に重ねる**: 手で足した登録が setup の後も残る。採らなかった。新しいマシンで登録する手順が残り、入れ忘れも検出できない
- **登録をテンプレートに書く**: パスがマシンごとに違うので書けない

## 結果

- 良くなること: Claude Code が設定を書いても setup が止まらない。新しいマシンでも、手で登録せずに mod まで入る
- 諦めること: テンプレートのキーを手で変えていても、setup は止まらずにテンプレートの値へ戻す。手で変えていた値は、写しを見て手で書き戻す。
  Claude Code が何か書くたびに、次の setup で写しが1つ増える
- 登録のパスは setup を実行した作業ツリー（`SCRIPT_DIR`）になる。setup は worktree では実行を拒むので、本体のパスになる

## 根拠

- https://code.claude.com/docs/en/plugins/marketplace-reference#marketplace-sources （`directory` の source は `path` を持ち、`extraKnownMarketplaces` から読み込まれる）
- `setup.sh` の `prepare_claude_files`（`settings.update(template)` でトップレベルを置き換える）と、`bin/setup-state.py` の `classify`（2026-12-28 時点）
