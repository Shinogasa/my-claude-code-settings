# 学習外の観測を記録する手順

`rules/off-learning-observations.md` で該当すると判定し、一行を書いた後に読む。設計と却下した案はADR 0063。

## 記録の形

`kind: "observation"`、`schema_version: 2` のrecordを保存する。
初版では `id`・`event_id`・`observed_at` を省略し、CLIに入れさせる。初版ごとに別の `event_id` になる。訂正は `supersedes` に訂正元の `id` を入れ、訂正元の `event_id` を写す（省略すると新しいeventになり、保存は拒否される）。

| 欄 | 値 |
|---|---|
| `mode` | `overturn`・`articulate`・`critiqued` |
| `verdict` | `valid`・`invalid`・`undetermined`。本人の主張が妥当だったかを、その場でAIが判定する。後で分かったら訂正recordで直す |
| `work_type` | `design`・`implementation`・`review`・`investigation`・`operation`・`other` |
| `layer` | `L1`・`L2`・`L3`・`L4`（下の表）・`unknown` |
| `project` | remoteの持ち主が本人なら repo 名。それ以外（業務）は抽象化したラベル |
| `session_id` | Claude Codeは環境変数 `CLAUDE_CODE_SESSION_ID`（Bashで読める）。取れなければ `null`。Codexは取れない見込みで `null` |
| `supersedes` | 初版は `[]`。訂正のときは現在の有効版のID |
| `body` | 次の節の4見出しを持つ本文（文字列） |

`layer` の目安は次のとおり（ADR 0063 の観測で使う層。もとは学習モードのruleにあった表を、ADR 0073 でここへ移した）。

| 層 | 判断の例 |
|---|---|
| L4 運用・進化 | 移行手順、切り戻し可能性、観測点、オンコール負荷 |
| L3 システム設計 | 可用性、整合性、性能、コスト、障害の波及範囲 |
| L2 モジュール設計 | 境界の位置、依存の向き、インタフェースの契約 |
| L1 実装 | 型の選択、データ構造、イディオム |

`schema_version`・`kind`・上の全欄・`body` が必須で、欠けても余分でも保存に失敗する（エラーに足りないキーと余分なキーが出る）。
最小の例を次に示す（`id`・`event_id`・`observed_at` は書かない）。

```json
{
  "schema_version": 2,
  "kind": "observation",
  "mode": "overturn",
  "verdict": "valid",
  "work_type": "design",
  "layer": "L2",
  "project": "my-claude-code-settings",
  "session_id": null,
  "supersedes": [],
  "body": "## 本人の発言\n別の案にしたい\n\n## 覆されたAIの案\n案A\n\n## 本人の基準\n戻しやすさ\n\n## AIの穴\n戻し方を見ていなかった"
}
```

## 本文の4見出し

```
## 本人の発言
## 覆されたAIの案
## 本人の基準
## AIの穴
```

当てはまらない見出しの中身は `なし` と書く。発言の引用や業務の固有名は入れず、言い換えにとどめる。
抽象化は `skills/learning-mode/SKILL.md` の「抽象化ルール」に従う。判断に迷ったら書かない。

- 1つの論点が2つの種類に当たるときは、主な種類で1件だけ記録し、もう一方の面は本文に書く
- 同じ論点で何往復しても1件にし、往復の経過は本文に書く

## project の決め方

remoteの持ち主が本人なら repo 名を使う。それ以外は業務として、抽象化したラベルにする。
remoteから判定できなければ、本人に質問して会話を止めることはせず、`"work-project"` 等の汎用ラベルへ自動フォールバックする。

## 保存

```bash
python3 ~/.claude/bin/learning-store.py status      # Codex CLI は ~/.codex/bin/
python3 ~/.claude/bin/learning-store.py record --input /absolute/path/to/abstracted-record.json
```

保存できた根拠は、成功したrecordのpathとIDだけである。失敗したら未保存と明示し、抽象化した記録案を会話に返す。
元の作業repoなどへfallbackしない。手順は `rules/learning-mode.md` の「記録」と同じ。

## critiqued の手がかり

癖らしい振る舞いに気づいたら、指摘する前に次で過去の件数を確かめる。

```bash
python3 ~/.claude/bin/learning-store.py observations --mode critiqued
```

AIから指摘してよいのは、次のどちらかのときだけである。

- 同じ癖が、この session の中で2回目以上見えた
- 上のコマンドで引いた過去のrecordに、同種が1件以上ある

どちらでもない1回目は指摘せず、何も記録しない（critiquedは、指摘されたか本人が自分で認めたときに記録する）。
手がかりは研究ノート `docs/research/2026-11-13-learning-usage-observation.md` の H1〜H4 と「5. 自己評価との突き合わせ」から作った。

- H3: AI のおすすめに理由を書かずに乗る（defer が約10件。研究ノートの評価は「半分ずれ」で、overturn 約35件に対し一部しか支持されない）
- H4: 判断の基準を言葉にできているのに、思い付かないと自己評価する
- 基準を言わずに結論だけ選ぶ、自分で認めたのに次の判断で同じことを繰り返す

## 確かめられないこと

当否の判定は、覆された当事者のAIが行う。迎合して `valid` に寄りうる。
月1回の棚卸し（`observations --mode overturn` / `articulate` で自分の判断基準とAIの穴を振り返る）で見直す。
`verdict` を文脈なしで判定し直す年1回の手順は `learning/README.md` にある。
