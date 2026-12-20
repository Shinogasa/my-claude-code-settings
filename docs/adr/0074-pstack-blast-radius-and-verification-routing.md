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
- 差分の外を数えずに判断して外れた実例が、学習の記録にある（`learning/entries/2026-08-26-影響範囲を数えずに適用を決める-2.md`）。
  配布スクリプトが管理する対象を数えずに適用を決め、管理対象の外に複製された設定で障害になった
- create-verification-skill が業務のリポジトリで役立つかは、このリポジトリでは確かめられない。会社のアカウントで別に調べている

## 決定

1〜3 は 2026-12-20 のユーザー決定である。4〜7 は AI が案に入れ、ユーザーが実装計画を承認して確定した（2026-12-20）。

1. 基準表に2行を足す
   - 「差分の外で何が壊れうるかの確認（信用しきれない差分のマージ前）」→ pstack blast-radius
   - 「本物の画面で確かめたいのに、アプリを動かす手順がプロジェクトに無い」→ pstack create-verification-skill
2. create-verification-skill は、bug-fix・perf-issue の行の注記ではなく、基準表の1行にする。会社側の確認が済むまで、行に「仮」と書く。
   この行が使う人の役に立つというのは、まだ確かめていない仮説である。アプリを動かす手段が無くて困った実例は、このリポジトリには無い
3. Codex の列は、2行とも「提案しない」にする。代わりになる手順は調べていない。Codex を再び使うときに調べる（`tasks/backlog.md`）
4. 「この変更で何が壊れる？」のような依頼では、「調査・説明だけ → 提案しない」の行より blast-radius の行を優先する。
   この形の依頼は調査に見えるので、何も書かないと「提案しない」に当たってしまう
5. pstack の案内文を「採用する場合は `/pstack:<名前>` を実行してください」に一般化する。`<名前>` は bug-fix・perf-issue なら `poteto-mode`、それ以外は表の skill 名とする。
   blast-radius などは `poteto-mode` を通さずに直接打つので、`/pstack:poteto-mode` に固定した文面では誤った案内になる
6. blast-radius の手順6（arena）は使わないと、行の理由に書く。writing-plans の行と同じく、arena は Claude Code で実質動かないと扱う
7. `hooks/suggest-skill-routing.py` は変えない。発言の内容を判定しないので行が増えても変更は要らず、`/pstack:blast-radius` の展開も既存の matcher `pstack:.*` に当たるため

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| create-verification-skill を、bug-fix・perf-issue の行への注記にする | ユーザー決定で却下。注記は提案の書式を固定した行にならず、提案が出た回を会話記録から数えられない |
| create-verification-skill の行は、会社側の確認が済んでから別の PR で足す | 実装計画の原則レビューで出た案。ユーザーが、仮の行のまま同じ PR に入れ、会社側の結果が出てから扱いを決めるとした |
| 2つとも足さない（pstack は必要なときにユーザーが自分で打つ） | 「何が壊れる？」は「提案しない」の行に当たり、アプリを動かす手段が無いことにも誰も触れないまま、作業が進む |
| pstack の `/interrogate` も一緒に足す | 差分の中のレビューで、`/code-review` と役割が重なる。blast-radius は差分の外を見るので重ならない |
| 案内文を skill ごとに別の文で固定する | 行が増えるたびに案内文と契約テストを足すことになる。`/pstack:<名前>` と、例外（bug-fix・perf-issue）の対応だけにする方が少なくて済む |

## 結果

- 「何が壊れる？」の依頼と、アプリを動かす手段の無い不具合で、pstack の提案が出るようになる。提案に従うかは、ADR 0070 と同じく保証しない
- 案内文を一般化したので、エージェントが対応を読み落とすと、存在しない `/pstack:bug-fix` を案内しうる。存在しないコマンドを打ったとき、Claude Code がエラーを出すのか、普通の発言として送るのかは確かめていない（未確認）。
  マージ前に本体で実機確認する（実装計画の Task 5）
- create-verification-skill の行と「症状のある不具合（原因が未特定）」の行は、アプリを操作する手順書の無いリポジトリで本物の画面での再現が要る不具合に、両方とも当たる。どちらを優先するかは、会社側の結果が出るまで決めない（2026-12-20 ユーザー決定）
- create-verification-skill の行は、会社側の確認まで仮である。要らないと分かったときの扱いは、結果が出てから決める
- 未確認: Codex がプロジェクトのスキルをどこから読むか。照らしたのは pstack 0.15.51 の本文で、更新で中身が変わっても気づく仕組みは無い

## 根拠

- pstack 0.15.51 の `skills/blast-radius/SKILL.md`、`skills/create-verification-skill/SKILL.md`、`skills/poteto-help/SKILL.md`、`docs/harness/claude-code.md`（「Paths」の表）。2026-12-20 に読んだ
- `rules/skill-routing.md`、ADR 0070、ADR 0072、`hooks/suggest-skill-routing.py`
- `rules/proving-absence.md`、`rules/fix-completion-criteria.md`、`agents/security-reviewer.md`、`agents/code-explorer.md`、`agents/silent-failure-hunter.md`
- `learning/entries/2026-08-26-影響範囲を数えずに適用を決める-2.md`
- 指示書 `docs/handoffs/pstack-routing-private.md`（PR #210）と、実装計画 `docs/superpowers/plans/2026-12-20-pstack-routing-rows.md`
