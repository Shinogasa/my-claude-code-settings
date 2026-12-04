# 各言語の公式資料からベストプラクティスを導入する（設計）

日付: 2026-12-04。backlog「P3: 各言語の公式資料から、ベストプラクティスを導入する」を扱う。
この設計書は実装前に書いた。実装後に分かったことと変えたことは、ADR 0061 と、行末の「（実装後）」の注記に書く。

## 目的と理由

解く問題: AIが書く Go・Kotlin が、ECC 由来の古い規約や誤った規約に引きずられないようにする。そのために、一次資料に基づく規約に置き換える。
学習では、動く答えを成功と認めたうえで、公式の書き方を教える。2つの目的がぶつかったときは、この一文で判断する。

利用者は、次の2つを同時に満たしたい。

1. **AIが書くコード**: AIが Go・Kotlin（Ktor・Kotest を含む）を書くとき、今の公式のベストプラクティスに沿ったコードを出す
2. **利用者の学習**: コード学習の問いと答え合わせが、ベストプラクティスの書き方へ導く形になる。Go は重点学習中である

ECC の言語スキルは古く、誤りもあるので入れていない（ADR 0049）。その代わりに、公式の一次資料から取り込む。
慣例寄りの Go の書き方（早期 return、レシーバの命名、interface の置き場所）は、実行で確かめられないので Read の対象から外した（ADR 0052）。
同じく、Ktor の設計の推奨は Kotlin カタログから外した（ADR 0060）。どちらも、ここで受け取る。

利用者は lint を使う案を退けた。チームの lint にルールを足すには相談が要る。自分の学習のために有効にしても、AIが指摘を読んで直してしまい、利用者の目に入らない。

## 目標

- Go・Kotlin のファイルを扱うとき、AIが守る書き方を短い rule として読み込ませる
- rule の各項目に、一次資料の出典・対象のバージョン・理由を書いた参照資料を対応させる
- コード学習の模範解と ★ Code Delta の差分の示し方を、rule の書き方に合わせる
- ECC 由来の古い規約 `rules/ecc-coding-style.md` を削除する（利用者の判断。2026-12-04）。Go・Kotlin では新しい rule とぶつかり、ほかの言語でも誤りを含む。範囲が Go・Kotlin の外に及ぶことは、利用者が範囲を広げて決めた。理由は「決まった設計」の6
- Codex CLI でも、Go・Kotlin を書く前に rule を読むようにする（実装後: 今回は取りやめ、Codex に合わせて設定を見直すときに扱う。backlog「P3: フックで言語の規約 rule を書く前に差し込むか決める」）

## 目標にしないこと

- チームの lint 設定、業務 repo の CLAUDE.md・docs を変えること。どちらもチームで共有していて、相談が要る
- ライブラリの選び方（Arrow の `Either`、`cockroachdb/errors`、testify、DI など）。プロジェクトが決めることなので、rule では扱わない
- Arrow（2.x へ移行するまで対象外。backlog）、Koin、Exposed
- `skills/coding-standards`・`skills/backend-patterns` の扱い。TS・Node 向けで、Go・Kotlin には効かない。backlog「ECC由来の資産を棚卸しする」で扱う
- 業務の共通ワークスペースへの切り出し（完了時に backlog へ積むか提案する）
- 演習用カタログ（`*-patterns.md`）の項目の追加。役割は変えない

## 失敗とみなすもの（動いていても）

- rule が長くなり、Go のファイルを触るたびに大きなコンテキストを消費する
- rule がプロジェクトの規約とぶつかり、AIがどちらに従うか分からなくなる（ADR 0049 の代替案D が退けた形）
- 出典が毎回出て、利用者が読み飛ばすようになる（利用者の懸念）
- Go 1.21 より前の書き方を、今の書き方として教える（ECC の言語スキルを退けた理由と同じ失敗）
- 参照資料の出典を、確かめていないのに「確認済み」と書く（ADR 0052 の根拠節で起きた言い過ぎ）

## 制約

- **この repo は public。** 業務 repo の名前・パス・コード断片を書かない。バージョンは ADR 0049・0060 に既に出ている範囲で書く
- 対象のバージョンは業務の環境に合わせる。Go 1.27。Kotlin 2.1.0、JVM 21、Ktor 2.3.12、Kotest 5.9.1、kotlinx.coroutines 1.10.1
- Ktor 2.3.x のドキュメントは公開されていない。ktor.io の現行版（3.x）を読み、2.3.12 で違いうる主張は source jar の KDoc か実行で確かめる（ADR 0060 と同じ扱い）
- `paths:` 付きの rule は、Claude Code ではマッチするファイルを読んだときに読み込まれる。`/compact` の後は、次にマッチするファイルを読むまで読み込まれない。Codex CLI は `rules/` を自動では読まない（CLAUDE.md の表）
- `rules/ecc-coding-style.md` は `paths:` で `go`・`kt`・`kts` を含んでいる。Go とぶつかる記述は次のとおり。
  「ALWAYS create new objects, NEVER mutate」「Constants: `UPPER_SNAKE_CASE`」「Variables and functions: `camelCase`」（Go は公開する識別子を MixedCaps で書く）、「No mutation」のチェック項目
- `ecc-coding-style.md` を参照しているのは次の箇所。`tests/test_instruction_graph.py` の `test_code_only_rule_is_path_scoped`（`paths:` で始まることを確かめている）、`README.md` のツリー、`tasks/backlog.md` の「rules を `paths:` で遅延読み込みにするか」。ADR 0040 と `docs/codex-compatibility-audit.md` の表は、その時点の記録なので直さない（監査文書は、すでに削除した `ecc-testing.md` も残している。計画を書くときにAIが提案し、利用者が了承した。2026-12-04）

## 検討した方式

| 方式 | 内容 | 採否 |
|---|---|---|
| A. `paths:` 付き rule だけ | 守る書き方と理由をすべて rule に書く | 採らない。毎回読み込まれるので短くする必要があり、出典と理由を書く余白が無い。学習で根拠を示せない |
| B. skill だけ | `skills/go-best-practices/` を description で発火させる | 採らない。Go を書くときに読まれるかがAIの判断に任され、読まれなくても気づけない（ADR 0050 と同じ失敗の形） |
| **C. 短い rule と、出典つき参照資料に分ける** | rule は守る書き方の箇条書きと参照先だけ。参照資料が出典・バージョン・理由を持つ | **採る（利用者が選んだ）**。AIが書くコードには rule が確実に効き、学習で根拠を示すときは参照資料を使う |

## 決まった設計

### 1. 置き場所はグローバル（この repo）

業務 repo の文書はチームで共有しているので書けない（利用者）。rule の冒頭に次を書く。

- プロジェクトの CLAUDE.md・docs・lint 設定・周りの既存コードの書き方とぶつかったら、プロジェクト側に従う
- この rule が扱うのは言語の一般的な慣例だけで、ライブラリの選び方は扱わない

### 2. 成果物

| パス | 役割 |
|---|---|
| `rules/go-conventions.md` | `paths: **/*.go`。守る書き方を1項目1行で書き、参照資料の節へのリンクを付ける |
| `rules/kotlin-conventions.md` | `paths: **/*.{kt,kts}`。Kotlin・コルーチン・Ktor・Kotest の節に分ける |
| `skills/code-learning/references/go-conventions.md` | rule の各項目の出典 URL、対象のバージョン、理由、確認の種類（原文・実行など） |
| `skills/code-learning/references/kotlin-conventions.md` | 同上 |
| `rules/ecc-coding-style.md` | 削除する。参照している箇所（上の「制約」）も直す。`test_code_only_rule_is_path_scoped` は、対象を新しい rule に置き換える |
| `skills/code-learning/SKILL.md` | 模範解と差分の示し方を rule に合わせる。出典の出し方（下の4）を書く |
| `skills/code-learning/references/go-patterns.md` | 16行目「扱い方は backlog の P3 で決める」を、新しい rule への参照に直す |
| `CLAUDE.md` | 変えない。当初は Codex CLI 向けに「書く前に該当の rule を読む」を足す予定だったが、確認で効かなかったため利用者が取りやめた（実装後。ADR 0061 の決定7）。Write だけで新しいファイルを作る場面で、AI は書く前に rule を読みに行かなかった。代わりに両ホストのフックで書く前に差し込む案を backlog で検討する |
| `docs/adr/0061-*.md` | この設計の決定。ADR 0052（Read から外した慣例の行き先）と ADR 0060 の決定6との関係を書く |
| `tests/` | 契約テスト（下の5） |
| `README.md`・`tasks/backlog.md` | ツリーの更新、P3 項目の削除 |

### 3. 資料の範囲

| 言語 | 一次資料 | 扱い |
|---|---|---|
| Go | Go Code Review Comments（https://go.dev/wiki/CodeReviewComments） | 主な出典 |
| Go | Google Go Style Guide（https://google.github.io/styleguide/go/）の Decisions・Best Practices | 主な出典。Google 社内の事情に依存する項目は除く |
| Go | Effective Go（https://go.dev/doc/effective_go） | 慣例の出典。初期の Go を前提に書かれていて、modules・generics などには触れていない。新しい API の判断には使わない |
| Go | リリースノート 1.21〜1.27（https://go.dev/doc/go1.21 など） | 標準ライブラリの新しい書き方（`slog`、`errors.Join`、`t.Context()`、`b.Loop()`、range over int など）の出典 |
| Kotlin | Coding conventions（https://kotlinlang.org/docs/coding-conventions.html） | 主な出典 |
| Kotlin | kotlinlang.org のコルーチンのページ | 構造化並行性などの出典 |
| Ktor | ktor.io（routing・modules・configuration file） | ルーティングの分割、モジュール構成、設定ファイルの構成 |
| Kotest | kotest.io | spec の書き方。5.9.1 の挙動と違いうる主張は実行で確かめる |

2026-12-04 に、上の URL がすべて HTTP 200 を返すことを確かめた。中身はまだ読んでいない（実装後: 実装で原文を読んで確かめた。参照資料の各項目の「確認」欄）。

項目を選ぶ基準:

1. 上の一次資料に書かれている
2. AIが書く Go・Kotlin によく現れる
3. ライブラリの選び方に踏み込まない（プロジェクトの規約とぶつからない）
4. 対象のバージョンで成り立つ

必ず含める項目: 早期 return（エラー分岐を先に返す）、レシーバの命名、interface を使う側に置くこと（Go）。Ktor のルーティングの分割、モジュール構成、設定ファイルの構成。

必ず含める項目でも、一次資料に書かれていなければ入れない（基準1を優先する）。外した項目と理由は参照資料に書く。

### 4. 学習との両立と、出典の出し方

- AIがコードを書くとき: 出典は出さない。rule に沿って書くだけ
- コード学習の答え合わせ: 本人の答えが rule の書き方と違ったときだけ、★ Code Delta の「最も重要な差分」に書き方の差と出典を1つ添える。根拠の種類は `verified_fact` とする。同じ書き方なら出さない。★ Code Delta に欄は足さない（AIの判断）
- 成功の数え方: 課題の対象の能力を満たしていれば、書き方が rule と違っても独立した成功に数える。書き方の差は上のとおり教え、記録の本文に残す（利用者の決定。2026-12-04）。成功の判定と learning-store の schema は変えない
- 本人が理由を尋ねたとき: 出典を示す
- 模範解と定石は rule の書き方に合わせる。ただし、プロジェクトの規約が違えばそちらに従い、Delta では根拠の種類を `repo_convention` として書く（SKILL の既存の区分）
- 慣例は Read の対象にしない（ADR 0052 のまま）。Write・Modify・Review の中で現れたときに、上の出し方で扱う
- 演習用カタログと参照資料は混ぜない。カタログは採点用で本人に見せない。参照資料は見せてよい

出典を「違ったときだけ」に絞る判断はAIが提案した。利用者が、毎回出すと読み飛ばしそうだと懸念したことを受けた。

### 5. 検証

- 契約テスト: rule が `paths:` で始まること。rule の各項目のリンク先の節が参照資料に実在すること。参照資料の各節に出典 URL と確認の種類があること
- 読み込みの確認（計画の最初の関門）: `paths:` 付きの rule が、Read だけでなく、新しい `.go` ファイルを Write で作るときにも読み込まれるかは未確認。一時ディレクトリに仮の rule と空の Go プロジェクトを置き、本物の `claude -p` に新しい `.go` ファイルを書かせて、rule にしか書いていない目印に従ったかを見る。一度だけ手で確かめ、結果を ADR に書く（AIの判断）。`tests/test_claude_headless.py` は `claude` をスタブにしているので、この確認には使えない。読み込まれないと分かったら、CLAUDE.md の一行を Claude Code にも効く書き方にする（実装後: 仮の rule では判定不能だったので、ユーザー階層で確かめ直した。Write だけのときは書いた後に読み込まれると分かり、CLAUDE.md の一行も効かなかったので、直さずに取りやめ、フックを backlog に積んだ）
- 一次資料の確認: 参照資料の各項目は、原文を読んで確かめる。確かめられなかったものは「未確認」と書く

### 6. `ecc-coding-style.md` を削除する理由

利用者が、削除・一般論だけ残す・Go と Kotlin だけ外す、の3案から削除を選んだ（2026-12-04）。

- 命名の指示（`camelCase`・`UPPER_SNAKE_CASE`）が、`paths:` に入っている言語の半分（Python・Ruby・Rust・shell・Go）で誤っている
- 不変性の言い切りや、ファイル・関数の行数の数字に、一次資料の裏付けが無い
- 一般論（KISS・DRY・早期 return など）は正しい。ただ、Claude の既定の振る舞いに足している効果は測っていない
- 直近30日の会話記録460件のうち76件に本文が入っていた（見出しの grep。サブエージェントの記録を含む）。コンテキストを使っている

失うもの: TS・Python などで、一般論の指示が rule から消える。影響は測っていない。利用者はこれを受け入れて削除を選んだ。ECC 由来のほかの資産は、backlog「ECC由来の資産を棚卸しする」で扱う。

### 7. 作業場所

設計書・ADR・計画・rule・参照資料・削除まで、下書きはすべて worktree のブランチ1本で書き、push する。並列セッションが終わったら本体でそのブランチを checkout し、マージ前に rule が効くことを確かめて仕上げる（利用者決定）

## 決定の出どころ

「AIの提案」「AIの判断」と書いた項目（選定の基準、出典を違ったときだけ出すこと、★ Code Delta に欄を足さないこと、60行の目安、読み込みの確認方法）は、AIが提案した。利用者が2026-12-04にこの設計書を承認したことで決まった。

## 作る人に任せること

- rule の項目の具体的な選定と文面（上の基準と必ず含める項目に従う）。rule 本文の長さは、1ファイル60行程度を目安にする（AIの提案）
- ADR の番号（0061 が空いていればそれを使う）
- 契約テストを新しいファイルにするか、`tests/test_code_learning_contract.py` に足すか
- README のツリーの書き方
