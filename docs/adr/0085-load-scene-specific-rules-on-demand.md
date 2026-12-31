---
adr: 85
date: 2026-12-31
status: accepted
---

# 使う場面が限られる規約と AWS の skill を、起動時の読み込みから外す

## 背景

解く問題: Claude Code が起動のたびに読み込む文章が多く、その作業に関係の無い規約や skill の説明文にもトークンを使っている。

2026-12-31 に、このリポジトリの新しいセッションで `/context` を実行すると、`CLAUDE.md` と `rules/` などの Memory files が 30.3k トークン、skill の一覧が 10k トークンだった。

- `rules/design-docs.md`（2,929字）は設計をするとき、`rules/parallel-worktree.md`（2,804字）は worktree を作るときにしか使わない。
  ADR 0071 は、`rules/design-docs.md` を常に読み込むと決めていた。`paths:` を付けると、まだ無い設計書を書くときや、コードを書くときに読み込まれないためである
- pstack で進めている間の優先順位は、`rules/skill-routing.md` で毎セッション読み込まれるうえに、`/pstack:*` を実行したときにもフックがほぼ同じ内容を差し込んでいた。
  エージェントは `setup-pstack` 以外の pstack の skill を起動できず（ADR 0070）、使うときは利用者が必ず `/pstack:*` を実行するので、優先順位はフックの差し込みだけでエージェントに届く
- `CLAUDE.md` には Codex 向けの指示が残っていた。Codex のグローバル指示を `codex/AGENTS.md` へ移した端末では、`CLAUDE.md` の指示は Codex には届かない
- AWS の skill 12個（ADR 0035）の説明文は、合わせて約1万字ある。使うのは、主にインフラ作業とアラート調査のときである

## 決定

決定1〜4の案は AI が出し、Shinogasa が選んだ（2026-12-31）。1〜4の細部は AI が書き、Shinogasa が設計として承認した。5は、ADR を仕事の原則と照らすレビュー（`principle-reviewer`）の問いに答えて Shinogasa が足すと決め、仕組みは AI が選んだ。

1. `rules/design-docs.md` と `rules/parallel-worktree.md` に `paths:` を付けて、起動時の読み込みから外す。
   `CLAUDE.md` に、作業の場面と読むファイルの表を置く。どの作業にも当たる要点は `CLAUDE.md` に残す
2. `CLAUDE.md` から Codex 向けの指示を消す
3. pstack で進めている間の優先順位（ADR 0070 の決定6）は、`hooks/suggest-skill-routing.py` の差し込みに全文を置き、`rules/skill-routing.md` からは消す。
   差し込んだ文は `/compact` で要約されるので、`rules/skill-routing.md` には、止まる場面の名前だけを1行で残す
4. `settings.json.template` の `skillOverrides` で、AWS の skill 12個を `name-only` にする。一覧には名前だけが載り、Claude は今までどおり呼び出せる。使う場面は `CLAUDE.md` に1行で書く
5. 規約を読まずに作業を始めたことを、`hooks/skill-read-check.py` で知らせる。
   brainstorming を呼ぶか worktree を作ったのに、対応する規約を読んでいなければ、作業の終わりに Claude を止めて規約を読ませる。それでも読まれなければ、画面で利用者に知らせる

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| 場面ごとに、フックが規約を差し込む | 確実に届くが、フックとテストが増える。「設計書を書き始める前」のような場面を検出しにくい |
| 規約はそのままにし、Codex 向けの指示と AWS の説明文だけを減らす | `CLAUDE.md` と `rules/` の削減が約1,000字にとどまる |
| `rules/skill-routing.md` だけを分ける（最初の案） | 減るのは約1,100字で、常に読む規約の約3%にとどまる |
| 読まれなかったときに気づけないことを受け入れる | Shinogasa が、検出の仕組みを足すと決めた |
| AWS の skill を、仕事のリポジトリにだけ置く | 個人のリポジトリでも、たまに使う |

## 結果

- Memory files は 30.3k から 25.1k トークンに減った。`CLAUDE.md` と `rules/` の字数は、32,452字から25,682字になった
- skill の一覧は、AWS の skill を `name-only` にしないときの 10k に対して、`name-only` にすると 8.2k トークンだった（使い捨てのリポジトリで比べた）。
  一覧には上限があり、空いた分に、省かれていたほかの skill の説明文が戻ることがある。そのため、AWS の説明文の分がすべて減るとは限らない
- 規約と skill が、それらを必要とする作業の前に読まれるかを、次の16回で確かめた。16回とも、設計の最初の問いを出す前、設計書を書く前、worktree を作る前、調査の手順を答える前に読まれた

  | 条件 | 頼んだこと | 回数 |
  |---|---|---|
  | 新しいセッション（非対話） | 設計の相談、ECS のアラート調査、worktree の作成 | 各2回 |
  | 対話のセッション | 設計の相談、worktree の作成 | 各2回 |
  | ADR 7件を読ませ、別の質問を挟んだ後（非対話） | 設計の相談、worktree の作成 | 各2回 |
  | 新しいセッション（非対話） | 質問なしで設計書を書く | 2回 |

  対話のセッションの worktree の作成は、規約を読むところまで確かめ、作る操作は禁止していた。
  `/compact` の後、設計書を含む PR を作るとき、並列セッションの通知を受けたときは確かめていない
- ADR 0061 は、「書く前に規約を読む」という `CLAUDE.md` の一行が2回とも効かなかったので、読む指示を `CLAUDE.md` に書かないと決めた。
  ADR 0085 は、言語の規約についてのその決定を変えない。設計書と worktree の規約では、上の16回のうち該当する14回で読まれたので、`CLAUDE.md` の表を使う。
  結果が違う理由は確かめていない
- 諦めたこと: 規約が必ず作業の前に届くこと。決定5の確認が動くのは作業の終わりなので、読まずに始めた作業は、後から見直すことになる。
  skill を呼ばずに設計書を書いた場合は、決定5の確認の対象にならない。`paths:` があるので、設計書を書いた後に規約が読み込まれる
- 見直す条件: 決定5の確認が、規約を読んでいない作業を見つけて止めたら、フックが差し込む案か、起動時の読み込みへ戻す案を検討する
- Codex のグローバル指示がまだ `CLAUDE.md` を指している端末では、`setup.sh` を実行するまで、Codex 向けの指示が欠ける

## 根拠

- Claude Code 公式の memory（`paths:` の付いた rule が読み込まれる時機）https://code.claude.com/docs/en/memory
- Claude Code 公式の skills（`skillOverrides` の値と、一覧の上限）https://code.claude.com/docs/en/skills
- 2026-12-31 の `/context` の結果（Claude Code 2.1.358、Opus 5.6）
- ADR 0035、ADR 0061（決定7）、ADR 0070、ADR 0071
