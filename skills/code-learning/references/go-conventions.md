# Go の規約の根拠（`rules/go-conventions.md` の参照資料）

`rules/go-conventions.md` の各項目について、一次資料の出典・対象のバージョン・理由をまとめる。
AIが Go を書くときに守る書き方の根拠であり、演習用のカタログ（`go-patterns.md`）とは別の資料である。
カタログと違い、この資料は本人に見せてよい。

コード学習では、本人の答えが rule の書き方と違ったときと、本人が理由を尋ねたときにだけ、ここの出典を1つ示す
（`skills/code-learning/SKILL.md` の「フィードバック」）。

- 対象: Go 1.27（業務の環境）。新しい言語機能・API の項目は、プロジェクトの `go.mod` の `go` 指令がそのバージョン以上のときだけ使う
- プロジェクトの規約（CLAUDE.md・docs・lint 設定・周りの既存コード）とぶつかったら、プロジェクトの規約を優先する
- 項目は次の基準で選んだ: 1. 下の一次資料に書かれている 2. AIが書く Go によく現れる 3. ライブラリの選び方に踏み込まない 4. Go 1.27 で成り立つ

## 項目の書式

- 書き方: rule に書いた書き方
- 理由: 一次資料が挙げている理由の要約。出典が理由を挙げていなければ「出典は理由を挙げていない」と書く
- 出典: 一次資料の URL（節のアンカーつき）
- 対象: 成り立つバージョン
- 確認: 「原文」は2026-12-04にページの本文を読んで確かめたもの。「未確認」はまだ読んでいないもの

## 項目

### G01 早期 return
- 書き方: エラー処理を先に書いて return し、正常系の字下げを浅く保つ。`if err != nil { ... } else { 正常系 }` と書かない
- 理由: 正常系を目で追いやすくなる
- 出典: https://go.dev/wiki/CodeReviewComments#indent-error-flow
- 対象: すべてのバージョン
- 確認: 原文

### G02 レシーバの名前
- 書き方: 型の略語で1〜2文字にし（`Client` なら `c`）、同じ型のメソッドすべてで揃える。`this`・`self`・`me` を使わない。使わないレシーバは名前を省く
- 理由: レシーバはただの引数で、どのメソッドにも出てくるので短くてよい。揃っていないと読み手が迷う
- 出典: https://go.dev/wiki/CodeReviewComments#receiver-names 、https://google.github.io/styleguide/go/decisions#receiver-names
- 対象: すべてのバージョン
- 確認: 原文

### G03 レシーバの型
- 書き方: 同じ型のメソッドで値レシーバとポインタレシーバを混ぜない。レシーバを書き換える、`sync.Mutex` を持つ、大きい構造体のときはポインタにする。迷ったらポインタ
- 理由: 値レシーバはコピーなので、書き換えが元に届かず、Mutex もコピーされる
- 出典: https://go.dev/wiki/CodeReviewComments#receiver-type
- 対象: すべてのバージョン
- 確認: 原文

### G04 interface の置き場所
- 書き方: interface は使う側のパッケージに置く。実装する側は具象型（ポインタか構造体）を返す。使う場面ができる前に定義しない。モックのためだけに実装側で定義しない
- 理由: 実装側が具象型を返せば、利用者を壊さずにメソッドを足せる。使い道が無いうちは、必要なメソッドが分からない
- 出典: https://go.dev/wiki/CodeReviewComments#interfaces
- 対象: すべてのバージョン
- 確認: 原文

### G05 MixedCaps
- 書き方: 複数語の名前は MixedCaps か mixedCaps で書き、アンダースコアを使わない。定数も同じで、非公開の定数は `maxLength`（`MAX_LENGTH` や `MaxLength` にしない）
- 理由: 他の言語の慣例とぶつかっても、Go ではこれに従う
- 出典: https://go.dev/wiki/CodeReviewComments#mixed-caps 、https://go.dev/doc/effective_go#mixed-caps 、https://google.github.io/styleguide/go/decisions#constant-names
- 対象: すべてのバージョン
- 確認: 原文

### G06 頭字語
- 書き方: 頭字語は大文字・小文字を揃える。`ServeHTTP`・`appID`・`userURL` と書き、`ServeHttp`・`appId` と書かない
- 理由: 名前の中で頭字語の綴りを一貫させる
- 出典: https://go.dev/wiki/CodeReviewComments#initialisms
- 対象: すべてのバージョン
- 確認: 原文

### G07 getter の名前
- 書き方: getter に `Get` を付けない。フィールド `owner` の getter は `Owner`。時間がかかる・失敗しうる処理なら `Fetch`・`Compute` などを使う
- 理由: 公開・非公開の大文字小文字で、フィールドとメソッドを区別できる
- 出典: https://go.dev/doc/effective_go#Getters 、https://google.github.io/styleguide/go/decisions#getters
- 対象: すべてのバージョン
- 確認: 原文

### G08 パッケージ名と繰り返し
- 書き方: `util`・`common`・`misc`・`types` のような意味の無いパッケージ名を避ける。パッケージ名を型名で繰り返さない（`chubby.ChubbyFile` ではなく `chubby.File`）
- 理由: 呼び出し側は常にパッケージ名を付けて参照する
- 出典: https://go.dev/wiki/CodeReviewComments#package-names
- 対象: すべてのバージョン
- 確認: 原文

### G09 エラー文字列
- 書き方: エラー文字列は小文字で始め（固有名詞・頭字語を除く）、末尾に句読点を付けない
- 理由: エラーは他の文脈の後ろに連結して表示されることが多い。ログはこの対象外
- 出典: https://go.dev/wiki/CodeReviewComments#error-strings
- 対象: すべてのバージョン
- 確認: 原文

### G10 エラーを捨てない・panic しない
- 書き方: エラーを `_` で捨てない。処理するか、返す。通常のエラー処理に panic を使わず、`error` を最後の戻り値で返す
- 理由: 関数が成功したかを確かめないと、後の処理が壊れる
- 出典: https://go.dev/wiki/CodeReviewComments#handle-errors 、https://go.dev/wiki/CodeReviewComments#dont-panic 、https://google.github.io/styleguide/go/decisions#returning-errors
- 対象: すべてのバージョン
- 確認: 原文

### G11 context の渡し方
- 書き方: `context.Context` は関数の第1引数で受ける。構造体のフィールドに持たせない。独自の Context 型を作らない
- 理由: 締め切りとキャンセルを、呼び出しの連鎖に沿って明示的に渡すため
- 出典: https://go.dev/wiki/CodeReviewComments#contexts
- 対象: すべてのバージョン
- 確認: 原文

### G12 空のスライス
- 書き方: 空のスライスは `var t []string` で宣言する。JSON で `[]` を出したいときなど、nil と区別が要るときだけ `[]string{}` にする
- 理由: nil スライスは長さ0として扱え、割り当てが要らない
- 出典: https://go.dev/wiki/CodeReviewComments#declaring-empty-slices
- 対象: すべてのバージョン
- 確認: 原文

### G13 小さな値をポインタで渡さない
- 書き方: 数バイトを節約するためだけにポインタで渡さない。`*string` や `*io.Reader` を引数にしない。大きい構造体はこの対象外
- 理由: 値そのものが固定の大きさで、そのまま渡せる
- 出典: https://go.dev/wiki/CodeReviewComments#pass-values
- 対象: すべてのバージョン
- 確認: 原文

### G14 同期的な関数
- 書き方: 結果を直接返す同期的な関数を優先する。並行にしたいなら、呼び出し側が goroutine で呼ぶ
- 理由: goroutine の寿命が呼び出しの中に閉じ、リークや競合を避けやすく、テストもしやすい
- 出典: https://go.dev/wiki/CodeReviewComments#synchronous-functions
- 対象: すべてのバージョン
- 確認: 原文

### G15 組み込みと標準パッケージ（Go 1.21）
- 書き方: 最小・最大は組み込みの `min`・`max`、map の全削除は `clear` を使う。スライスと map の汎用操作（検索・並べ替え・比較など）は `slices`・`maps` パッケージに該当する関数があれば使う。1.21 の `maps` に `Keys` は無く、1.23 の `maps.Keys` はスライスではなくイテレータを返す
- 理由: 出典は理由を挙げていない。リリースノートは、`slices`・`maps` を要素の型によらず使える汎用の関数として告げている
- 出典: https://go.dev/doc/go1.21#language 、https://go.dev/doc/go1.21#slices 、https://go.dev/doc/go1.21#maps 、https://go.dev/doc/go1.23#iterators （`maps.Keys` はイテレータを返す）
- 対象: Go 1.21 以降
- 確認: 原文

### G16 ループ変数と整数の range（Go 1.22）
- 書き方: `for` が `:=` で宣言したループ変数を、クロージャや goroutine に渡すための `v := v` を書かない。`for _, v = range s` のように `=` で既存の変数に代入するループは、変数がループの外にあるので対象外で、コピーが要る。0 から n-1 までの繰り返しは `for i := range n` と書く
- 理由: Go 1.22 から、ループ変数は繰り返しごとに新しく作られる
- 出典: https://go.dev/doc/go1.22#language
- 対象: Go 1.22 以降
- 確認: 原文

### G17 テストの context とベンチマーク（Go 1.24）
- 書き方: テストで使う context は `t.Context()` で得る（`context.Background()` にしない）。`t.Context()` は `t.Cleanup` に登録した関数が呼ばれる直前に取り消されるので、Cleanup の関数の中では使わない。ベンチマークは `for b.Loop() { ... }` で書く（`for range b.N` にしない）
- 理由: `t.Context()` はテストの終了時にキャンセルされる。`b.Loop()` は準備を1回だけ実行し、ループ本体が最適化で消えるのを防ぐ
- 出典: https://go.dev/doc/go1.24#testingpkgtesting 、https://go.dev/doc/go1.24#new-benchmark-function
- 対象: Go 1.24 以降
- 確認: 原文

### G18 WaitGroup.Go（Go 1.25）
- 書き方: goroutine を起動して数えるときは、`wg.Add(1)` と `go func() { defer wg.Done(); ... }()` の組ではなく `wg.Go(func() { ... })` を使う
- 理由: よく使う起動と数え方の組を、一つの呼び出しで書ける
- 出典: https://go.dev/doc/go1.25#syncpkgsync
- 対象: Go 1.25 以降
- 確認: 原文

### G19 errors.AsType と new の式（Go 1.26）
- 書き方: エラーの型を取り出すときは、変数を宣言して `errors.As` に渡す代わりに `errors.AsType[T](err)` を使う。型パラメータは `E error` なので、`T` は error を実装する型に限る。`interface{ Timeout() bool }` のような error を実装しない interface は、これまでどおり `errors.As` を使う。省略可能な値をポインタで持つフィールドには、補助関数を作らずに `new(式)` で初期値つきの変数を作る
- 理由: `AsType` は型安全で速い。`new` が式を受け取れるようになった
- 出典: https://go.dev/doc/go1.26#errorspkgerrors 、https://go.dev/doc/go1.26#language
- 対象: Go 1.26 以降
- 確認: 原文

### G20 any（Go 1.18）
- 書き方: 空の interface の型は `interface{}` ではなく `any` と書く
- 理由: `any` は空の interface の別名として追加され、`interface{}` の代わりに使える
- 出典: https://go.dev/doc/go1.18#generics
- 対象: Go 1.18 以降
- 確認: 原文

### G21 エラーの比較と取り出し
- 書き方: センチネルエラーとの比較は `err == ErrX` ではなく `errors.Is(err, ErrX)`、エラーの型の取り出しは型アサーションではなく `errors.As`（1.26 以降は G19 の `errors.AsType`）を使う
- 理由: `errors.Is` はラップされたエラーの木もたどるので、`err` が `ErrX` をラップしていても一致する。単純な等値比較より優先するよう書かれている
- 出典: https://pkg.go.dev/errors#Is 、https://pkg.go.dev/errors#As 、https://go.dev/doc/go1.13#error_wrapping
- 対象: Go 1.13 以降
- 確認: 原文

### G22 map のキーを並べる（Go 1.23）
- 書き方: map のキーを並べ替えたスライスが要るときは、キーを集めるループと `sort` を書かずに `slices.Sorted(maps.Keys(m))` を使う。`Sorted` はキーが `cmp.Ordered` のときだけ使えるので、`time.Time` のようなキーは `slices.SortedFunc(maps.Keys(m), 比較関数)` を使う
- 理由: `maps.Keys` はキーのイテレータを返し、`slices.Sorted` はイテレータの値を新しいスライスに集めて並べ替える
- 出典: https://go.dev/doc/go1.23#iterators
- 対象: Go 1.23 以降
- 確認: 原文

## 外した項目

| 話題 | 外した理由 |
|---|---|
| テストの失敗メッセージの書き方（Useful Test Failures） | アサーションのライブラリ（testify など）をどう使うかはプロジェクトが決める（基準3） |
| `log/slog`（Go 1.21） | ログのライブラリの選び方に踏み込む（基準3） |
| エラーのラップ（`%w`）の書き方 | エラーのライブラリ（`cockroachdb/errors` など）をどう使うかはプロジェクトが決める（基準3） |
| generic methods（Go 1.27） | 使うかどうかは API 設計の判断で、一行の規約にできない |
| 変数名の長さ（Variable Names） | スコープとの兼ね合いで決まり、一行の規約にすると誤用しやすい。レシーバの部分は G02 で扱う |
