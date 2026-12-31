# Kotlin パターンカタログ（「読む」の題材と、ずれの補足用）

もとはコード学習の Read（読解）の候補を見つけるための材料だった。コード学習は ADR 0073 で退役し、
今は、「読む」の場面の題材にするほか、ずれを補足するときに Kotlin の定石を示す材料として使う（`../SKILL.md` の「読む」と「本人の一言」）。

対象のバージョン: Kotlin 2.1.0、JVM 21、kotlinx.coroutines 1.10.1、kotlinx.serialization 1.5.1、Ktor 2.3.12、Kotest 5.9.1、MockK 1.14.5。
バージョンを上げたら、`tools/catalog-verify/kotlin/` の検証テストを新しいバージョンで流し直してから記述を直す。

## 選定の基準

次の3つをすべて満たすパターンだけを載せる。項目の数は基準から決まるもので、固定の目標数は無い。

1. 公式の一次資料（kotlinlang.org の言語・標準ライブラリ・コルーチン・シリアライズのドキュメント、
   kotlinx.coroutines と Ktor のソースに付いた KDoc、ktor.io、kotest.io、mockk.io）がそのパターンを扱っている
2. AIが書く Kotlin のコードによく現れる
3. 一部を変えたときの挙動を予測でき、実行で確かめられる

Arrow・Koin・Exposed は載せない（Arrow は 2.x への移行後に扱う。Koin と Exposed は確かめるのに DI コンテナや DB の起動が要る）。
Ktor の設計の推奨（ルーティングの分割、モジュール構成、設定ファイルの構成）は、基準3を満たさないので載せない。
どのパターンがよく現れるか（基準2）は、測った値ではなく判断である。pilot の記録を見て入れ替える。

## 各項目の書き方

- 能力ID: この項目の固定の識別子。ADR 0073 より前の記録の `capability_id` と同じ値
- 検出: コード上の目印
- 変えて確かめる例: 一部を変えると挙動がどう変わるかを、使い捨てのコピーで確かめるときの候補
- 読むときの観点: このパターンのコードを読むとき、ずれを補足するときに見る所
- 検証: 予測を実行で確かめる道具と、このカタログの主張を確かめた検証テスト（`tools/catalog-verify/kotlin/`）
- 出典: 主張の根拠にした一次資料
- 確認: 主張を何で確かめたか。「原文」はページの本文から逐語で引いた文で確かめたもの（2026-12-03 取得。Ktor のページは 3.6.2 のもので、2.3 系の文書は公開されていない）、
  「原文（ソース）」は上のバージョンのライブラリのソースとその KDoc で確かめたもの、「実行」は検証テストで観測したもの（Kotlin 2.1.0、JVM 21、2026-12-03）

「読む」の場面では、「検出」の目印がある1か所を選び、「変えて確かめる例」を実際のコードに当てはめて、変えたら何が起きるかを聞く（`../SKILL.md` の「読む」）。
「変えて確かめる例」は、ずれの補足で挙動の違いを示すときにも使う（例: 「`!!` を `?.` と `?:` に置き換えたら何が起きるか」）。
変更は使い捨てのコピーで行い、production のコードは変えない。

## 言語

### null 安全と `!!`

- 能力ID: `kotlin-null-assertion`
- 検出: `!!`、`lateinit`、Java の API から受け取った値
- 変えて確かめる例: `!!` を `?.` と `?:` に置き換える。null を返す経路を通す入力にする
- 読むときの観点: `!!` は「ここは null にならない」という主張で、外れると NullPointerException になる。null になりうる理由と、既定値・早期 return・例外のどれで扱うべきか
- 検証: Kotest の `shouldThrow<NullPointerException>`。`tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（NullSafetyTest）
- 出典: https://kotlinlang.org/docs/null-safety.html （Not-null assertion operator）
- 確認: 原文（値が null のとき `!!` は NPE になる）。実行

### data class の equals と copy

- 能力ID: `kotlin-data-class-copy`
- 検出: `data class`、`.copy(`、本体（`{ }` の中）で宣言した `var` / `val`
- 変えて確かめる例: 本体のプロパティだけが違う2つを `==` で比べる。`copy` した側の可変のリストに要素を足す
- 読むときの観点: 生成される `equals` / `hashCode` / `toString` が使うのは主コンストラクタのプロパティだけ。`copy` は浅いコピーで、主コンストラクタの可変のコレクションは元と同じ参照を共有する（本体で宣言したプロパティは `copy` に引き継がれず、初期化子で作り直される）
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（DataClassTest）
- 出典: https://kotlinlang.org/docs/data-classes.html （Properties declared in the class body、Copying）
- 確認: 原文（主コンストラクタのプロパティだけを使う、`copy()` は浅いコピー）。実行

### value class

- 能力ID: `kotlin-value-class`
- 検出: `@JvmInline value class`、その `init` ブロック
- 変えて確かめる例: `init` の `require` に引っかかる値で生成する。同じ値の2つを `==` で比べる
- 読むときの観点: `init` の検証は生成のたびに走る。等価性は中身の値で決まり、`===` は使えない。ジェネリクスや nullable として使うと箱に包まれる
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（ValueClassTest）
- 出典: https://kotlinlang.org/docs/inline-classes.html
- 確認: 原文（`init` ブロックを持てる、参照の等価性は禁止、別の型として使うと箱に包まれる）。実行（`init` と `==`。箱に包まれることは実行していない）

### sealed と when の網羅性

- 能力ID: `kotlin-sealed-when`
- 検出: `sealed class` / `sealed interface` を対象にした `when`、その `else` 分岐
- 変えて確かめる例: サブクラスを1つ足す。`else` を消す、または足す
- 読むときの観点: `else` の無い `when` 式はコンパイラが網羅性を確かめるので、既存の分岐（`is` で受ける親の型など）で覆われないサブクラスを足すと、分岐の書き漏れがコンパイルエラーになる。`else` があると、新しいサブクラスはコンパイルエラーにならずに既定の分岐へ入る
- 検証: コンパイルが通るかどうか。`tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（SealedWhenTest）
- 出典: https://kotlinlang.org/docs/sealed-classes.html （Use sealed classes with when expression）
- 確認: 原文（コンパイラが網羅性を確かめる）。実行（`else` が新しいサブクラスを既定の分岐で処理すること）。サブクラスを足したときのコンパイルエラーは原文に明記が無く、実行もしていない

### スコープ関数の戻り値

- 能力ID: `kotlin-scope-function`
- 検出: `.let {`、`.run {`、`.apply {`、`.also {`、`with(`
- 変えて確かめる例: `apply` を `let` に、`also` を `run` に入れ替える
- 読むときの観点: `apply` と `also` はレシーバ自身を返し、`let`・`run`・`with` はラムダの結果を返す。入れ替えると、続く呼び出しや代入の型が変わる
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（ScopeFunctionsTest）
- 出典: https://kotlinlang.org/docs/scope-functions.html （Return value）
- 確認: 原文。実行

### reified な型引数

- 能力ID: `kotlin-reified`
- 検出: `inline fun <reified T>`、`is T`、`T::class`
- 変えて確かめる例: `inline` と `reified` を外す
- 読むときの観点: 型引数は実行時に消えるので、`is T` が使えるのは `inline` 関数の `reified` な型引数だけ。外すとコンパイルが通らない
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/language/LanguageTest.kt`（ReifiedTest）
- 出典: https://kotlinlang.org/docs/inline-functions.html#reified-type-parameters
- 確認: 原文（reified な型引数で `!is` と `as` が使える、inline でない関数は reified を持てない）。実行（`is T` での絞り込み）

## コルーチン

### CancellationException を飲み込む catch

- 能力ID: `kotlin-cancellation-swallow`
- 検出: `suspend` 関数の中の `catch (e: Exception)` / `catch (e: Throwable)`、`runCatching { ... }`
- 変えて確かめる例: 繰り返しの途中で親の Job を `cancel` する。`catch` に `CancellationException` を投げ直す分岐を足す
- 読むときの観点: キャンセルは `CancellationException` として届くので、`Exception` を捕まえると飲み込まれ、キャンセル後も処理が続く。`runCatching` も同じ。投げ直すか、`ensureActive()` で確かめる
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/coroutines/CoroutinesTest.kt`（CancellationSwallowTest）
- 出典: https://kotlinlang.org/docs/exception-handling.html （Cancellation and exceptions）、https://kotlinlang.org/api/core/kotlin-stdlib/kotlin/run-catching.html 、kotlinx.coroutines の `Deferred.await` の KDoc
- 確認: 原文（キャンセルの例外はハンドラに無視される、`runCatching` はあらゆる Throwable を捕まえる）。原文（ソース）（`await` の KDoc が `catch (e: CancellationException)` の後に `ensureActive()` を呼ぶ書き方を示す）。実行（`catch (e: Exception)` と `runCatching` でキャンセル後も残りが走り切ること）。「Exception で捕まえるとキャンセルが壊れる」という直接の記述は、読んだ資料には無かった

### 構造化並行性と supervisorScope

- 能力ID: `kotlin-structured-concurrency`
- 検出: `coroutineScope {`、`supervisorScope {`、`launch` / `async` を並べた箇所
- 変えて確かめる例: `coroutineScope` を `supervisorScope` に入れ替える。子の1つで例外を投げる
- 読むときの観点: 通常のスコープでは、子の失敗が親を取り消し、兄弟も取り消され、例外が呼び出し元へ伝わる。`supervisorScope` では子の失敗が兄弟に及ばない。失敗を扱う場所は子の作り方で違い、`async` の子は `await` した側、`launch` の子は `CoroutineExceptionHandler` で扱う
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/coroutines/CoroutinesTest.kt`（StructuredConcurrencyTest）
- 出典: https://kotlinlang.org/docs/exception-handling.html （Exception propagation、Supervision）
- 確認: 原文（CancellationException 以外の例外で親を取り消す、SupervisorJob の子の失敗は他の子に伝わらない）。実行（`async` の子と、ハンドラを付けた `launch` の子の両方）

### suspend とスレッド

- 能力ID: `kotlin-suspend-thread`
- 検出: ブロッキングする呼び出し（JDBC、`Thread.sleep`、同期の HTTP クライアント）を含む `suspend fun`、`withContext(Dispatchers.IO)`
- 変えて確かめる例: `withContext(Dispatchers.IO)` を外す。外したときに、どのスレッドで動くかを予測する
- 読むときの観点: `suspend` を付けただけでは別のディスパッチャへ移らず、呼び出し元のディスパッチャで動く。中でブロッキングすると、そのディスパッチャのスレッドを塞ぐ。ブロッキングする処理は `Dispatchers.IO` へ移す
- 検証: `Thread.currentThread().name` を比べる。`tools/catalog-verify/kotlin/src/test/kotlin/coroutines/CoroutinesTest.kt`（DispatcherTest）
- 出典: https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-core/kotlinx.coroutines/-dispatchers/-i-o.html 、https://kotlinlang.org/docs/coroutine-context-and-dispatchers.html
- 確認: 原文（`Dispatchers.IO` はブロッキングする IO を共有のスレッドプールへ移すためのもの、`withContext` は文脈を切り替える、コルーチンはあるスレッドで中断して別のスレッドで再開しうる）。実行（中断点の無い `suspend` 関数が、`runBlocking` の上では呼び出し元のスレッドで、`Dispatchers.Default` の上では Default のスレッドで動くこと。読んだ資料に明記は無い）

## kotlinx.serialization

### 既定値と必須のプロパティ

- 能力ID: `kotlin-serialization-defaults`
- 検出: `@Serializable` のクラスで、既定値を持つプロパティと持たないプロパティ、`Json { encodeDefaults = ... }`
- 変えて確かめる例: 既定値を消す、または足す。入力から必須のキーを消す。`encodeDefaults` を切り替える
- 読むときの観点: 既定値と同じ値のプロパティは、既定ではエンコードされない。既定値のあるプロパティは入力に無くてもよく、既定値の無いプロパティが欠けると `MissingFieldException` になる
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/serialization/SerializationTest.kt`（SerializationDefaultsTest）
- 出典: https://kotlinlang.org/docs/serialization-customization-options.html
- 確認: 原文（既定値を持つプロパティは既定で出力されない、既定値のあるプロパティはデコードで省略できる、すべてのプロパティがそろったときだけデコードできる）。実行

### 未知のキーと null

- 能力ID: `kotlin-serialization-unknown-keys`
- 検出: `Json { ignoreUnknownKeys = ...; coerceInputValues = ... }`、外部 API のレスポンスを受けるクラス
- 変えて確かめる例: 入力に知らないキーを足す。null にできないプロパティへ `null` を渡す。設定を切り替える
- 読むときの観点: 未知のキーは既定でエラーになる。null にできないプロパティに `null` が来ると、既定値があってもエラーになる。`coerceInputValues` で既定値に置き換えられるのは既定値があるときだけで、既定値が無ければ欠けたものとして扱われ、デコードは失敗する
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/serialization/SerializationTest.kt`（SerializationJsonConfigTest）
- 出典: https://kotlinlang.org/docs/serialization-json-configuration.html 、https://kotlinlang.org/docs/serialization-customization-options.html
- 確認: 原文（未知のキーは既定でデコードのエラー、`coerceInputValues` は不正な値を欠けたものとして扱う、null にできないプロパティへの null は例外）。実行

## Ktor

### StatusPages と、テストでの未処理の例外

- 能力ID: `kotlin-ktor-status-pages`
- 検出: `install(StatusPages)`、`exception<T> { call, cause -> ... }`、ハンドラで扱っていない例外を投げるルート
- 変えて確かめる例: ハンドラの型を親の型に変える。ハンドラを外して `testApplication` で呼ぶ
- 読むときの観点: `exception<T>` のハンドラは T の子の型の例外も処理する。ハンドラの無い例外は、本番では 500 になるが、`testApplication` の既定ではテスト側へ投げ直される（設定 `ktor.test.throwOnException` を `false` にすると 500 になる）
- 検証: `testApplication`。`tools/catalog-verify/kotlin/src/test/kotlin/ktor/KtorServerTest.kt`（StatusPagesTest）
- 出典: https://ktor.io/docs/server-status-pages.html 、https://ktor.io/docs/server-testing.html 、Ktor 2.3.12 の `TestApplicationEngine` のソース
- 確認: 原文（`exception` ハンドラで例外になった呼び出しを扱う）。原文（ソース）（テストのエンジンが `ktor.test.throwOnException` を見て、投げ直すか 500 を返すかを決める）。実行（テストのエンジンでの投げ直しと、`throwOnException = false` のときの 500、親の型のハンドラ。本番のエンジンでの 500 は実行していない）

### 本文は一度しか受け取れない

- 能力ID: `kotlin-ktor-receive-once`
- 検出: 1つのハンドラの中の複数の `call.receive` / `call.receiveText`、ログ出力のために本文を読むプラグイン
- 変えて確かめる例: `receive` をもう一度呼ぶ。DoubleReceive プラグインを入れる
- 読むときの観点: 2回目の `receive` は `RequestAlreadyConsumedException` になる。複数回読むなら DoubleReceive を入れるか、1回読んだ値を使い回す
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/ktor/KtorServerTest.kt`（DoubleReceiveTest）
- 出典: https://ktor.io/docs/server-double-receive.html 、Ktor 2.3.12 の `ApplicationReceiveFunctions.kt` の KDoc
- 確認: 原文（DoubleReceive で `RequestAlreadyConsumedException` なしに複数回受け取れる）。原文（ソース）（「本文を受け取り済みのときに投げる。たいてい `receive` の二重呼び出しが原因」）。実行

### ContentNegotiation と不正な JSON

- 能力ID: `kotlin-ktor-content-negotiation`
- 検出: `install(ContentNegotiation) { json() }`、`call.receive<T>()`
- 変えて確かめる例: 壊れた JSON や、必須のキーが欠けた JSON を送る
- 読むときの観点: 本文を型へ変換できないと `BadRequestException` になり、400 が返る。500 にはならない。どのメッセージを返すかは StatusPages で決める
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/ktor/KtorServerTest.kt`（ContentNegotiationTest）
- 出典: https://ktor.io/docs/server-serialization.html 、Ktor 2.3.12 の `RequestConverter.kt`
- 確認: 原文（リクエストの Content-Type で変換器を選ぶ）。原文（ソース）（変換に失敗すると `BadRequestException("Failed to convert request body to ...")` を投げる）。実行。ドキュメントのページには失敗時の記述が無い

### ルーティングの優先度

- 能力ID: `kotlin-ktor-routing-priority`
- 検出: パスパラメータ（`{id}`）と定数のパスが同じ位置に並ぶルート
- 変えて確かめる例: ルートの宣言の順番を入れ替える
- 読むときの観点: 宣言の順番ではなく、一致の質（定数 > パラメータ > ワイルドカード）でルートが選ばれる
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/ktor/KtorServerTest.kt`（RoutingQualityTest）
- 出典: https://ktor.io/docs/server-routing.html 、Ktor 2.3.12 の `RouteSelector.kt`
- 確認: 原文（パスパラメータは1つのセグメントに一致する）。原文（ソース）（`qualityConstant = 1.0`、`qualityPathParameter = 0.8`、`qualityWildcard = 0.5`）。実行。ドキュメントのページには優先度の記述が無い

### HttpClient の expectSuccess

- 能力ID: `kotlin-ktor-expect-success`
- 検出: `HttpClient(...)`、`client.get(...)` の戻り値の `status` を見ずに本文を使う箇所
- 変えて確かめる例: 相手が 5xx を返すようにする。`expectSuccess = true` にする
- 読むときの観点: 既定ではステータスコードで検証しないので、4xx・5xx でも例外にならない。`expectSuccess = true` なら 4xx で `ClientRequestException`、5xx で `ServerResponseException` になる
- 検証: `MockEngine`。`tools/catalog-verify/kotlin/src/test/kotlin/ktor/KtorClientTest.kt`（ClientExpectSuccessTest）
- 出典: https://ktor.io/docs/client-response-validation.html 、https://ktor.io/docs/client-testing.html
- 確認: 原文（既定ではステータスコードで検証しない、有効にすると失敗のステータスで例外を投げる）。実行（5xx のみ）

## テスト

### Kotest の分離モード

- 能力ID: `kotlin-kotest-isolation`
- 検出: spec の本体（`FunSpec({ ... })` の中、テストの外）で宣言した可変の値やモック
- 変えて確かめる例: テストの順番を入れ替える。`isolationMode = IsolationMode.InstancePerTest` にする
- 読むときの観点: 既定の `SingleInstance` では、spec のインスタンスを1つ作って全テストを順に走らせるので、本体の状態がテスト間で引き継がれる。テストごとに作り直すか、分離モードを変える
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/testing/TestingTest.kt`（SharedStateTest、IsolatedStateTest）
- 出典: https://kotest.io/docs/framework/isolation-mode.html
- 確認: 原文（既定は `SingleInstance`、インスタンスを1つ作って各テストを順に実行する。ページは 6.2 のもの）。実行（Kotest 5.9.1。`InstancePerTest` も 5.9.1 で実行した。6.x での `InstancePerTest` の扱いは未確認なので、Kotest を上げるときに確かめ直す）

### MockK の strict と relaxed

- 能力ID: `kotlin-mockk-strict-relaxed`
- 検出: `mockk<T>()`、`mockk<T>(relaxed = true)`、`every` / `coEvery`、`verify(exactly = n)`
- 変えて確かめる例: `every` を1つ消す。`relaxed = true` を付ける。`verify` の回数を変える
- 読むときの観点: 既定のモックは strict で、振る舞いを決めていない呼び出しは `MockKException` になる。relaxed は既定値を返すので、決め忘れに気づけない。suspend 関数には `coEvery` / `coVerify` を使う
- 検証: `tools/catalog-verify/kotlin/src/test/kotlin/testing/TestingTest.kt`（MockkTest）
- 出典: https://mockk.io/
- 確認: 原文（既定は strict、relaxed は単純な値を返す、suspend には `coEvery` と `coVerify`、`verify(exactly = 1)` の例）。実行（strict での `MockKException`。例外の型はページに明記が無い）
