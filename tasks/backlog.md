# Backlog

着手していない課題の置き場。`todo/<タスク名>.md`（実行中のタスク・使い捨て）とは役割が違う。

- 着手したらタスク用ファイルへ移して展開する
- 完了したらここから消す（履歴は git に残る）
- 判断待ちの項目は「決めること」を明記する。作業内容だけ書くと放置される

---

## 依頼の種類に応じた手順の提案（ADR 0070）の残り

### 提案の効果を測る方法を設計する

提案の行は `進め方の提案: <手順> — <理由>` に固定したので、出た回は会話記録から数えられる。
ただし、提案すべきだったターン（分母）を抜き出す方法が無いので、無視された割合は出せない。

**決めること**: 分母をどう作るか（会話記録のどの出来事を「提案すべきだった」とみなすか）と、測る道具。
道具については、`bin/measure-rename-proposals.py` と同じく件数だけを出し、会話記録のガードがあるのでユーザーが `!` で実行する形が前例。
提案は確認の問いの書き出しにも書ける（ADR 0070 の決定4）ので、道具は text ブロックだけでなく `AskUserQuestion` の問い（tool_use の input）も数える。
前例の `bin/measure-rename-proposals.py` は text ブロックしか見ていない（最終レビューの指摘、2026-12-09）。

**着手条件**: 運用を始めて、提案の行が会話記録にたまったとき。何件で見るかも、このとき決める。

### Codex にも UserPromptSubmit のフックを入れるか決める

Codex では `rules/skill-routing.md` だけで動き、発言ごとの差し込みが無い。
`codex/hooks.json` には UserPromptSubmit の前例（`codex-model-switch-hook.py`）がある。

**決めること**: Codex の UserPromptSubmit が、Claude Code と同じように文脈を差し込めるか（一次資料と実測で確かめる）。
差し込めるなら、同じスクリプトを共有するか分けるか。`/hooks` の承認が要り、未承認だと通知なく飛ばされる点をどう扱うか。

**着手条件**: Codex で提案が出ない回が見つかったとき。

### 別モデルによる設計レビューを仕組みにするか決める

事例では、goals / non-goals を決めないまま別モデルのレビューを全部反映しようとして、設計書が膨らんだ。
2026-12-09 の設計では、別ベンダーのモデルを headless で呼べない環境だったので、設計書とプロンプトを md にまとめ、ユーザーが手元のAIへ渡した。

**決めること**: どの節目で別モデルにレビューさせるか。指摘をどこまで反映するかの基準（goals / non-goals で仕分けるか）。
headless で呼べない環境での渡し方を、手順として残すか。

**着手条件**: 次に設計書を別モデルのレビューへ回すとき。

---

### 最終レビューで見送った小さな指摘を片付ける

2026-12-09 のブランチ全体のレビューで Minor とされ、PR では直さなかったもの。影響は1ターンか文面に限られる。

- 区切りが1つのパス（`/etc を見て`、`/tmp に置いた`）は、`hooks/suggest-skill-routing.py` の `SLASH_COMMAND` に当たり、その1ターンだけ差し込まれない。
  ADR 0070 の決定7はパスを避けるためと説明しているが、避けられるのは `/tmp/foo/bar` のように区切りが2つ以上のパスだけ
- `rules/skill-routing.md` の「採否が決まるまでは、読み取りだけを行い」と、原因未特定の不具合の「再現（コマンドの実行を含む）」が、文面の上で食い違う。
  「読み取りと再現だけを行い」にそろえる案がある

**決めること**: 1つ目を直すか、限界として ADR 0070 の結果に書くか。直すなら、パスとコマンドをどう見分けるか（実在のコマンド名と照らすなど）。

**着手条件**: 次に `rules/skill-routing.md` か `hooks/suggest-skill-routing.py` を触るとき。

---

## 設計書の後の考慮漏れ（2026-12-18 の調査）

### 設計書を書いた後に grilling を挟むか決める

brainstorming で設計書を書いた後に `grilling` を回す案を検討し、2026-12-18 に見送った（今は builder check で足りる）。
理由と比較の結果を残しておき、考慮漏れが目立ったら、同じ調査をやり直さずに再開できるようにする。

builder check（brainstorming が設計書を書いた後に起動するサブエージェント）は、設計書だけを読み、計画に必要な問いを1回だけ返す。
作る人が決められる細部は、親の AI が自分で決める。そのため、次の3つは拾えない。

1. 作った後の決定（誰が持ち続けるか、費用、窓口、引き継ぎ）。計画に影響しないので対象外になる
2. 答えから生まれる追い質問。1回きりなので出ない
3. AI が細部として自分で決めたこと。設計書に「AIの判断」と書かれるだけで、問われない

実例（個人の Wiki 移行の設計、2026-11-17）では、builder check の問いは4問だった（2問は本人に聞き、2問は AI が決めた）。
その後に回した grilling は16問で、builder check と同じ問いが2問、AI が決めたことを本人が覆したものが1問、新しい問いが約13問だった。
新しい問いの多くは、1に当たるもの（運営アカウント、引き継ぎ、ドメイン、ライセンス）と、答えから生まれた2の連鎖だった。
ただし grilling の範囲は、メインの AI が弱点（管理者が1人）に気づいて絞ったもので、仕組みだけで見つけたものではない。実例は1件しかない。

漏れの種類ごとの対策の案は次のとおり。

- 1だけが漏れるなら、grilling は要らない。builder check に「運用する人」の目線の読み手をもう1本足す
- 2が漏れるなら、grilling が要る。プロジェクト規模の設計書では既定で回し、builder check の問いを1ラウンド目に入れる（二重に聞かない）。小さな変更では回さない
- 3は、AI が決めたことの一覧を見せれば済む

**決めること**: 漏れた種類に合わせて、上の案のどれを入れるか。入れる場所（`rules/design-docs.md` が候補）。

**着手条件**: 実装やレビューの段階で、設計時に決めておくべきだった考慮漏れが繰り返し出たとき。どの種類（1〜3）の漏れかを、出たときに書き足していく。

## plan mode の使いどころ（ADR 0072）の残り

### Codex に plan mode に当たる機能があるか確かめる

`rules/skill-routing.md` の「plan mode の使いどころ（Claude Code）」は、Codex では plan mode を使わず、読み取りだけで調べるとしている。
ただし、Codex に同じような機能が無いことは確かめていない（原則レビュー P03a の指摘、2026-12-16）。

**決めること**: Codex に、ファイルの編集を本体が止める機能（plan mode に当たるもの）があるか。一次資料と実測で確かめる。
あれば、Codex でも同じ段階で使うか。使うなら、rule の Codex の行と ADR 0072 の決定7を書き直す。

**着手条件**: Codex で、原因が未特定の不具合を調べている途中に編集へ進んでしまう回が見つかったとき。または Codex の設定を見直すとき。

## ペルソナ（ADR 0066、旧0047）の残り

### ペルソナに原作の例文を入れるか決める

今のペルソナは、短い台詞の引用を指示に添えているだけで、例文（会話の往復）は入れていない。
キャラクターカードの作成者の間では例文がよく勧められる。一方で、例文の名前や言い回しがそのまま写されるという報告もある
（`docs/research/persona-hokuto-source.md` の「他の人のペルソナの作り方」）。

**決めること**: 例文を入れるか。入れるなら、何往復をどこに置き、写されるのをどう防ぐか。
毎セッション読み込むので、増えるトークンも含めて判断する。

**着手条件**: 指示だけでは直らない口調のずれが出たとき。

---

## コード学習のカタログ（ADR 0060）の残り

### Arrow 2.x の書き方をカタログに足す

業務コードが Arrow 1.x のため、Kotlin カタログ（ADR 0060）から Arrow を外した。2.x へ移行した後に、2.x の推奨する書き方（`Either`、`either {}` と `bind`、`Raise` など）を一次資料で調べ、実行で確かめられるものを `kotlin-patterns.md` に足す。

**着手条件**: 業務コードが Arrow 2.x へ移行した後。

---

## Depthの4問と道具の区別（ADR 0048）の残り

### 4問と道具の区別が効いているかを測る

ADR 0048 は成功の判定を2つ決めた。「未確認（読んだだけ）」か道具の名前が報告に出ること、
4問の答えで計画を変えた行がタスク用ファイルに残ること。まだ一度も数えていない。
タスク用ファイルは完了後に消してよいので、後から数えるならファイルではなく会話記録（Writeの呼び出し内容）を見る。
0件だけでは、効いていないのか該当するタスクが無かったのかを区別できないので、分母（計画を書いたタスクの数、性能・並行性の主張をした回数）も数える。

**決めること**: いつ数えるか（期間か、計画を書いたタスクの件数か）。どちらの判定も出ていなければ、置き場所を変えるか取り下げるか。

**着手条件**: 2026-11-04 以降、計画を書くタスクが10件程度たまったとき。
2026-12-05 の棚卸しで、満たしたと判断した（`tasks/todo/` へ Write したセッションが64件。サブエージェントの分を含むので多めに出ている）。残るのは「いつ数えるか」を決めることだけ。

---

## 長時間のクラウドセッションに任せるための準備（2026-12-18 の調査）の残り

クラウドのセッションは `~/.claude` 側のフック・deny 規則・`rules/` を持っていかない。今の守りはほぼすべてローカルにあるので、
クラウドで動くのは、リポジトリに入れた `.claude/settings.json` の deny 規則だけになる（2026-12-18 に追加）。
クラウドをたまにしか使わないため、今回は deny 規則と sandbox（ユーザー設定）だけを入れ、次の項目は見送った。

### CI と、Linux で通るテスト

- 下の「CIで全件テストを流す」と同じ課題。`scripts/check.sh`（まっさらな clone で動き、失敗したら非0で終わる）を作り、PR ごとに GitHub Actions で流す
- ruleset には必須の status check、会話の解決、ブランチを最新にする要件が無い。今はテストが一度も走らないまま PR をマージできる
- マージして本体で pull すると、`hooks/` と `rules/` がシンボリックリンク経由ですぐ効き、post-merge が `bin/persona` を実行する。マージは実質デプロイになる

**決めること**: Linux で落ちるテストを直すか、CI では macOS 前提のテストを外すか。

### クラウドセッションの仕上がりを確かめる仕組み

Stop フック（`CLAUDE_CODE_REMOTE=true` のときだけ `scripts/check.sh` を流し、失敗したら exit 2 で戻す）、`.claude/skills/verify/SKILL.md`、
最初のタスクの受け入れテスト、テストのコマンドを `.claude/rules/` に書くこと（`CLAUDE.md` はグローバルの指示と同じファイルなので、ここには書かない）。
Projects のスレッドはリポジトリの deny 規則もフックも読まないので、使うならプロジェクトの指示に「完了の定義」と「触らない範囲」を書く。

**決めること**: CI の後にやるか。クラウドを使う頻度が上がったら着手する（案）。

### `.claude/settings.json` の deny 規則の漏れ

2026-12-18 のセキュリティレビューで、ADR 0044 の2条件を満たさなかったので見送った。Bash の規則は文字列照合なので、どれを足しても補助にとどまる。

- main への取り込み: `gh api ... /pulls/N/merge` が通る（main への push と force push は ruleset が止める）
- 未コミットの変更の破棄: `git checkout -f`、`git checkout HEAD -- f`、`git switch -f` / `--discard-changes`、`git reset --merge`、`git -C <dir> reset --hard` が通る
- 秘密の公開: `gh gist edit`、`gh release upload`、`gh issue create` / `comment`、`gh pr comment` が通る。`Read(**/.env)` は `.env.local` などに効かない
- 日常の作業の摩擦: `git restore *` が `--staged` も、`git clean *` が `-n` も、`rm -rf *` が一時ディレクトリの掃除も止める

**決めること**: 規則を広げるか（摩擦が増える）、絞るか（`git restore --worktree *` など）、このままにするか。クラウドで実際に止まった・漏れた事例が出てから決める（案）。

### PR のレビュアー

Pro ではマネージドの Code Review と Claude Ship を使えない（Team / Enterprise 限定）。残る選択肢は GitHub Actions で Claude を動かすか、`/code-review` を自分で回すか。
GitHub Actions のほうは、ドキュメントでは API キーかクラウドプロバイダーの認証情報が要るとされている（サブスクリプションの OAuth トークンで動くかは未確認）。

**決めること**: API キーの費用を払って PR ごとに回すか、`/code-review` を手で回すままにするか。

---

## テスト実行環境と再実行の削減

### P3: Codexサンドボックスでlocalhostの待受が拒否される理由を特定する

全テストの再実行を防ぐ対応（fixtureの環境隔離、localhostの事前検査）はPR #51で完了した。
そのとき未確認のまま残った2点だけを追う。Codex側の調査のため優先度は低い。

- `socket.bind` の制約が、起動引数・CLI設定・ホスト管理設定のどこで決まるか
- 過去の「毎回」の失敗が、すべて同じ原因（localhost拒否とGit署名の継承）だったか

**着手条件**: Codexのサンドボックス内で全テストを回す必要が出たとき。恒久的な権限設定の変更は別途判断する。

### P3: 全件テストがたまに1件だけ落ちる原因を調べる

2026-11-06、ブランチ `docs/backlog-ecc-submodule`（`5f7855a`、`tasks/backlog.md` だけを変更）で `bash tests/run.sh --all` を流すと、
`1 failed, 1324 passed` になった。直後に同じコミットで流し直すと、`bash tests/run.sh`（遅いテストを除く）も `--all` も全件通った。
変更は backlog だけなので、変更が原因とは考えにくい。並列実行（pytest-xdist）での干渉か、時間に依存するテストが疑わしい。

どのテストが落ちたかは分からない。出力の最後の1行だけを見ていて、失敗したテスト名を残していなかったため。
同じ現象は、PR #131 でも1回起きている（`test_jp_doc_review_hook.py` の失敗。こちらは原因が個人の git 除外設定で、修正済み）。

調べ方の案は次のとおり。

- 次に落ちたら、`FAILED` の行とトレースバックを残す。`tests/run.sh` が失敗したテストの一覧を必ず表示するようにしてもよい
- `--all` を何回か流し、落ちるテストが毎回同じか、別のものかを見る
- 同じテストだけを `-p no:xdist`（直列）で流し、並列のときだけ落ちるのかを確かめる

2026-12-05 の棚卸しで、会話記録に「1 failed」がほかに2回見つかった。開発途中の正当な失敗か、たまに起きる失敗かは見分けていない。
`test_jp_doc_review_wiring` の `test_stop_runs_read_check_and_code_learning_check` と、
`test_guard_dangerous_bash` の `test_omitted_refspec_with_simple_push_default_is_allowed` が候補になる。

2026-12-12 に `test_jp_doc_review_hook.py` の `ReviewerDiffTests` で落ちた2件の原因は、フックの時間予算（既定5秒）だった。
負荷で使い切ると、差分の代わりに「差分を書き出せなかった」が入る。テストの setUp で予算を固定して直した（fix/backlog-small-items）。
同じファイルにある PR 作成のテスト群も予算に頼っているが、こちらの既定は20秒で、落ちた記録は無い。

**決めること**: 落ちたテストが分かったあと、直すか、並列から外すか、再実行で吸収するか。

### CIで全件テストを流す

- 利点: 毎回まっさらな環境で流すので、コピー以外から入る環境依存（HOME、グローバルなgit設定、ツールのバージョン）も捕まえられる。
  `hooks/require-full-tests-before-pr.py` は「CIが無いので記憶頼みになる」という理由で作られたため、CIがあれば外せる可能性がある
- 懸念: macOS前提の箇所（`setup.sh`、`sed -i ''` など）がある。Linuxのランナーではそのまま動かない可能性がある。macOSのランナーは料金が高い
- 参考（2026-10-22）: クラウドのLinuxコンテナで `bash tests/run.sh` を流すと35件落ちた。submoduleが未初期化（yomiyasu）、
  `/tmp` が他ユーザーも書き込める（Codex設定の書き込み検査）など、どれも環境の違いによるもの

**着手条件**: 環境依存の事故がもう一度起きたとき（案）。

### テストを速くする（2026-10-23 の調査）

2026-10-23 に、サブエージェント2本が別々に原因を調べた（どちらも1回ずつの計測で、並列セッションの負荷で±10秒ほどぶれる）。
既定の組は54秒、`--all` は100〜195秒だった。効果の大きい順に並べる。

最大の原因（git の ident が無く、並列時に mDNS で5秒待つ）は、2026-10-23 に `tests/git_fixture.py` で直した。既定の組は66秒から43秒になった。
2番目の原因は、`copy_repository` が約460ファイルを `shutil.copytree` で写すことだった。2026-10-23 に `tests/repository_copy.py` で写し方を APFS の clonefile に替えた。`--all` は115〜125秒から84秒になり、ident の修正と合わせると62秒になった。

1. **新しく作った実行ファイルの初回起動を減らす**: 1回110〜340msかかり、システム全体で一列に並ぶ。
   clonefile に重ねて、スタブをワーカーごとに1回だけ作り、各テストには symlink を置くと、setup 系が48秒から44秒になった
2. **`setup.sh` の外部コマンドを減らす**: 1回の実行で `python3` が62回（うち26回は `setup.sh:190` の normpath）、`dirname` が約260回起動する。
   一括処理とパラメータ展開に替えると、1回あたり約20%短くなる見込み（未計測）。本番のコードを変える
3. **フックのタイムアウトを待つテスト**（principle-review の10秒、guard-dangerous-bash の3秒×4件）。実時間への影響は約2秒で、割に合わない

**決めること**: 1〜3のどれをやるか。
**着手条件**: テストにまた時間がかかるようになったと観測したとき（2026-10-23 にユーザーが決めた。この時点の実測は、既定の組が約35秒、`--all` が約1分）。

---

## Claude Codeのプロファイル切り替え

### P3: 2026-10-14のセキュリティレビュー（ADR 0036）で残ったLow

実害が出てから直す。

- 実体の比較はディレクトリしか見ない。中の `auth.json` だけを会社用へのsymlinkにすると見逃す（`cxp` も同じ）
- `stat -f '%Lp'` は、GNU coreutilsの `stat` がPATHの先にあると失敗し、`-c '%a'` に切り替わる。その場合も見逃すことはなく、警告が余分に出る（実機では未確認）
- `OPENAI_API_KEY` などがシェルにあると、`CODEX_HOME` を切り替えてもAPIキーの認証が優先されるかもしれない（codexの優先順位は未確認。2026-10-14時点で、この端末には設定されていない）

### P3: サブエージェントやフックが起動する `claude -p` も、親と同じプロファイルで動かす

2026-10-04に `bin/claude-headless` と、`settings.personal.json` の目印 `CLAUDE_PROFILE=personal` を入れた。
Bashから手で起動する経路はこれで足りるが、サブエージェントやフックが `claude -p` を起動する経路は、まだ `claude-headless` に寄せていない。

**決めること**: 該当する経路が出てきたときに、`claude-headless` を呼ぶよう書き換えるか。
目印を読めるのは、`ccp` で起動したセッションと、そのBashから起動したプロセスだけである。

### P3: 2026-10-04のセキュリティレビューで残ったLow

PR作成時の日本語レビュー、マージ済みPRの照会、`claude-headless` をレビューしたところ、次のLowが残った。どれも、実際に困った例が出てから直す。

- 個人プロファイルが空にする認証系のenvは5つだけ。`ANTHROPIC_API_KEY`、`CLAUDE_CODE_OAUTH_TOKEN`、`apiKeyHelper` などは空にしない（`ccp` から引き継いだ挙動）
- `block-commit-on-merged-pr.py` は `cd <dir> && git commit` で移動先を追わず、`bash -c` の中も見ない。
  `gh pr list --head` はforkの持ち主を区別しないので、同じ名前のブランチで別人がマージしたPRがあると誤って止める
- `jp-doc-review.py` の `--base` の取り出しは、コマンド全体から最初の `--base` を拾う。`gh -R x pr create` のように語の並びが違う形は、PR作成とみなさない
- `gh` の標準エラーを、そのまま画面に表示している

---

## ステータスラインの3段化（PR #150）の残り

### P3: 最終レビューで見送ったMinor

設計は `docs/superpowers/specs/2026-11-24-statusline-layout-design.md`。どれも実際に困った例が出てから直す。

- M-1: `session_name` などの名前が文字列でないと、`displayWidth` と `truncateMiddle` が例外を投げ、全段が1行のフォールバック表示になる。
  公式の仕様では文字列なので、ふだんは起きない。直すなら `buildRepoRow` で `typeof === 'string'` を確かめる
- M-2: 「各名前は8文字までは残す」をコードポイントで数えている。そのため、NFD の日本語（macOS のパスから取った worktree 名で起こりうる）や
  ZWJ で組み合わせた絵文字は、見た目の文字の途中で切れ、幅もずれる。直すなら `Intl.Segmenter` で書記素単位に分ける

**決めること**: 狭いペイン（幅60前後）で1段目が折り返すのが気になったら、名前の最小8文字を減らすか、PR表示も縮める対象に入れるか。

---

## 日本語文書レビュー（yomiyasu）の続き

設計は `docs/superpowers/specs/2026-10-01-jp-doc-review-design.md`、判断の経緯はADR 0024・0025・0032。
最初の実装はClaude Codeだけを対象にした。

### P2: Codexでも日本語文書のレビューを動かす

Codexの公式ドキュメント（2026-10-01確認）では、PreToolUse・PostToolUseが `apply_patch` とMCPツールにも動き、
Stopの `decision: block` で作業を続けさせられる。ただし0.159.2の実機では未確認で、
このリポジトリには「合成テストが通っても実機で動く証拠にならない」という教訓がある。

**決めること**: Claude Code用の `hooks/jp-doc-review.py` を共有するか、Codex用の入口を分けるか。
`/hooks` で信頼されていないフックが通知なくスキップされる問題を、どう利用者に知らせるか。

### P3: Confluence の投稿先のキーに cloudId などが入っていない

`_confluence_target` は、最初に値のある項目（pageId など）だけで投稿先を決める。cloudId や、題名で作るときの親・スペースは入らない。
同じセッションで、別のサイトの同じ pageId へ同じ本文を送ると、レビュー済みとして通る。
PR #157 で `ok:false` の応答でも記録を残すようにしたので、記録が残る場面が増えた（CodeRabbit、Trivial。前からある問題）。
起きてもレビュー済みの本文が通るだけで、secret は出ない。

**決めること**: キーに cloudId（と、題名で作るときの親・スペース）を入れるか。入れるなら、今ある状態ファイルのキーとの互換をどう扱うか。

### P3: 2026-12-07のセキュリティレビュー（ADR 0067）で見送った指摘

レビュワー起動時に差分を書き出す変更（ADR 0067）への、security-reviewer と CodeRabbit（PR #186）の指摘。
どれも「普段の作業で起きる形で、取り返しがつかない」には当たらないので見送った。`--literal-pathspecs` の指摘は PR #186 で直した。

- Medium: 作業ツリーと比べる `git diff <merge-base> -- <files>` は、リポジトリの設定の clean フィルタ（`filter.<name>.clean`・`.process`）を走らせうる。
  承認の前に、Agent の起動のたびに走る。悪意のある `.git/config` と `.gitattributes` が要る（普通の clone では運ばれない）。
  CodeRabbit が Git 2.56.1 で、作業ツリーとの比較だけで走ることを再現した。`hooks/principle-review.py` の `_filter_overrides` を流用すれば打ち消せる
- Low: 依頼文のファイルが guard-secret-read で読めないものでも、フックの状態ディレクトリに書いた差分のコピーは読める。読み取りの制限が、差分の受け渡しに引き継がれない（CodeRabbit）
- Low: 依頼文に足す文字列（git の stderr、realpath 後のファイル名）を、`pr_candidates` の `CONTROL_CHAR` 除外のように無害化していない。改行で偽の指示行を作れる。レビュワーの道具の制限は超えない
- Low: 差分を足すときに `permissionDecision: allow` を返すので、Agent を ask にしていても確認が出ない（ADR 0067 の「結果」に書いた）。
  差分を作れなかった知らせだけのときも allow を返す（CodeRabbit）

**決めること**: clean フィルタを止める方法（`_filter_overrides` の流用、未コミット分を difflib で作る、など）を選ぶか、受け入れるか。Low の3件は同じ変更でまとめて直すか。

### P3: 日本語レビューの報告に出す「元 → 後」の対の上限を決め直す

yomiyasu v2対応（`docs/superpowers/specs/2026-10-22-yomiyasu-v2-design.md`）では、重要な直しだけを選び、件数の上限は設けなかった。
今後どれだけ直しが出るかは予想できないためである。

**着手条件**: 1回の報告で対が10組を超えたとき。

**決めること**: 上限の数と、超えた分の見せ方（件数だけ出す、など）。

### P3: リンターの記録のディレクトリが既にあると、権限を締め直さない

2026-12-16、security-reviewer の指摘（Low）。`hooks/jp-doc-lint.py` の `record_run` は `mkdir(mode=0o700, exist_ok=True)` だけで、
既にあるディレクトリの権限を直さない。`jp_doc_sources.py` の `_ensure_private_dir` は `chmod` まで行う。
状態ディレクトリはふだんフックが先に 0700 で作るので、実害は小さい。記録のファイル自体は 0600 で、文書の実パスが入る。
ADR 0044 の条件1・2のどちらにも当たらないので見送った。

**決めること**: `record_run` も `_ensure_private_dir` を使うようにするか。

### P3: PR作成の前に日本語レビューが要ることをAIへ事前に知らせる

PR作成時にフックで止められ、「日本語の文書を含むので、先に日本語レビューが要る」と言われることが多い（2026-10-29、利用者の体感）。
`CLAUDE.md` と `rules/` には、この要件の記述が無い（grepした範囲。skillは未確認）。
止められるたびに、PR本文を書き直す出力トークンと時間が無駄になる。止められたのに「PRを作った」と誤って報告する危険もある。

2026-10-29に、PR作成の前にjp-doc-reviewerを自分で起動してから `gh pr create` を実行したところ、それでもフックに止められた。
フックは自分で差分ファイルを書き出し、それを渡したレビューだけを認める。そのため、事前に知らせても、PR作成で1回止められることは変わらない。

**決めること**: 先に行ったレビューをフックが認める仕組み（コミット時に差分ファイルを書き出す、など）を作るか。
作らない場合は、事前に知らせる効果が「止められたのにPRを作ったと報告する」誤りの防止だけになる。それでも知らせるなら、常時読み込まれるruleに2〜3行足すか（毎セッション約100トークン強。キャッシュが効く）、
PR作成の手順を扱うskillの側に書くか。足す前に、実際のブロック回数を会話記録から数えるか。

設計書の読み手確認（ADR 0071）にも同じ形がある。`rules/design-docs.md` は、Claude Code では読み手確認を始める時点を「フックが最初の `gh pr create` を止めた後（止める前の起動は数えられない）」と定めている。
新しい設計書を含む PR では、止められると分かっていても、`gh pr create` を一度打って止められるまで、outside-reader を起動できない。
2026-12-16 の cw-workspace-local の PR #41 では、`gh pr create` が読み手確認の段と日本語レビューの段で1回ずつ、合わせて2回止まった（利用者が「予想されているなら事前にエージェントに渡せないのか」と聞いた）。
フックの止め文にある「確認済みの記録と内容が同じと添えた設計書は省く」が、事前の読み手確認にも使えるかは確かめていない。

**決めること（読み手確認）**: 設計書の中身が止める前と同じなら、止める前に起動した読み手確認を数えるか。数えるなら、中身が同じことを何で確かめるか（ファイルのハッシュなど）。

### P3: 日本語文書レビューの細かい残り

- 状態ファイルを開くときに `O_NOFOLLOW` を使っていない。出力の中のパスをエスケープしていない
- 依頼文から取り出せるパスは英数字と記号だけ。日本語やスペースを含むパスのファイルは、レビュワーが直せない（止める扱いになる）
- Confluenceの投稿は本文だけを見る。タイトルだけが長い投稿は、タイトルをレビューしない
- `pre-tool-use-bash` はBashを使うたびにPythonを起動する

**決めること**: どれも、実際に困った例が出てから個別に直す。それまでは着手しない。

### P2: 日本語文書レビューで、実機ではまだ確かめていない点

2026-10-02の実機確認（`docs/research/2026-10-02-claude-code-hook-payloads.md`）では、次の点を確かめられなかった。

- 利用者が `/yomiyasu` と打ったときに会話記録に残る `Base directory for this skill:` の行の形（Skillツールからの呼び出しだけ確かめた）
- サブエージェントがPRを作るときに、PreToolUse の入力に `agent_type` が入るか
- worktreeの中でのsubmoduleの判定
- 対話のセッションで、SubagentStop の誤った表示が出ないか（利用中に見る）
- Confluenceへの投稿が失敗したとき（403など）に、PostToolUseが動かず、記録と下書きが残るか（ADR 0033）。
  根拠は、公式ドキュメントの説明と、2026-10-13の会話記録で失敗の結果が `is_error: true` だったことだけ。
  応答が `ok:false` のときに状態と下書きを残すよう、805b2f0（2026-12-02）で直してテストした。403 の実機ではまだ確かめていない
- Confluenceの事前チェックが `ask` を返したときに、auto modeとバックグラウンドのセッションで、確認画面が実際に出るか
- サブエージェントがConfluenceへ投稿したときの判定。レビュワーを起動できないので、毎回 `ask` になる見込み

**決めること**: 該当する場面になったら、会話記録と状態ディレクトリを見る。形が設計と違ったら、設計書とテストを先に直す。

---

## Confluence ガードの残り（ADR 0046）

### P3: Codex でも Markdown の上書きを止めるか

2026-11-02 に、Claude Code だけに `hooks/guard-confluence-markdown.py` を入れた（ADR 0046 の決定6）。

**決めること**: Codex にも登録するか。登録するなら、先に次を一次資料で確かめる。
- Codex での Atlassian MCP のツール名と、`codex/hooks.json` の matcher の書式
- PreToolUse の deny と、その理由がエージェントに届く形

**着手条件**: 仕事用の Codex で Confluence に投稿するようになったとき。

### P3: MCP のツール名が変わってフックが発火しなくなったことを検出するか

2026-11-06、公式 Atlassian MCP v2 へ移ったとき、Confluence 用のフック2つが何も言わずに発火しなくなっていた（ADR 0046 の追記）。
気づけたのは、人がツール名を確かめたからである。

**決めること**: 検出の仕組みを入れるか。入れるなら、次のどれにするか。
- matcher に一致する呼び出しが一定期間ないことを知らせる
- つながっている MCP のツール一覧と、フックが想定するツール名を照合する（`/mcp` か、ツール定義から取る）
- 入れずに、MCP を入れ替える手順（README）に確認を書くだけにする（今の状態）

### P3: security-reviewer で見送った指摘（2026-11-06、Confluence フックの v2 対応、ADR 0044 の2条件に当たらない）

レビュワーの確信度は insufficient で、利用者に確認したうえで見送った。
- `executeWrite` で許可しているのは `createConfluenceComment` / `updateConfluenceComment` だけ。ほかの Confluence 書き込み（`name: updateConfluenceContent` など）を `executeWrite` 経由で呼ぶと、どちらのフックも通らない
- `inputs` が JSON 文字列のときや、`body: ""` と `edits` が両方あるときは、本文を空として素通しする
- `cleanup_old_state()` と `_confluence_post()` は try の外にある。例外が出ると終了コード1になり、投稿は止まらない
- 投稿先のキーが粗い（同じページへの別のコメントが同じキーになる）。本文が変われば ask になるので、黙っては通らない
- 下書きの細部: 文字列でない `value` は repr になる。形式名の大文字小文字を区別する。同じ本文は下書きを共有する
- 上書きガードは、形式の指定が無い更新を通す
- フック本体や python3 が無いときは止まらない（ADR 0046 の既知の限界と同じ）

### P3: security-reviewer で見送った指摘（2026-11-02、ADR 0044 の2条件に当たらない）

- フックが動かないとき（`python3` が無い、異常終了、timeout）は、Markdown の更新がそのまま送られる。直すなら、シェルのラッパーで `ask` に包む
- フックが止めるのは `contentFormat` が `markdown` のときだけで、それ以外の未知の値（`md` など）は通す。`html` / `adf` / 省略以外の値は `ask` にするかを決める
- 止めるのは名前が `__updateConfluencePage` か `__updateConfluenceContent`（2026-11-06 に v2 用に追加）で終わるツールだけ。
  別の名前で同じ操作をするツールは対象外。ツール名の変更を検出する仕組みも無い（実際に MCP v2 への移行で発火しなくなった）
- 変換スクリプトがリンクの href のスキームを絞らない（`javascript:` もリンクになる）。`http` / `https` / `mailto` / `#` / 相対パスに絞るかを決める
- 変換スクリプトには、引用の深い入れ子で `RecursionError` が出る可能性と、バッククォートの多い行で遅くなる可能性がある（未実行）
- 変換の細かい誤り: 本文の `&amp;` が二重にエスケープされる、コードフェンスの中の `</details>` 行も入れ子として数える、入力の NUL 文字が表の中で `|` に化ける

---

## 未マージブランチの削除ガードの残り（ADR 0047）

### P3: ガードが拾わない、ローカルブランチを消す・上書きする経路

2026-11-03 に `git branch -d/-D/--delete-merged` と `git update-ref -d refs/heads/*` を止めた。
次の経路は、AI がブランチを片付けるときにふだん書く形ではないので、見送った（ADR 0044 の条件1に当たらない）。

- ファイル操作: `rm .git/refs/heads/<name>`、packed-refs の直接編集
- `git update-ref --stdin` の delete 指示、`git push . :refs/heads/<name>`（ローカルへの push）
- `--git-dir` / `--work-tree` / `--namespace` との組み合わせ（照会は `-C` のディレクトリだけで行う）
- git alias（`git config alias.bd 'branch -D'` など）
- 上書き: `git branch -M` / `-C` / `-f`、`git checkout -B`、`git switch -C`
- `xargs git branch -D` や `bash -c '...'` の中の git（入れ子のシェルは、フック全体の既知の限界）

**決めること**: どれかを止めるか。止めるなら、上書きは「上書きされるブランチの今の先端」を同じ祖先判定にかける形にするか。
**着手条件**: AI がこのどれかでブランチを失った事例が出たとき。

### P3: セキュリティレビューで見送った指摘（2026-11-03、ADR 0044 の2条件に当たらない）

- `--delete-merged --dry-run --no-dry-run` のように後ろで打ち消す形や、`--sort --dry-run` のように値を取るオプションに `--dry-run` を飲み込ませる形は、dry-run として通る（自動レビュー）
- git の出力に UTF-8 でないバイト列が出ると、`UnicodeDecodeError` で終了コード1になり、fail-open で通る。既存の判定にも共通する構造。`errors="replace"` を付けるか、`run_checks` 全体を包んで終了コード2で終わらせるかを決める（security-reviewer）
- `/usr/bin/git` のようにパス付きで git を呼ぶと、どの判定にもかからない。既存の判定にも共通する（security-reviewer）
- `git update-ref` の `-d` は、完全一致の場合だけ拾う（security-reviewer）
- default ブランチが develop などのリポジトリでは、すべての削除が止まる。`refs/remotes/origin/HEAD` を最初の候補に足すかを決める（security-reviewer）

---

## Codex CLI 対応の続き

全量監査と判断根拠は `docs/codex-compatibility-audit.md`、設計判断は
`docs/adr/0003-codex-native-first-activation-policy.md`、実装手順は
`docs/superpowers/plans/2026-08-18-codex-compatibility-migration.md` を参照。

### P2: 個人用の `CODEX_HOME` 分離（ADR 0026）の残り

2026-10-06に、本体（`cxp` の切り替え、setupによる両方へのリンク、個人プロファイル生成の廃止、
会社用の `auth.json` をSessionStartで警告する検査）を実装し、ホスト側も `~/.codex-personal` へ移行した。
残りは、個人アカウントでCodexを使えるようになるまで止めている。

**着手条件**: 個人アカウントのCodex契約を再開したとき。

- `cxp` で `/hooks` を承認する（個人用はhooks.jsonのパスが変わったので承認し直しが要る）
- setupで、両方の `CODEX_HOME` のSessionStart hookが承認済みか（`[hooks.state]` の `trusted_hash`）を検査し、
  未承認ならFAILURESに積む。hookが未承認だと、`auth.json` の検知そのものが通知なく走らない
- SSH署名の設定とサブエージェントの既定値は、setupが会社用の `config.toml` にしか当てていない。
  個人用にも要るかを決める
- 実機確認: `cxp` で `/hooks` 承認後、hookが動くこと
- `codex/hooks.json` のhookコマンドは `$HOME/.codex/hooks/...` の直書き。個人用でも会社用のリンク経由で動くので、
  `~/.codex` が無いマシンでは個人用のhookも動かない。`CODEX_HOME` 基準にするかを決める
- keyringに保存する設定（`cli_auth_credentials_store`）では、`auth.json` が作られないので検知できない
- 2026-10-06のセキュリティレビューの指摘（どちらも分離前からある穴で、今回の変更で悪化はしていない）
  - `cxp` はシェルの環境変数をそのまま引き継ぐ。`ASANA_TOKEN` や `ANTHROPIC_AUTH_TOKEN` はexportされているので、
    個人用のCodexの子プロセス（ツール実行、MCPサーバ）から読める。会社のゲートウェイの認証は `config.toml` のヘッダにあり、
    環境変数では渡していない
  - 会社のリポジトリで `cxp` を実行すると、信頼済みプロジェクトの `.codex/config.toml` が適用されうる（未確認）。
    `CODEX_HOME` を分けても、プロジェクトの設定層は分かれない
- 9/21に `model_provider` を消した主体は未特定。opencodeの初回起動（9/21 20:29）の4分後に `config.toml` が
  更新されているが、opencodeのログに書き込みの記録は無い

### P2: Claude用のpluginがCodexで有効に戻る

2026-08-26に `~/.codex/config.toml` で無効にした8件（`@claude-plugins-official` のasana、claude-md-management、
code-review、context7、learning-output-style、security-guidance、serena、superpowers）が、10/03に `enabled = true` に戻っていた。
`security-guidance` はCodexのSessionStartで `invalid session start JSON output` を起こす。

**原因（2026-10-05に特定）**: Codexの「Claude Codeから取り込む」機能。`~/.codex/state_5.sqlite` の
`external_agent_config_imports` に、2026-09-22 17:30に `PLUGINS` 8件を取り込んだ記録があり、8件は完全に一致した。
取り込みを実行したときだけ起きるので、起動のたびに戻す処理は要らない。

**決めたこと**: 既存のsetupの監査（`bin/audit-codex-plugins.py`）で検知する。取り込み後に気づけるよう、
SessionStartの検査（`hooks/check-codex-base-provider.py`）にもplugin監査を足す。

2026-12-05 の棚卸しの時点では、setup の監査は動いていて、違反は0件だった（`setup.sh:1015` から `bin/audit-codex-plugins.py` を呼ぶ）。
残っているのは、SessionStart の検査へ plugin 監査を足すことだけ。
`~/.codex/config.toml` の `desktop.external-agent-import-sync-enabled` が true なら、取り込みが自動で繰り返されうる。値はまだ確かめていない。

**着手条件**: Codexの作業を再開したとき。

### P3: allexport が有効だと `setup.sh` の `.env` の値が子プロセスへ渡る

`setup.sh` は `SETUP_ENV_JSON` を `export -n` してから代入する（fix/backlog-small-items）。ただし allexport が有効だと、
`.env` を読んだ後の代入（`SETUP_ENV_JSON="$(python3 ...)"`）で値がもう一度 export される。そのため、`.env` の値が後の子プロセス
（claude・git・codex）へ渡る。allexport が有効になるのは、呼び出し元が `SHELLOPTS=allexport` を export したときか、
`BASH_ENV` のファイルが `set -a` を実行するときである。2026-12-15 に security-reviewer が出した Low の指摘である。
ふだんの `bash setup.sh --all` では起きないので、直さずに見送った（`rules/security-review-policy.md` の条件1）。
回帰テストが確かめるのは、呼び出し元が `SETUP_ENV_JSON` を export した形だけである。

**決めること**: 代入の直後にも `export -n` を置くか、`setup.sh` の先頭で `set +a` にするか。直すなら、allexport の形のテストも足す。

### P3: `setup.sh` が毎回出す Codex の注意を片付ける

2026-10-29に `setup.sh --all` を実行したとき、次の注意が出た。どれも今回の変更とは関係がなく、実行のたびに出る。

- 「Codex hooks を配置しました。trust state は変更していません。/hooks で review して承認してください」は、
  承認済みかどうかを見ずに毎回出る。`~/.codex/config.toml` の `[hooks.state]` には `~/.codex/hooks.json` の
  `trusted_hash` があるが、今の `hooks.json` と一致するかは、setup.sh も照合しておらず、手でも確かめていない。
  一致しなければ、危険コマンドのガードが
  通知なくスキップされる。個人用（`~/.codex-personal`）の検査は上の「`CODEX_HOME` 分離の残り」にあり、
  個人アカウントの再開まで止めている。会社用の `~/.codex` の検査は止める理由が無い
- `~/.codex/personal.config.toml`（ADR 0026 で廃止）が残っていて、退避を促す注意が毎回出る

**決めること**: 承認の検査を会社用の `~/.codex` だけ先に入れるか、個人用と一緒にするか。
一致しないときに、FAILURESに積んで止めるか、注意を出すだけにするか。
`personal.config.toml` は中身を確かめてから退避する（setupに消させるか、手で退避するか）。

### P2: `context7` / `serena` のCodex向け候補を個別評価する

両者は有用候補だが、Claude版のimportをそのまま使わない。Codex公式・curated・公開pluginを
含めて候補を探し、version、起動、認証、代表read-only操作、エラー伝播、副作用を1件ずつ
確認してからallowへ移す。

**着手条件**: Codex移行が完了し、どちらかの機能が実務タスクで必要になったとき。

### P2: Codex agentsのruntime適用を検証する

生成ドリフトとschemaのテストは通っている。read-onlyの`code-explorer`、write可能な
`code-simplifier`、高reasoningの`planner`を実際にspawnし、modelとsandboxを確認する。
静的TOML検査だけで完了扱いにしない。read-onlyの確認では、ファイルを1つ作らせて失敗するところまで見る。

2026-08-31 に Codex 0.150.1 で実測した（`docs/codex-runtime-smoke-test.md:207-295`）。親が read-only のとき、
`code-explorer` と `planner` の書き込みは拒否された。親が workspace-write なら子も workspace-write になり、これは公式の仕様と合う。

残っているのは次の2点（2026-12-05 の棚卸しで確認）。

- 子が実際に使った model と reasoning effort は、まだ確かめていない
- 9/28 の GPT-6 移行（2ddbb06）の後と、Codex 0.173.0 では測り直していない

Codexのモデルには別名が無い（`codex debug models` の `alias` が全件null）。そのため、モデルの世代交代のたびに
`bin/generate-codex-agents.py` の `CODEX_AGENT_PROFILES` などを書き換える必要がある。
更新箇所の集約は下の「P2 TODO」で扱う。

### P2: `codex/agents/*.toml`のモデル・推論ペアを公式基準で再評価する

**2026-12-05 の棚卸しの時点**: toml は今も `gpt-6-sol` / `gpt-6-luna` で、会社用 config の既定は `gpt-6.1-sol`。

**GPT-6.2 世代へ上げる（ADR 0064 の残り）**: PR #175 で別の項目として足し、マージ後にここへ統合した。
Claude Code 側は別系列のモデルを使える環境で `gpt-6.2-sol` に上書きできるようになった（ADR 0064）。
Codex 側の `CODEX_AGENT_PROFILES`（`bin/generate-codex-agents.py`）は、2026-12-11 の時点でも `gpt-6-sol` / `gpt-6-luna` のまま。
全roleを6.2世代へ上げるか `security-reviewer` だけか、handoff validator に許可するペアをどうするか（ADR 0018 の旧ペアの扱いに倣うか）を、下の「決めること」と一緒に決める。
6.2 世代については、Codex で `gpt-6.2-sol` が使えることを `codex exec -m gpt-6.2-sol` で確かめてから着手する。
下の本文は GPT-6.1 を前提に書いているので、着手するときは最新の世代に読み替える。下の「P2 TODO」も合わせて扱う。

**追加要望（2026-09-30）**: GPT-6.1の登場に追従し、既存のGPT-6基準ペアを
性能・推論ベンチマークから再評価する。旧形式skills親symlinkの移行とは別タスクで扱う。
公式ベンチマークの評価条件・推論強度・価格・待ち時間と、ローカルCLIで提供される
モデルを確認し、従来モデルの維持も含めて各工程・roleの変更を判断する。

現行8 roleのGPT-6固定ペアは、公式のモデル位置づけと公開単価を基に移行した暫定値であり、
個別roleの品質・所要時間・実際の総コストを代表タスクで比較して決めたものではない。
`security-reviewer`のGPT-6 Sol + highと旧GPT-5.6 Terra + highも実測で比較する。

**調べること**:

- OpenAI公式のモデル選択・推論強度・custom agent例と各roleの責務を照合する
- GPT-6 Luna / Sol / Astraと旧GPT-5.6 Terraの品質、待ち時間、総コストを代表タスクで比較する
- 固定roleが必要な範囲と、動的ルーターへ委ねる範囲を分ける
- `sandbox_mode`とdeveloper instructionsも、モデル変更と独立に再監査する

**決めること**:

- 各roleの基準ペアを維持・変更・統合のどれにするか
- 公式例から外すroleに、どの実測根拠を必須とするか
- 新しいモデル世代が出たときの再評価条件をどう検知するか

**完了条件**:

- 8 roleすべてに公式根拠または再現可能な実測根拠がある
- 生成元、生成済みTOML、テスト、モデルルーティング文書、ADRが一致する
- read-only / workspace-writeの権限がモデル選択の都合で広がっていない
- runtime smoke testで実際のmodel、reasoning effort、sandboxを確認する

### P2 TODO: 新しいモデル世代へのルーティング更新を容易にする

今回のGPT-6移行では生成元、既定値、validator、方針、テストを個別に更新した。
次の世代交代前に、基準ペアの正本を一つに寄せ、生成物・validator許可ペア・setup既定値・
文書とテストの整合性を検査する方法を設計する。履歴用handoff、ADR、runtime fixtureは
一括置換しない。公式のmodel/effort対応、ローカルCLIの提供状況、代表タスクの品質・
所要時間・総コストを確認してから新世代へ切り替える。今回の変更では共通化を実装しない。

### pilot待ち: 親工程ルーティングの実タスク検証

**実装判断**: ADR 0016（0015を置換）。工程ごとに再分類し、検証済みhandoff付きの明示ペアsubagent、
または明示ペアfresh sessionへ渡す。新規same-thread beginは停止。旧pendingは自然文の復旧依頼を
受け付け、Codex内からdiagnose / cancelを実行できる。通常local toolは取消まで止める。

**実測済み**: 隔離HOME・一時repo・localhost mockを使う実App Serverで、新規begin拒否、旧pendingの
副作用拒否→診断→取消→通常操作、およびresumeのmodel観測とeffort申告を検証した。
Python 3.9の深いJSONによるhook例外も拒否へ変換し、providerへ配送しないことを検証した。

**残作業**（[運用引継書](../docs/codex-parent-routing-operations-handoff.md)を正本とする）:

- コード学習の実装タスクで明示ペアの委譲・handoff読了・最終reviewまで完走する
- Desktop/CLIとhosted modelでの利用を記録し、旧Desktop threadの原因は証拠が揃った時点で再調査する
- fresh sessionの起動・両軸のloaded設定・handoff受信を同じ試行で記録する
- review runner本体は別タスクで実装する。設計資料を稼働証拠と呼ばない
- 新規beginを再開するなら、別hookの拒否・turn終了・後続のraw CLI実行にまたがるgrant流用を防ぐ
  実行束縛を実runtimeで証明する。期限追加やActive表示だけでは再開しない

### Codex review runnerの初回除外項目

ADR 0013と`docs/superpowers/specs/2026-09-18-codex-review-runner-design.md`の初回実装は、
read-onlyなsecurity / integration reviewの起動・回収・resume-once・重複実行抑止に限定する。
次は初回へ混ぜず、着手条件が成立した項目だけを独立タスクへ移す。

2026-12-05 の時点で、初回の runner そのものがまだ実装されていない（あるのは ADR 0013 と spec・plan だけ）。
そのため、runner を前提にした下の項目は着手条件を満たしていない。
「spawn gatewayがtool引数を空objectへ落とす問題を切り分ける」は runner を待たない独立した調査なので、いつでも着手できる。

#### P1: Markdown reportを`--output-schema`へ移行する → 安定性評価待ち

OpenAI公式の`--output-schema`を使えばseverity、confidence、ready-to-commitを構造化できる。
一方、初回から導入するとreview実行の状態機械と既存Markdown返却契約の移行を同時にデバッグする
ことになる。

**決めること**:

- Markdownを互換出力として残すか、JSONを唯一の正本にするか
- security / integrationを一つのunion schemaにするか、別schemaにするか
- schema不成立時にresumeするか、即時fail-closedにするか

**着手条件**: 初回runnerのfixture suiteと明示smoke testが完了し、Markdown契約違反または
downstream parseの不便を1件以上観測したとき。

#### P1: validatorへ機械可読read plan / range receiptを追加する → JSONL解析の限界待ち

初回runnerは、成功した`command_execution`のvalidator commandと`DOCUMENT:` headerを突き合わせて、
全行がgap・overlap・duplicateなしで読まれたか検査する。validator自身にread planやreceiptを
追加すると証拠は強くなるが、入力検証CLIのinterfaceも変わる。

**決めること**:

- validatorが署名またはdigest付きreceiptを返すか
- planをrunnerが作るか、validatorがdocument行数から作るか
- command eventを証拠にする現行方式から移行する互換期間を置くか

**着手条件**: CLI version差でcommand event shapeが変わる、strict tokenizeできない正当な実行が
発生する、またはreceipt偽装を防げない反例を観測したとき。

#### P1: 修正後review範囲を保証境界から自動選択する → policy設計待ち

初回runnerはhandoffで指定された範囲をそのまま読む。Critical、confidence不足、設計境界変更は
全体review、局所Importantはdiff中心という候補はあるが、runnerがfile数だけで局所判定してはいけない。

**決めること**:

- 保証境界の変化を機械入力でどう表すか
- 局所再reviewから全体reviewへ戻す条件
- security boundaryと最終integration reviewの最低範囲

**着手条件**: 初回runnerで修正後reviewを3件以上実行し、全体再読が不要だった事例と、
局所reviewでは不足した事例の両方を得たとき。

#### P2: review runnerを汎用agent runnerへ広げる → review運用の安定待ち

実装agentはwrite sandbox、承認、変更回収、rollbackを必要とし、read-only reviewと成功条件が異なる。
初回runnerへ任意agent、任意prompt、任意sandboxを追加しない。

**決めること**:

- review runnerと共通化する最小coreが実在するか
- write agentの変更成果物、承認、cancel、rollback契約
- model + effort以外に固定すべきroleとsandbox境界

**着手条件**: review runnerが安定し、同じJSONL監視・lock・manifestを別agentで再利用したい
具体的タスクが発生したとき。

#### P2: Web UIと長時間実行monitorを追加する → CLI不足の証拠待ち

初回はmanifest、event件数、経過時間のCLI表示だけを提供する。UIを先に作ると、未安定な状態機械を
表示層へ固定してしまう。

**着手条件**: CLIだけでは実行状態や失敗理由を判断できず、同じ誤操作が2回以上起きたとき。

#### P2: retry / backoffを一般化する → failure taxonomyと予算設計待ち

初回はreport欠落時の同一session resumeを1回だけ許可し、resume失敗後の新規review自動実行を
禁止する。network、rate limit、provider障害を区別せずretryすると二重課金とthundering herdを招く。

**決めること**:

- retry可能なerror codeと、retryしてはいけない契約違反
- attempt、wall-clock、tokenまたは費用の上限
- cancellationと部分成果物の扱い

**着手条件**: runnerのmanifestからtransient failureを再現可能に分類でき、ユーザーが自動retryの
予算上限を決めたとき。

#### P2: 複数provider対応・provider自動切替 → 却下状態を維持

ADR 0010のprovider不変・fail-closed方針を維持する。runnerはprovider関連引数を公開しない。
再検討する場合は、認証、データ境界、model同等性、費用の判断を新しいADRへ記録する。

#### P2: 高度なmodel router → 代表taskの実測待ち

初回runnerは親AIが選んだmodel + effortを検証して実行するだけで、自動選択しない。
全custom agent profileの基準ペアは直前の独立backlogで再評価し、runnerへ混ぜない。

**着手条件**: role別の品質、待ち時間、token量を同じfixtureで比較できるようになったとき。

#### P1: spawn gatewayがtool引数を空objectへ落とす問題を切り分ける

model routing作業中、`agents__spawn_agent`へ渡したmodel、reasoning effort、task等の引数が
gateway経路で空objectへ落ちる症状を同一sessionで複数回観測した。正しいペアを選んでもchildへ
伝わらず、routing policyでは回避できない。review runnerは同じproviderの`codex exec`を使うため、
この互換性問題を修正したことにはしない。

**調べること**:

- clientが送ったtool call、gatewayが転送したpayload、backendが受け取ったargumentsのどこで消えるか
- `fork_turns`、`agent_type`、model + effortの組み合わせで再現条件が変わるか
- gatewayを通さない同一CLI versionのbaselineでは引数が保持されるか

**決めること**:

- repository設定で回避できる互換性問題か、gatewayまたはCodex本体の修正待ちか
- runtime smoke testへ引数round-trip検査を追加するか
- 修正までspawnをfail-closedにし、review runnerへ限定する範囲

**完了条件**:

- 引数が保持される成功caseと空になる失敗caseを同じ観測点で区別できる
- modelとreasoning effortの実runtime値をchild側の証拠で確認できる
- providerを変更せず、根因または上流issueと安全な暫定運用が文書化されている

#### P2: 外部modelを使うintegration test → 明示smoke testとして分離

通常suiteはfixture JSONLとstub `codex`だけを使う。credential、rate limit、model更新で不安定な
external callを毎回のtestへ入れない。

**決めること**: 手動または明示flag付きsmoke testの頻度、費用上限、成功証拠の保存期間。

**着手条件**: fixture suite完成後、runnerを実環境へ配布する直前。

既存の独立backlogへ残す項目:

- 全custom agent profileのモデル再評価: 直前のP2項目
- gatewayの空引数問題: gateway互換性の調査タスク
- コード学習統合: `feat/code-learning-mode-plan`が所有するADR 0012の統合後に判断する
- resume失敗後の新規review自動実行: 後続候補ではなく、ADR 0013で禁止した失敗時契約

### Codex statuslineの自前化 → 着手条件待ち

当面はCodex公式のデフォルトstatuslineを使い、`statusline.js`はClaude専用のまま維持する。
公式footerで足りない項目が実務上の事故や継続的な不便を起こした場合だけadapterを検討する。

**着手条件**: 不足している表示項目と、それにより起きた具体的な問題を記録できたとき、
またはCodex公式がcustom providerを公開したとき。

### 定期: skills・commands・agents・rules の棚卸し → 次回 2027-01

資産は足すだけでは減らない。使っていないものがコンテキストを圧迫し、モデルの進歩で不要になるものも出る。
組み込みスキルを同名で上書きしていても気づけない（2026-10-07に `verify` などで判明）。定期的に見直す。

**着手条件**（どれか1つ）

- 四半期ごと。前回は2026-10-07なので、次回は2027-01
- Claude CodeまたはCodexで、使うモデルの世代を切り替えたとき
- Claude Code本体を大きく更新したとき（組み込みスキルが増えると、手元の資産と名前がぶつかる）

**見ること**

1. 利用: 直近60日の会話記録で、スキル（`"skill":"<名前>"`）、サブエージェント（`"subagent_type":"<名前>"`）、
   スラッシュコマンド（`<command-name>/<名前></command-name>`）の呼び出しを数える。
   **先に、確実に使った資産が検出できることを確かめる**（2026-10-07は `pr-create`、`jp-doc-reviewer`、`/rename` で確認した）。
   検出できなければ、0件は「使っていない」の証拠にならない。Codexでの利用とSKILL.mdの直接読み込みは、この方法では数えられない
2. 名前の衝突: 手元の資産が、組み込みスキルやpluginと同じ名前になっていないか。セッション開始時のスキル一覧で、
   手元の説明文に置き換わっていないかを見る。組み込みの一覧を取る公式の手段は未確認
3. コンテキスト: 常時読み込まれる rules と CLAUDE.md の文字数。増えていれば、`paths:` での遅延読み込みや削除を検討する
4. モデルの進歩: モデルが自力でできるようになった指示（手順の念押し、汎用の規約）が残っていないか

結果は棚卸しした日付と件数をこの項目に追記し、次回の日付を更新する。

---

## 学習モード

### コンテナのセッションで見つかった guard-secret-read の誤検知（2026-11-30）

出典: CW ワークスペースのコンテナ内セッションの引き継ぎ資料（`tasks/handoff/learning-mode-predict-without-context.md`）。
本題（問いを文脈なしに出す件）は `fix/learning-predict-context` で直した。付随の3件のうち、残るのはこの1件だけ。ほかの2件は、ADR 0068 で operation の保存と Stop フックが無くなり、前提が消えた。

- **`guard-secret-read.py` の誤検知。** `python3 -c` 内の `int(u, 16)` やシェルの `16#$u` を「`/` を読む」と判定した。
  運用文書 `~/.claude/learning/code/README.md` も secret を含みうる場所として止めた。
  2026-12-05 の棚卸しでも、`cut -d/`・`awk -F'/'`・`~/.claude/projects` を glob するスクリプトを heredoc で渡す形が止められた。
  再現入力に使える。`int(u, 16)` は再現できなかった。`cat ~/.claude/learning/code/README.md` は今も exit 2 で止まる。
  **決めること**: 判定式を直すか、運用文書を許可リストに入れるか（再現入力を先に作る）

### コード学習の形式と言語の一覧を見直す（ADR 0062） → 着手条件待ち

**決めること**: (1) 言語の一覧に足すか（`other` の record が出たとき）。(2) 形式が数える単位として合っているか。(3) 前提知識か答えかの線引きを直すか。
**着手条件**: (1) は `learning-store.py forms` に `other` の言語が現れたとき。(2) は運用して、形式が単位として変だとユーザーが感じたとき。(3) は年1回の棚卸し（ADR 0055）で、数えなかった支援の理由1行の中に答えを含むものが見つかったとき。
**材料**: `forms` の出力と、record 本文の「支援と再試行」。
(3) の着手条件が見る「数えなかった支援の理由」は、保存前に示す手順ごと ADR 0068 で廃止した（2026-12-09）。今の記録に残るのは、数えたヒントと「答えを含む前提知識としてヒントに数えた」の1行だけである。(3) を残すなら、何を材料に見るかを決め直す。

### defer の場面で理由を促すか → 着手条件待ち

AI の案に理由なしで乗る（defer）場面は、観測で約10件あった。今の理由の質問は学習イベントの中でしか出ないので、この場面には届かない。

別の材料（2026-07〜11 の会話記録129件）では、推奨の印を付けた問い19件のうち、本人が推奨以外を選んだのは0件だった。
この割合は、ADR 0057 の指標（理由の印がある返答の割合）とは別のものなので、比較の基準には使わない。defer の傾向を示す補足として残す。
案として、通常の確認で推奨を付けるときは、推奨の理由と並べて「選ばない場合に何を失うか」を1行書く。

**決めること**: 学習イベントの外の確認でも、一言だけ理由を促すか。
**着手条件**: grilling の推奨回答を外した後（2026-11-25、ADR 0057）の会話記録で、defer がまだ残るかを見る。数週間分のセッションがたまってから測る。
測り始める前に、ADR 0057 の見直す条件の「変わらない」とみなす幅と、目指す値をユーザーと決める（2026-12-02 に後回しにした）。
2026-12-09 に ADR 0069 が ADR 0057 を置き換え、推奨を伏せるのは `[Core]` の問いだけになった。`[Recommended]` の問いは推奨付きで、理由なしの一括承認を設計として認めている。そのため、全問で推奨を伏せていたのは 2026-11-25〜12-09 だけである。12-09 以降は `[Core]` への返答だけを数える。決める幅と目指す値も、ADR 0069 の見直す条件と照らして決め直す。

### 書籍の提示を検証付きで解禁する → 着手条件待ち

捏造を防ぐため、`skills/learning-mode/references/delta-supplements.md` は書籍名・記事名・URLを出すことを禁止している。
一次資料の URL は、`code-learning` の解説で出せるようになった（`skills/code-learning/SKILL.md:123-125`、`references/go-conventions.md`、PR #168）。
残っているのは、書籍の解禁と、★ Delta への広げ方だけ（2026-12-05 の棚卸し）。
2026-08-14 に**検証を通したものだけ解禁する**方針で合意したが、
レビュー訓練モードと同時に入れるとスコープが膨らむため保留。
レビュー訓練は、2026-09-17に `code-learning` skillの `Review` 形式として導入した（ADR 0012）。

**運用方針（合意済み）**

- 提示前に必ず検索して**実在・著者・版**を確認する。確認できなければ出さない
- **書籍単体で薦めない。** その場の判断に紐付けて出す
  （「◯◯を読め」ではなく「今回の見逃しの背景はこの考え方で、出典はこれ」）。
  紐付いていない推薦は読まれないまま消える

**着手条件**: `code-learning` の `Review` で、見逃しの背景を説明するために出典を示したくなったとき。
単独で入れても使いどころが無い。

**決めること**: 書籍を解禁するか。解禁するなら、`code-learning` の解説だけに限るか、★ Delta の `概念` 欄にも広げるか。

### 設計Predict の ★ Delta のヒント梯子（5段階） → 決めること

予測を外したとき、★ Delta で全開示せず段階的にヒントを出す。
ADR 0001 の A4 で**保留**にした。

2026-12-05 の棚卸しの時点で、範囲は設計Predict の ★ Delta に絞られた。コード学習はヒントを数えている（`skills/code-learning/SKILL.md:85-86`）。
設計Predict には、軸が足りないときの追加の問いが入った（ADR 0058）。★ Delta を段階的に開示する仕組みは無い。
下の「確信度が高かった miss」は、確信度の案を取り下げたので選べない。

**保留理由**: D4 で既に往復が1回増えている。同時に入れると摩擦が過大になる。

**決めること**: 入れるか。入れるなら**全ての miss に適用するか、
確信度が高かった miss だけに絞るか**（後者は確信度の実装が前提）。

**着手条件**: D4 の往復増が許容範囲だと確認できたとき。

### 軸そのものが妥当か（3軸で足りているか） → 決めること

`axis` の値の問題（2026-08-16 に `全軸充足` を追加して解決）とは別に、
**3軸（トレードオフ / 失敗モード / 前提の検証）が正しい分解なのかは未検証**。

現時点で言えるのは「まだ測れていない」ことだけ。軸評価が付いているのは28件で、
うちトレードオフは2件しかないが、これは得意だからではなく
**旧設計で構造的に検出できなかった**ため（→ `learning/README.md` の「集計する前に確認すること」）。
D1/D4 改訂後のエントリは7件（2026-08-16 時点）で、判定に足りない。

**取りこぼしの候補: 観測可能性**（壊れたときに気づけるか）。
「どう壊れるか」（失敗モード）とは別の問いだが、現状は失敗モード軸に吸収されて
記録に残らない。2026-08-16 のセッションだけで3回出た論点。

**決めること**: 4軸目を足すか、3軸のままにするか。
足すと既存28件との比較可能性が切れる（`rules/learning-mode.md` が
「軸を勝手に増やすな」と書いているのはこのため）。

2026-12-03 に軸を数える単位にした（ADR 0058）ので、軸の妥当性の重みが増した。
**着手条件**: ADR 0058 の後の版2の記録が10件たまったとき。`axes` の `recent` と本文で、3軸で拾えなかった論点（観測可能性など）を数える。
（旧条件「D1/D4 改訂後のエントリが20件」は、軸別の分布を `axes` で出せるようになったので、この条件に置き換えた）

### 概念ノート層を新設してエントリと相互リンクする → 決めること

ADR 0007 の A2（`docs/adr/0007-learning-mode-decision-layer-gate.md`）。2026-08-21 の測定で、供給した概念名（`fail-safe defaults` /
`failure domain` / `policy-mechanism separation` 等）は抽象度としては十分だが、
**23件に付いたまま一度も再訪されていない**ことが分かった。
エントリ間の相互リンク（wiki 記法・相対 `.md` リンク）は実質0件で、
「過去の判断原則との接続」節は23件あるが全て散文のためたどれない。

ADR 0001 の A5（カレンダー駆動の間隔反復）を却下した理由は
「エピソードは当時の文脈を再現できず orphan prompt になる」だった。
**概念ノートはこの制約に当たらない**（概念は元から文脈を剥がした単位）ため、
A5 の却下理由をこの案の却下根拠に流用してはいけない。

**決めること**:

- ノートの粒度（1概念1ファイルにするか、関連概念を束ねるか）
- エントリ側からの参照記法（`[[name]]` か通常の相対リンクか）
- バックリンクを手で書くか、生成物として作るか（生成物ならソースのみコミットする運用が要る）

**着手条件**: 無し。ADR 0007 の層ゲートが効いたかを判定する経路でもあるため、
D1〜D3 の運用が数週間回った時点で着手する。数週間はすでに過ぎた。2026-12-05 の時点で、store の records に相互リンク（`[[`）は0件。

### 実作業の外から題材を持ってくる → 決めること

ADR 0007 の A4。現在の発火は実作業に完全従属しており、
設定リポジトリを触っている期間は設定リポジトリの判断しか出題対象にならない
（2026-08-19 は11件中10件がメタ作業）。

**決めること**: 予測に対する「実際」を何で担保するか。
AI が正解を作ると差分フィードバックの信頼性が落ちるため、
**正解が外部に既に存在する題材**（マージ済み OSS PR、公開 postmortem）に
限定できるかを先に決める必要がある。

**着手条件**: 層ゲート（ADR 0007 D1）を入れた結果、題材の偏りがどれだけ解消したかを
測ってから。層ゲートだけで足りるなら不要になる可能性がある。

### `learning-mode` の改名と、常時読み込みの削減（2026-12-08 に見送り） → 着手条件待ち

経緯: コード学習が Skill ツールの発火として見えなかったため、本人が `rules/learning-mode.md` との違いを尋ねた。
そのとき、名前から設計判断用だと分からないと指摘した。
2026-12-08 のセッションで検討すると、本人の懸念は名前ではなく「skill が読み込まれて、学習が実際に回っているか」にあると分かった。
それは名前と関係なく確かめられたので（同日、設計Predictが判定から store への保存まで回った）、変更は見送った。

検討した案（再開時に読み直す）:

- **分割と改名**: 共通方針を `rules/learning-policy.md` に切り出す。残りを `rules/design-predict.md`、
  skill を `skills/design-predict/` にする。動作に効く参照（rules・skills・tests・manifest・CLAUDE.md の Codex 読み込み一覧・`.githooks`）だけを直し、
  ADR と学習storeの記録は旧名のまま残す。壊れ方として、Codex の必須読み込み一覧に新ファイルを足し忘れると、
  エラーも警告も出ないまま、共通方針が読まれなくなる。テストで一覧を検査してから移す
- **常時読み込みの削減**: 「設計かコードか」を共通方針で振り分け、必要なほうだけを読む案。
  ただし判定基準そのものは毎回要るので、遅延読み込みにできない（遅延させると、エラーも警告も出ないまま発火しなくなる）。
  実際にできるのは、発火した後にしか要らない記述（開示前の禁止事項など）を rule から skill へ移すことだけ。
  rule と skill の分け方は ADR 0021 を読み直してから決める。2026-12-08 時点の `rules/learning-mode.md` は約13KB で、
  共通方針が約6.9KB、設計固有の部分が約6KB。常時読み込み全体（rules と CLAUDE.md で約81KB）のうち、
  減るのは数KB という見積もり（未計測）
- `skills/learning-mode/references/observations.md`（学習外の観測の手順）も、設計Predictとは別の仕組みの資料で、同じ skill に同居している

**決めること**: 改名するか（人が読んで区別できることに、約250行の参照を直す価値があるか）。
常時読み込みを削るなら、どの記述を skill へ移すか。

**着手条件**: 名前の取り違えがもう一度起きたとき。またはコンテキストの圧迫が問題になり、常時読み込みの量を測るとき。

---

## フックの守備範囲の穴

### P3: heredoc の本文を除く処理を、フック間で共通化する

heredoc の本文を除く処理の写しが、3つのフックにある（`guard-agent-profile.py`、`guard-dangerous-bash.py`、
`guard-secret-read.py`）。どれも似ているが、戻り値と、終端が見つからないときの扱いが少しずつ違う。
`jp-doc-review.py`・`principle-review.py`・`report-evidence-check.py` は、`guard-dangerous-bash.py` の `strip_heredocs` を読み込んで使っている。
4つ目の写しだった `code-learning-check.py` は、2026-12-09 にフックごと撤去した（ADR 0068）。`hook_support.py` は会話記録の読み取りに役割を絞っているので、heredoc の本文を除く処理をそこへは入れなかった。

**決めること**: シェルの解析用に共有モジュールを新しく作るか。作るなら、3つの写しの違い（本文を返すか、引用した区切り語を区別するか）をどれに揃えるか。

### P3: Orca がグローバル設定へフックを差し込む

2026-10-30に、Orca（`/Applications/Orca.app`、フックの本体は `~/.orca/agent-hooks/`）が、
`~/.claude/settings.json` と `~/.codex/hooks.json` へ自分のフックを差し込んだ。
`~/.codex/hooks.json` はこのリポジトリの `codex/hooks.json` へのsymlinkなので、作業ツリーが汚れ、
Codex のランタイムテストが1件落ちた。`~/.claude/settings.json` は setup.sh が conflict として扱い、更新できなかった。
このときは利用者の判断で Orca のフックを外し、setup.sh で作り直した（元のファイルは setup.sh のバックアップにある）。
同じ日の18:36にも、Orca が `codex/hooks.json` へ再び差し込み（`codex/hooks.json.bak` も作った）、同じテストが落ちた。外して作り直しても、また差し込まれる。

2026-12-05 の棚卸しの時点では、差し込まれていない（`~/.claude/settings.json` の hook の数は template と同じ21件。`codex/hooks.json` に orca は0件）。
ただし `~/.orca/agent-hooks/*.sh` は 2026-12-03 に更新されていて、Orca はどこかで今も動いている可能性がある。

**決めること**: Orca を使い続けるか。使うなら、Orca のフックをテンプレートに取り込むか、
Orca がsymlink先（リポジトリ）へ書き込まないようにする方法があるか（Orca がいつ再び差し込むかは未確認）。

### P3: ADR 0045（pr-create の呼び出し許可）の原則レビューで出た問い

2026-10-30に番号を振り直したとき（0043→0045）、原則レビューが本文の中身について次を問うた。番号の振り直しとは別の話なので、そのときは直していない。

- 例外の基準「同じ守りをフックが受け持っているなら」に対し、結果の節はフックが `gh pr create` しか守らないと認めている。基準を書き直すか
- Codex で `/hooks` が未承認だとフックがスキップされるリスクを、誰が受け入れたかが書かれていない
- ADR 0040 の「背景」に足した取り消しの注記が、決定5の注記と重なる。背景の側を消すか

**決めること**: 上の3点を直すか。直すなら、基準の書き直しは判断のやり直しになるので、改めて考える。

### P3: secret 読み取りガード（ADR 0043）の残り

2026-10-30に、Claude Code の Read・Grep・Bash を対象にして入れた。
その後、案内を `show-config-structure` のフルパスにし（9ad60b4）、判定できないときのメッセージに発生箇所を出すようにした（886d467）。
次の点は残っている（2026-12-05 の棚卸しで確認）。

- **Codex への展開**: Codex には `permissions.deny` に当たる層が無いので、入れるならフックだけが守りになる。
  利用者は2026-10-29の時点でCodexを使っていない
- **組み立てたパス**: `python3 -c` や `node -e` の中でパスを組み立てて読む経路は止まらない（受け入れた抜け道）
- **フックのファイルが無いとき**: 既存の決まりで、止めずに通す。fail-close と食い違う
- **MCP のファイル読み取りツール**（serena など）: 対象外
- **`~/.claude/settings.json` の `ANTHROPIC_AUTH_TOKEN`**: 設定ファイルに値が残っている
- **プロンプトインジェクションによる持ち出し**: フックは文字列からの推定なので、AIが意図して回り込むと止まらない。
  OS のレベルで止めるには sandbox が要るが、SSH の git push や Go 製 CLI の TLS 検証が失敗するため、2026-10-29に見送った

- **リポジトリ配下の `.env` を `grep` で読む経路**: Read と `cat` は既存の deny が止めるが、`grep KEY .env` は止まらない（2026-10-30の最終レビュー）
- **例外にした場所の広さ**: `.claude/projects`（会話記録）と `.claude/plugins` は丸ごと読める。過去に出た値を読み直しうる
- **読み口の行モード**: キーの位置にある大文字スネークの値（s3fs の passwd 形式のアクセスキーIDなど）がキー名として出る
- **フックの入力の `cwd`**: 前の Bash 呼び出しの `cd` を反映するかは未確認
- **前置きの代入をインタプリタが読む経路**: `F=<パス> python3 -c "open(os.environ['F'])"` のように、前置きの代入で渡したパスは判定しない（自動レビュー5回目）
- **HOME への書き込みの残りの形**: `HOME[0]=`、`-vHOME`（つなげた形）、`declare -n` で HOME を指す形（自動レビュー6回目）
- **chmod のモードの解釈**: `chmod --reference=x` など、モード以外の指定を権限を絞る変更と取り違えうる（自動レビュー6回目）
- **リポジトリ配下の deny に無い名前**: `.env.staging`・`.env.test`・`terraform.tfvars`・`*.pem`・`credentials.json` は通る。
  `grep -rn password .`、`find . -name '.env*' -exec cat {} \;` のように名指ししない読み方も通る（2026-10-30の security-reviewer、Medium）
- **644 の secret 入りファイル**: `~/.zshrc`・`~/.zshenv`・`~/.profile`・`~/.kube/config`・`~/.config/gcloud/**` などは、deny に無く権限も 644 なので通る（同 Medium）
- **ファイルを読まずに secret を出すコマンド**: `git config --list`、`git remote -v`（URL にトークン）、`gh auth token`、`terraform output`、
  `kubectl get secret -o yaml`、`security find-generic-password -w`、`python3 -c 'print(os.environ)'` などは検査していない（同 Medium）
- **fail-open の残り**: `resolve_home()` が try の外にある。python3 が無い・10秒のタイムアウトは非ブロック（同 Low）
- **例外にした場所**: `~/.claude/shell-snapshots`・`session-env`・`file-history` の中身と権限は未確認（同 Low）
- **疑わしいコメントの判定**: 行の残りに目印（`}` など）があるかで決めている。`${...}` と `$((...))` の入れ子の深さを追って、深さ0の語の頭だけをコメントとして扱う形にするか（自動レビュー11回目の High。2026-10-30から、指摘は High も含めて backlog に積むと利用者が決めた）
- **自動セキュリティレビューが毎回新しい指摘を出す件**: 原因は、レビューがコミットごとの差分を対象にすること、bash の文法を文字列解析で真似る方式に終わりが無いこと、レビュワーが脅威モデル（事故だけ）を知らないことだと見ている。
  effort は主因ではない（レビュワーはプラグイン側の Opus で動き、セッションの effort は関係しない）。
  **決めること**: `.claude/claude-security-guidance.md`（プラグインがレビューのプロンプトに足すプロジェクト規則）に、脅威モデルと ADR 0043 で受け入れた限界を書くか。sandbox へ移るか
- **置換の中のコメントと ANSI-C のエスケープ**: `$(...)` の中の `#` コメントや、`$'\x2e'` のような ANSI-C のエスケープを、bash と同じには読まない（自動レビュー8回目の Medium）
- **rm で対象範囲のディレクトリを消すと止まる**: 中身は出さないので止めすぎ（2026-10-30の実機確認）
- **インタプリタを含むコマンドの単一引用符**: コマンドのどこかに `sh`・`python3` などがあると、単一引用符の中の `$KEY` も止める。`echo '$KEY'; sh x.sh` のように、インタプリタが別の単純コマンドにある場合も止まる（2026-10-30、止めすぎる側を選んだ）
- **小文字の secret 変数**: 小文字の名前は、同じコマンドで `=` で代入したときだけ判定する。前の Bash 呼び出しやシェルの起動時に設定した
  `$github_token`、`read token` で読んだ変数は通る（2026-10-30に受け入れた）
- **疑わしいコメントの `'`**: `extract_substitutions` が除かなかったコメント（`}` などを含むもの）の `'` を、`expandable_text` が単一引用符の始まりとして扱い、
  次の `'` まで飲み込む。`# don't print ${X}` の次の行の `echo "$GITHUB_TOKEN"` が通る（2026-10-30の security-reviewer、Low）
- **HOME の差し替え先の検査**: `is_new_temp_dir` は `normpath` の文字列だけで判定し、`realpath` も、実ホームが `/tmp`・`$TMPDIR` の配下にあるかも見ない。
  `/tmp` の下にホームを指す symlink がある場合や、ホームが `/tmp` 配下のコンテナでは、差し替え後の `~` が判定とずれる（同 Low・自動レビュー Medium。macOS の普段の環境では起きない）
- **判定できないときのメッセージに出すパス**: `describe_error` は `OSError.filename` をそのまま出す。実際に入るのは deny 一覧の正本（`settings.json.template`）のパスだけと見ているが、
  `expandvars` で展開した値が入る経路が理論上ある。パスを出すのは、正本のパスと一致するときだけにするか（2026-11-11 の security-reviewer F1、Low。読んだだけで測っていない）
- **`describe_error` 自身の例外**: `except` の中で `describe_error` が例外を投げると、python3 が exit 1 で終わり、ブロックにならずに通る。例外を投げる要因は見当たらない。
  try で囲み、失敗したらメッセージに出すものを例外の型名だけに戻すか。`suspicious_after_error` の `realpath` も同じ形（2026-11-11 の security-reviewer F2、Low）
- **deny 一覧を読めないときに入力の見た目で通る経路**: 例外が出ても、入力に `~/.` などが無く cwd も対象範囲外なら exit 0 で通る。
  一覧を読めないなら、リポジトリ配下の `.env` のような deny 対象も判定できていない。一覧を読めないときだけは、入力に関係なく止めるか
  （2026-11-11、コンテナで `settings.json.template` が配られずに起きた不具合の調査で見つけた。同日の security-reviewer F3 も同じ指摘）
- **例外の場所の中を symlink を辿って走査する経路**: ディレクトリは入口の実体パスだけで判定するので、`grep -R`・`rg -L`・`find -L ... -exec cat` は、
  例外の場所の中から ~/.config の secret を指す symlink を辿って読める。`.claude/projects` などの既存の例外にもあった限界で、
  2026-12-02 に設定リポジトリの7つの場所を例外に足して範囲が広がった（同日の security-reviewer F1、Low。コードを読んだだけで、実機では未確認）。
  symlink に限らず、deny 一覧に当たる子孫（例外の場所の中の `.env` など）も、`grep -r` で入口を指定すれば読める
  （PR #157 の CodeRabbit、Minor。例外の場所に `.env` を置く形は普段の作業で起きないので見送った）
- **設定リポジトリの場所に secret を置かない前提**: 2026-12-02 に `~/.claude` の rules・agents・skills・hooks・commands・output-styles・bin を例外にした。
  当日は `~/.claude/skills` 配下（リンク先を含む）に owner-only のファイルが0件だったが、skill が権限600（本人だけが読める）の設定ファイルを置くようになっても気づく仕組みは無い。
  ホストの `~/.claude/skills` は実体のディレクトリなので、ホストでも判定が緩んだ（同日の security-reviewer F2、Low。判定に迷った）

**決めること**: Codex を再び使い始めたら、フックを `codex/hooks.json` にも登録するか。
`ANTHROPIC_AUTH_TOKEN` を `apiKeyHelper` などで settings.json の外へ出すか。
フックのファイルが無いときに、secret 読み取りガードだけは止めるようにするか。
sandbox を、`excludedCommands` で git や Go 製 CLI を外に出す形で入れ直すか（入れるなら、外に出したコマンドは守られない）。

PR #17 の本文にレビュー観点として書いたが、マージで参照されなくなったため移した。
**PR 本文は残課題の置き場にならない。**

### terraform の state 書き換えが `state` サブコマンドの外にもある

`guard-dangerous-bash.py` は `terraform state` 配下を allowlist で守っているが、
以下は `state` の外なので対象外。

- `terraform import` — state にリソースを書き込む
- `terraform taint` / `untaint` — 次の apply での再作成を予約する
- `terraform apply -replace=ADDR` — 同上。ブランチが遅れているときのみ別フックが止める

**決めること**: allowlist の範囲を `terraform` のトップレベルまで上げるか、
これらを名指しで足すか、対象外のままにするか。
トップレベルまで上げると `fmt` `validate` `version` まで巻き込むため、
そのままでは摩擦が大きい。

**着手条件**: terraform を扱うリポジトリで `import` を実際に使う場面が出たとき。

### 共同作業ブランチへの force push は素通りする → 受け入れ済み（2026-08-16）

force push を対象 ref で判定する形に変えた（保護ブランチ以外は通す）。この例外が
成立する前提は**そのブランチに自分以外がコミットしていないこと**だが、フックは
それを検査していない。上書きされたコミットの退避先は上書きした本人のローカル
reflog だけなので、他人が push したブランチでは復旧経路が無い。

リモートの ref に誰のコミットがあるかは push 前には確定しない（fetch が要り、
fetch 直後でも競合しうる）。フックの層では原理的に見切れない。

**決めたこと**: 受け入れる。実際に事象が起きてから対応する。
**着手条件**: 共同作業ブランチへの force push で実際にコミットを失ったとき。

### `--all` / `--mirror` の判定が denylist になっている

`GIT_PUSH_BROADCAST_FLAGS` は3つを名指しする denylist。git が新しい一括更新フラグを
足すと「対象を特定できた」側に落ちて通る。`TERRAFORM_STATE_READONLY` が allowlist を
選んだ理由（新しい操作は止まる側に入る）と方針が揃っていない。

**決めること**: push の位置引数解析を allowlist 側へ寄せるか、現状維持か。
**着手条件**: git が新しい一括 push フラグを追加したとき、または誤判定を観測したとき。

2026-10-23（PR #104）に、略記（`--al`・`--b`・`--mi`）は接頭辞で拾うようにした。名指しの denylist であることは変わっていない。

---

### 入れ子のシェルと環境変数で判定対象を見失う

2026-10-01 のセキュリティレビューの指摘（以前からある穴）。`guard-dangerous-bash` は
次の形では commit や移動先を見失う。前置き（time / exec / nohup / command / builtin / env）、
予約語、リダイレクト、先頭の `NAME=value` は除去するようにした。

- `bash -c 'git commit'`、`x="$(git commit -m y)"`（文字列が1トークンで解析されない）
- `GIT_DIR=` / `GIT_WORK_TREE=` / `git -c core.hooksPath=...` による対象・フックの差し替え
- 引用符で名前を隠した CDPATH の設定（`export "CDP"ATH=...`）
- 値を取る前置きのオプション（`env -u NAME`、`env -C DIR`、`exec -a NAME`）と、
  `sudo` / `timeout` / `nice` / `xargs` のような前置きコマンド
- プロセス置換 `<(...)` / `>(...)` の中のコマンド
- リダイレクト直前の数字を fd とみなすため、`cd 2 >/dev/null` の `2` を引数として扱えない
- `${v/ #/y}` のようにパラメータ展開の中の空白の直後にある `#` を、コメントの始まりとみなす
- 環境変数で渡すgitの設定（`GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_n` / `GIT_CONFIG_PARAMETERS`）。
  先頭の `NAME=value` を取り除いて判定するので、refspecを省略したforce pushで `push.default` を差し替えられても検出できない。
  `git -c` で渡す形は、2026-10-03に止めるようにした
- force pushの宛先の判定に残った穴（2026-10-03のセキュリティレビューの指摘、Low・未検証）。`refs/heads//main` は `/main` とみなされて通る。
  大文字と小文字を区別しない保存先（macOSのローカルbareリポジトリなど）では `Main` が通る。これらの宛先をgitが受け付けるかは、確かめていない

**決めること**: どこまで追うか。入れ子のシェルの解析はシェル意味論の再実装に近づく。
追わない範囲は「確定できない」として止めるか、制約として受け入れるか。

**着手条件**: この経路での取りこぼしを観測したとき。

### `warn-branch-behind-main` が、https のリモートで fetch が止まると通る（2026-10-23 の調査）

深刻度は低。未再現。fetch の時間を制限しているのは `GIT_SSH_COMMAND` の ConnectTimeout だけなので、
https のリモートで fetch が止まると、フック全体のタイムアウト（Claude 30秒、Codex 10秒）に達し、止めずに通る。
同じ調査で見つかった前置き（`rtk` など）と `tofu` の件は、2026-10-23 に直した。

**決めること**: fetch 全体の時間を制限するか（`timeout(1)` が無い環境への備えが要る）、制約として受け入れるか。
**着手条件**: https のリモートで terraform を扱うリポジトリが出たとき。

### `warn-branch-behind-main` の判定を正規表現で続けるか（2026-10-23 のセキュリティレビュー）

2026-10-23 に、レビューで見つかった書き方（値を取る前置きのオプション、コマンド名の別表記、リダイレクト、行継続、
バッククォート、taint など）は正規表現を広げて読むようにした。残るのは、正規表現では直せない安全側の誤検知だけ。

- 引用符の中の `; terraform apply`、ヒアドキュメントの行頭の `then terraform apply`、閉じるバッククォートの後
  （``echo `date` terraform apply``）でも止まる

guard-dangerous-bash にも値を取る前置きのオプションなど同じ部類の穴がある（上の「入れ子のシェルと環境変数で判定対象を見失う」）。

同じレビューで、次の書き方はまだ通ると分かった（未再現。コードを読んで判断した）。guard-dangerous-bash も `sudo` や入れ子のシェルは追っていない。
- 入れ子のシェル: `bash -c "terraform apply"`、`eval "terraform apply"`。引用符を区切りに足すと拾えるが、
  `git commit -m "terraform apply を直す"` のようなコミットメッセージまで止まる
- 前置きのコマンド: `sudo`、`timeout 600`、`nice`、`xargs`、`aws-vault exec p --` などの認証情報のラッパー
- 別のコマンド名: `terragrunt apply`、`$TF apply`
- 引用符で囲んだサブコマンド（`terraform "apply"`）、空白を含む引用符付きのオプションの値（`-chdir="my dir" apply`）
- 対象のサブコマンドに `test` が無い（実際のリソースを作ることがある）

**決めること**: guard の同じ穴を直すときに、前置きの解析を共通のモジュールへ切り出し、このフックもそれを使うか。
**着手条件**: guard の前置きの解析を直すとき、または誤検知が作業の邪魔になったとき。

### Codex の `apply_patch` で、パッチの本文を Bash のコマンドとして検査してしまう（2026-10-23 の調査）

深刻度は中。合成した payload では再現した。実機の Codex で `apply_patch` がこの形で届くかは未確認。

- `codex/hooks.json` は guard-dangerous-bash を matcher 無しで登録している。そのため、全ツールの `tool_input.command` が検査に入り、
  `apply_patch` ではパッチの本文が入る（`codex-model-switch-hook.py` がその前提で書かれている）
- 本文に引用符が1つだけあり、`git`・`rm` などの語を含むと、解析できないとして止める（例: `+Don't git push here.`）。
  個人用のセッションでは、guard-agent-profile も「codex's」のような語で止める

**決めること**: matcher で Bash（shell）に絞るか、各フックで `apply_patch` を除くか。
**着手条件**: Codex で実際に誤検知を観測したとき、または Codex のフック対応を進めるとき。

### ほかのフックの小さな穴（2026-10-23 の調査、どれも深刻度は低）

2026-10-23 に、guard-agent-profile の起動の見逃し、block-commit-on-merged-pr の rtk、require-full-tests-before-pr の cwd が無いときの素通し、skill-read-check の一部だけの Read を直した。残りは、そのレビューで出た Low、Codex に関係するもの、未確認のもの。

- guard-agent-profile（2026-10-23 のセキュリティレビューで残った Low。コードを読んで判断した）:
  - 誤検知: 前置きより後ろにある引用符付きの引数が claude / codex で始まると止まる（``time git commit -m "Claude の設定を直す"``、`xargs grep "claude code" .`）
  - 見逃し: 前置きより後ろでパッケージを起動する形（`timeout 5 npx -p foo -- claude`）、`env -uCODEX_HOME codex`（-u に値を続けた形）
  - オプションの値を数え上げる方式の限界なので、直すなら guard の前置きの解析と合わせて考える
- require-full-tests-before-pr: matcher が Bash だけなので、Bash 以外（MCP など）で PR を作る経路は見ない（jp-doc-review も同じ）。未確認
- skill-read-check: Bash の `head` / `sed -n` で一部だけ読んだ場合も、パスがあれば読んだと数える（2026-10-23 に Read の offset / limit だけ直した）
- detect-parallel-sessions: 列挙が `pgrep -x claude` だけなので、Codex のセッション同士の並列は検出しない。未再現
- check-codex-base-provider: `profile` で provider を選ぶ構成や、`-c model_provider=` による上書きを考慮しない。未再現
- codex-model-switch-hook: 切り替えが無いときでも、例外（cwd のディレクトリが消えたなど）で exit 2 になり、Codex の全ツールが止まりうる。未再現

**決めること**: 個別に直すか、まとめて1回で直すか。
**着手条件**: 該当するフックを触るとき、またはその経路で問題を観測したとき。

---

---

## フックの cwd 解決

### payload に cwd が無いときのフォールバック → 決めること

`guard-dangerous-bash.py` は `payload.get("cwd") or os.getcwd()` で判定対象を決める。
`cwd` が無いとき、**フックプロセスがたまたま居るディレクトリ**で判定する。
無関係なリポジトリのブランチを見て誤ブロックする、あるいは見るべきリポジトリを
見ずに素通しする可能性がある。

実際にこの経路がテストへ漏れた（`cwd` を渡さないテストが、チェックアウト中の
ブランチ次第で結果を変えた）。テスト側は既定 cwd を中立化して直したが、
**本体のフォールバックはそのまま**。現在の挙動は
`TestMissingCwdFallback` で意図的に固定してある。

**決めること**: `cwd` が無いときに (a) 現状どおり `os.getcwd()` を使うか、
(b) 判定不能として repo 依存のチェックを飛ばすか。
(b) は保護ブランチのブロックを取りこぼす方向なので、単純に安全とは言えない。

**関連**: `warn-branch-behind-main.sh` は payload の `cwd` を見ず、
プロセスの `cwd` だけで判定している。2つのフックで解決方法が揃っていない。
どちらかが正しいならもう片方は間違っている。

`detect-parallel-sessions.sh`（SessionStart フック）も同様に、payload は
`cat >/dev/null` で読み捨て、判定には `pwd -P`（プロセスの cwd）だけを使っている。
`warn-branch-behind-main.sh` と同じ側に付いたことで3フック中2つがプロセス cwd
派になったが、これは「多数派だから正しい」根拠にはならない。揃っていない問題
そのものは未解決のまま。

**着手条件**: ホストが `cwd` を渡さない事例を実際に観測したとき。
（旧条件の「フックを別ホスト（Codex CLI）へ配線するとき」は、666d4c5（2026-08-18）でガードを Codex へ配線したときにすでに満たしていたので外した。
2026-12-05 の棚卸し）

---

## terraform state の機密性

### フックでは囲めない持ち出し経路 → 別の層で決めること

`guard-dangerous-bash.py` が塞いだのは terraform 経由の主要経路
（`state pull` / `output -json` / `output -raw` / `show -json`）のみ。

**塞げないもの**: local backend では state はただのファイルなので、
`cat` `grep` `cp`、任意の言語のワンライナーから読める。
**任意のコマンドから読めるものを Bash のトークン判定で囲むことは原理的にできない。**

現状のフックは「普通に作業しているエージェントが目立つ経路で結果的に漏らす」
ことは防ぐが、それ以上の保証はない。中途半端な防御を守られている証拠と
読み替えないこと。

**決めること**（どれを採るか。複数可）

1. remote backend + 保存時暗号化 + アクセス制御に寄せて、そもそもローカルに
   平文の state を置かない
2. state に秘密を入れない設計へ寄せる（外部シークレットマネージャ参照に置き換える）
3. `.githooks/pre-commit` の検査を state 由来の値に対しても効く形にする
   （ランダム生成のパスワードはパターン検査では捕まらないため、現状は素通りする）

**着手条件**: terraform を扱うリポジトリで、state に秘密が入る構成を実際に採るとき。

---

## 設定リポジトリのworktree対応（ADR 0031）の残り

PR #74 のレビューで見送ったMinor。どれも、通常の構成では止まる側に倒れるか、警告が出る。

### P3: pre-commitが本体の定義を探す方法を堅くする

**決めること**: 次の3点を、まとめて直すか個別に直すか。
- common-dirの親を作業ツリーとみなしている。`--separate-git-dir` などの構成では外れる。`git worktree list --porcelain` の先頭から本体を求める形にするか
- worktreeに空の `patterns-local.txt` があると、本体の定義が使われない（黄色の警告は出る）。本体の定義と結合するか、本体を優先するか
- `exists()` を `is_file()` に替え、本体の定義に切り替えたときは読んだパスを表示するか

**着手条件**: 本体以外の構成でこのリポジトリを使うとき、またはworktreeで定義の取り違えが起きたとき。

### P3: `bin/detect-parallel-sessions` をworktreeから実行すると、本体のセッションが出ない

スクリプトは「自分と同じ作業ツリーにいるセッション」を返す仕様なので、worktreeから実行すると本体のセッションは出ない。
2026-10-22に、この結果を「本体に誰もいない」と読み違えた。規約の「本体でブランチを切る前に実行する」は、本体から実行することを前提にしている。

**決めること**: スクリプトにオプションを足して本体のセッションも出せるようにするか、worktreeから実行されたら標準エラーで注意を出すか、何もしないか。

**着手条件**: 読み違えがもう一度起きたとき。

### `bin/detect-parallel-sessions` が、見つけたセッションが何をしているかを出さない

2026-12-04 にユーザーから頼まれた。出力は PID と作業ディレクトリだけなので、待つか進めるかを決められなかった。
そのときは手で次の順に調べた。`ps eww` で相手のプロセスの `CMUX_PANEL_ID` を取り、
`cmux list-panels --workspace <ID>` でタブの題（例: 「コード学習を形式で数える (feat/t4-code-learning-forms)」）を引き、
`gh pr list --head <ブランチ>` で PR がマージ済みかを見た。相手の会話記録は `guard-secret-read.py` が止めるので読めない。

あわせて分かったこと: 相手は `EnterWorktree` で worktree へ移っていたが、プロセスの作業ディレクトリ（`lsof` の cwd）は本体のままだった。
つまり、このスクリプトは worktree で作業中のセッションも「本体にいる」と出す。検出の誤りなので、表示を足す前に扱いを決める必要がある。

**決めること**: 表示に何を足すか（cmux のタブの題、ブランチ、PR の状態のどれか）、cmux の外で動くセッションをどう出すか、
cwd が本体のままの worktree セッションを「本体にいる」から外すか。

---

## 並列セッション検出フックの残課題

### 対象外リポジトリでも「衝突している」ことだけは伝えたい

現在のフックは「分離すべきか」と「何か伝えるべきか」を1つの除外判定にまとめており、
検出より**手前**で抜けている（`hooks/detect-parallel-sessions.sh` の除外判定）。
この2つは本来別の問い。分離できないリポジトリでも、衝突していることは伝えたい。

**動機**: 本ブランチの作業中に実際に事故が起きた（無関係なコミットが他人のブランチに混入）。

**決めること**: 除外判定を検出の**後ろ**に移し、対象外リポジトリでは別の文面
（「衝突しているが分離できないので共有ルールに従え」）を出すか、現状どおり完全に黙るか。
フックの挙動と fail-open のコスト構造が変わるため、別タスクとして扱う。

**着手条件**: F4 の規約追記だけでは事故が防げなかったと分かったとき。

### 動作中のエージェントの規約が背後で入れ替わる → 決めること

`~/.claude/rules` は本リポジトリの作業ツリーへの symlink であるため、別セッションが
本体でブランチを切り替えると、**動作中のエージェントが読む規約の内容が入れ替わる**。
エージェントに届く通知は「ファイルが変更された（意図的な変更）」としか読めず、
**編集とブランチ切替を区別できない**。結果、巻き戻った旧規約を現行規約として扱う。

`rules/parallel-worktree.md` は「worktree 側の編集が本体に反映されない」方向のみ扱っており、
この逆方向（本体の切替が動作中エージェントに影響する）を扱っていない。

**発生例**: 2026-08-13。規約が 25 コミット分巻き戻った状態で作業が進行した。
ただし**実際の判断は誤らなかった**（セッション前半に新しい規約を読んでいたため）。
現実化したのは潜在的な危険であって損害ではない。

**決めること**: 検知を入れるか、入れないか。
設計案（`UserPromptSubmit` フックで HEAD を監視し、動いていれば切替・動いていなければ編集、
と一意に判定する）は検討済みだが、2026-08-16 に**見送りと判断した**。理由は次の3点。

1. 発火条件が狭い（並列稼働 × セッション途中の切替 × 規約差が判断に効く、の連言）
2. 全リポジトリ・全セッションのプロンプト毎に git 呼び出しという恒久コストが乗る
3. 既存の `detect-parallel-sessions.sh` と重なる。**同フックの未解決の穴（上記項目）を
   塞ぐ前に3つ目の機構を足すのは順序が逆**

**着手条件**: 規約の巻き戻りが原因で**実際に誤った判断をした**とき。
潜在的な危険の再発だけでは着手しない。

**参照**: 設計と費用対効果の評価は `cw-workspace-local` の
`docs/superpowers/specs/2026-08-14-local-layer-and-rules-drift-design.md` に記載。

### 列挙を `pgrep` から `ps` へ替える選択肢

macOS の `pgrep` は呼び出し元の祖先プロセスを返さない（実測で確認）。現状は
祖先集合による除外で pgrep の挙動に依存しない形にしたため実害は無いが、
`pgrep` が祖先を返さないぶん**検出漏れ**の可能性は残る。
`ps -Ao pid=,comm=` + basename 一致なら全プロセスを拾えることは実測済み。

**決めること**: 置き換えるか、現状維持か。列挙器の変更は影響範囲が広く、
現時点で観測された不具合は無いため見送っている。

**着手条件**: 検出漏れ、または単独セッションの誤警告を実際に観測したとき。

---

## 並列化の判定と統合

### 並列化の判定と統合を作るか

複数タスクの並列可否を判定し、サブエージェントを起動して並列に進め、結果をまとめる仕組み。
2026-10-22に作るものを「完了条件の固定」（`rules/fix-completion-criteria.md`、ADR 0039）へ変え、この仕組みを作るかは事例を溜めてから決めることにした。

**決めること**: そもそも作るか。作るなら、形・発火・任せる範囲・名前。

**着手条件**: 2026-11-22ごろの見直しで、事例を見て「作る・作らない・もう少し待つ」を決める。
2026-12-05 の棚卸しの時点で、見直しの日は過ぎたが、まだ見直していない。事例は2件になった。
見直しの日を付け直すか、今決めるかを決める。

**事例欄**（作業中に「並列にできた（または並列にした）」と気づいたら、ここに1行追記する。`rules/fix-completion-criteria.md` の指示）

- 2026-10-22、ある脆弱性への対応: 修正のPRと報告資料（社内wiki）を並列で進めた。下の材料を参照
- 2026-12-05、backlog の棚卸し: 131項目を章ごとに6つへ分け、読み取り専用のサブエージェントで並列に照合した。メインは根拠を抜き取りで確かめて集約した。
  6つのうち3つは auto mode の分類器に起動を止められ、利用者が権限モードを変えてから起動し直した。2つは報告を返さずに終わり、催促して受け取った

#### 材料: 2026-10-22の事例

並列で進めたのは次の2つだった。本体のエージェントが修正のPRを作り、バックグラウンドのサブエージェントが社内wikiに報告資料を書いた。

| 観点 | 状況 |
|---|---|
| 書き込み先 | 修正はGitのブランチ（worktree）、資料はwikiのページ。重ならない |
| 入力 | どちらも、それまでの調査結果だけで始められた |
| 後から渡す情報 | 資料側は修正の成果（PRのURL、レビュー後に確定した事実）を必要とした。親が途中から追加指示で渡した |
| ユーザー確認の時点 | 資料側は投稿の直前に1回だけ必要だった。日本語レビューのフックが承認を求めたため。親が `AskUserQuestion` で聞いて中継した |
| 共有資源 | ほぼ無い。Dockerは修正側だけが使った |
| 想定外 | 資料側が投稿でフックに止められ、承認待ちで一度戻ってきた。親が中継の手順を知らなければ、止まったままになっていた |

#### 材料: 既存の仕組みで賄える部分と賄えない部分

| 段階 | 既存で賄える | 賄えない |
|---|---|---|
| 発火 | superpowers の `dispatching-parallel-agents` の description にモデルが合うと判断したとき | 複数タスクがあれば必ず判定する強制 |
| 判定 | 状態を共有しないか、同じファイルを触るか（dispatching）。writing-plans の Files / Interfaces | 書き込み先（Gitの外も含む）、ユーザー確認の時点、後から渡す依存、共有資源 |
| 起動 | 同じ応答で複数呼ぶ | 並列か逐次かの切り替え、worktreeの割り当て、バックグラウンド実行と途中からの追加指示 |
| 中継 | 無い | 承認待ちで戻ったサブエージェントの扱い。エージェントの報告をユーザーの承認として扱わないこと |
| 統合 | 要約を読む、衝突を確かめる、全体テスト（dispatching） | Gitの外の成果物の確認、マージ順、統合後の検証 |

#### 材料: 未解決事項

- agent teams が使えるか（`CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1` を残す決定との関係）
- Workflow ツールは、ユーザーの明示が無いと呼べない。この仕組みから使わないか、勧めるだけにするか
- 「既存に無い」の反証条件のうち未確認のもの: managed settings や `--plugin-dir` から読み込まれるプラグイン、組み込み `workflow-authoring` の本文、
  キーワードを使わない言い回し（「同時に」「分担」など）

---

## superpowers の実行フロー

### SDD のレビュー完走を検証する → 着手条件待ち

`subagent-driven-development` はタスクごとに実装 → レビュー → 修正ループを回すが、
**その一連が最後まで回ったことを検証する手段が無い**。台帳（`.superpowers/sdd/<計画>/progress.md`）
はエージェント自身が書くため、書き漏れても誰も気づかない。

確かな事例は2026-07-27〜28 の別リポジトリの1件だけである（2026-08-10 に確認）。
全8タスクのうち最終タスクだけ `review clean` もコミット範囲も無く、実装者ブリーフとレビュー報告も無かった。
最終レビュー後に消すはずの作業ディレクトリも残っていた。生成物はドキュメント1件で、実害は無い。

**2026-12-07 の調査で、ほかの「事例」は数え間違いだと分かった。**
`executing-plans`（インライン実装）も同じ見出し `# SDD ledger` の台帳を同じ場所に書く。
その完了行は付属の `task-done` が書く `Task N: complete (commits …, tests: <コマンド> → <結果>)` の形である（superpowers 7.0.2 の `executing-plans/scripts/task-done:53`）。
インライン実装ではレビュワーを立てず、各タスクの関門は TDD とするのが正しい手順である（同 `executing-plans/SKILL.md:17`）。
2026-12-05 の棚卸しと 12-07 の最初の説明では、この形を「レビュー抜け」と数えていた。

- 2026-11-17〜18（Go のツール）と 2026-12-01〜02（文書の運用）の台帳を書いた実行は、会話記録で `superpowers:executing-plans` を呼んでいた。インライン実装で、抜けではない
- 本体の 2026-09-22 の台帳も、完了行がインライン実装の `tests:` の形
- 本体の 2026-09-20 の台帳は完了行が規定の形ではないが、レビュー用の差分ファイルが2つ残っており、レビューは回っていた可能性が高い
- 最新版の SDD はこのリポジトリで 2026-12-03・12-05 に回り、レビュワーをそれぞれ10回・16回起動し、作業ディレクトリも消えていた
- 2026-09-22〜30 のベンチマークの台帳は、Claude Code の会話記録に計画名が無かった（Codex の記録は読んでいない）。未確認

**決めたこと（2026-12-07、ユーザー）**: 今はフックも散文も足さない。
PR 作成時に台帳を検査するフックを一度書いたが、インライン実装の台帳との見分けがつかず、実物の6リポジトリすべてで止まったので捨てた。

**着手条件**: SDD（`subagent-driven-development` を呼んだ実行）で、レビュー抜けがもう一度見つかったとき。
そのときは、`tests:` の形の完了行（インライン実装）を通し、`review clean`・`parked`・`tests:` のどれも無い完了行だけを止める案から考える。

本体の `.superpowers/sdd/` に残っていた使い終えた作業ディレクトリ5つ（2026-08-20・09-20・09-22・codex-adaptive・todo）は、2026-12-07 にユーザーの判断で消した。

---

## design doc に埋もれている未検証事項

`docs/superpowers/specs/` に「未検証」と書いたまま backlog へ上げていなかったもの。
**spec は設計時点の記録であって、残課題の置き場にはならない**（PR 本文と同じ問題）。

### `ANTHROPIC_BASE_URL` と headroom 設定の衝突

`docs/superpowers/specs/2026-07-31-rtk-integration-design.md:11,88` — headroom 導入を
「既存の `ANTHROPIC_BASE_URL` との衝突リスクが未検証」として先送りしたまま。

**決めること**: headroom を入れるか。入れるなら衝突の有無を先に実機で確認する。
**着手条件**: headroom が必要になったとき。

### 認証プロファイル切り替えの「未検証事項5」

`docs/superpowers/specs/2026-08-01-auth-profile-switching-design.md:52,107` — 未検証事項5と
そのフォールバック節が残っている。設計は入れたが、前提が成立しているかを確認していない。

**決めること**: 検証するか、フォールバック側の設計に倒すか。
**着手条件**: プロファイル切り替えを実際に使うとき。
2026-12-05 の棚卸しで、満たしたと判断した。`bin/ccp` は使われている（f0647fe、ADR 0056:24 で会社用の modelPicker が消えることを確かめた）。
ただし確かめたのは modelPicker で、env の優先順位を検証した記録は無い。`ccp` で切り替えたセッションで、spec の未検証事項5に書かれた env の値が実際に効いているかを見る。

---

## フックの実行環境

### P3: 保護ブランチ上のローカルマージを止めていない経路

2026-10-23に、main / master 上の `git merge` を止めた。そのときの自動セキュリティレビューの指摘のうち、次を残した。

- main 上の `git pull origin feat/x` のように、取り込む ref を指定した `git pull` で、作業ブランチを取り込める。
  main の更新に使う `git pull` は通すと決めたので、引数の無い形と区別するかどうかは決めていない
- `git -c alias.m=merge m feat/x` のような alias、`git cherry-pick` / `git rebase` / `git am` でも main を進められる
  （`bash -c` と同じく、既知の限界として扱っている）。`git symbolic-ref` などでブランチを変えた後の merge も追わない
- `git switch main && git commit` のように、同じコマンドの中で main へ切り替えた後のコミットは通る（以前からある穴）。
  merge と同じく切り替え後を一律に止めると、`git switch -c <branch> && git commit`（CLAUDE.mdの復帰の手順）まで止まる
- `git --git-dir=... merge` / `--work-tree`（`-C` しか追わない）、`/usr/bin/git merge` や `\git merge`（先頭が `git` でない）、
  `git fetch . feat:main` のような ref の直接更新も通る。commit 側と同じく以前からある穴

**決めること**: ref を指定した `git pull` を止めるか。止めるなら、通す形（引数なし、`--ff-only` だけなど）をどこまでにするか。
エージェントがこの形でローカルマージした事例が出たら着手する。

### P2: guard-dangerous-bash が「検査できなかった」を通す経路の残り

2026-10-12に、gitの照会のタイムアウトと起動失敗では止めるように直した（`GitQueryFailed`）。そのときのsecurity-reviewerの指摘のうち、
この変更より前からある次の穴を残した。

- 想定していない例外（`UnicodeDecodeError`、cwdが消えたときの `os.getcwd()`、オブジェクトでないJSONなど）で落ちると、exit 1になって通る。
  PreToolUseのフックはexit 1では止めない
- gitが0以外で終わったときは、すべて正当な「無い」として扱う。所有者が違うリポジトリ（safe.directory）、読めない `.git`、壊れた設定も、
  「リポジトリではない」「detached HEAD」「まだコミットが無い」と同じ扱いになる。そうした状態では、git自身もコミットを拒むことが多い
  （2026-10-23に足した保護ブランチ上の `git merge` の判定も、同じ `protected_branch` を使うので、この穴を引き継ぐ）
- タイムアウトしても、孫プロセスがパイプを開いたままにしていると、`subprocess.run` は3秒より長く待つ。フック全体のtimeoutに達すると、止めずに通る
- `core.hooksPath` を `--type=path` なしで読むので、`~/hooks` のような値を展開しない。フックを見つけられず、`--no-verify` を通す

**決めること**: 1つ目は、`main()` ですべての例外を拾って止めるか。拾うと、guardに不具合があったときにすべてのBashが止まる
（「フックの無いブランチへ戻すと全 Bash が止まる」と同じ種類の痛み）。拾うなら、commit・push・`--no-verify` を含むコマンドだけを止める形にするか。
2つ目は、stderrの文面で区別するか（ロケールで文面が変わる）、exitコードだけで区別できる照会に替えるか。

**着手条件**: どれかの経路で、実際に止められずに通った例を観測したとき。または、guardに手を入れる別の作業が来たとき。


### P2: 1回のBashにつき、PreToolUseのフックが2回呼ばれているらしい

2026-10-04に、`claude bg-spare` のバックグラウンドのセッションで、PR作成時の日本語レビューのフックが2回目の呼び出しでも止め続けた。
状態ファイルから、1回のBashでフックが2回呼ばれたと推定した。

2026-10-11に記録用のフックを置いて数えた。バックグラウンドと対話のセッション（どちらも自動モード）で計125件、同じ `tool_use_id` で2回呼ばれた例は無かった。
10/04 と違う条件（Claude Code のバージョン、`claude bg-spare` かどうか、権限の確認が出たか）は確かめていない。
PR作成時のレビューは、2回呼ばれても判定が変わらない形に直してある（ADR 0025）。

**着手条件**: 同じ症状が再び出たとき。そのときは記録用のフック（`log-hook.py` と同じもの）を入れ直して数える。
2回呼ばれていると分かったら、状態を持つフック（Confluence への投稿前のレビュー、`skill-read-check.py`、`guard-dangerous-bash.py`）を、2回呼ばれても同じ結果になる形にそろえるかを決める。

### P3: 2026-10-10に、PreToolUseのフックが10秒前後かかった

同じBashで、`rtk hook claude` に9.7秒かかり、`jp-doc-review.py pre-tool-use-bash` は10秒のtimeoutで打ち切られた。
同じ入力をフックへ直接渡すと、1秒かからなかった。原因は分かっていない。ADR 0032の決定7で、
予算を使い切ったときは、どこで使い切ったかが止める理由に出るようにした。

**決めること**: 次に起きたら、止める理由に出た処理（gitの呼び出しかロックの待ちか）から調べるか。

---

## Claude Code 設定の追随

### P3: テンプレートに入れられない個人の設定（autoMode）の置き場 → 判断待ち

生成された `settings.json` の `autoMode`（信頼するアカウント、secretの管理方法、止めてほしい操作とローカルのパス）は、
このリポジトリがPUBLICなのでテンプレートに入れられない。setupはテンプレートに無い最上位のキーを残して合成するので、
消えはしない。ただし、生成先のファイルの中にしか無く、バックアップも履歴も無い。

あわせて、Claude Code自身が `settings.json` を書き換える（`/model` など）と、setupは前回書いたファイルとのハッシュの違いから
conflict と判定して止まる（2026-11-12に発生。原因は推定で未確認）。合成するので `--replace-conflicts` でも大半の設定は残るが、
テンプレートの最上位のキー（`enabledPlugins` など）に手で加えた変更は消える。

**決めること**: 個人の設定を非公開の場所（例: 別の非公開リポジトリ、またはgit管理外のファイル）に置き、setupで合成する仕組みを作るか。
作るなら、合成の優先順位（テンプレート・非公開の設定・Claude Codeが書いた値）と、conflict を合成後の値で判定するかも決める。

### P3: 作業の種類ごとに effort を振り分ける

Claude 5.x の既定 effort は `medium` で、4.x の `high` より低い。利用者は medium での見逃しを感じている。
ただし2026-10-29の失敗調査では、ミスの大半が「確かめずに報告した・動かした」型だった。
high に上げた後も、secret の出力は防げていない。そのため、effort が主な原因かは未確認である。

既定を上げる案は、推奨から外れ、コストも増えるため見送った。
動いているClaudeに推奨 effort を判断させる案も、medium の判断力に頼ることになり、発火が漏れやすいため見送った。

案: `codex/MODEL_ROUTING.md` の作業の分け方（機械作業／通常作業／複雑なロジック／複数レイヤーのデバッグ／曖昧な設計）を、
Claude 側の判断表の軸に流用する。割り当てる effort の値はGPT-6向けなので流用しない。
frontmatter の `effort:` を確実に付けられるのは、自作のskillとagentである。superpowers のskillはプラグインの持ち物で、
プラグインを更新するとfrontmatterへの書き換えが消える。プラグインのskillに、設定の側から effort を上書きする手段は、
submodule `claude-code-best-practice` の skills・settings の文書を `effort` でgrepした範囲では見つからなかった。
公式ドキュメントの最新版は見ていないので、そこに手段があれば、この前提は崩れる。
skill の `effort` 上書きが呼び出しの後まで続くかは未確認。

**決めること**: どの作業で effort の差が出るかを、正解が分かっている題材（既知のバグを含む差分への `/code-review` など）で
medium と high を比べて測るか。差が出た作業だけ、`effort:` を付けるか、利用者が `/effort` で上げる判断表にするか。
**着手条件**: secret対策を入れた後も、medium で起き、high なら防げたと考えられるミスが残るとき。

**frontmatter の `effort` の候補**（旧項目「frontmatterの `effort` で、難しい仕事を担うagent・skillだけeffortを上げる」を、2026-12-05 の棚卸しでここへ統合した）:
2026-10-27に、既定のeffortを公式どおりmediumへ戻した（ADR 0040）。skillとサブエージェントは、frontmatterに `effort` を書けば、それが動く間だけ段階を上げられる。
`agents/planner.md` には `effort: high` がすでにある。残りの候補は security-reviewer と principle-reviewer。
上の測定で差が出た作業に当たるものから付ける。

### `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` を外せるか → 残すと決めた（2026-10-07）

`.env` 経由で `settings.json` に `"1"` が焼き込まれており、beta 配信される機能を
受け取れない。**この変数は公式の env-vars ページに記載が無い**（submodule の
全 env var 一覧にはある）。

LiteLLM 公式ドキュメントによれば、Claude Code の beta ヘッダ問題は
**Anthropic 直呼びでは発生せず**、Bedrock / Azure AI / Vertex AI へルーティングする
場合に起きる。恒久対応は proxy 側（`anthropic_beta_headers_config.json` の整備と
v1.81.11-nightly 以降への更新）であり、クライアント側の無効化は回避策でしかない。

**決めること**: 外すかどうか。判断には次の2つが要る。

1. gateway のバックエンドが Anthropic 直か、Bedrock / Vertex か
2. gateway 側 LiteLLM のバージョンが v1.81.11-nightly 以降か

両方が「Anthropic 直 かつ 更新済み」なら、この変数は不要になる。

**決めたこと（2026-10-07）**: 残す。gatewayのバックエンドはBedrock経由で、betaヘッダの問題が起きる経路にあたる。
LiteLLMのバージョンは分からない（gatewayの `/health/readiness` と `/health/liveliness` の応答にバージョンは含まれず、`/version` は404）。
試しに外して1回通っても、betaヘッダは機能ごとに送られるので、外して大丈夫な証拠にはならない。

**着手条件**: gatewayの管理者に、LiteLLMが v1.81.11-nightly 以降かを確かめられたとき。

### rules を `paths:` で遅延読み込みにするか → 決めること

`paths:` を付ければマッチするファイルを読んだときだけ読み込まれるが、
**`/compact` 後に再注入されない**（次にマッチするファイルを読むまで復帰しない）。
常時効いている必要がある規約（学習モード等）には付けられない。

候補は `rules/ecc-development-workflow.md` の1つだけになった（`ecc-testing.md` は 2026-10-07 に、`ecc-coding-style.md` は 2026-12-04 に削除。ADR 0061）。
今は frontmatter が `alwaysApply: true` で、`paths:` は無い。

**決めること**: `ecc-development-workflow.md` を条件付きにするか。
目的はトークン量ではなく、コードを書かない作業で指示が薄まるのを減らすこと。効果は定量的に測れない。
（2026-08〜10 のトークン計測の経緯は git の履歴にある）

**着手条件**: 指示が守られない事例が実際に出たとき、または CLAUDE.md と rules の
合計がさらに増えたとき。

### Context7 と一次資料の使い分けを `rules/ecc-development-workflow.md` に書くか → 決めること

`rules/ecc-development-workflow.md` の Research & Reuse は「Context7 or primary vendor docs」を同じ価値で並べている。
2026-12-11 に Context7 で rtk の設定ファイルの場所を引いたところ、Linux の場所（`~/.config/rtk/`）を macOS の答えのように返した。
開発中のブランチの文書が混ざっていたためで、使っている版（1.3.0）の macOS での場所は `~/Library/Application Support/rtk/` だった。
Context7 は Claude Code の公式ドキュメントのように網羅的な文書には向くが、版や OS で答えが変わる事実では取り違える。

**決めること**: 「版や OS で変わる事実と不在の主張は、使っている版の一次資料（リリースのタグのソース、手元の `--help`、実測）で裏を取る」を1行足すか。
足すなら、Context7 の答えに版が書かれていないときの扱い（版を指定して引き直すか、一次資料へ行くか）も決める。

### コンテナ環境で PreToolUse フックが fail-open している → `cw-workspace-local` へ移管した

2026-12-11 に、`cw-workspace-local/tasks/backlog.md` の「コンテナ内で PreToolUse の守りのフックが効いているかを確かめていない」へ移した。
経緯と残りの確認（コンテナ内で `guard-dangerous-bash` が効いているか）は、そちらで追跡する。

### P2: sandboxを有効にするか検証する

公式 best-practices は、セキュリティに関わるものについて、deny rulesとsandboxの両方を勧めている（ADR 0040）。
今はdeny rulesだけで、sandboxは無効。全プロジェクトに効き、`gh`・`uvx`・ネットワークを使うコマンドが動かなくなりうるので、
2026-10-27に別タスクへ回した。

**決めること**: sandboxを有効にするか。有効にするなら、動かなくなるコマンドへの例外をどこまで許すか、strictモードにするか。

### P3: `env.json.template` から消した環境変数キーも、settings.json から消す

ADR 0041で、`settings.json.template` から消したキーは3-wayで消すようにした。`env.json.template` 由来の `env` のキーは
対象外で、テンプレートから消しても `settings.json` と `settings.personal.json` に残る。

**決めること**: 同じ3-wayの仕組みを `env` にも使うか。`.env` の値との関係（空文字で上書きする今の動き）をどう扱うか。

### P3: superpowers v7.0.2 の変更がこのリポジトリの前提と食い違わないかを確かめる

superpowers は 2026-11-13 に v7.0.2 へ上がった（`~/.claude/plugins/installed_plugins.json`）。上げる作業は済んだ。
v7.0.0 からの変更が、このリポジトリの学習モードや workflow の前提（`rules/`、`output-styles/`）と食い違わないかは、まだ確かめていない。

**決めること**: 確かめるか、捨てるか（食い違いが出たら、そのときに直す運用でもよい）。

### P3: 更新の洗い出し（2026-10-22）で確かめられなかったもの

submoduleとプラグインの更新を洗い出したとき、次は版を比べられなかった。「更新なし」ではなく「未確認」である。

- `skills/backend-patterns`・`skills/coding-standards`（everything-claude-code 由来）: 上流から写したときのcommitを記録していない。扱いは下の「ECC由来の資産を棚卸しする」で決める
- Codexの `superpowers@openai-api-curated`（`codex/plugin-policy.json`）: 版を見ていない
- `claude-md-management`・`learning-output-style`・`gopls-lsp`・`swift-lsp`: 1.0.0でSHAが無く、marketplaceの版と突き合わせられない

**決めること**: 写したスキルを上流と比べるか、比べるなら写したcommitを記録する仕組み（READMEか、スキルの先頭のコメント）を作るか。

### P3: ECC由来の資産を棚卸しする（古さの確認、削除、上流submoduleへのsymlink化）

2026-12-04、利用者が棚卸しを決めた。P3「各言語の公式資料から、ベストプラクティスを導入する」の中で `rules/ecc-coding-style.md` を読み直したところ、
命名の指示（`camelCase`・`UPPER_SNAKE_CASE`）が `paths:` に入っている言語の半分（Python・Ruby・Rust・shell・Go）で誤りだった。
不変性の言い切りや行数の数字にも、一次資料の裏付けが無かった。このruleは P3 のタスクで削除した（ADR 0061）。
ECC由来のほかの資産も、同じように古いか誤っている可能性がある。言語スキルについては、ADR 0049が古さと誤りを確かめている。

棚卸しでは、資産ごとに次を確かめてから、下の「決めること」に進む。

- 使われているか（会話記録で数える。2026-10-07 の削除と同じ方法）
- 中身が古いか、誤っていないか（一次資料と照らす）
- 自前で作り変えた部分があるか（下の「作り変えたもの」）

2026-11-05、自作に近いコピーだった `skills/grill-me` を削除し、公式 `mattpocock/skills` のsubmoduleへのsymlink（`grilling` ほか）に置き換えた（PR #131、ADR 0035と同じ方式）。
同じ扱いを、`0ca0337`（2026-04-07）で [affaan-m/ECC](https://github.com/affaan-m/ECC)（旧 everything-claude-code）から写した資産にも広げたい。
2026-11-05に上流mainと比べた結果は次のとおり（類似度は `difflib.SequenceMatcher` の値）。

- ほぼそのままのコピー: `skills/backend-patterns`（0.93）、`skills/coding-standards`（0.90）。差の大半は、上流が後から更新した分（description、`metadata: origin: ECC` など）
- frontmatterだけ変えたもの: `agents/` の `build-error-resolver`・`code-architect`・`code-explorer`・`code-simplifier`・`refactor-cleaner`・`silent-failure-hunter`。
  ローカルの差は `tools:` の書き方と `color:` だけ。上流は後から「Prompt Defense Baseline」の節を足した
- 作り変えたもの（自前の資産として残す想定）: `agents/security-reviewer`（読み取り専用・`permissionMode: plan`。`rules/security-review-policy.md` が前提にしている）、
  `agents/planner`（`effort: high` と手順の追加）、`rules/ecc-development-workflow.md`（superpowersとの分担に書き換え）、`rules/ecc-coding-style.md`（ADR 0040で `paths:` を追加。2026-12-04 に削除済み。ADR 0061）

気をつける点は次のとおり。

- ECCは6,449ファイルある。2〜8ファイルのために丸ごとsubmoduleにすると、cloneと `submodule update` が重くなる
- エージェントをsymlinkにすると、`color:` などのローカルの変更は消える。`setup.sh` が `agents/` をファイル単位でリンクできるかは未確認
- 上流のスキルはdescriptionが変わっているので、置き換えると発火のしかたが変わりうる
- ADR 0003 に「ECC由来資産の競合は未監査」とある。置き換える前に、そもそも使っているかを会話記録で確かめる方が先かもしれない

**決めること**: (1) 使っていない資産を消すか。(2) 残すものをsubmodule化するか、自前のコピーのまま上流の版だけ記録するか。
(3) submodule化するなら、対象をスキル2つに絞るか、frontmatterだけ変えたエージェント6つまで含めるか。

ECCから新しい資産は導入しない（ADR 0049）。ここで決めるのは、導入済みの資産の扱いだけである。

**agents の利用**（旧項目「Everything Claude Code由来資産の残り（agents 6件）」を、2026-12-05 の棚卸しでここへ統合した）:
2026-10-07 の棚卸しで、直近60日の利用が0件だった agents は6件ある（build-error-resolver、code-architect、code-simplifier、planner、
refactor-cleaner、silent-failure-hunter）。`codex/agents/*.toml` がこの定義から生成されるため、消すと Codex 側も変わる。
Codex での利用も合わせて数えてから決める。

### P3: フックで言語の規約 rule を書く前に差し込むか決める

ADR 0061 で、Go・Kotlin の規約 rule（`rules/go-conventions.md`・`rules/kotlin-conventions.md`）を入れた。2つの穴が残っている。

- Claude Code: 新しいファイルを Write で作るだけのとき、`paths:` の rule は書いた後に読み込まれ、そのファイルには効かない。CLAUDE.md の一行で「書く前に読む」と指示しても、確かめた2回とも効かなかった
- Codex CLI: `rules/` の Markdown を指示として読まない。CLAUDE.md（＝`~/.codex/AGENTS.md`）を肥大させないため、読ませる一行も置いていない。Codex に合わせて設定を見直すときに一緒に扱う

Codex の公式ドキュメント（https://developers.openai.com/codex/hooks 、2026-12-04 取得）では、PreToolUse が `apply_patch` を対象にでき、
`additionalContext` でモデルに文脈を足せる。ただし文脈が届くのはパッチを書き終えた後なので、その編集には効かない。効かせるには一度 deny して rule を読ませる。

**決めること**: (1) deny して読ませる形にするか、`additionalContext` で次の編集から効かせる形にするか（Claude Code の PreToolUse の Write でも同じ）。(2) 手元の codex-cli で PreToolUse が `apply_patch` に届くかを確かめてから入れるか。(3) Codex では、フックの代わりに AGENTS.md の一行で済ませるか。
固定している `codex-cli-best-practice` submodule（2026-06-04）は PreToolUse を「Bash only」と書いていて古い。submodule の更新も一緒に検討する。

---

## リンク先のディレクトリへの混入

### P3: ツールが書き込んだファイルが、未追跡のままリポジトリに現れる

**着手条件**: 同じ形の混入がもう一度起きたとき。それまでは `.gitignore` に1件ずつ足して対処する。
**決めること**: 次の2つのどちらで止めるか、両方を使うか。
- リンクの粒度: `rules/`・`commands/` はディレクトリごとリンクしている。skillsと同じように、中身を1件ずつリンクする形に変える
- 検出: `setup.sh` かコミット前の検査で、リンク対象のディレクトリにある未追跡のファイルを警告する

これまでに2回起きた。`rules/*.rules` は、Codexが `~/.codex/rules` を通して書き込んでいた。このリンクはディレクトリごとに張っている。
`skills/synced/` は、claude.aiから同期されたスキルで、2026-10-08に作られた。
`~/.claude/skills` と `~/.agents/skills` はskillごとのリンクなので、どの経路で書き込まれたかは分かっていない。
書き込んでいるのはツール本体なので、エージェント向けのルールでは止められない。

---

## 仕事の原則集

`jp-doc-review` の課題は、上の「日本語文書レビュー（yomiyasu）の続き」にある（P1）。ここには重ねて書かない。

### 原則集の basis を照合して公開する

**決めること**: basis を動画と照合する範囲（全25件か、助言でよく引かれる原則だけか）。
仕事の原則集の公開コピーには、照合していない basis を入れていない（ADR 0028）。照合したら、書き出しの公開する欄に basis を足す。

### 原則レビューのフックと助言スキルを Codex に対応させる

**決めること**: Codex のフック（`codex/hooks.json`）で同じ挙動を作るか、助言スキルだけを共有するか。
`principle-reviewer` の指示文が名指しする原則集のパスは `~/.claude/skills/work-principles/` だけで、Codex では読む先が違う。対応するときに、ホスト別のパスを併記する。

### 並列の全件実行でまれに落ちるテスト（原則レビュー・マージ済みPR）

2026-12-05 の棚卸しで、2項目を1つにまとめた。「テスト実行環境と再実行の削減」の「全件テストがたまに1件だけ落ちる原因を調べる」とも関係する。

- `test_principle_review_hook` の `test_only_excluded_paths_pass_with_message`: 素通しを期待した場面で `deny` が返った（2026-10-11、並列11回中1回）。
  負荷をかけて同じ手順を150回繰り返しても再現しなかった。2026-10-14に、失敗したときにフックの出力全体がメッセージに残るようにした。
  もう1回の失敗で落ちた `test_hanging_git_is_killed_with_its_group` は、しきい値をホストのtimeout（`settings.json.template` の30秒）から導く形に直した。
- `test_block_commit_on_merged_pr` の `MergedPrHookTests::test_commit_on_branch_with_only_merged_pr_is_blocked`: 2026-10-14、`tests/run.sh --all` で1回落ちた。
  単独で3回、全件をもう1回流すと通った。失敗の出力は残していない。変更していたのは `setup.sh`・README・backlogだけで、このフックには触れていない。

**着手条件**: どちらかが再び落ちたとき。そのときは失敗の出力（原則レビューなら `deny` の理由）を残す。

### `permissions.deny` に kubeconfig を足すか

2026-10-23 に、秘密鍵・認証情報・トークン・シェルの履歴・`.env` の類・terraform の state の Read を `settings.json.template` で拒否した。
`~/.kube/config` は kubernetes を使っていないので見送った（ユーザーが決めた）。

**着手条件**: kubernetes を使い始めたとき。`Read(~/.kube/config)` を足す。

---

## 応答の言語の効果測定

### 圧縮の前後で言語を保つフック（compact-language）が効いたかを測る

応答がときどき英語になる件。2026-12-04 に、`bin/measure-response-language.py` で全プロジェクトの会話記録を測った
（数える単位はメインの会話の text ブロック、区切りは 2026-12-03 UTC）。

- `language: japanese`（2026-12-02 に追加）では、英語の割合は下がらなかった。圧縮の前だけで比べると 8.0% → 8.6%。`language` は残す（ユーザー判断）
- 圧縮の後に英語が増える。圧縮の前は 8%、日本語の要約の後は 12%（27/231）、英語の要約の後は 20%（47/233）
- 圧縮の要約は、`language` の追加前に 30件中18件、追加後に 5件中5件が英語だった

そこで `hooks/compact-language.py` を入れた。`PreCompact` で要約を日本語で書かせ、`SessionStart`（matcher `compact`）で
日本語で書く指示を入れ直す。

**決めること**: 要約が日本語になり（「判定不能」が多いときは、日本語と言えない）、圧縮後の英語の割合が圧縮の前（8%）に近づいていれば、終える。
要約が英語のままなら、`PreCompact` の出力が要約の指示として効いているかを調べる。要約は日本語なのに圧縮後の割合が下がらなければ、
入れ直す文面を見直す。圧縮と関係ない途中経過の英語（約8%）が残って困るなら、`PostToolUse` で入れ直す案を
文脈の負担（ツール1回ごとに入る）と比べて検討する。

**着手条件**: setup.sh を実行した日から2週間ほど経ち、圧縮の要約が10件以上たまったとき。
ユーザーが `python3 ~/.claude/bin/measure-response-language.py --since <setup.sh を実行した日時（UTC）>` を実行して、
「圧縮の要約」と「圧縮後の英語」の行を変更前と比べる。`--since` には `2026-12-05T06:00` のように時刻まで渡す。
日付だけだと、その日の setup.sh より前の記録も「後」に入る。区切りより前に圧縮したセッションの続きは
「区切り前の圧縮」に分かれるので、比べるのは「要約が英語」「要約が日本語」の欄にする。

### 読ませる文章の言語の検査フック（reply-language-check）で足りたかを測る

`hooks/reply-language-check.py` を入れた。ターンの最後の報告（Stop）と `AskUserQuestion` の問い（PreToolUse）が英語なら差し戻し、
日本語で出し直させる。途中経過は検査しない。設計は `docs/superpowers/specs/2026-12-16-reply-language-check-design.md`。

**決めること**: 差し戻しで足りたか、予防（`PostToolUse` で日本語のルールを入れ直す）も要るか。次の2つを会話記録で数えて決める。

- 英語の出力を受けて、ユーザーが「日本語で」と指示し直した発言の件数（導入前と後の同じ期間で比べる。設計書の成功の条件4）
- 別の Stop フックの差し戻しの直後に、英語の報告が検査されずに通った件数（設計判断3の失敗するケース）。多ければ、
  会話記録からこのフック自身の差し戻しを見分ける案を確かめてから足す

**着手条件**: setup.sh を実行して2週間ほど経ったとき。

### compact-language と測定スクリプトのレビューで見送った指摘（PR #173、CodeRabbit）

どれもセキュリティレビュー方針の仕分けの1つ目（ふだんの作業で起きる形）を満たさないため見送った。

- `bin/measure-response-language.py` は、ユーザーが実行する前提だが、エージェントの Bash からも実行できる。
  出すのは件数だけで、会話の中身は出さない
- `PreCompact` の登録は、ファイルの有無を確かめてから Python が開くまでの間にファイルが消えると、
  Python の終了コード2がそのまま返り、圧縮が1回止まりうる。隙間はミリ秒の単位で、本体でブランチを切り替えた瞬間に圧縮が重なったときだけ起きる
- 測定スクリプトは、日時として読めない timestamp でも、先頭10文字をそのまま日ごとの行の見出しに出す。
  timestamp の形式が崩れた記録や外から持ち込んだ記録では、件数以外の文字列が出力に混ざりうる。ふだんの会話の本文がここへ流れる経路は無い
- 測定スクリプトは `compact_boundary` の行が無い要約を、直前の圧縮の時刻に結び付ける。
  境界の行が無い要約が記録される場面は、今回の記録では確かめていない（仕様としては未確認）。ずれるのは「区切り前の圧縮」に入るかどうかだけ

**決めること**: 2つ目を `|| true` などで塞ぐか。塞ぐなら `tests/test_missing_hook_files.py` の引数の取り出し方も合わせて直す。
3つ目と4つ目は、効果測定の結果がおかしく見えたときに直す。

**着手条件**: 圧縮が止まったことに気づいたとき、または `settings.json.template` のフック登録の形を次に見直すとき。

### `claude plugin test` を許可リストで通すと、mod のコードを素のまま動かせる

2026-12-03、paste-blocks の作業で `hooks/guard-agent-profile.py` の許可リストに `plugin validate` / `plugin test` を足した。
セキュリティレビューの所見（Low）: `plugin test` は対象フォルダの mod のコードをサンドボックス無しで動かす。
ダウンロードしたばかりの信用できないプラグインに当てると、そのコードが何でもできる。
仕分けの1つ目（ふだんの作業で起きる形）を満たさないため見送った。ふだん当てるのはこのリポジトリの `mods/` だけ。

**決めること**: 許可を `mods/` の下のパスに限るか、このまま受け入れてガードの説明に1行書くか。

### paste-blocks の mod が黙って効かなくなったことを、自動で見つける

2026-12-03、PR #160 の原則レビューの問い。mod が効かなくなったとき、今は「枠が無い」ことを目で見て気づくしかなく、元の事故（見た目が同じで見落とした）と同じ形で見落としうる。
安い手は、`claude plugin test mods/paste-blocks` を `tests/run.sh` の全件実行に入れること。ただし捕まるのはテストで検査できる範囲（hook の組み立て）までで、本物の画面で `CodeBlock` が呼ばれるかは分からない。

**決めること**: `tests/run.sh` に入れるか。入れるなら、`claude` が無い環境（CI など）でどう扱うか。

### `setup.sh` にこのリポジトリのマーケットプレイスを登録させるか

2026-12-04、`paste-blocks` を `settings.json.template` の `enabledPlugins` に足した。新しいマシンでは、`setup.sh` の前に
`/plugin marketplace add <本体のパス>` を手で打たないと、`paste-blocks` の導入が失敗する（README の「Claude Code の mod」に手順を書いた）。
`setup.sh` が `claude plugin marketplace add "$SCRIPT_DIR"` を先に打てば、手順も入れ忘れも無くなる。パスは実行時に決まるので、公開リポジトリにユーザー名を書かずに済む。

**決めること**: `setup.sh` に登録させるか（入れ忘れが実際に起きたら検討する、で保留中）。させるなら ADR 0059 の「入れる手間」を見直す。

### Codex で学習外の観測の `session_id` を取る手段

2026-12-05、ADR 0063 のレビューで出た。Claude Code は環境変数 `CLAUDE_CODE_SESSION_ID` で取れるが、Codex では取れない見込みで、今は `null` で記録する。
Codex のフックの stdin で渡る session ID を使う経路などが考えられる。

**決めること**: Codex で `session_id` を取る手段を作るか、`null` のまま受け入れるか。着手条件: Codex で observation を記録し始めたとき。

## rtk の除外（2026-12-11）の残り

### P3: rtk の除外の見張りの最終レビューで見送った軽微な指摘

`hooks/check-rtk-exclusions.py` と `codex/RTK.md` の契約テストについて、2026-12-11 の最終レビューで出た Minor の5件。どれも、警告が出なくなる不具合ではない。

- 時間切れや起動の失敗でも、警告文が「rtk hook check の出力が想定と違う」と書く。原因を書き分けていない
- 警告の回避策が `/usr/bin/git` で打ち直すことだけで、rtk のドキュメントにある `RTK_DISABLED=1` を併記していない
- テストに、`git branch -a` だけが書き換わる場合と、読めない標準入力の場合が無い。`excluded` モードのテストが、どのコマンドを確かめたかを固定していない
- 正規表現の行が `git -C log status` のようにディレクトリ名がちょうど `log` か `branch` のときも外す（設計書 2026-12-11-rtk-silent-elision-design.md の設計判断2-2で受け入れ済み。縮まなくなるだけ）
- `tests/test_codex_rtk_contract.py` は `git log` と `git branch` の語があるかだけを見て、「付けない（never prefix）」という向きを確かめていない

**決めること**: どれを直すか。直さないものは、受け入れた理由を設計書の失敗するケースに書くか。

## pstack プラグインの導入（2026-12-09）の残り

### P3: Codex で blast-radius・create-verification-skill の代わりに提案する手順があるか調べる

`rules/skill-routing.md` の基準表に足した2行（ADR 0074）は、Codex の列を「提案しない」にした。
Codex に pstack は無いが、代わりになる手順（superpowers など）は調べないまま置いている。

**着手条件**: Codex を再び使うとき。
**決めること**: 2行の Codex の列に代わりの手順を書くか、「提案しない」のままにするか。

### P3: プラグインの部品の見張りが、大文字小文字の違う名前を見落とす（2026-12-16 の自動セキュリティレビュー）

`hooks/check-plugin-exec-parts.py` の `parts_in` は、権限のエラーを拾うために版の中の名前を `os.scandir` で一覧し、`hooks` などと完全一致で比べる。
macOS の既定のファイルシステムは大文字小文字を区別しないので、`Hooks/` や `.MCP.json` も Claude Code には読まれうるのに、見張りは部品として数えない。
置き換える前の `Path.exists()` では拾えていたので、この穴は 2026-12-16 の修正で開いた。
上流の作者が普段書く形ではなく、わざと組んだ形なので、security-review-policy の条件1に当たらないとして見送った。

**決めること**: `casefold()` でそろえて比べるか、一覧に加えて `os.stat` で名前を引くか。Claude Code が実際に大文字の名前を読むかを、先に確かめるか。

### P3: プラグインの部品の見張りの範囲を広げるか（マーケットプレイスの項目、skill の差し込み）

`hooks/check-plugin-exec-parts.py` は、キャッシュの版のディレクトリ（標準の置き場所と `plugin.json`）だけを見る。次の2つの経路で、このマシンでコードが動いても気づかない。

- マーケットプレイスの項目に直接書いた部品: 公式ドキュメント（plugins/marketplace-reference の「How an entry combines with plugin.json」）によれば、
  マーケットプレイスの clone にある `.claude-plugin/marketplace.json` の各プラグインの項目にも `hooks` を直接書け、`plugin.json` があっても足される（`strict` が既定の `true` のとき）。
  `plugin.json` が無いプラグインでは、項目の `mcpServers`・`lspServers` も効く。2026-12-12 の時点の `cursor-plugins` の項目は `name`・`description`・`source` だけだった。
  2026-12-12 のコミットごとの自動セキュリティレビュー（Medium）で見つかり、セキュリティ方針の2条件（設計で決めた見張る範囲の外）に当たらないので見送った
- skill・command の本文の差し込み: 公式ドキュメント（skills の「Inject dynamic context」「Permission checks on injected commands」）によれば、
  本文の `` !`コマンド` `` は skill を読み込んだ時点で、許可を求めずにシェルで動く。deny のルールに当たるものだけ止まり、`PreToolUse` フックは動かない
  （このリポジトリの `guard-dangerous-bash` なども効かない）。記録や阻止には `PreSkillShellCommand` フック、全体を止めるには `disableSkillShellExecution: true` がある
  （自分の skill の差し込みも止まる）。2026-12-12 の最終レビューで見つかり、Shinogasa が backlog に積むと決めた

**決めること**: 見張りに `marketplace.json` の項目（`hooks`・`mcpServers`・`lspServers`・`monitors`）と、skill・command の本文の差し込みを足すか（設計書 2026-12-11-pstack-update-watch-design.md の設計判断3も直す）。
差し込みは、見張りで数えるか、`PreSkillShellCommand` フックで記録するか、`disableSkillShellExecution` で止めるか。
足すなら、clone の `marketplace.json` が読めないときは「確かめられなかった」と扱うか。差し込みを数えるなら、pstack の今の skill で誤検知が出ないかを先に測る。

### P3: `rules/pstack-models.md` がレビューの対象外のまま毎セッション読み込まれる

`/pstack:setup-pstack` は `~/.claude/rules/pstack-models.md`（本体の `rules/` へのリンク）に書き込み、`.gitignore` で追跡から外している。
`paths:` が無いので全セッションに展開され、Codex の `~/.codex/rules` からも見える。それでいて、中身は差分にもPRにも出てこない。
pstack の更新でモデル設定以外の指示が書き込まれても、気づけない（2026-12-09 の security-reviewer で Medium）。

**決めること**: 初回の生成後に中身を目で確かめる運用で足りるか。`paths:` を付けて常時の展開を避けるか（pstack のスキルは「読み込まれていなければファイルを読む」と書いているので、外しても動く見込み）。setup が `rules/` 以外にも書くかどうかは未確認。

### P3: `setup.sh` の marketplace add で残った Low（2026-12-09 の security-reviewer）

テンプレートは自分で書く信頼済みのファイルなので、どれも実害は出にくい。

- `extraKnownMarketplaces` の `repo` と `url` は、文字列であることしか検証していない。`-` で始まれば CLI のオプションとして読まれ、タブや改行が入ればタブ区切りの受け渡しが崩れる。`enabledPlugins` のキーも同じ
- `claude plugin marketplace add` の stderr を捨てているので、失敗の原因（認証、到達不能など）が記録に残らない

**決めること**: 検証を正規表現（github は `owner/repo`、git は `https://`・`ssh://`・`git@` で始まるもの）まで締めるか。stderr を失敗の記録に添えるか。

### P3: プラグイン操作の後の settings.json 再適用で残った指摘（2026-12-09 の security-reviewer）

- Low: CLI の書き込みが終わってから `snapshot_targets` がスナップショットを撮るまでの間に別のプロセスが編集すると、その編集は競合ではなく基準として取り込まれる（消えはしない）
- Low: 再適用の `validate_target_snapshots` は個人用の設定も比べる。初回の適用から再適用までの間に `settings.personal.json` を編集すると、再適用は settings.json を扱えずに失敗として報告される（安全側の誤検知で、再実行すれば通る）

**決めること**: 1件目は、この窓での編集を競合として扱う必要があるか（再適用の前後で、CLI が書いた差分以外の変更を検出するか）。2件目は、再適用の検査を settings.json だけに絞るか（誤検知は消えるが、検査の範囲が通常の適用とずれる）。

## 設計書の読み手確認（ADR 0071）の残り

### P3: 原則レビューのフックのパス判定を、読み手確認と同じ判定にそろえるか → 判断待ち

`hooks/principle-review.py` は設計書のパスを前方一致で判定するので、モノレポのサブディレクトリにある設計書を拾わない（ADR 0071 の背景）。
読み手確認は `spec_reader.is_spec`（パスの区切りで `docs/specs/` か `docs/superpowers/specs/` を含む `.md`、`README.md` を除く）で判定している。

**決めること**: `principle-review.py` の前方一致を `spec_reader.is_spec` に置き換えるか。置き換えると、これまで拾わなかったサブディレクトリの設計書でも原則レビューが止まる。
**着手条件**: サブディレクトリの設計書で原則レビューが働かなかった事例が、もう1件出たとき。

### P3: 設計書と実装の自動照合

設計書の判断表や手順が実装と食い違っても、今は作成者がセルフレビューの4項目めで1回照らすだけで、どこでも自動では見つからない。

**決めること**: 照合を自動にするか。するなら、読み手役とは別の役を起動するか、実装のレビューに設計書を渡すか。
**着手条件**: セルフレビューを通った設計書で、実装との食い違いが PR のレビューで見つかった事例が出たとき。

### P3: pstack で進めた PR の本文の読み手確認

pstack は設計書を書かず、計画ファイル・フェーズの一覧・PR の本文を書く。読み手確認は新しい設計書だけが対象なので、pstack の PR の本文は確かめられない。

**決めること**: PR の本文を読み手役に読ませるか。読ませるなら、止める時機（`gh pr create` の前か後か）と、判定する観点（設計書と同じ3種類でよいか）。
**着手条件**: pstack で出した PR の本文が、会話を見ていないレビュアーに通じなかった指摘を受けたとき。

### P3: ADR を読み手確認の対象に含めるか

ADR は対象外にした。直近30件の PR のうち12件に ADR が入り、止める回数が増えるため。一方、ADR は「検討した代替案」が型で必須で、チームに出す場合は設計書と同じ読み手に読まれる。

**決めること**: ADR を対象に含めるか。含めるなら、新しい ADR だけにするか、すべて対象にするか。
**着手条件**: チームに出した ADR が、会話でしか通じない参照や理由の欠落で指摘されたとき。

### P3: テンプレートの育て方

`rules/design-doc-template.md` は初版で、実際の設計書でどれだけ指摘を減らせるかは測っていない。

**決めること**: 次に設計書を含む PR を出したときの、チームの指摘と読み手役の指摘の件数と種類を見て、テンプレートの節や設計判断の4項目を足すか削るか。
**着手条件**: 設計書を含む PR を次に出し、レビューの指摘が出そろったとき。

### P3: 読み手確認のセキュリティの見送り（security-review-policy の条件1を満たさない）

最終レビューと `security-reviewer` の指摘のうち、「普段の作業で起きる形である」を満たさず、見送ったもの。

1. 設計書の symlink を realpath で解決した後、リポジトリ内かを確かめていない（repo 外のファイルを読み手役に渡しうる）。普段の作業で起きる形ではない: repo 外を指す symlink の設計書を、わざと置く必要がある
2. 制御文字のフィルタが symlink の解決後のパスに効かない。普段の作業で起きる形ではない: 制御文字を含むパスの symlink を、わざと作る必要がある
3. git の stderr と例外メッセージを、制御文字の除去と長さの制限なしで止める理由に入れている。普段の作業で起きる形ではない: git が制御文字や長大な出力を返す状況は、通常の失敗では起きない
4. outside-reader の出力を親が直しに使う経路を、設計書に埋め込んだ文面で動かされうる（親に「指摘の箇所を自分で Read して確かめてから直す」と書くか）。普段の作業で起きる形ではない: 設計書に指示を埋め込む悪意のある書き手が要る
5. `PATH_TOKEN` の正規表現が長い連続文字列で二乗時間になる。普段の作業で起きる形ではない: 依頼文に長大な連続文字列を入れる必要がある

**決めること**: 各項目を直すか、脅威モデルの外として閉じるか。1は直すと repo 外の設計書を扱えなくなる。4は親向けの文面を足すだけで済む。
**着手条件**: 設計書を共有リポジトリで複数人が書く運用になったとき、または項目のどれかが通常の入力で起きた事例が出たとき。

### P3: 読み手確認の既存コード側の問題（このブランチの外）

6. `hooks/jp-doc-review.py` の Agent 経路 `_branch_diff_lines`（作業ツリーとの diff）が、リポジトリ設定の `filter.<x>.clean` を承認前に起動する（プローブで確認）

**決めること**: 6は、diff に作業ツリーを使う経路を、設定のコマンドを起動しない git 呼び出し（`SAFE_GIT_CONFIG`）に揃えるか。
**着手条件**: 6は jp-doc-review を次に触るとき。

### P3: 読み手確認の仕様を広げる案（ユーザーが決める）

8. 成功の条件4（回答があるまで PR を作らない）が文面の指示だけで守られている。止めた後に AskUserQuestion があったかを報告するか
9. gitignore で無視された設計書があるとき、設計完了時に systemMessage で一言知らせるか

**決めること**: 8は報告を足すか（足すと、止めた後の会話記録の読み取りが増える）。9は知らせるか（知らせないと、無視された設計書は読み手確認の対象から気づかないうちに外れる）。
**着手条件**: 8は回答を待たずに PR を作った事例が出たとき。9は無視された設計書が確認から漏れた事例が出たとき。

### P3: Codex の outside-reader が、親のモデルか推論強度が違うと受信ガードで止まる

ADR 0011 の受信ガードは、別モデル（モデルか推論強度が違う親）から受け取った作業に handoff のパスを求め、無ければ `NEEDS_CONTEXT` を返して止まる。
`rules/design-docs.md` は読み手役の依頼文に設計書の絶対パスだけを書くよう決めているので、親が gpt-6-sol・high 以外だと、読み手役は設計書を読む前に止まる。
handoff を渡せば、確定済みの設計判断など会話の内容が読み手役に入り、会話を知らない読み手という前提が崩れる（PR #195 の CodeRabbit のレビュー、2026-12-11）。
PR #195 で outside-reader の生成物から受信ガードを外す変更（d3778f6・016b851）を作ったが、実機の Codex で確かめていないので戻した。

**決めること**: outside-reader だけ受信ガードを外して ADR 0011 の例外として記録するか、ほかの形にするか。
着手するときは、実機の Codex で、ガードが本当に止めることと、直した定義で読み手役が設計書を読んで判定を返すことを確かめる。
**着手条件**: Codex を使い始めたとき（Shinogasa、2026-12-11）。

### P3: コンテナ内の `gh-agent pr create` では読み手確認と日本語レビューの段を通らない → 判断待ち

`hooks/jp-doc-review.py` の `_is_gh_pr_create` は、コマンドの1語目の basename が `gh` のときだけ PR 作成とみなす。
業務ワークスペース（cw_coding_agent_workspace）の `AGENTS.md` は、コンテナ内の GitHub 操作に `gh` ではなく `gh-agent` を使うよう定めている。
そのため、コンテナ内のエージェントが `gh-agent pr create` で PR を作ると、新しい設計書の読み手確認の段と日本語レビューの段の両方を通らない。
2026-12-17 にコードを読んで見つけた。実行して確かめてはいない（cw-workspace-local の `scripts/launchers/gh` がコンテナ内の `gh` をどう扱うかも未確認）。
業務ワークスペースへ読み手確認を移植する設計の引き継ぎ（同ワークスペースの `tasks/handoff/spec-outside-reader-port.md`）にも、同じ事実を書いた。

**決めること**: `gh-agent` を PR 作成のコマンドとして数えるか（数えるなら、`gh-agent` に続く語の読み方を `gh` と同じにしてよいか）。
着手するときは、コンテナ内で `gh-agent pr create` を打つと止まることを、実機で確かめる。
