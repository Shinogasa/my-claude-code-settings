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
- `CLAUDE.md` には Codex 向けの指示が残っていた。Codex は `codex/AGENTS.md` を読むので、`CLAUDE.md` の指示は Codex には届かない
- AWS の skill 12個（ADR 0035）の説明文は、合わせて約1万字ある。使うのは、主にインフラ作業とアラート調査のときである

## 決定

次の案は AI が出し、Shinogasa が選んだ（2026-12-31）。1〜4の細部は AI が書き、Shinogasa が設計として承認した。

1. `rules/design-docs.md` と `rules/parallel-worktree.md` に `paths:` を付けて、起動時の読み込みから外す。
   `CLAUDE.md` に、作業の場面と読むファイルの表を置く。どの作業にも当たる要点は `CLAUDE.md` に残す
2. `CLAUDE.md` から Codex 向けの指示を消す
3. pstack で進めている間の優先順位（ADR 0070 の決定6）は、`hooks/suggest-skill-routing.py` の差し込みだけに置き、`rules/skill-routing.md` から消す
4. `settings.json.template` の `skillOverrides` で、AWS の skill 12個を `name-only` にする。一覧には名前だけが載り、Claude は今までどおり呼び出せる。使う場面は `CLAUDE.md` に1行で書く

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| 場面ごとに、フックが規約を差し込む | 確実に届くが、フックとテストが増える。「設計書を書き始める前」のような場面を検出しにくい |
| 規約はそのままにし、Codex 向けの指示と AWS の説明文だけを減らす | `CLAUDE.md` と `rules/` の削減が約1,000字にとどまる |
| `rules/skill-routing.md` だけを分ける（最初の案） | 減るのは約1,100字で、常に読む規約の約3%にとどまる |
| AWS の skill を、仕事のリポジトリにだけ置く | 個人のリポジトリでも、たまに使う |

## 結果

- Memory files は 30.3k から 25.0k トークンに減った。`CLAUDE.md` と `rules/` の字数は、32,452字から25,495字になった
- skill の一覧は、AWS の skill を `name-only` にしないときの 10k に対して、`name-only` にすると 8.2k トークンだった（使い捨てのリポジトリで比べた）。
  一覧には上限があり、空いた分に、省かれていたほかの skill の説明文が戻ることがある。そのため、AWS の説明文の分がすべて減るとは限らない
- 使い捨てのリポジトリの新しいセッションで、設計の相談・ECS のアラート調査・worktree の作成を2回ずつ頼むと、6回とも、該当する規約を読むか skill を呼び出した。
  どれも非対話の実行で、対話のセッションや、長い会話の途中では確かめていない
- 諦めたこと: 規約が必ず届くこと。表を見て読むかどうかは Claude しだいで、読まずに作業を始めても気づけないことがある
- 見直す条件: 規約を読まずに設計や worktree の作業を始めた例が見つかったら、フックが差し込む案か、起動時の読み込みへ戻す案を検討する
- Codex のグローバル指示がまだ `CLAUDE.md` を指している端末では、`setup.sh` を実行するまで、Codex 向けの指示が欠ける

## 根拠

- Claude Code 公式の memory（`paths:` の付いた rule が読み込まれる時機）https://code.claude.com/docs/en/memory
- Claude Code 公式の skills（`skillOverrides` の値と、一覧の上限）https://code.claude.com/docs/en/skills
- 2026-12-31 の `/context` の結果（Claude Code 2.1.358、Opus 5.6）
- ADR 0035、ADR 0070、ADR 0071
