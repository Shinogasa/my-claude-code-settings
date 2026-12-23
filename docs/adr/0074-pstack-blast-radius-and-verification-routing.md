---
adr: 74
date: 2026-12-20
status: accepted
---

# pstack の blast-radius と create-verification-skill を、進め方の提案の基準表に足す

## 背景

解く問題: 変更が差分の外で何かを壊しうる場面や、アプリを動かす手段が無いまま本物の画面で確かめたい場面で、合う pstack の手順が提案されるようにしたい。
今の進め方の提案（`rules/skill-routing.md`、ADR 0070）には、その手順が載っていない。

- ADR 0070 の基準表が使う pstack の手順は、bug-fix と perf-issue（どちらも `poteto-mode` のプレイブック）だけだった
- pstack 0.15.51 の `blast-radius` は、変更が差分の外で壊すものを探す。変更が安全だと言える根拠を1つの事実に絞り、その事実を実際のコードを呼ぶスクリプトで確かめる。
  確からしさを「言っただけ」から「動いているアプリで再現した」までの5段階で示す。手順6では、大きな変更を `arena`（複数のモデルに同じ問いを出す）に回す
- pstack 0.15.51 の `create-verification-skill` は、プロジェクト用の検証スキル（`verify-<app>`）を作る。中身は起動・状態確認・利用者と同じ操作・証跡・後片付けの手順と、機能ごとの手順の一覧である。
  作った後に一度通して動かし、確かめてから渡す。出力先は `.cursor/skills/` と書いてあるが、pstack の `docs/harness/claude-code.md` が `.claude/skills/` への読み替えを定めている
- 2つとも `disable-model-invocation: true` で、エージェントは起動できない。ユーザーが `/pstack:<名前>` を打って使う
- 既存の資産との重なりを読んで比べた（2026-12-20）
  - blast-radius: `rules/proving-absence.md`（「問題が無い」と言うなら道具で測る）と、`rules/fix-completion-criteria.md` の4問の4番目は、確かめるべきことを定めているが、手順は持たない。
    `/code-review` と pstack の `/interrogate` は差分の中を見る。`code-explorer` は呼び出し元や依存を洗い出す。blast-radius 自身は、呼び出し元の洗い出しを「本題ではない」としている。
    `security-reviewer` は読むだけで、コードを動かせない
  - create-verification-skill: Claude Code 組み込みの `run` スキルは、アプリを動かす前に「起動を扱うプロジェクトのスキル」を探す。bug-fix の行の理由は「本物の画面で再現し、直した後も同じ画面で確かめる」である。
    どちらも、create-verification-skill が作る手順書を使う側にあたり、置き換えにはならない
- 2026-12-22 に Claude Code の新しいセッションで確かめると、利用者が原因を挙げて不具合の修正を頼んだのに、エージェントは bug-fix を提案せず、原因の裏取りを先に始めた（1回。提案が出る前に利用者が中断した）。
  ADR 0070 の基準表は「原因が特定済み」を、利用者がそう言ったときなのか、エージェントが確かめたときなのか書いていなかった
- 差分の外を数えずに判断して外れた実例が、学習の記録にある（`learning/entries/2026-08-26-影響範囲を数えずに適用を決める-2.md`）。
  配布スクリプトが管理する対象を数えずに適用を決め、管理対象の外に複製された設定で障害になった
- create-verification-skill を業務のリポジトリで使えるかを、会社のアカウントで調べた（2026-12-22 に結果を受け取った）。HTTP API の範囲なら、条件付きで手順書を作れる。
  外部の認証基盤に頼る経路は手元で再現できず、アプリはホストでしか起動できない。E2E の基盤はすでにあるが、起動から証跡までをまとめた手順書は無い。
  調べたのは作れるかどうかまでで、実際には生成していない

## 決定

1〜3 は 2026-12-20 のユーザー決定で、create-verification-skill の行の条件（1）、「仮」を付けないこと（2）、8 は、会社側の結果を受けた 2026-12-22 のユーザー決定である。9 は、セッションでの確認の結果を受けて AI が案を出し、ユーザーが承認した（2026-12-22）。適用範囲は、独立したレビューの指摘を受けて絞り、ユーザーが承認した（2026-12-23）。4〜7 は AI が案に入れ、ユーザーが実装計画を承認して確定した（2026-12-20）。

1. 基準表に2行を足す
   - 「差分の外で何が壊れうるかの確認（信用しきれない差分のマージ前）」→ pstack blast-radius
   - 「動いているアプリで確かめたいのに、起動から操作・証跡までの手順書（`verify-*` スキルなど）がプロジェクトに無い」→ pstack create-verification-skill。
     操作用の基盤（E2E など）があっても、手順書が無ければ提案する
2. create-verification-skill は、bug-fix・perf-issue の行の注記ではなく、基準表の1行にする。会社側の結果を待つ間は行に「仮」と書いていたが、作れると分かったので外した。
   この行が使う人の役に立つというのは、まだ確かめていない仮説である。アプリを動かす手段が無くて困った実例は、このリポジトリには無い
3. Codex の列は、2行とも「提案しない」にする。代わりになる手順は調べていない。Codex を再び使うときに調べる（`tasks/backlog.md`）
4. 「この変更で何が壊れる？」のような依頼では、「調査・説明だけ → 提案しない」の行より blast-radius の行を優先する。
   この形の依頼は調査に見えるので、何も書かないと「提案しない」に当たってしまう
5. pstack の案内文を「採用する場合は `/pstack:<名前>` を実行してください」に一般化する。`<名前>` は bug-fix・perf-issue なら `poteto-mode`、それ以外は表の skill 名とする。
   blast-radius などは `poteto-mode` を通さずに直接打つので、`/pstack:poteto-mode` に固定した文面では誤った案内になる
6. blast-radius の手順6（arena）は使わないと、行の理由に書く。writing-plans の行と同じく、arena は Claude Code で実質動かないと扱う
7. `hooks/suggest-skill-routing.py` は変えない。発言の内容を判定しないので行が増えても変更は要らず、`/pstack:blast-radius` の展開も既存の matcher `pstack:.*` に当たるため。
   決定8・9の細かい条件も差し込み文には足さない。差し込み文は毎ターン文脈に積まれるので短く保ち、細かい条件は常時読み込まれる rule に任せる
8. 手順書の無いリポジトリで原因が未特定の不具合を頼まれたら、調査を先にする。アプリを動かさないと再現できないと分かった時点で create-verification-skill を提案し、作り終えたら bug-fix を提案し直す。
   手順書づくりを先にすると、アプリを動かさずに原因が分かる不具合でも、手順書を作ることになる
9. 利用者が原因を挙げて直すよう頼んだ不具合は（「〜かも」という推測でも）、特定済みとして扱い、確かめる前に bug-fix（Codex は `systematic-debugging`）を提案する。原因の裏取りは bug-fix の手順の中で行う。
   pstack の bug-fix は、最初の2段で再現と原因の絞り込みをする。先に確かめると同じことを2回することになり、見立てが外れていても bug-fix の中で気づける。
   作り直しを求めていれば brainstorming、遅さの問題なら perf-issue、調べるだけの依頼なら調査を優先する。原因が書いてあるだけで bug-fix に寄せると、これらの行とぶつかる。
   手順書が無くても bug-fix を先に提案し、アプリを動かさないと再現できないと分かったら create-verification-skill を提案する。決定8と同じく、必要と分かるまで手順書は作らない

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| create-verification-skill を、bug-fix・perf-issue の行への注記にする | ユーザー決定で却下。注記は提案の書式を固定した行にならず、提案が出た回を会話記録から数えられない |
| create-verification-skill の行は、会社側の確認が済んでから別の PR で足す | 仮の行のまま同じ PR に入れ、結果が出てから扱いを決めれば、blast-radius の行と一緒に進められる（2026-12-20 ユーザー決定）。マージ前に結果が出て、「仮」は外れた |
| 操作用の基盤も無いときだけ、create-verification-skill を提案する（pstack 自身の条件） | ユーザー決定で却下。E2E の基盤はあるが手順書の無いリポジトリで、提案が出なくなる |
| 「テストの通過だけでは証明できない変更」や「同じ確認の繰り返し」も条件に入れる（会社側の調査で出た案） | ユーザー決定で却下。前者は当てはまる変更が広すぎ、後者は新しい会話からは判断できない |
| 2つとも足さない（pstack は必要なときにユーザーが自分で打つ） | 「何が壊れる？」は「提案しない」の行に当たり、アプリを動かす手段が無いことにも誰も触れないまま、作業が進む |
| pstack の `/interrogate` も一緒に足す | 差分の中のレビューで、`/code-review` と役割が重なる。blast-radius は差分の外を見るので重ならない |
| 案内文を skill ごとに別の文で固定する | 行が増えるたびに案内文と契約テストを足すことになる。`/pstack:<名前>` と、例外（bug-fix・perf-issue）の対応だけにする方が少なくて済む |

## 結果

- 「何が壊れる？」の依頼と、動いているアプリで確かめたいのに手順書の無い場面で、pstack の提案が出るようになる。提案に従うかは、ADR 0070 と同じく保証しない
- 案内文を一般化したので、エージェントが対応を読み落とすと、存在しない `/pstack:bug-fix` を案内しうる。打つと Claude Code が `Unknown command` と表示するので、誤りにはその場で気づける（2026-12-22 に確認）
- Claude Code の新しいセッションで1回ずつ確かめた（2026-12-22）。blast-radius は提案と案内が期待どおりに出た。create-verification-skill は、先に調査をして、アプリを動かさないと再現できないと分かってから提案が出た。
  bug-fix は、決定9を足した後に同じ依頼の文面で試し直すと、調べ始める前に提案と `/pstack:poteto-mode` の案内が出た。
  その後に絞った決定9の適用範囲（作り直し・性能・調査だけ・手順書なし）は、セッションでは確かめていない（未確認）
- 利用者の見立てが外れていて、作り直しが要ると後で分かった場合は、最初の bug-fix の提案が無駄になる
- 調査を先にするので、手順書づくりの提案は、アプリを動かさないと再現できないと分かるまで出ない
- 未確認: create-verification-skill が役に立つか。作れることまでしか確かめていない
- 未確認: Codex がプロジェクトのスキルをどこから読むか。照らしたのは pstack 0.15.51 の本文で、更新で中身が変わっても気づく仕組みは無い

## 根拠

- pstack 0.15.51 の `skills/blast-radius/SKILL.md`、`skills/create-verification-skill/SKILL.md`、`skills/poteto-help/SKILL.md`、`skills/poteto-mode/playbooks/bug-fix.md`、`docs/harness/claude-code.md`（「Paths」の表）。2026-12-20 に読んだ
- `rules/skill-routing.md`、ADR 0070、ADR 0072、`hooks/suggest-skill-routing.py`
- `rules/proving-absence.md`、`rules/fix-completion-criteria.md`、`agents/security-reviewer.md`、`agents/code-explorer.md`、`agents/silent-failure-hunter.md`
- `learning/entries/2026-08-26-影響範囲を数えずに適用を決める-2.md`
- 会社のアカウントでの調査結果（2026-12-22 に受け取った）。会社固有の情報を含むので、原文は載せず、一般化して背景に書いた
- 指示書 `docs/handoffs/pstack-routing-private.md`（PR #210）と、実装計画 `docs/superpowers/plans/2026-12-20-pstack-routing-rows.md`
