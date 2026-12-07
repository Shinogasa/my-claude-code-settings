---
adr: 64
date: 2026-12-05
status: accepted
---

# security-reviewer を、作業リポジトリが同名の定義で別系列のモデルへ上書きできるようにする

## 背景

解く問題: Claude 以外のモデルも呼べる環境で、Claude Code の security review を、実装した Claude とは別の提供元のモデルに行わせたい。
今の `security-reviewer` は `model: sonnet` で動き、実装する側と提供元が同じになる。

2つ目の問題: `rules/security-review-policy.md` は「`gpt-6-sol` + `high` による意味レビュー」とホストを区別せずに書いており、
Claude Code の実態とずれていた（ADR 0018 で Codex の基準を移したときの記述）。
上書きでモデルが環境ごとに変わるので、rules にモデル名を書いたままだと、1つ目の問題を解いた時点で記述がさらに実態から離れる。そのため同じADRで扱う。

決めた人: この設定の持ち主（ユーザー）。下の「配る側」も同じ人で、別系列のモデルを使える環境を管理するリポジトリ（このリポジトリの外）で、
使うモデルと追加レビューの順を決める。

同じ提供元・同じ系統のモデルは誤りが相関しやすい（Kim et al., ICML 2025）。LLM は自分の生成物を見分けて高く評価する
（Panickssery et al., NeurIPS 2024）。サブエージェントで文脈を切ると経緯へのアンカリングは外せるが、モデル自体の癖は外せない。

環境は2つある。

- Claude 以外のモデルも呼べる環境（社内のLLMゲートウェイ経由。`claude -p --model <id>` で Read ツールの往復を確かめた）
- Claude しか使えない環境（個人のアカウント）

両方が同じ `agents/security-reviewer.md`（`~/.claude/agents` のリンク先）を読む。

## 決定

- このリポジトリの `agents/security-reviewer.md` は `model: sonnet` のままにする。Claude しか使えない環境では、
  実装（Opus）と別のモデル・別の文脈になる。ここが限界で、別の提供元にはできない
- 別系列のモデルを使える環境では、その作業リポジトリの `.claude/agents/` に同名の定義を置いて上書きする
  （プロジェクトの定義はユーザー側より優先される）。定義はこのリポジトリの本文から生成し、`model:`（追加レビューでは `name:` と `description:` も）を変えたうえで、結果の1行目に `Reviewer-definition:` を書く指示を加える。
  生成と、使うモデルの一覧は、その環境を管理する側（このリポジトリの外）に置く
- 追加レビュー用に `security-reviewer-*` を置けるようにする。起動するのは、ユーザーの指示か、AIが提案してユーザーが確認したときだけ。
  提案する順は、定義の description にある `priority` で配る側が決める
- 生成した定義は、レビュー結果の1行目に `Reviewer-definition:` を書く。親はこの行の有無で、どちらの定義で動いたかをユーザーに伝える
- `rules/security-review-policy.md` から具体的なモデル名を外し、ホストごとの決まり方を書く

## 検討した代替案

### 別名（`security-reviewer-sol` など）だけを足す

採らない。rules に環境ごとの分岐が要り、呼び忘れが起きる。同名で上書きすれば、呼び出し側も rules も変えずに済む。

### Claude Code から Codex CLI を呼ぶラッパー

採らない。ゲートウェイ経由で Claude Code のサブエージェントとして直接動かせることを確かめたので、仕組みを増やす理由がない。

### `CLAUDE_CODE_SUBAGENT_MODEL` / `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` で切り替える

採らない。すべてのサブエージェントに効き、役割ごとに選べない。

### 起動時の `--agents` フラグで注入する

採らない。優先順位はプロジェクトより高く、作業場所を選ばず効く。しかし、ゲートウェイを使う環境は素の `claude` で起動しており、
`claude` を `--agents` 付きのラッパーで包むと、個人用の起動コマンド（`bin/ccp`）やヘッドレス呼び出しも巻き込む。別の起動コマンドにすると、素の `claude` で起動したときに
気づかないうちに sonnet 版へ戻る。上書きが届かない場所は `Reviewer-definition:` 行の有無で気づけるようにした。

### 子リポジトリにも定義を配る

採らない。worktree はそれぞれがリポジトリのルートなので、配っても届かない。

### 変更の種類に応じてAIが追加レビューのモデルを選び分ける

採らない。セキュリティ系のベンチマークは断片的で、測り方と役割で順位が変わる（SecLens, arXiv 2604.01637。arXiv 2609.32890）。
選び分けの根拠が無い。配る側が手元で比べた結果で順を決める。

## 結果

- Claude しか使えない環境は、今と同じ動き。別の提供元によるレビューにはならない
- 上書きは、定義を置いた作業リポジトリのルート配下で起動したセッションにだけ効く。届かない場所では `Reviewer-definition:` 行が出ない。
  行が無ければ、親はユーザー側の定義で動いたことをユーザーに伝える。別の提供元のレビューが要るなら、ユーザーは定義を置いた作業リポジトリのルートでセッションを起動し直して、レビューをやり直す
- 新しいモデルの採否と順は、このリポジトリを触らずに、配る側の一覧の更新で済む
- Codex 側の世代更新（`CODEX_AGENT_PROFILES`）は別課題として `tasks/backlog.md` に残す

不利な面と、確かめていない範囲:

- 提供元が変わることで、レビューの質が上がる保証は無い。性能の高いモデル同士は提供元が違っても誤りが重なりやすいという報告もある（Kim et al.）。
  sonnet 版との質の比較は、配る側の実環境確認（問題を仕込んだ差分のレビュー）で行い、その結果で切り替えを見直す。
  問題を仕込んだ差分で、sonnet 版が見つけた問題を上書き版が見落としたとき、または上書き版がレビューを最後まで終えられなかったときは、`default` を sonnet 版に戻すことを検討する。
  最初の比較（問題3つを仕込んだファイル1本）では、どちらも3つとも見つけた。1本だけなので、差があるとも無いとも言えない
- ゲートウェイ経由で確かめたのは、各モデル1回ずつの Read ツールの往復だけ。Grep・Glob と、長い文脈でのふるまいは確かめていない
- Claude Code が知らないモデルIDは、コンテキスト長を 1M トークンとみなす。実際の上限が小さいモデルでは、長いレビューで失敗しうる
- ゲートウェイを経由するモデルは、MCP の案内など Claude Code が足すメッセージに引きずられることがある（1モデルで、MCPを外すと直った）

## 根拠

- Claude Code Docs: https://code.claude.com/docs/en/sub-agents （同名の定義の優先順位、`model:` に完全なモデルID）
- Claude Code Docs: https://code.claude.com/docs/en/model-config （`CLAUDE_CODE_SUBAGENT_MODEL` の優先順位）
- Kim et al., Correlated Errors in Large Language Models, ICML 2025: https://proceedings.mlr.press/v267/kim25e.html
- Panickssery et al., LLM Evaluators Recognize and Favor Their Own Generations, NeurIPS 2024: https://nips.cc/virtual/2024/oral/97998
- `docs/adr/0018-codex-gpt6-routing-baseline.md`、`docs/adr/0044-security-finding-triage.md`
