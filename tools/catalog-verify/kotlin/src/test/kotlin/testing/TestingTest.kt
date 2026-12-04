package testing

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.IsolationMode
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.mockk.MockKException
import io.mockk.coEvery
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify

// Kotest の分離モード
class SharedStateTest : FunSpec({
    val seen = mutableListOf<String>() // 既定の SingleInstance では、全テストで同じインスタンスを共有する

    test("first") { seen.add("first"); seen.size shouldBe 1 }
    test("second は first の状態を引き継ぐ") { seen.add("second"); seen.size shouldBe 2 }
})

class IsolatedStateTest : FunSpec({
    isolationMode = IsolationMode.InstancePerTest
    val seen = mutableListOf<String>()

    test("first") { seen.add("first"); seen.size shouldBe 1 }
    test("InstancePerTest では second も空から始まる") { seen.add("second"); seen.size shouldBe 1 }
})

// MockK の strict と relaxed
interface PriceRepository {
    fun price(id: Int): Int
    suspend fun fetch(id: Int): Int
}

class MockkTest : FunSpec({
    test("strict なモックは、振る舞いを決めていない呼び出しで MockKException") {
        val repo = mockk<PriceRepository>()
        shouldThrow<MockKException> { repo.price(1) }
    }
    test("relaxed なモックは既定値を返す") {
        mockk<PriceRepository>(relaxed = true).price(1) shouldBe 0
    }
    test("suspend 関数には coEvery を使う") {
        val repo = mockk<PriceRepository>()
        coEvery { repo.fetch(1) } returns 100
        repo.fetch(1) shouldBe 100
    }
    test("verify(exactly = n) は呼び出し回数を確かめる") {
        val repo = mockk<PriceRepository>()
        every { repo.price(any()) } returns 10
        repo.price(1)
        repo.price(2)
        verify(exactly = 2) { repo.price(any()) }
    }
})
