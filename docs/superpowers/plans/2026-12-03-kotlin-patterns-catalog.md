# Kotlin パターンカタログ 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Go 版と同じ基準の Kotlin パターンカタログを作り、カタログ参照と生成時の判定を「カタログがある言語」に広げる。あわせて、利用者が承認した backlog の整理（Go linter 項目の P3 への統合、Arrow 2.x、Kotlin の判定の検証）を行う（設計書「backlog の変更」）。

**Architecture:** 文面（rules / SKILL.md）の条件を変え、`references/kotlin-patterns.md` を足す。主張は `tools/catalog-verify/kotlin/` の Gradle 検証用プロジェクトで実行して確かめ、repo に残してバージョンを上げたときに再検証できるようにする（原則レビュー P07a を受けて利用者が選択、2026-12-03）。判断は ADR 0060、残りは backlog に置く。

**Tech Stack:** Markdown、Python unittest（`tests/test_code_learning_contract.py`）、検証用に Kotlin 2.1.0 / JVM 21 / Gradle 8.9 / Ktor 2.3.12 / Kotest 5.9.1 / MockK 1.14.5

**Spec:** `docs/superpowers/specs/2026-11-24-kotlin-patterns-catalog-design.md`

## Global Constraints

- このrepoは PUBLIC。業務repoの名前・ファイル・コード・出現数を、カタログ・ADR・backlog・テスト・コミットメッセージに書かない。照合用の語の一覧は、追跡されないタスク用ファイル（`tasks/todo/kotlin-patterns-catalog.md` の「非公開メモ」）にだけ置く
- 確認のバージョン: Kotlin 2.1.0、JVM 21（Corretto 21）、Gradle 8.9、Ktor 2.3.12、Kotest 5.9.1、MockK 1.14.5。kotlinx.coroutines と kotlinx.serialization は Ktor 2.3.12 が引き込むバージョン
- 選定の基準は Go 版と同じ3つ（公式の一次資料がある／AIのコードによく現れる／実行で確かめられる）
- 範囲外: Arrow、Koin、Exposed、Ktor の設計の推奨（ルーティングの分割・モジュール構成・設定ファイルの構成）
- 「予測できる変更の例」「採点の観点」は本人に見せない
- 判定の一行と `hooks/code-learning-check.py` は変えない（重点学習中の言語だけのまま）。理由と保留した案は設計書「「カタログがある言語」に広げる範囲」（利用者が選択。Kotlin の作業は当面少なく、検証してから決める）
- 検証用プロジェクトは `tools/catalog-verify/kotlin/` に置く（`skills/` の外。`~/.claude/skills` へリンクされないように）。`build/` と `.gradle/` は追跡しない。`tests/run.sh` からは呼ばない（遅く、ネットワークが要る）
- Kotlin カタログの各項目の「検証」欄は、検証テストのファイル（`tools/catalog-verify/kotlin/src/test/kotlin/...Test.kt`）を名指しし、契約テストがその実在を確かめる
- TDD の段階ごとにコミットする（RED → GREEN）。コミットメッセージに段階と証拠を書く

## Review Focus

1. 業務情報の混入: 差分に業務repoの名前・パス・出現数が無いこと。各タスクのコミット前に、非公開メモの語で `git diff` を grep して空であること
2. バージョン違い: 公式ドキュメントは Ktor 3.x などが中心。2.3.12 と挙動が違いうる主張は、手元のバージョンで実行するか、バージョンを指定した資料で確かめ、できなければ「要約経由」「未確認」と書く
3. 「実行」と書いたのに実行していない: 「確認」欄に実行と書いた主張は、`tools/catalog-verify/kotlin/` にそれを確かめるテストがあり、`./gradlew test` で観測した結果と一致すること。各項目のテストは、期待値を逆にして RED を見てから正しい期待値で GREEN にする
4. Kotlin で判定の一行が要るように読める文面: rules の「判定の一行」の節が重点学習中の領域のままであることを、テストで固定する
5. 範囲外のライブラリの項目が混ざる: Arrow・Koin・Exposed の見出しが無いことをテストで固定する

---

### Task 1: カタログ参照と生成時の判定を「カタログがある言語」に広げる

**Files:**
- Modify: `rules/code-learning.md:19-22`
- Modify: `skills/code-learning/SKILL.md:27-28, 69-70`
- Test: `tests/test_code_learning_contract.py`

**Interfaces:**
- Produces: 文面の目印「カタログがある言語」。Task 4 の ADR が引用する

- [ ] **Step 1: 失敗するテストを書く**

```python
    def test_catalog_and_generation_check_cover_languages_with_catalogs(self):
        # カタログ参照と生成時の判定は重点学習の宣言に結び付けない（ADR 0060）
        router = ROUTER.read_text(encoding="utf-8")
        self.assertIn("重点学習中かどうかにかかわらず", router)
        self.assertNotIn("重点学習中の言語について", router)
        self.assertIn("AIがカタログのある言語のコードを生成したとき", router)
        self.assertNotIn("AIが重点学習中の言語のコードを生成したとき", router)
        # 判定の一行は重点学習中の領域のまま（フックと対応させる）
        self.assertIn("重点学習中の領域のコードを、そのターンで読む・書く・実行したときは", router)
        skill = SKILL.read_text(encoding="utf-8")
        self.assertNotIn("重点学習中の言語にパターンカタログ", skill)
        self.assertNotIn("重点学習中の言語のパターンカタログ", skill)
        self.assertIn("カタログのある言語", skill)
```

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m pytest tests/test_code_learning_contract.py -k catalog_and_generation -q`（pytest が無ければ `uv run --with pytest==9.1.1 pytest ...`）
Expected: FAIL（`重点学習中かどうかにかかわらず` が無い）

- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: 文面を直す**

`rules/code-learning.md` 19行目を「`skills/code-learning/references/` にその言語のパターンカタログ（`<言語>-patterns.md`）がある場合は、重点学習中かどうかにかかわらず、」で始め、22行目を「AIがカタログのある言語のコードを生成したときは、」で始める。`SKILL.md` の2か所も同じく「カタログのある言語」にする。回数の上限は重点学習の宣言で決まる、と一文添える。27行目（判定の一行）は変えない。

- [ ] **Step 5: GREEN を確かめる**

Run: `bash tests/run.sh`
Expected: 全件 PASS

- [ ] **Step 6: コミット（GREEN）**

---

### Task 2: 検証用プロジェクトと、言語・コルーチン・kotlinx.serialization の節

**Files:**
- Create: `skills/code-learning/references/kotlin-patterns.md`
- Create: `tools/catalog-verify/kotlin/`（`settings.gradle.kts`、`build.gradle.kts`、`gradle/wrapper/`、`gradlew`、`.gitignore`、`README.md`、`src/test/kotlin/`）
- Test: `tests/test_code_learning_contract.py`

**Interfaces:**
- Produces: `KOTLIN_CATALOG` 定数と、全カタログに当てはめる契約テスト。Task 3 が節を足すと同じテストが検査する

- [ ] **Step 1: 失敗するテストを書く**

```python
KOTLIN_CATALOG = ROOT / "skills" / "code-learning" / "references" / "kotlin-patterns.md"
CATALOGS = sorted((ROOT / "skills" / "code-learning" / "references").glob("*-patterns.md"))

    def test_kotlin_catalog_exists_with_pinned_versions(self):
        text = KOTLIN_CATALOG.read_text(encoding="utf-8")
        for marker in ("## 選定の基準", "Kotlin 2.1.0", "Ktor 2.3.12", "本人に見せない"):
            with self.subTest(marker=marker):
                self.assertIn(marker, text)
        headings = [l for l in text.splitlines() if l.startswith("#")]
        for excluded in ("Arrow", "Koin", "Exposed"):
            with self.subTest(excluded=excluded):
                self.assertFalse(any(excluded in h for h in headings))

    def test_every_catalog_hides_grading_and_cites_sources(self):
        self.assertGreaterEqual(len(CATALOGS), 2)
        for catalog in CATALOGS:
            text = catalog.read_text(encoding="utf-8")
            with self.subTest(catalog=catalog.name):
                self.assertIn("採点の観点", text)
                self.assertNotIn("問う範囲", text)
            for item in text.split("\n### ")[1:]:
                with self.subTest(catalog=catalog.name, item=item.splitlines()[0]):
                    for field in ("- 検出: ", "- 予測できる変更の例: ", "- 採点の観点: ",
                                  "- 検証: ", "- 出典: ", "- 確認: "):
                        self.assertIn(field, item)
                    self.assertIn("https://", item)

    def test_kotlin_catalog_items_name_existing_verification_tests(self):
        # 「実行」の裏付けを再現できるようにする（原則レビュー P07a）
        text = KOTLIN_CATALOG.read_text(encoding="utf-8")
        for item in text.split("\n### ")[1:]:
            verify = next(l for l in item.splitlines() if l.startswith("- 検証: "))
            paths = re.findall(r"`(tools/catalog-verify/kotlin/[^`]+Test\.kt)`", verify)
            with self.subTest(item=item.splitlines()[0]):
                self.assertTrue(paths)
                for path in paths:
                    self.assertTrue((ROOT / path).is_file(), path)
```

既存の `test_go_catalog_items_cite_primary_sources_and_record_checks` は新しいテストに含まれるので消す。Go 固有の `test_go_catalog_hides_grading_points_and_drops_style_items` は残す。

- [ ] **Step 2: RED を確かめる** — Expected: FAIL（`kotlin-patterns.md` が無い）
- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: 検証用プロジェクトを作る**

`tools/catalog-verify/kotlin/` に Gradle 8.9 の wrapper（業務repoの wrapper をコピーしてよい。業務repo側は変えない）、`settings.gradle.kts`、`build.gradle.kts`（`kotlin("jvm") version "2.1.0"`、`kotlin("plugin.serialization") version "2.1.0"`、`jvmToolchain(21)`、依存: `ktor-server-test-host` / `ktor-server-status-pages` / `ktor-server-content-negotiation` / `ktor-serialization-kotlinx-json` / `ktor-client-mock` 2.3.12、`kotest-runner-junit5` / `kotest-assertions-core` 5.9.1、`mockk` 1.14.5）。coroutines と serialization のバージョンは、業務repoで `./gradlew dependencies --configuration runtimeClasspath` を実行して読み、同じバージョンに固定する（出力は scratchpad に置き、repo に入れない）。`.gitignore` に `build/` と `.gradle/` を書き、`README.md` に実行方法（`./gradlew test`）と固定したバージョンを書く。

Run: `./gradlew test`
Expected: BUILD SUCCESSFUL（空のテストで）

- [ ] **Step 5: 冒頭（目的・選定の基準・各項目の書き方）と、言語・コルーチン・kotlinx.serialization の節を書く**

冒頭は Go 版の構成に合わせる。「確認」の凡例は「原文」「要約経由」「実行（Kotlin 2.1.0、JVM 21、<日付>）」。候補は設計書の「範囲と項目の候補」。項目ごとに、検証用プロジェクトに Kotest のテストを1つ以上書く。期待値を逆にして RED を見てから正しい期待値で GREEN にし、観測してから「確認」を書く。「検証」欄にテストのファイルパスを書く。基準を満たさない候補は落とし、落とした理由をタスク用ファイルに1行書く。

- [ ] **Step 6: GREEN を確かめる**

Run: `bash tests/run.sh` と `tools/catalog-verify/kotlin` で `./gradlew test`
Expected: どちらも PASS

- [ ] **Step 7: 業務情報の混入を確かめる** — 非公開メモの語で `git diff --cached` を grep して空
- [ ] **Step 8: コミット（GREEN）**

---

### Task 3: Ktor とテスト（Kotest・MockK）の節

**Files:**
- Modify: `skills/code-learning/references/kotlin-patterns.md`
- Modify: `tools/catalog-verify/kotlin/src/test/kotlin/`

**Interfaces:**
- Consumes: Task 2 の契約テスト（追加の節も同じ検査を受ける）

- [ ] **Step 1: Ktor の節を書く**

候補: StatusPages の例外とステータスの対応、`call.receive` の二重呼び出し、ContentNegotiation に不正な JSON が来たときの応答、ルーティングのマッチ、プラグインの適用範囲、HttpClient のタイムアウトと `close`。検証は `testApplication` と `MockEngine` で 2.3.12 を実行する。出典は ktor.io。3.x の文書しか見つからない主張は「確認」にバージョンを書き分ける。

- [ ] **Step 2: テストの節を書く**

候補: Kotest の `shouldBe` とデータクラスの比較、MockK の `every` と `coEvery`、`relaxed`、`verify` の呼び出し回数。出典は kotest.io、mockk.io。

- [ ] **Step 3: 確かめる** — `bash tests/run.sh` と `./gradlew test` がどちらも PASS
- [ ] **Step 4: 業務情報の混入を確かめる** — Task 2 Step 7 と同じ
- [ ] **Step 5: コミット**

---

### Task 4: ADR 0060、Go カタログの一文、backlog

**Files:**
- Create: `docs/adr/0060-pattern-catalog-for-any-language.md`
- Modify: `docs/adr/README.md`（一覧に1行）
- Modify: `skills/code-learning/references/go-patterns.md:16`
- Modify: `tasks/backlog.md`
- Test: `tests/test_code_learning_contract.py`

- [ ] **Step 1: 失敗するテストを書く**

```python
    def test_go_catalog_points_style_items_to_rules_not_linter(self):
        text = GO_CATALOG.read_text(encoding="utf-8")
        self.assertNotIn("linter の指摘で扱う", text)
        self.assertIn("P3", text)
```

- [ ] **Step 2: RED を確かめてコミット**

- [ ] **Step 3: `go-patterns.md` 16行目を直す**

「慣例寄りの書き方は基準3を満たさないので載せない。backlog の P3 で、`paths:` を付けた rule として扱う。」の趣旨にする。

- [ ] **Step 4: ADR 0060 を書く**

書式は `docs/adr/README.md` に従う。内容は設計書の「方式」の3つの表（採用・却下・保留とその理由）、Arrow・Koin・Exposed を外した理由、Read の record を言語ごとに数えること。ADR 0052 を部分的に変える関係（カタログ参照の条件、linter で扱うとした一文）を相互に書く。ADR 0052 本文は書き換えない。

- [ ] **Step 5: backlog を直す**

- 「Readの回数枠を見直す」: 着手条件を「言語ごとに、mode=read の record が5件たまったとき」に直し、「2026-11-24 時点で 0 件」を書き添える
- 「慣例寄りの Go の書き方を linter で覚える」: 消して、P3 に統合する
- P3: 着手時期「Kotlin パターンカタログのタスクの直後」。対象に Ktor の設計の推奨を足す。Go の慣例は lint ではなく `paths:` で `**/*.go` を指定した rule で入れる案、チームで lint のルールを増やすかは品質の話として別に扱うことを書く
- 追加: 「Kotlin でコード学習が判定されているか」。Kotlin を扱ったセッションが3つたまった時点で会話記録を数える。0件ならフックを広げる。2026-12-24 に3つに届いていなければ「検査できなかった」として期日を延ばす
- 追加: Arrow 2.x の項目。着手条件は業務コードが 2.x へ移行した後。プロジェクト名は書かない

- [ ] **Step 6: GREEN を確かめる** — `bash tests/run.sh` 全件 PASS
- [ ] **Step 7: 業務情報の混入を確かめる**
- [ ] **Step 8: コミット（GREEN）**

---

### Task 5: 仕上げ

- [ ] **Step 1:** `git fetch && git rebase origin/main`。ADR 番号が衝突したら次の空き番号へ振り直す
- [ ] **Step 2:** `bash tests/run.sh` 全件 PASS
- [ ] **Step 3:** 全体の差分を非公開メモの語で grep して空
- [ ] **Step 4:** push して PR を作る（ローカルマージしない）。PR 本文に「確かめていないこと」を書く
