package ktor

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.FunSpec
import io.ktor.server.config.MapApplicationConfig
import io.kotest.matchers.shouldBe
import io.ktor.client.request.get
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import io.ktor.serialization.kotlinx.json.json
import io.ktor.server.application.call
import io.ktor.server.application.install
import io.ktor.server.plugins.contentnegotiation.ContentNegotiation
import io.ktor.server.plugins.statuspages.StatusPages
import io.ktor.server.request.RequestAlreadyConsumedException
import io.ktor.server.request.receive
import io.ktor.server.request.receiveText
import io.ktor.server.response.respond
import io.ktor.server.response.respondText
import io.ktor.server.routing.get
import io.ktor.server.routing.post
import io.ktor.server.routing.routing
import io.ktor.server.testing.testApplication
import kotlinx.serialization.Serializable

class ConflictException(message: String) : IllegalStateException(message)

// StatusPages
class StatusPagesTest : FunSpec({
    test("testApplication の既定では、ハンドラが無い例外はテスト側へ投げ直される") {
        shouldThrow<ConflictException> {
            testApplication {
                routing { get("/") { throw ConflictException("dup") } }
                client.get("/")
            }
        }
    }
    test("ktor.test.throwOnException = false なら、本番と同じく 500 になる") {
        testApplication {
            environment { config = MapApplicationConfig("ktor.test.throwOnException" to "false") }
            routing { get("/") { throw ConflictException("dup") } }
            client.get("/").status shouldBe HttpStatusCode.InternalServerError
        }
    }
    test("親の型のハンドラが、子の型の例外も処理する") {
        testApplication {
            install(StatusPages) {
                exception<IllegalStateException> { call, _ -> call.respond(HttpStatusCode.Conflict) }
            }
            routing { get("/") { throw ConflictException("dup") } }
            client.get("/").status shouldBe HttpStatusCode.Conflict
        }
    }
})

// 本文は一度しか受け取れない
class DoubleReceiveTest : FunSpec({
    test("call.receive を二度呼ぶと RequestAlreadyConsumedException") {
        testApplication {
            routing {
                post("/") {
                    call.receiveText()
                    val second = runCatching { call.receiveText() }.exceptionOrNull()
                    call.respondText(second?.let { it::class.simpleName } ?: "none")
                }
            }
            client.post("/") { setBody("x") }.bodyAsText() shouldBe RequestAlreadyConsumedException::class.simpleName
        }
    }
})

// ContentNegotiation と不正な JSON
@Serializable
data class CreateUser(val name: String)

class ContentNegotiationTest : FunSpec({
    fun postJson(body: String): HttpStatusCode {
        var status = HttpStatusCode.OK
        testApplication {
            install(ContentNegotiation) { json() }
            routing { post("/") { call.respondText(call.receive<CreateUser>().name) } }
            status = client.post("/") { contentType(ContentType.Application.Json); setBody(body) }.status
        }
        return status
    }

    test("正しい JSON は受け取れる") { postJson("""{"name":"a"}""") shouldBe HttpStatusCode.OK }
    test("壊れた JSON は 400 になる") { postJson("""{"name":""") shouldBe HttpStatusCode.BadRequest }
    test("必須のプロパティが欠けても 400 になる") { postJson("""{}""") shouldBe HttpStatusCode.BadRequest }
})

// ルーティングの優先度
class RoutingQualityTest : FunSpec({
    test("定数のパスは、先に宣言したパスパラメータより優先される") {
        testApplication {
            routing {
                get("/users/{id}") { call.respondText("param") }
                get("/users/me") { call.respondText("constant") }
            }
            client.get("/users/me").bodyAsText() shouldBe "constant"
            client.get("/users/42").bodyAsText() shouldBe "param"
        }
    }
})
