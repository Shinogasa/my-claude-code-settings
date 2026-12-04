package serialization

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import kotlinx.serialization.MissingFieldException
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

@Serializable
data class Profile(val name: String, val plan: String = "free")

// 既定値と必須プロパティ
class SerializationDefaultsTest : FunSpec({
    test("既定値と同じ値のプロパティは、既定ではエンコードされない") {
        Json.encodeToString(Profile("a")) shouldBe """{"name":"a"}"""
    }
    test("encodeDefaults = true にするとエンコードされる") {
        Json { encodeDefaults = true }.encodeToString(Profile("a")) shouldBe """{"name":"a","plan":"free"}"""
    }
    test("既定値のあるプロパティは欠けていてもよい") {
        Json.decodeFromString<Profile>("""{"name":"a"}""") shouldBe Profile("a", "free")
    }
    test("既定値の無いプロパティが欠けると MissingFieldException") {
        shouldThrow<MissingFieldException> { Json.decodeFromString<Profile>("""{"plan":"pro"}""") }
    }
})

// 未知のキーと null
class SerializationJsonConfigTest : FunSpec({
    test("未知のキーは既定でエラーになる") {
        shouldThrow<SerializationException> { Json.decodeFromString<Profile>("""{"name":"a","age":3}""") }
    }
    test("ignoreUnknownKeys = true なら無視される") {
        Json { ignoreUnknownKeys = true }.decodeFromString<Profile>("""{"name":"a","age":3}""") shouldBe Profile("a")
    }
    test("null でない型に null が来ると、既定値があってもエラーになる") {
        shouldThrow<SerializationException> { Json.decodeFromString<Profile>("""{"name":"a","plan":null}""") }
    }
    test("coerceInputValues = true でも、既定値の無いプロパティへの null はデコードに失敗する") {
        shouldThrow<SerializationException> {
            Json { coerceInputValues = true }.decodeFromString<Profile>("""{"name":null}""")
        }
    }
    test("coerceInputValues = true なら既定値に置き換わる") {
        Json { coerceInputValues = true }.decodeFromString<Profile>("""{"name":"a","plan":null}""") shouldBe Profile("a")
    }
})
