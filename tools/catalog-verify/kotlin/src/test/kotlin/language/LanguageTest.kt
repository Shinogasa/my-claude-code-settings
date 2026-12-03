package language

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.kotest.matchers.types.shouldBeSameInstanceAs

// null 安全と !!
class NullSafetyTest : FunSpec({
    fun lookup(found: Boolean): String? = if (found) "value" else null

    // Kotest では「!」で始まるテスト名は無効化されるので、先頭に置かない
    test("null に !! を使うと NullPointerException を投げる") {
        shouldThrow<NullPointerException> { lookup(false)!!.length }
    }
    test("?. と ?: に置き換えると例外にならず既定値になる") {
        (lookup(false)?.length ?: -1) shouldBe -1
    }
})

// data class の equals と copy
data class Order(val id: Int, val items: MutableList<String>) {
    var note: String = "" // 本体で宣言したプロパティは equals に入らない
}

class DataClassTest : FunSpec({
    test("本体で宣言したプロパティが違っても equals は true") {
        val a = Order(1, mutableListOf()).apply { note = "a" }
        val b = Order(1, mutableListOf()).apply { note = "b" }
        (a == b) shouldBe true
    }
    test("copy は浅いコピーで、可変のリストを共有する") {
        val original = Order(1, mutableListOf("x"))
        val copied = original.copy(id = 2)
        copied.items.add("y")
        original.items shouldBe listOf("x", "y")
        copied.items shouldBeSameInstanceAs original.items
    }
    test("本体で宣言したプロパティは copy に引き継がれず、初期化子の値になる") {
        val original = Order(1, mutableListOf()).apply { note = "keep" }
        original.copy().note shouldBe ""
    }
})

// value class
@JvmInline
value class UserId(val value: Long) {
    init {
        require(value > 0) { "UserId must be positive" }
    }
}

class ValueClassTest : FunSpec({
    test("init の検証は生成のたびに走る") {
        shouldThrow<IllegalArgumentException> { UserId(0) }
    }
    test("等価性は中身の値で決まる") {
        (UserId(1) == UserId(1)) shouldBe true
    }
})

// sealed と when
sealed interface Payment
data object Card : Payment
data object Cash : Payment
data object Point : Payment // 後から足したサブクラス

class SealedWhenTest : FunSpec({
    fun feeWithElse(p: Payment): Int = when (p) {
        Card -> 30
        Cash -> 0
        else -> 0 // else があると、新しいサブクラスを黙って既定値で処理する
    }
    fun feeExhaustive(p: Payment): Int = when (p) {
        Card -> 30
        Cash -> 0
        Point -> 10 // else が無いので、この分岐を書かないとコンパイルが通らない
    }

    test("else 付きの when は、後から足したサブクラスを既定値で処理する") {
        feeWithElse(Point) shouldBe 0
    }
    test("else の無い when はサブクラスごとに分岐を持つ") {
        feeExhaustive(Point) shouldBe 10
    }
})

// スコープ関数の戻り値
class ScopeFunctionsTest : FunSpec({
    test("apply と also はレシーバ自身を返す") {
        val sb = StringBuilder()
        sb.apply { append("a") } shouldBeSameInstanceAs sb
        sb.also { it.append("b") } shouldBeSameInstanceAs sb
    }
    test("let と run はラムダの結果を返す") {
        "abc".let { it.length } shouldBe 3
        "abc".run { length } shouldBe 3
    }
})

// reified
inline fun <reified T> List<Any>.onlyOf(): List<T> = filter { it is T }.map { it as T }

class ReifiedTest : FunSpec({
    test("reified な型引数は実行時の is 判定に使える") {
        listOf<Any>(1, "a", 2L, "b").onlyOf<String>() shouldBe listOf("a", "b")
    }
})
