# 学習記録

新規記録の正本は、この設定リポジトリとは別の**専用学習store**である。
今の学習モードは、予想とのずれだけを `kind: "gap"` のrecordで保存する（ADR 0073）。
場面と手順は `rules/learning-mode.md` と `skills/learning-mode/SKILL.md` を参照する。
ADR 0073 より前の設計Predict（`decision`）とコード学習（`code`）の記録は、同じstoreに残り、そのまま読める。
新規には保存しない。コード学習の記録契約は、旧記録を読むために `learning/code/README.md` に残す。

このリポジトリの `learning/entries/` と旧 `learning/code/entries/` は、既存ADRからの参照を
保つための**読み取り専用履歴**である。新規記録を追加せず、専用storeとの双方向同期もしない。

## 公開前の境界

記録には、社名、組織・顧客名、リポジトリ名、内部ホスト・URL・path、非公開の型・データ名、
業務コードを含めない。本文だけでなく、能力ID、ファイル名、operation、import manifestも確認する。
安全に抽象化すると判断や証拠が失われる場合は保存せず、未保存であることをユーザーへ伝える。
機密の生データを一時入力ファイルへ書いてから消す運用もしない。

## CLI入口

`setup.sh` は同じ `bin/learning-store.py` を両ホストへ配布するが、storeの作成やbindingは行わない。

| ホスト | CLI |
|---|---|
| Claude Code | `~/.claude/bin/learning-store.py` |
| Codex CLI | `~/.codex/bin/learning-store.py` |

以下では利用中ホストのCLIを `LEARNING_STORE` と表記する。
CLIには実行権限を付けていないので、rule や skill と同じく `python3` で呼ぶ。

```bash
# Claude Codeの場合
LEARNING_STORE="$HOME/.claude/bin/learning-store.py"

# Codex CLIの場合
LEARNING_STORE="$HOME/.codex/bin/learning-store.py"
```

bindingは `$XDG_CONFIG_HOME/agent-learning/config.json`、`XDG_CONFIG_HOME` 未指定時は
`~/.config/agent-learning/config.json` に置かれる。共有ruleや作業repoへマシン固有pathを書かない。

Codexを`workspace-write`で使う場合は、専用storeをそのsessionの書込可能なrootへ
追加する。たとえば起動時に`--add-dir`を指定するか、マシン固有のCodex設定で
書込可能rootを追加する。`init`と`bind`ではbinding先にも書込権限が必要で、
`record`ではbindingを読み取れる必要がある。
Codexは書込可能root内でも`.git`を保護するため、排他にはstore directory自体の
OS lockを使う。lock fileは作らない。markerの`schema_version: 2`はこの
排他方式を識別し、旧CLIが同じstoreへ同時に書くことを防ぐ。
`status`の`writable`はOS権限の予備確認であり、sandbox内の保存成功を保証しない。
実際の保存可否は`record`の結果で確認する。

## 初回作成と旧記録の取込

`init` の対象は、利用者が明示した正規化済み絶対pathの空ディレクトリだけにする。
この時点のstoreは `prepared` であり、新規recordはまだ保存できない。

```bash
python3 "$LEARNING_STORE" init --repo /absolute/path/to/learning-store
python3 "$LEARNING_STORE" import --source /absolute/path/to/my-claude-code-settings
python3 "$LEARNING_STORE" status
```

`import` は旧 `learning/entries/` と `learning/code/entries/` を本文不変でlegacy領域へ複製し、
source commit、相対path、SHA-256をmanifestへ残す。対象が0件でも空manifestを確定し、全件照合後だけ
storeを `active` にする。中断後は同じ `import --source` を再実行し、同名異内容なら解決せず停止する。
旧marker（`schema_version: 1`）のstoreは新CLIで読み書きできない。旧CLIの実行を止め、
移行前後のmarkerとbindingを確認してから排他方式を移す。無検証でmarkerだけを書き換えない。

## 日常操作

保存前に `status` でbinding、marker、Git root、`store_id`、state、書込可否を確認する。

gap を初めて記録する前と、増えた区分（`mode`）の gap を初めて記録する前に、store を使うすべてのマシンでこのリポジトリを pull して、CLI を新しくする。`~/.claude/bin` などはこのリポジトリの `bin/` へのリンクなので、`setup.sh` を実行し直す必要は無い。旧CLI（gap や、増えた区分に対応する前の CLI）は読み込むたびに全記録の形式を検査し、知らない kind や区分の記録が1件でもあると `INVALID_RECORD` で止まる（`list`・`axes`・`forms`・`observations` も止まる）。記録そのものは変わらないので、pull すれば直る。

予想とのずれは `kind: "gap"`（`schema_version: 2`）で保存する。キーは `schema_version`・`id`・`event_id`・
`observed_at`・`kind`・`mode`・`language`・`supersedes` と本文で、採点の値も能力IDも持たない。
`mode` は、実作業の出題の `design`（設計）・`debug`（原因）・`write`（書く）・`read`（読む）と、`review`（レビューの問い）・`handwrite`（月1回の手書き）・`generate`（ADR 0086 より前の、生成前の予想）の7つである。本文の見出しは `## 予想`・`## 実際`・`## ずれ`・`## 本人の一言` に固定する。
`gaps` は、ずれを末尾のrecordで一覧し、月×mode と言語ごとの件数を返す。`list`・`axes`・`forms` には出ない。

```bash
python3 "$LEARNING_STORE" gaps
python3 "$LEARNING_STORE" gaps --mode handwrite --since 2027-01-01
python3 "$LEARNING_STORE" gaps --language kotlin --since 2027-01-01 --until 2027-01-31
```

`--mode` は上の7つ、`--language` は `go`・`kotlin`・`ruby`・`typescript`・`swift`・`other` のどれか。`--since`・`--until` は `YYYY-MM-DD` で、両端を含む。

以下の `list`・`axes`・`forms` は、ADR 0073 より前の `decision`・`code` を読むためのものである。
能力IDを知らない場合は引数なしの `list`、既知の能力を調べる場合は `list --capability` を使う。
0件と読取失敗は異なる結果であり、失敗を「記録なし」に読み替えない。
設計Predictのdecision recordは `schema_version: 2` で、`axes` に固定3軸の値を持つ。
`axes` は軸ごとの独立した成功と再挑戦待ちを返す（ADR 0058）。
コード学習のcode recordは `schema_version: 2` で、`language` と `hints` を持つ。
`forms` は言語×形式ごとの独立した成功と直近のヒント数を返す（ADR 0062）。
どちらも数え方を書いた補助資料は ADR 0073 で消した。当時の定義はADRとgitの履歴で読む。

```bash
python3 "$LEARNING_STORE" status
python3 "$LEARNING_STORE" list
python3 "$LEARNING_STORE" list --capability public-capability-id
python3 "$LEARNING_STORE" axes
python3 "$LEARNING_STORE" forms
python3 "$LEARNING_STORE" record --input /absolute/path/to/abstracted-record.json
```

`record` の入力は公開可能な内容だけを持つJSONファイルである。同じID・同じ内容の再送は
`created: false`、異なる内容の再送は競合になる。訂正は現在の有効版を `supersedes` へ指定する。
複数末尾へ分岐した場合は、全末尾を指定した `record --resolve-conflict --input ...` だけを使い、
旧版を消さない。CLIは採点、Git commit、push、remote作成を行わない。

成功時に返るrecord IDと相対pathは**ファイル保存**の証拠である。**Git commit**と**remote反映**は
それぞれ別の状態として確認・報告する。commitする場合は新規対象ファイルだけをstageし、store内の
無関係なdirty差分を含めない。

学習外の観測は `kind: "observation"`（`schema_version: 2`）で保存する。書式は
`skills/learning-mode/references/observations.md`、設計はADR 0063。`list` には出ず、専用の
`observations` で引く。種類と期間で絞り込め、種類×月の件数、当否と層の内訳を出す。

```bash
python3 "$LEARNING_STORE" observations
python3 "$LEARNING_STORE" observations --mode overturn --since 2026-12-01 --until 2026-12-05
```

`--mode` は `overturn`・`articulate`・`critiqued` のどれか。`--since`・`--until` は `YYYY-MM-DD` で、両端を含む。どれも省略できる。

保存に失敗した場合は、session内の演習と通常作業を続け、抽象化済みの記録案を会話へ返す。
元の作業repoやこの設定リポジトリへfallbackしない。

## observation と棚卸し

observation の本文は、本人の発言とAIの案を抽象化して言い換えたものを含む。
「会話やコードを入れない」決まりの例外はこの言い換えだけで、発言の引用や業務の固有名は入れない。

当否（`verdict`）は覆された当事者のAIが付けるので、迎合して `valid` に寄りうる。年1回の棚卸し（ADR 0055）で次のとおり見直す。

1. 退避した元の jsonl（`session_id` でたどる）を材料にする
2. 判定を書いたときの文脈を持たないサブエージェントが、recordの `verdict` を見ずに当否を判定し直す
3. 食い違った件を本人が見て決め、訂正recordで直す
4. 元の jsonl が残っていない分と `session_id` が `null` の分は見直せない。そのまま残し、見直せなかった件数を棚卸しの結果に書く

あわせて、セッションをさらい直して拾い漏れを record と突き合わせる。

## 別マシンと移設

別マシンでは既存の専用storeを `clone` し、clone先へbindingを作る。再度 `init` や `import` はしない。

```bash
git clone <approved-remote> /absolute/path/to/learning-store
python3 "$LEARNING_STORE" bind --repo /absolute/path/to/learning-store
python3 "$LEARNING_STORE" status
```

storeを移設する前に、そのstoreへ書き込む全CLI処理を終了する。移動と同時に保存を走らせない。
最初のマシンと同じ `store_id` が返ることを確認する。既存bindingが別storeを指す場合は停止し、
意図的な切替時だけ `bind --replace-binding --repo ...` を使う。storeを移設した場合も同じ手順で
markerとGit rootを再検査してbindingだけを更新する。

## 旧記録の読み方

旧 `learning/entries/` の `result: hit|miss` は当時の結論一致だけを表す。hit率から習得、難易度、
保持を断定しない。`axis` や本文の判断基準も当時の形式と支援条件の範囲で読む。
旧コード記録も新schemaの独立成功へ変換しない。後日の関連実作業で本人が示した行動は、
新しいrecordとして専用storeへ保存する。

履歴の形式と設計経緯は次を参照する。

- `docs/adr/0001-learning-mode-prediction-format.md`: 自己生成、再出題、旧Predict形式
- `docs/adr/0007-learning-mode-decision-layer-gate.md`: 判断層と評価の限界
- `docs/adr/0012-code-learning-mode.md`: コード技能の証拠とteachの境界
- `docs/adr/0017-programming-learning-integration.md`: 専用store統合の決定

2026-07-01までの11件はPRIVATEな作業環境から抽象化して取り込んだ履歴である。
2026-08-09には `tasks/learning-journal.md` から1エントリ1ファイルへ移行した。
これらの履歴本文を新schemaへ合わせて改作しない。
