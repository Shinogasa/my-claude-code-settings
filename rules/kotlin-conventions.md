---
paths:
  - "**/*.{kt,kts}"
---

# Kotlin の書き方

Kotlin を書く・直すときに守る、言語と主なフレームワークの一般的な慣例。プロジェクトの CLAUDE.md・docs・lint 設定・周りの既存コードとぶつかったら、プロジェクトの規約を優先する。
ライブラリの選び方（エラーの表し方、DI、テストの書き方の様式など）は扱わない。

各項目の出典と理由は、Claude Code では `~/.claude/skills/learning-mode/references/kotlin-conventions.md`、
Codex CLI では `~/.agents/skills/learning-mode/references/kotlin-conventions.md` にある。
コードを書くときに出典は示さない。予想とのずれの補足で示す場面は `skills/learning-mode/SKILL.md` に従う。

## Kotlin

- 関数・変数は lowerCamelCase。`const val` と深く不変なトップレベル・object の `val` は SCREAMING_SNAKE_CASE [K01]
- クラス一つのファイルはクラス名にする。`Util` のような名前のファイルを作らない [K02]
- 変えないものは `val`。変更しないコレクションは `List`・`Set`・`Map` 型で、`listOf()` などで作る [K03]
- オーバーロードより既定引数。同じ型が並ぶ引数と `Boolean` の引数は、意味が文脈から明らかでなければ名前付きで渡す（Java の関数には名前付き引数を使えない） [K04]
- `if`・`when`・`try` は式で使う。二択は `when` ではなく `if` [K05]
- nullable な `Boolean` は `== true` / `== false` で調べる [K06]
- 変換は `filter`・`map` など。`forEach` より `for`。上限を含まない範囲は `0..<n` [K07]
- 連結より文字列テンプレート。`\n` より複数行の文字列と `trimIndent` [K08]
- 安く副作用の無い値はプロパティにする。一つのオブジェクトを扱う関数は拡張関数にし、可視性を狭める [K09]
- `Unit` の戻り値型・セミコロン・単純な変数のテンプレートの波括弧を書かない（メンバーを持つ enum の定数の後のセミコロンは要る） [K10]

## コルーチン

- `GlobalScope` を使わない。寿命を管理するスコープの中で起動し、関数内の並行は `coroutineScope { }` で囲む [K11]
- `runBlocking` は suspend でない関数から suspend の関数を呼ぶほかに手が無いときだけ。suspend 関数やハンドラの中で使わない [K16]
- `CancellationException` を握りつぶさない。捕まえたら投げ直す。`Exception` をまとめて捕まえるときも同じ [K17]

## Ktor

- ルートは `Route` の拡張関数に分けて `routing { }` から呼ぶ [K12]
- アプリは `Application` の拡張関数のモジュールに機能ごとに分け、依存はモジュールの引数で渡す。2.x で設定ファイルから読み込むモジュールは、`Application` 以外の引数に既定値が要る（無いと起動時に失敗する） [K13]
- `EngineMain` で起動するときは、設定を `application.conf` に置き、環境ごとの値は `${ENV}` で環境変数から入れる [K14]

## Kotest

- 既定の SingleInstance では spec 本体の可変の状態がテスト間で共有される。テストごとに作り直す [K15]
