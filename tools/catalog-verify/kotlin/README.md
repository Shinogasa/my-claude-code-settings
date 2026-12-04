# Kotlin パターンカタログの検証テスト

`skills/code-learning/references/kotlin-patterns.md` の「確認: 実行」を裏付けるテスト。
各テストはカタログの項目の主張を1つずつ確かめる。

## 実行

```bash
cd tools/catalog-verify/kotlin
./gradlew test
```

JDK 21 が要る。初回は Maven Central から依存を取得する。`tests/run.sh` からは呼ばない。

## バージョン

Kotlin 2.1.0、kotlinx.coroutines 1.10.1、kotlinx.serialization 1.5.1、Ktor 2.3.12、Kotest 5.9.1、MockK 1.14.5、Gradle 8.9。
バージョンを上げるときは `build.gradle.kts` を変えて流し直し、結果が変わった項目のカタログの記述を直す。
