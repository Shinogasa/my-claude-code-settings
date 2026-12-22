---
paths:
  - "**/*.go"
---

# Go の書き方

Go を書く・直すときに守る、言語の一般的な慣例。プロジェクトの CLAUDE.md・docs・lint 設定・周りの既存コードとぶつかったら、プロジェクトの規約を優先する。
ライブラリの選び方（エラー・ログ・テストのライブラリなど）は扱わない。

各項目の出典と理由は、Claude Code では `~/.claude/skills/learning-mode/references/go-conventions.md`、
Codex CLI では `~/.agents/skills/learning-mode/references/go-conventions.md` にある。
コードを書くときに出典は示さない。予想とのずれの補足で示す場面は `skills/learning-mode/SKILL.md` に従う。

## 名前

- レシーバ名は型の略語で1〜2文字にし、同じ型で揃える。`this`・`self` にしない [G02]
- 複数語は MixedCaps。定数も `maxLength` のように書き、`MAX_LENGTH` にしない [G05]
- 頭字語は大文字・小文字を揃える（`ServeHTTP`・`appID`） [G06]
- getter に `Get` を付けない（`Owner`。時間がかかるなら `Fetch` など） [G07]
- `util`・`common` のようなパッケージ名を避け、パッケージ名を型名で繰り返さない [G08]

## 制御とエラー

- エラー処理を先に書いて return し、正常系の字下げを浅く保つ。`else` に正常系を書かない [G01]
- エラー文字列は小文字で始め、末尾に句読点を付けない [G09]
- エラーを `_` で捨てない。通常のエラーに panic を使わない [G10]
- エラーの比較は `==` ではなく `errors.Is`、型の取り出しは型アサーションではなく `errors.As` [G21]

## 型と設計

- 同じ型で値レシーバとポインタレシーバを混ぜない。書き換える・Mutex を持つ・大きいならポインタ [G03]
- interface は使う側に置き、実装側は具象型を返す。使う前やモックのためだけに定義しない [G04]
- `context.Context` は第1引数で受け、構造体に持たせない [G11]
- 空のスライスは `var s []T`。nil と区別が要るときだけ `[]T{}` [G12]
- 小さな値（`string`・interface）をポインタで渡さない [G13]
- 同期的な関数を優先し、並行にするかは呼び出し側に任せる [G14]

## 新しい書き方（`go.mod` の `go` 指令がそのバージョン以上のときだけ）

- 1.18: 空の interface は `interface{}` ではなく `any` [G20]
- 1.21: `min`・`max`・`clear` と、`slices`・`maps` パッケージに該当する関数があれば使う [G15]
- 1.22: `for` で `:=` を使って宣言したループ変数には `v := v` を書かない（`=` で既存の変数に代入するループは対象外）。`for i := range n` を使う [G16]
- 1.23: map のキーを並べるときは `slices.Sorted(maps.Keys(m))`。キーが `cmp.Ordered` でなければ `slices.SortedFunc` に比較関数を渡す [G22]
- 1.24: テストの context は `t.Context()`（`t.Cleanup` の関数の中では取り消し済みなので使わない）、ベンチマークは `for b.Loop()` [G17]
- 1.25: goroutine の起動と数えは `wg.Go(func() { ... })` [G18]
- 1.26: `errors.AsType[T](err)`（`T` が error を実装する型のとき。そうでない interface は `errors.As`）と、初期値つきの `new(式)` を使う [G19]
