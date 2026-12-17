---
adr: 72
date: 2026-12-16
status: accepted
---

# plan mode を、編集を止めたい段階で使う任意の道具にする

## 背景

解く問題: 計画の進め方を指示する決まりが重なっていて、同じ依頼に「最初にやること」の指示が2つ当たっていた。
達成したいこと: 計画の進め方の指示を1か所にまとめ、plan mode は、本体が編集を止めるという利点が生きる段階でだけ使うようにする。

- `CLAUDE.md` のワークフロー設計の節には「3ステップ以上か、アーキテクチャに関わるタスクは、必ずPlanモードで始める」と書いてあった。
  一方、`rules/skill-routing.md`（ADR 0070）の基準表は、設計なら brainstorming を、設計済みの実装なら writing-plans を提案する。
  設計も実装もたいてい3ステップを超えるので両方が当たるのに、どちらを先にするか、両方やるのかは書いていなかった。
  ADR 0070 の設計書も「計画は選んだ手順と `CLAUDE.md` のワークフロー設計が担う」と書くだけで、2つの関係を決めていなかった。
  ADR 0070 を入れたコミット 65df8b9 は、`CLAUDE.md` の Codex 向けの必読一覧に1行足しただけで、この行を見直さなかった。
  テストも一覧に載っているかは確かめるが、中身が食い違っていないかは確かめない
- plan mode の中では、ファイルツールでの編集が計画の承認まで止まる（公式 permission-modes）。
  そのため、次の3つはどれも plan mode を抜けるまで書けない。
  brainstorming の設計書（`docs/superpowers/specs/`）、writing-plans の計画（`docs/superpowers/plans/`）、
  `rules/fix-completion-criteria.md` の完了条件のファイル（`tasks/todo/`）
- superpowers 7.0.2 の `using-superpowers` には「Before entering plan mode: if you haven't already brainstormed, invoke the brainstorming skill first.」とある。
  v4.3.0（2026-02-12）は plan mode に入らせない作りだったが、7.0.2 ではこの一文まで緩んでいる
- pstack 0.15.51 は、計画を既定の手順にしていない（README: "personally, i don't believe in planning. the best spec is code."）
- 公式 permission-modes によると、plan mode は手順ではなく権限モードである。
  ファイルツールでの編集は "usually blocked" だが、"a shell command that runs during planning can change your files" とも書いている。
  auto mode が使えて `useAutoModeDuringPlan` が有効（既定）なら、計画中のシェルコマンドは分類器が審査する
- 公式 best-practices（2026-12-15 取得）には、plan mode を勧める記述が無い。代わりに、Claude にインタビューさせて `SPEC.md` を書かせ、
  新しいセッションでそこから実装する流れを勧めている
- 実装後の最終レビュー（2026-12-16）で、計画の時点で分かっていなかった事実が2つ出た
  - v2.1.346 以降、fullscreen で110桁以上の端末のセッションでは、`/plan` も「plan mode にして」という依頼もサイドバーを開くだけになる。
    権限モードは変わらない。公式 permission-modes の「Plan in a sidebar」には "Claude can take any action your current mode allows, including edits, while it plans" とある。
    手元は 2.1.348 なので条件に当たりうる。組み込み mod の `cc-plugin-plan` を無効にすれば、本物の plan mode に戻る。
    2026-12-17 に手元（2.1.349、`/tui` が fullscreen）で確かめると、サイドバーは動いていなかった（「結果」の節）
  - plan mode の中では、本体がモデルに「編集・読み取り以外のツールの実行・システムへの変更をしてはならない」と渡し、
    "This supercedes any other instructions you have received." と続ける（2.1.348 のバイナリの文字列。公式ドキュメントでは確かめていない）。
    そのため、書き込みを伴う再現や学習 store への記録は、分類器が通すかどうかより前に、この指示で止まりうる
- 測定値は無い。ここに書いたことは、文書の記述・バイナリの文字列と、2026-12-15〜16 の会話での整理にもとづく。
  例外は、2026-12-17 に手元で `/tui`・`/plugin`・Shift+Tab を操作して確かめたサイドバーの有無だけである（「結果」の「確かめた点」）

## 決定

すべて 2026-12-16 のユーザー決定である。会話で AI が出した案をユーザーが採用し、
範囲は実装計画の原則レビュー（Q1・Q2）への回答で決めた。

1. plan mode を必須にしない。使ってよいのは「編集を止めておきたい段階」とし、手順の種類では決めない
2. 「編集を止めておきたい段階」は次の2つとする。原則レビュー Q1 で、1つの場面に限らず、この基準で広げると決めた
   - 依頼が編集を含まない段階（調査・説明だけ、変更しないレビュー、知らないコードの探索）
   - 編集を含む依頼のうち、編集の前の段階（原因が未特定の不具合の調査、手順の採否待ち）
3. plan mode には、ユーザーが切り替えて入っても、エージェントが自分で入ってもよい。
   理由: ユーザーが切り替えを忘れても、エージェントが調査や採否待ちに入ったと気づいた時点で、本体が編集を止める状態にできる。
   ADR 0070 の背景には、手順を切り替える区切りを見逃して先へ進んだ事例がある。そのときにプロンプトだけに頼らずに済む（AI の整理）
4. 原因が分かっても、手順を提案しても、採否が決まるまで plan mode を抜けない
5. ファイルを書く段階（採用した手順、完了条件のファイル、手順を使わない修正）は、plan mode を抜けてから始める。
   抜けるときは、次にやることを計画として承認に出す
6. この用途で plan mode に入るときは、`using-superpowers` の「plan mode の前に brainstorming」より rule を優先する
7. Codex では plan mode を使わず、基準表の行のとおり読み取りだけで調べる
8. 中身は `rules/skill-routing.md` の「plan mode の使いどころ（Claude Code）」の節に書き、`CLAUDE.md` には参照の1行だけを置く
9. 本体から「Plan mode is active」の通知が届いていなければ、編集は止まっていないとみなし、文面どおり読み取りだけで進める（最終レビュー I-1 への回答）
10. 書き込みを伴う再現や記録が要る時点で、抜けるための承認を出す。学習 store への記録は、抜けた直後に保存する（最終レビュー I-2 への回答）
11. 完了条件の対象のタスクでは、抜けるときの計画に原因・採用した手順・完了条件を入れ、その承認を完了条件の確認とみなす。
    完了条件のファイルは抜けた直後に書き写す（最終レビュー I-3 への回答）

9〜11 は、最終レビューの指摘に対してユーザーが選んだ（2026-12-16）。

3〜7 は、AI が rule の節を書くときに足した項目である。原則レビュー Q2 で、ユーザーがユーザー決定として書くと決めた。

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| `CLAUDE.md` の「必ずPlanモードで始める」を残す | 基準表と同じ依頼に当たってしまう。また plan mode の中では、選んだ手順の設計書や計画を書けない |
| 採用した手順の種類で区切る（brainstorming・writing-plans・pstack のどれかを採用したら plan mode に入らない） | AI の最初の案だった。ユーザーに区分の軸を問われて、AI が撤回した。plan mode は編集を止める権限の仕組みで、手順とは層が違う。pstack はそもそも計画の手順ではない |
| 使ってよい場面を、原因が未特定の不具合の調査の1つに限る | 原則レビュー Q1 で、ユーザーが基準で広げると決めた |
| plan mode を完全にやめる | ユーザーが、まず運用してから判断するとした（「結果」の見直す条件を参照） |
| superpowers v4.3.0 のように、plan mode に入らせずに brainstorming へ回す | plan mode にしか無い利点を捨てることになる。本体が編集を止めることと、抜けるのにユーザーの承認が要ることである（AI の整理） |
| 基準表を `CLAUDE.md` に写す | `CLAUDE.md` は182行で、ADR 0040 の目安（200行未満）に近い。同じ内容を2か所で管理することにもなる |

## 結果

- 計画の進め方の指示が `rules/skill-routing.md` にまとまり、`CLAUDE.md` と食い違わなくなった
- plan mode の利点として使うのは、本体が編集を止めることと、抜けるのにユーザーの承認が要ることの2つである。
  計画をリポジトリの外に置けることは利点に数えない。plan mode は `plansDirectory` で、writing-plans は置き場所の設定で、どちらも置き場所を変えられるため
- 運用して確かめる点（未確認）:
  - 原因の調査で、再現のためにビルドやテストを回すとき、plan mode 中の分類器がどこまで通すか
  - 承認画面の手間。調査・説明だけの依頼でエージェントが plan mode に入ると、その後で編集へ進むたびに承認を挟む
  - auto mode でも、計画の承認画面が必ず出るか
  - エージェントが `EnterPlanMode` で入ったときにも、サイドバーになるか（公式ドキュメントは `/plan`・依頼・Shift+Tab しか書いていない）
  - エージェントが `EnterPlanMode` を呼ぶと、入るときにも確認が出るか（2.1.348 のバイナリに "Enter plan mode?" の文字列がある。公式では確かめていない）
- 確かめた点: 手元のサイドバーは動いていなかった（2026-12-17、2.1.349）
  - `/tui` は `fullscreen` を返した。ドキュメントの条件のうち、版と fullscreen には当たる（端末の桁数は測っていない）
  - `/plugin` の Built-in タブに `cc-plugin-plan` は出なかった。ユーザー設定の `enabledPlugins` にも `@builtin` の項目は無い（値を伏せて構造だけ見た）
  - Shift+Tab で `⏸ plan mode on` になった。サイドバーが有効なセッションでは Shift+Tab が plan を飛ばす（公式 permission-modes）ので、無効だと判断した
  - バイナリには `cc-plugin-plan@builtin` と `cc-plugin-flag-gate` があるので、feature flag で配る相手を絞っていると推測している（確かめていない）。
    後から配られうるので、rule の「通知が届いていなければ、編集は止まっていない」は残す
- 見直す条件: plan mode の表示や設計が合わなければ、排除を検討する（ユーザー決定）。
  排除するときは、`CLAUDE.md` の「セッションの見つけやすさ」にある `/rename` の例外（plan 承認時の自動タイトル）と ADR 0053 も見直す
- Codex に plan mode に当たる機能があるかは確かめていない。実装計画の原則レビューで、P03a（作る側の都合なら別の手段を探す）として指摘された。
  ADR の原則レビューで、backlog に積むと決めた（`tasks/backlog.md` の「Codex に plan mode に当たる機能があるか確かめる」）

## 根拠

- Claude Code 公式 permission-modes（2026-12-15 取得。「Analyze before you edit with plan mode」「Review and approve a plan」の節。2026-12-16 再取得で「Plan in a sidebar」の節） https://code.claude.com/docs/en/permission-modes
- Claude Code 2.1.348 のバイナリの文字列（"Plan mode is active."、"This supercedes any other instructions you have received."。2026-12-16 確認）
- Claude Code 2.1.349 のバイナリの文字列（`cc-plugin-plan@builtin`、`cc-plugin-flag-gate`、"Sent from the plan sidebar"。2026-12-17 確認）と、
  同日の手元での `/tui`・`/plugin`・Shift+Tab の結果
- Claude Code 公式 best-practices（2026-12-15 取得。「Brainstorm with Claude first」の節） https://code.claude.com/docs/en/best-practices
- Claude Code 公式 tools-reference（2026-12-16 取得。`EnterPlanMode`・`ExitPlanMode`） https://code.claude.com/docs/en/tools-reference
- superpowers 7.0.2 の `skills/using-superpowers/SKILL.md`、`skills/writing-plans/SKILL.md`、`RELEASE-NOTES.md`（v4.3.0 の節）
- pstack 0.15.51 の `README.md`（「why are there no planning skills?」の節）
- ADR 0070、`docs/superpowers/specs/2026-12-09-skill-routing-suggest-design.md`
- 実装計画 `docs/superpowers/plans/2026-12-16-plan-mode-edit-gate.md` と、その原則レビュー（2026-12-16）
