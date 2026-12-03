package ktor

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.ktor.client.HttpClient
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.plugins.ServerResponseException
import io.ktor.client.request.get
import io.ktor.http.HttpStatusCode

// HttpClient の expectSuccess
class ClientExpectSuccessTest : FunSpec({
    val engine = MockEngine { respond("down", HttpStatusCode.InternalServerError) }

    test("既定では 5xx でも例外にならず、status を見ないと失敗に気づかない") {
        HttpClient(engine).use { it.get("http://example.test/").status shouldBe HttpStatusCode.InternalServerError }
    }
    test("expectSuccess = true なら 5xx で ServerResponseException") {
        HttpClient(engine) { expectSuccess = true }.use {
            shouldThrow<ServerResponseException> { it.get("http://example.test/") }
        }
    }
})
