package coroutines

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.kotest.matchers.shouldNotBe
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.supervisorScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.withContext

// CancellationException を飲み込む catch
class CancellationSwallowTest : FunSpec({
    // 5回の繰り返しのうち、何回分の本体が実行されたかを数える。
    // 仮想時間（runTest）で 150ms 進めてからキャンセルするので、実行環境の負荷に左右されない
    fun runAndCancel(body: suspend () -> Unit): Int {
        var done = 0
        runTest {
            val job = launch {
                repeat(5) {
                    body()
                    done++
                }
            }
            advanceTimeBy(150)
            job.cancel()
            job.join()
        }
        return done
    }

    test("catch (e: Exception) で包むと、キャンセル後も残りの繰り返しが走り切る") {
        runAndCancel {
            try {
                delay(100)
            } catch (e: Exception) {
                // CancellationException もここで捕まる
            }
        } shouldBe 5
    }
    test("runCatching で包んでも同じく走り切る") {
        runAndCancel { runCatching { delay(100) } } shouldBe 5
    }
    test("CancellationException を投げ直すと、キャンセルで止まる") {
        runAndCancel {
            try {
                delay(100)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
            }
        } shouldBe 1
    }
})

// 構造化並行性
class StructuredConcurrencyTest : FunSpec({
    test("coroutineScope では子の失敗が兄弟を取り消し、呼び出し元へ伝わる") {
        var siblingFinished = false
        shouldThrow<IllegalStateException> {
            coroutineScope {
                launch { delay(200); siblingFinished = true }
                launch { delay(50); error("boom") }
            }
        }
        siblingFinished shouldBe false
    }
    test("supervisorScope の launch の子の失敗は await ではなく CoroutineExceptionHandler に渡る") {
        var handled: Throwable? = null
        val handler = CoroutineExceptionHandler { _, e -> handled = e }
        var siblingFinished = false
        supervisorScope {
            launch(handler) { delay(50); error("boom") }
            launch { delay(200); siblingFinished = true }
        }
        (handled is IllegalStateException) shouldBe true
        siblingFinished shouldBe true
    }
    test("supervisorScope では子の失敗が兄弟に及ばない") {
        var siblingFinished = false
        supervisorScope {
            val failing = async { delay(50); error("boom") }
            launch { delay(200); siblingFinished = true }
            runCatching { failing.await() }
        }
        siblingFinished shouldBe true
    }
})

// suspend とスレッド
class DispatcherTest : FunSpec({
    suspend fun blockingWork(): String = Thread.currentThread().name
    suspend fun offloadedWork(): String = withContext(Dispatchers.IO) { Thread.currentThread().name }

    test("suspend を付けただけでは、呼び出し元のスレッドで動く") {
        runBlocking {
            val caller = Thread.currentThread().name
            blockingWork() shouldBe caller
        }
    }
    test("suspend 関数は呼び出し元のディスパッチャで動く（Default の上なら Default のスレッド）") {
        runBlocking(Dispatchers.Default) {
            blockingWork().startsWith("DefaultDispatcher-worker") shouldBe true
        }
    }
    test("withContext(Dispatchers.IO) で別のスレッドへ移る") {
        runBlocking {
            val caller = Thread.currentThread().name
            offloadedWork() shouldNotBe caller
        }
    }
})
