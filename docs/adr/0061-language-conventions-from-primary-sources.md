---
adr: 61
date: 2026-12-04
status: accepted
---

# 言語の規約を、一次資料に基づく短い rule と出典つき参照資料に分けて入れる

## 背景

解く問題: AIが書く Go・Kotlin が、ECC 由来の古い規約や誤った規約に引きずられないようにする。そのために、一次資料に基づく規約に置き換える。
学習では、動く答えを成功と認めたうえで、公式の書き方を教える。

ECC の言語スキルは古く、誤りもあるので入れていない（ADR 0049）。慣例寄りの Go の書き方（早期 return、レシーバの命名、interface の置き場所）は、
実行で確かめられないので Read の対象から外した（ADR 0052）。Ktor の設計の推奨も Kotlin カタログから外した（ADR 0060 の決定4・6）。
この ADR は、それらの行き先を決める。

利用者は lint を使う案を退けた。チームの lint にルールを足すには相談が要る。自分の学習のために有効にしても、AIが指摘を読んで直してしまい、
利用者の目に入らない。業務 repo の CLAUDE.md・docs もチームの共通ワークスペースで Git 管理していて、相談なしには書けない。

一方で、ECC 由来の `rules/ecc-coding-style.md` が `paths:` で Go・Kotlin・Python・shell などに読み込まれていた。読み直すと次のとおりだった。

- 命名の指示（`camelCase`・`UPPER_SNAKE_CASE`）が、対象言語の半分（Python・Ruby・Rust・shell・Go）で誤っている
- 不変性の言い切り（「NEVER mutate」）と、ファイル・関数の行数の数字に、一次資料の裏付けが無い
- 一般論（KISS・DRY・早期 return など）は正しいが、Claude の既定の振る舞いに足している効果は測っていない
- 直近30日の会話記録460件のうち76件に本文が入っていた（見出しの grep。サブエージェントの記録を含む）

設計書は `docs/superpowers/specs/2026-12-04-language-conventions-design.md`、計画は `docs/superpowers/plans/2026-12-04-language-conventions.md`。

## 決定

1. **短い rule と出典つき参照資料に分ける。** `rules/go-conventions.md`（`paths: **/*.go`）と `rules/kotlin-conventions.md`（`paths: **/*.{kt,kts}`）は、守る書き方を1項目1行で並べ、項目ID（`G01`・`K01` など）を付ける。
   出典・対象のバージョン・理由・確認の種類は、`skills/code-learning/references/go-conventions.md`・`kotlin-conventions.md` に項目IDごとに書く。対応は契約テスト（`tests/test_language_conventions_contract.py`）で固定する
2. **置き場所はグローバル（この repo）。** rule の冒頭に「プロジェクトの規約を優先する」と書き、言語の一般的な慣例だけを扱う。ライブラリの選び方（エラー・ログ・テストのライブラリ、DI、Arrow など）は扱わない
3. **項目は次の基準で選ぶ。** 1. 一次資料に書かれている 2. AIが書くコードによく現れる 3. ライブラリの選び方に踏み込まない 4. 業務の環境のバージョンで成り立つ（Go 1.27、Kotlin 2.1.0、Ktor 2.3.12、Kotest 5.9.1、kotlinx.coroutines 1.10.1）。
   必ず扱うと決めた話題でも、基準1を満たさなければ入れず、参照資料の「外した項目」に理由を書く。AIが選んだ Go 19項目・Kotlin 15項目に、最終レビューの指摘で利用者が5項目を足し、Go 22項目・Kotlin 17項目になった（下の「結果」）
4. **出典は違ったときだけ示す。** AIがコードを書くときは出典を出さない。コード学習では、本人の答えが rule の書き方と違ったときだけ、★ Code Delta の「最も重要な差分」に書き方の差と出典を1つ添える（根拠は `verified_fact`）。本人が理由を尋ねたときも示す。
   毎回出すと読み手の目が滑り、差分の要点が伝わらなくなる、という利用者の懸念による。学習効果のための選択で、出力やコンテキストを減らすためではない
5. **動く答えは成功に数える。** 課題の対象の能力を満たしていれば、書き方が rule と違っても独立した成功に数える。書き方の差は上のとおり教える。成功の判定と learning-store の schema は変えない
6. **`rules/ecc-coding-style.md` を削除する。** 一般論だけ残す案と、Go・Kotlin だけ外す案も比べた（下の代替案）
7. **CLAUDE.md には、規約 rule を読む指示を書かない。** CLAUDE.md は `~/.codex/AGENTS.md` としても配られ、両ホストで常に読み込まれる。
   書く前に読ませる一行を両ホスト向けに入れて確かめたが、Claude Code では Write だけのときに効かなかった（下の「根拠」）。Codex で読ませる方法は、Codex に合わせて設定を見直すときに決める（backlog）

この ADR は ADR 0052 の「結果」にある「linter の指摘に任せる」と、ADR 0060 の決定6が P3 に回した論点を受ける。

目的（AIの書くコードと学習の両方）、置き場所、方式（1）、5、6、作業場所は、利用者が決めた。
3 の基準、4、★ Code Delta に欄を足さないこと、rule を60行程度に収めること、読み込みの確認方法はAIが提案し、利用者が2026-12-04に設計書を承認して決まった。
7 は、利用者が2026-12-04に決めた。最初はAIが、計画の関門（`paths:` の読み込みの確認）が判定不能だったときのフォールバックとして、CLAUDE.md に一行を入れていた。
ユーザー階層での確認でその一行が効かなかったと分かり、利用者は CLAUDE.md を肥大させないために、Codex 向けの一行も残さず消すことを選んだ。

## 検討した代替案

### `paths:` 付き rule だけで入れる

守る書き方と理由をすべて rule に書く。rule はマッチするたびに読み込まれるので短くする必要があり、出典と理由を書く余白が無い。学習で根拠を示せない。採らない。

### skill だけで入れる

`skills/go-best-practices/` を description で発火させる。両ホストに配れて長く書けるが、Go を書くときに読まれるかがAIの判断に任され、読まれなくても気づけない（ADR 0050 と同じ失敗の形）。採らない。

### lint のルールで覚える

revive の `indent-error-flow`・`receiver-naming` などを有効にする。チームとの相談が要り、自分のために有効にしても AIが指摘を直してしまう（背景）。採らない。チームで lint を増やすかは、品質の話として別に相談する。

### 業務 repo の CLAUDE.md・docs に書く

プロジェクトの規約と同じ場所に置けば優先順位も一緒に書けるが、チームの共通ワークスペースなので相談なしには書けない。採らない。

### `ecc-coding-style.md` を残す（2案）

一般論だけ残して誤りを削る案は、残す部分の効果を示す手段が無く、一次資料に基づくものだけを入れる方針（ADR 0049）と合わない。
Go・Kotlin だけを `paths:` から外す案は、命名の誤りが Python・Ruby・Rust・shell に残る。
利用者は、ほかの言語（TS・Python など）への効果も影響も測れないことを聞いたうえで、3案から削除を選んだ。理由は、ほとんど読み込まれておらず、学習している言語も少ないので、コンテキストを使う割に効果が小さいことだった。

### Codex のフックで rule を差し込む（今回は見送り、backlog）

Codex の公式ドキュメント（https://developers.openai.com/codex/hooks 、2026-12-04 取得）では、PreToolUse が `apply_patch`（matcher は `apply_patch`・`Edit`・`Write`）を対象にでき、
`hookSpecificOutput.additionalContext` でモデルに文脈を足せる。`.go`・`.kt` を含むパッチの前に rule を差し込めば、Codex でも読ませ忘れが無くなる。
ただし、文脈が届くのはパッチを書き終えた後で、その編集には効かない。効かせるには、一度 deny して rule を読ませる形になる。
手元の codex-cli 0.173.0 での挙動は確かめていない。今回はフック化を見送り、backlog に積む（「P3: フックで言語の規約 rule を書く前に差し込むか決める」。Claude Code の Write だけのときの穴も同じ項目で扱う）。
再開するときに決めることは、deny して読ませるか `additionalContext` で足すか、手元の codex-cli で挙動を確かめてから入れるか、の2つである。
なお、固定している `codex-cli-best-practice` submodule（2026-06-04 の版）は PreToolUse を「Bash only」と書いていて、公式ドキュメントより古い。

## 結果

- 良くなること: Go・Kotlin を書くときに、一次資料に基づく書き方が読み込まれる。学習の答え合わせでも、同じ書き方と出典を使える
- 良くなること: 誤りを含む ECC の規約が、Python・shell などの作業からも外れ、その分のコンテキストが空く
- 諦めること: Claude Code では、新しいファイルを Write で作るだけのとき、rule は書いた後に読み込まれ、そのファイルには効かない。`/compact` の後も、次にマッチするファイルを読むまで rule は無い。CLAUDE.md の一行で補う案は、確かめた2回とも AI が書く前に rule を読みに行かなかったので、採らなかった（下の「根拠」）。書く前に差し込むにはフックが要る
- 諦めること: Codex CLI は、今は規約 rule を読まない。`rules/` の Markdown を指示として読み込まず、読ませる指示も CLAUDE.md に置いていないため
- 諦めること: TS・Python などで、`ecc-coding-style.md` の一般論の指示が無くなる。影響は測っておらず、利用者はそれを承知で削除を選んだ（上の代替案）
- 既知のリスク: Ktor の3項目（K12〜K14）は ktor.io 3.x の文書だけで確かめ、2.3.12 では未確認。参照資料にそう書いた
- 既知のリスク: 項目の選定（基準2「よく現れる」）は測った値ではなく判断である。最終レビューで反対の立場から見てもらった（次の節）。使っていて外した項目が要る、入れた項目が合わない、と分かったら入れ替える

## 最終レビューでの見直し

ブランチ全体を、書いた経緯を見ていないレビュアーが読み（2026-12-04）、出典との突き合わせと一緒に、選定を反対の立場から見た。

- 版や原文と食い違っていた4項目を、AIが直した。K13 は、Ktor 2.3.12 では設定ファイルから読み込むモジュールに既定値の無い引数を渡せず、起動時に失敗する（source jar の `CallableUtils.kt` で確かめた）。K14 は原文に無い選び方を言い切っていた。K11 は引用元に `GlobalScope` が無かった。G15 はループを禁じる言い過ぎだった
- 4基準を満たすのに入っていなかった5項目を、利用者が足すと決めた（G20 `any`、G21 `errors.Is`・`errors.As`、G22 `slices.Sorted(maps.Keys(m))`、K16 `runBlocking`、K17 `CancellationException`）。K16・K17 は正しさに直結する
- 価値が低いと指摘された項目（K02 ファイル名、K06 nullable な Boolean、K10 セミコロン・`Unit`、K12 ルートの分割）は、AIが残すと決めた。外す根拠も測っていないため、使いながら見直す
- 外した項目の判断は妥当とされた

## 根拠

- 一次資料（2026-12-04 に原文を読んだ）: Go Code Review Comments、Effective Go、Google Go Style Guide（Decisions）、Go 1.21〜1.27 のリリースノート、
  Kotlin Coding conventions、kotlinlang.org のコルーチンの基礎と What's new in Kotlin 2.1.0、ktor.io（routing・modules・application structure・configuration file）、kotest.io（5.9.x の isolation mode）。
  参照資料の各 URL のアンカーは、取得したページの id に実在することを確かめた
- `paths:` の読み込みの確認（2026-12-04、Claude Code 2.1.336）: 一時ディレクトリのプロジェクト階層に、目印を出させる仮の rule を置き、`claude -p` で既存の `.go` を読ませてから編集させた。2回とも目印は出なかった。
  stream-json の出力にも rule の読み込みの記録が出ないため、「読み込まれなかった」のか「読み込まれたが従わなかった」のかを区別できず、判定不能とした。
  一方、ユーザー階層の `paths:` 付き rule（`ecc-coding-style.md`）は会話記録76件に本文が入っており、ユーザー階層では読み込まれている。ユーザー階層での新しい rule の読み込みは、マージ前に本体で確かめた（次の項目）
- ユーザー階層での確認（2026-12-04、本体でこのブランチを checkout、`claude -p` を各場面1回。回数は利用者が十分と判断した）: 作業の後にツールを使わせずに「`[G22]`（Kotlin は `[K16]`）を含む行を一字一句書け」と聞いた。項目IDと文言は rule を読み込まないと書けないので、Task 1 で区別できなかった「読み込まれたが従わなかった」と区別できる。rule ファイルの Read は禁じ、stream-json で読んでいないことを確かめた。
  既存のファイルを Read して Edit した Go・Kotlin では、行を書き出し、コードも rule に沿った（Go は `slices.Sorted(maps.Keys(...))`）。
  何も読まずに Write だけした Go・Kotlin でも行は書き出したが、どちらも「Write の後に入ってきた」と答え、Go のコードは `sort.Strings` で rule に沿わなかった
- 会話記録の件数: `~/.claude/projects` の直近30日の `*.jsonl` を、`ecc-coding-style.md` の見出しで grep した
