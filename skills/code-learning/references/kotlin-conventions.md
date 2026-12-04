# Kotlin の規約の根拠（`rules/kotlin-conventions.md` の参照資料）

`rules/kotlin-conventions.md` の各項目について、一次資料の出典・対象のバージョン・理由をまとめる。
AIが Kotlin を書くときに守る書き方の根拠であり、演習用のカタログ（`kotlin-patterns.md`）とは別の資料である。
カタログと違い、この資料は本人に見せてよい。

コード学習では、本人の答えが rule の書き方と違ったときと、本人が理由を尋ねたときにだけ、ここの出典を1つ示す
（`skills/code-learning/SKILL.md` の「フィードバック」）。

- 対象: Kotlin 2.1.0、JVM 21、kotlinx.coroutines 1.10.1、Ktor 2.3.12、Kotest 5.9.1（業務の環境）
- プロジェクトの規約（CLAUDE.md・docs・lint 設定・周りの既存コード）とぶつかったら、プロジェクトの規約を優先する
- 項目は次の基準で選んだ: 1. 下の一次資料に書かれている 2. AIが書く Kotlin によく現れる 3. ライブラリの選び方に踏み込まない 4. 上のバージョンで成り立つ
- Ktor 2.3.x のドキュメントは公開されていない（ADR 0060）。Ktor の項目は ktor.io の現行版（3.x）を読んだもので、2.3.12 で同じかは項目ごとに「確認」に書く

## 項目の書式

- 書き方: rule に書いた書き方
- 理由: 一次資料が挙げている理由の要約。出典が理由を挙げていなければ「出典は理由を挙げていない」と書く
- 出典: 一次資料の URL（節のアンカーつき）
- 対象: 成り立つバージョン
- 確認: 「原文」は2026-12-04にページの本文を読んで確かめたもの。「未確認」はまだ確かめていないもの

## Kotlin

### K01 名前
- 書き方: 関数・プロパティ・ローカル変数は lowerCamelCase。`const val` と、深く不変なデータを持つトップレベル・object の `val` は SCREAMING_SNAKE_CASE。振る舞いや可変のデータを持つものは lowerCamelCase
- 理由: 定数とそれ以外を名前で見分けられる
- 出典: https://kotlinlang.org/docs/coding-conventions.html#function-names 、https://kotlinlang.org/docs/coding-conventions.html#property-names
- 対象: Kotlin 2.1.0
- 確認: 原文

### K02 ファイル名
- 書き方: クラスを一つだけ持つファイルはクラス名と同じ名前にする。複数の宣言を持つファイルは中身を表す UpperCamelCase の名前にし、`Util` のような意味の無い語を使わない
- 理由: ファイル名から中身が分かる
- 出典: https://kotlinlang.org/docs/coding-conventions.html#source-file-names
- 対象: Kotlin 2.1.0
- 確認: 原文

### K03 不変を優先する
- 書き方: 初期化後に変えないものは `var` ではなく `val`。変更しないコレクションは `List`・`Set`・`Map` 型で宣言し、`listOf()` などで作る（`arrayListOf()`・`HashSet` を型に出さない）
- 理由: 変更されないことが型から分かる
- 出典: https://kotlinlang.org/docs/coding-conventions.html#immutability
- 対象: Kotlin 2.1.0
- 確認: 原文

### K04 既定引数と名前付き引数
- 書き方: オーバーロードを並べず、既定値つきの引数で書く。同じ基本型の引数が複数あるときと `Boolean` の引数には、すべての引数の意味が文脈から明らかでなければ、名前付き引数を使う。JVM で Java の関数を呼ぶときは名前付き引数を使えない（https://kotlinlang.org/docs/functions.html#named-arguments）
- 理由: 呼び出し側で引数の意味を取り違えない
- 出典: https://kotlinlang.org/docs/coding-conventions.html#default-parameter-values 、https://kotlinlang.org/docs/coding-conventions.html#named-arguments
- 対象: Kotlin 2.1.0
- 確認: 原文

### K05 式としての if・when・try
- 書き方: `if`・`when`・`try` は式の形で使う（`return if (x) a else b`）。二択には `when` ではなく `if` を使う
- 理由: 出典は理由を挙げていない。式の形のほうが好ましい（preferable）とだけ書いている
- 出典: https://kotlinlang.org/docs/coding-conventions.html#conditional-statements 、https://kotlinlang.org/docs/coding-conventions.html#if-versus-when
- 対象: Kotlin 2.1.0
- 確認: 原文

### K06 nullable な Boolean
- 書き方: nullable な `Boolean` は `if (value == true)` か `if (value == false)` で調べる
- 理由: null の場合の扱いが読み手に明確になる
- 出典: https://kotlinlang.org/docs/coding-conventions.html#nullable-boolean-values-in-conditions
- 対象: Kotlin 2.1.0
- 確認: 原文

### K07 ループ
- 書き方: 変換・絞り込みは `filter`・`map` などの高階関数で書く。ただし `forEach` より通常の `for` を使う（nullable な受け手や長い呼び出しの連鎖の中は除く）。上限を含まない範囲は `0..<n` と書く（`0..n - 1` にしない）
- 理由: 意図が読みやすい。複雑な連鎖とループで迷うときは、処理のコストも考える
- 出典: https://kotlinlang.org/docs/coding-conventions.html#loops 、https://kotlinlang.org/docs/coding-conventions.html#loops-on-ranges
- 対象: Kotlin 2.1.0
- 確認: 原文

### K08 文字列
- 書き方: 連結ではなく文字列テンプレートを使う。`\n` を埋め込まず、複数行の文字列と `trimIndent`・`trimMargin` を使う
- 理由: 出典は理由を挙げていない。「〜を優先する（Prefer）」とだけ書いている
- 出典: https://kotlinlang.org/docs/coding-conventions.html#strings
- 対象: Kotlin 2.1.0
- 確認: 原文

### K09 関数とプロパティ・拡張関数
- 書き方: 例外を投げず、計算が軽く、状態が変わらなければ同じ値を返すものは、引数なしの関数ではなく読み取り専用のプロパティにする。主に一つのオブジェクトを扱う関数は拡張関数にし、可視性をできるだけ狭める
- 理由: プロパティは「安く、副作用が無い」ことを示す。拡張関数の公開範囲を絞ると API が汚れない
- 出典: https://kotlinlang.org/docs/coding-conventions.html#functions-vs-properties 、https://kotlinlang.org/docs/coding-conventions.html#extension-functions
- 対象: Kotlin 2.1.0
- 確認: 原文

### K10 冗長な書き方を省く
- 書き方: `Unit` の戻り値型を書かない。セミコロンを書かない。ただし、メンバーを持つ enum では、定数とメンバーの間のセミコロンが要る（https://kotlinlang.org/docs/enum-classes.html）。単純な変数のテンプレートに波括弧を付けない（`"$name"`）
- 理由: 言語が省略を許している構文は省く
- 出典: https://kotlinlang.org/docs/coding-conventions.html#avoid-redundant-constructs
- 対象: Kotlin 2.1.0
- 確認: 原文

## コルーチン

### K11 構造化並行性
- 書き方: コルーチンは寿命を管理する `CoroutineScope` の中で起動する。`GlobalScope` を使わない。関数の中で並行に動かすときは `coroutineScope { }` で囲み、子が終わるまで待つ
- 理由: 親は子の完了を待ち、親が失敗・キャンセルされると子も再帰的にキャンセルされる。キャンセルとエラー処理が予測できる
- 出典: https://kotlinlang.org/docs/coroutines-basics.html#coroutine-scope-and-structured-concurrency 、https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-core/kotlinx.coroutines/-global-scope/ （`GlobalScope` は delicate API で、構造化並行性の利点を失う）
- 対象: kotlinx.coroutines 1.10.1
- 確認: 原文

### K16 runBlocking を使う場面
- 書き方: `runBlocking` は、suspend でない関数から suspend の関数を呼ぶほかに手が無いとき（変えられない外部の interface の実装など）だけ使う。suspend 関数・コルーチン・Ktor のハンドラの中では使わない
- 理由: `runBlocking` は、起動したコルーチンが終わるまで今のスレッドを止める
- 出典: https://kotlinlang.org/docs/coroutines-basics.html#runblocking
- 対象: kotlinx.coroutines 1.10.1
- 確認: 原文。ハンドラの中で使わないことは、スレッドを止めるという原文の説明からの帰結で、原文に直接は書かれていない

### K17 CancellationException を握りつぶさない
- 書き方: `CancellationException` を捕まえたら、処理の後に投げ直す。`catch (e: Exception)` は `CancellationException` も捕まえるので、同じように投げ直すか、先に分けて投げ直す
- 理由: 捕まえたままにすると、取り消しが親子のコルーチンへ正しく伝わらなくなる
- 出典: https://kotlinlang.org/docs/coroutines-cancellation.html#cancel-coroutines
- 対象: kotlinx.coroutines 1.10.1
- 確認: 原文。`Exception` をまとめて捕まえる場合は、`CancellationException` が `Exception` の下位の型であることからの帰結

## Ktor

### K12 ルーティングの分割
- 書き方: ルートは `Route` の拡張関数に分け、`routing { }` からそれを呼ぶ。一つの `routing` ブロックにすべてのルートを書かない
- 理由: 一つの関数に全ルートが集まる散らかりを避ける
- 出典: https://ktor.io/docs/server-routing.html#route_extension_function
- 対象: Ktor 2.3.12（読んだのは ktor.io 3.x の文書）
- 確認: 原文（ktor.io 3.x）。2.3.12 で同じ書き方ができるかは未確認

### K13 モジュール構成
- 書き方: アプリは `Application` の拡張関数（モジュール）に分け、機能ごとにルート・サービス・DTO をまとめる。依存はモジュールの引数で渡し、モジュールの中で作らない。ただし 2.x で設定ファイルの `ktor.application.modules` から読み込むモジュールは、`Application`・`ApplicationEnvironment` 以外の引数に既定値が要る。既定値の無い引数は "is not supported" で起動時に失敗する
- 理由: モジュールの境界で依存を差し替えられ、テストしやすい
- 出典: https://ktor.io/docs/server-modules.html#defining-a-module 、https://ktor.io/docs/server-modules.html#passing-dependencies-through-parameters 、https://ktor.io/docs/server-application-structure.html#feature_modules
- 対象: Ktor 2.3.12（読んだのは ktor.io 3.x の文書）
- 確認: 原文（ktor.io 3.x）。設定ファイルから読み込むモジュールの引数の制限は、原文（source jar）で確かめた（ktor-server-host-common-jvm 2.3.12 の `CallableUtils.kt`）。それ以外が 2.3.12 で同じかは未確認

### K14 設定ファイル
- 書き方: `EngineMain` で起動するときは、設定を `resources` の `application.conf`（HOCON）に置き、読み込むモジュールを `ktor.application.modules` に書く。環境ごとに変わる値は `${ENV}` で環境変数から入れ、コードに書かない
- 理由: 起動時に設定が自動で読み込まれ、環境ごとの値をコードから外せる
- 出典: https://ktor.io/docs/server-configuration-file.html#configuration-file-overview 、https://ktor.io/docs/server-configuration-file.html#environment-variables
- 対象: Ktor 2.3.12（読んだのは ktor.io 3.x の文書）
- 確認: 原文（ktor.io 3.x）。2.3.12 で同じ書き方ができるかは未確認

## Kotest

### K15 分離モードと共有状態
- 書き方: Kotest 5.9 の既定の分離モードは SingleInstance で、spec の本体に置いた可変の状態はテスト間で共有される。テストごとに初期化が要る状態は、spec の本体に直接置かず、テストの中か lifecycle hook で作り直す
- 理由: spec のインスタンスは一つだけ作られ、すべてのテストがそれを使う
- 出典: https://kotest.io/docs/5.9.x/framework/isolation-mode.html
- 対象: Kotest 5.9.1（5.9.x の文書。6.x では InstancePerRoot が足され、選択肢が変わる）
- 確認: 原文

## 外した項目

| 話題 | 外した理由 |
|---|---|
| Kotest の spec の書き方（`DescribeSpec`・`FunSpec` など） | どの書き方にするかはプロジェクトが決める（基準3） |
| Ktor の DI プラグイン、設定のデータクラスへの読み込み | ktor.io 3.x の機能で、Ktor 2.3.12 にあるか確かめていない（基準4） |
| when のガード条件 | Kotlin 2.1.0 ではプレビュー機能で、コンパイラの指定が要る（基準4） |
| スコープ関数（`let`・`apply` など）の使い分け | 規約のページは別のページへ案内するだけで、一行の規約にできない |
| エラーの表し方（`Result`・Arrow の `Either`・例外） | ライブラリの選び方に踏み込む（基準3） |
