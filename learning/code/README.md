# コード学習の記録契約（旧運用・読み取り用）

**ADR 0073 でコード学習を退役し、`code` recordの新規保存を止めた。** 今の記録は予想とのずれ（`kind: "gap"`）で、
書式は `learning/README.md` にある。この文書は、保存済みの `code` recordを読むときの契約として残す。

当時は、コード学習のskillの実課題で、ユーザーが実際に示した能力を専用学習storeへ残していた。
新規ファイルの配置と排他保存は `learning-store.py record` が担う。このリポジトリの旧
`learning/code/entries/` は読み取り専用履歴であり、新規保存先ではない。

## 保存する条件

- Investigate、Review、Modify、Write、Readで、本人が調査・変更・レビュー・検証・予測した実行動を観測した場合だけ保存する。
- Readで証拠にするのは、本人の外れうる予測と、その変更を使い捨てのコピーで実行した結果（予測と実行結果の照合）だけである。読解の説明だけでは保存しない。
- 説明・転移回答だけ、AIによる解説だけ、skip、未回答は能力証拠として保存しない。
- tool出力、diff、agent報告、AIが完成させたテストや修正は支援として明記する。
- `★ Code Delta` と同じ一つの能力について、行動、理由、検証、未確認事項を分ける。
- 公開できる最小再現形へ一般化し、**抽象化できない場合は保存しない**。
- 記録をteachへ**自動同期しない**。

Writeを固定で優先しない。現在の要求に関係し、本人が所有でき、検証できる形式を
Investigate、Review、Modify、Write、Readから選ぶ。Explainだけなら能力recordを作らない。

## 能力recordのJSON

入力JSONは次の固定キーを持つ。未知のキーや範囲外の値は受理されない。

| キー | 内容 |
|---|---|
| `schema_version` | `2`（新規保存は版2だけ。版1は読み込みと同じ内容の再送だけ受け付ける） |
| `id` | record固有のUUID。省略する（下記） |
| `event_id` | 初回・再試行・訂正で共有するUUID。イベントの最初の保存では省略する（下記） |
| `observed_at` | timezone付きISO 8601。省略する（下記） |
| `kind` | `code`。設計判断は `decision` |
| `mode` | `investigate` / `review` / `modify` / `write` / `read` |
| `capability_id` | `rules/learning-mode.md` の固定slug（コード学習はパターンカタログ項目の `能力ID`） |
| `scope` | 行動と対象範囲を表す短い説明 |
| `initial_result` | `pass` / `partial` / `fail` / `unverified` |
| `retry_result` | 上記4値または `not_attempted` |
| `transfer_result` | 上記4値または `not_attempted` |
| `language` | `go` / `kotlin` / `swift` / `other` または `null`（言語ではない対象） |
| `hints` | 0以上の整数。event全体（初回・再試行・転移）のヒント数の合計 |
| `supersedes` | 同じeventの旧record ID配列。初版は空配列 |
| `body` | 下記見出しを持つ非空本文 |

`id` と `event_id` は値を自分で作らない。省略すると `learning-store.py record` が `uuid4()` で生成し、
結果のJSONに `id` と `event_id` を返す。イベントの最初の保存では両方を省略し、同じイベントの2件目以降
（訂正版など）は `id` だけを省略して、最初の保存結果に返った `event_id` を写す。
`supersedes` には、訂正元の保存結果に返った `id` を写す。
IDを渡した場合はそのまま使い、同じIDと同じ内容の再送は `created: false` で既存のrecordを返す。
IDを省略したまま再送すると別のrecordとして保存されるので、保存結果が分からないときは再送せず、`list` で確かめる。

`observed_at` も手書きしない。省略すると保存した時点のUTC時刻が入り、結果のJSONに返る。
現在時刻より5分を超えて先の値は `FUTURE_OBSERVED_AT` で拒否される。IDを渡して再送するときは、
最初の保存結果に返った `observed_at` も写す（写さないと保存時刻が変わり、`RECORD_ID_CONFLICT` になる）。

入力JSONは、ファイルを書くツールで一時ファイルに書き、`learning-store.py record --input <path>` を
単独のコマンドとして実行する。heredocやパイプと一つのコマンドにまとめない。worktreeに隔離された
Claude Codeのsessionでは、複合コマンドを「worktreeの外に出ないか検査できない」として本体が拒否する。

`capability_id` が同じでも、`scope` が異なれば同じ能力として集計しない。初版と訂正版は
同じeventの履歴であり、別の成功回に数えない。

## 本文の形式

```markdown
# 抽象化した能力名

## 能力
能力IDとscope。扱った挙動・失敗経路・依存・変更影響を一つに絞る。

## 形式
Investigate / Review / Modify / Write / Readのどれを行ったか。

## 担当範囲と完了条件
本人が担った範囲、外部の完了条件、完了または中断の状態。

## 開始契機と提示済み情報
自発・依頼・再開の別。先に示されていた対象箇所、仮説、検証ケース。

## ユーザーが実証
本人が選んだ次の行動、実際の行動と理由。観測していない推測は書かない。

## 支援と再試行
ヒント、tool出力、AI修正、初回結果、再試行の差分と最終結果。

## 検証方法
本人が選んだ検査、実行結果、repository契約、残る不確実性。

## ★ Code Delta
一致点、重要な差分、事故条件、再利用できる確認問い。根拠の種類を分ける。

## 転移結果
変えた一条件、本人の行動、検証結果。未実施ならnot_attemptedと理由。

## 未解消のgap
次の関連実作業で確認する一点。関連record IDもここへ記す。
```

中断後に再開する場合も同じ `event_id` を使い、途中の支援と観測済み結果を残す。
完了と中断を曖昧にせず、AIが引き取った範囲を本人の成功に数えない。

## operation record（旧運用・読み取りのみ）

`kind: operation` は、発火、skip、中断、再開、上限到達（`end_reason: cap_reached`）の運用回数を数えていた別schemaである。
日時、ID、能力ID、終了理由、回答待ち回数だけを持ち、会話やコードを入れない。
新規には保存しない（`rules/learning-mode.md` の共通方針）。保存済みのoperationはstoreの `operations/` に残り、
CLIは読み込むたびに形式を検査する。operationは習得証拠ではなく、能力recordとも別に扱う。

## 成長と保持

独立成功は、能力IDではなく**言語×形式**で数える。同じ言語・同じ形式で、初回`pass`・event全体の`hints`が0・転移`pass`の
recordが**別のeventに2件以上**あるときに成り立つ（ADR 0062）。
数えるのは各eventの有効な末尾（訂正されていない最新の版2 record）だけである。成功の回を後で失敗に訂正したら、その回は数えない。
開始契機、既知のコード、提示済み情報、支援量が比較不能なら判断を保留する。記録が無いことは未習得の証拠ではない。

最後の独立成功から**7日以上**空いた**関連実作業**が来た場合だけ保持確認の候補に戻せる。
日付を変えたfixtureや即時の転移を長期保持と呼ばない。関連実作業が来なければ保持は未確認とする。
