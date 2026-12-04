// Kotlin パターンカタログ（skills/code-learning/references/kotlin-patterns.md）の
// 「確認: 実行」を裏付ける検証テスト。版はカタログの冒頭に書いた版に固定する。
plugins {
    kotlin("jvm") version "2.1.0"
    kotlin("plugin.serialization") version "2.1.0"
}

repositories {
    mavenCentral()
}

val ktor = "2.3.12"

dependencies {
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.10.1")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.10.1")
    testImplementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.5.1")
    testImplementation("io.ktor:ktor-server-core-jvm:$ktor")
    testImplementation("io.ktor:ktor-server-status-pages-jvm:$ktor")
    testImplementation("io.ktor:ktor-server-content-negotiation-jvm:$ktor")
    testImplementation("io.ktor:ktor-serialization-kotlinx-json-jvm:$ktor")
    testImplementation("io.ktor:ktor-server-test-host-jvm:$ktor")
    testImplementation("io.ktor:ktor-client-core-jvm:$ktor")
    testImplementation("io.ktor:ktor-client-mock-jvm:$ktor")
    testImplementation("io.kotest:kotest-runner-junit5:5.9.1")
    testImplementation("io.kotest:kotest-assertions-core:5.9.1")
    testImplementation("io.mockk:mockk:1.14.5")
}

kotlin {
    jvmToolchain(21)
}

tasks.test {
    useJUnitPlatform()
}
