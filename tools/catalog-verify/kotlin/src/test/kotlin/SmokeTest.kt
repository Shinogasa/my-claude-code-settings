import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe

class SmokeTest : FunSpec({
    test("検証用プロジェクトが動く") { (1 + 1) shouldBe 2 }
})
