---
adr: 76
date: 2026-12-22
status: accepted
---

# ECC由来の資産を `security-reviewer` だけにし、指示を Opus 5.6 の挙動に合わせる

## 背景

既定のモデルが Opus 5.6 に変わったので、古い指示や、重複・矛盾する指示を減らし、好みとプロジェクト固有の要件だけが確実に効く状態にする。

公式のガイドは「5.5 のプロンプトは残し、ガイドにある挙動が見えた所だけ変える」よう勧めている。
同時に、5.5 との違いとして、自分から行う検査が増えて時間がかかりやすい、ほかのエージェントの根拠の無い反対で止まることがある、
方針を伝える前にツールを使い始めることがある、の3点を挙げている。

`CLAUDE.md`・`rules/`・自作の skill・agent を通読したところ、5.5 向けと分かる回避策は無かった。
古い指示の多くは、2026-04-07 に ECC（affaan-m/ECC）から写した資産だった（`0ca0337`）。
導入済みの資産の扱いは ADR 0049 で保留にしていた。ユーザーは、ECC 由来の資産を洗い出し、5.6 に合うかを確かめて、不要なら消すよう依頼した。

## 決定

残っていた ECC 由来の11件を、次のとおり判定した。
決めたのは Shinonome（2026-12-22、AIとの会話）。skill 2件の削除、rule の絞り込み、`security-reviewer` の文言の削除は、対象と理由の一覧を見て承認した。
ほかの agent 7件は「5.6 に合うかを確かめて、不要なら消す」という基準を決め、基準への当てはめをAIに任せた。
rule を丸ごと消して3点を `CLAUDE.md` へ移す形にしたのも、この基準によるAIの判断である。この当てはめは PR で確かめる。

| 資産 | 判定 | 理由 |
|---|---|---|
| `skills/coding-standards` | 削除 | 一般論が中心。配列を書き換えるなと書きながら、例では `sort` で書き換えている |
| `skills/backend-patterns` | 削除 | 一般論が中心。類似度の低い順に並べる例や、失敗を握りつぶす SQL の例がある |
| `agents/planner` | 削除 | superpowers の `writing-plans` と重なる。自動起動を促す文言が `rules/skill-routing.md` とぶつかる |
| `agents/code-architect` | 削除 | superpowers の `brainstorming`・`writing-plans` と、組み込みの Plan と重なる |
| `agents/code-explorer` | 削除 | 組み込みの Explore と重なる |
| `agents/code-simplifier` | 削除 | 組み込みの `/simplify` と重なる |
| `agents/refactor-cleaner` | 削除 | npm 前提の手順で、指示が無くてもできる作業である |
| `agents/build-error-resolver` | 削除 | 同上。lockfile を消すコマンドを勧め、存在しない agent を参照している |
| `agents/silent-failure-hunter` | 削除 | `/code-review` と重なる |
| `rules/ecc-development-workflow.md` | 削除 | 小さな実装にも GitHub 検索を必須にしていた。残す価値のある3点（条件付きの事前調査、Conventional Commits、レビューを頼む前の競合とCIの確認）は `CLAUDE.md` へ移した |
| `agents/security-reviewer` | 残す | 自前に作り変えてあり、`rules/security-review-policy.md` が前提にしている。実行できない緊急対応、合わない skill への参照、過剰な検出を促す文言だけを消した |

指示の変更は次のとおり。

- 検査の量の目安を `CLAUDE.md` に書く（変更箇所のテストを1回、全件は最後に1回。例外も書く）
- ほかのエージェントの指摘は従う前に確かめる。フック、ユーザーの承認、`security-reviewer` の人間確認は対象から外す
- 途中の報告を、始める前・大きな区切り・方針の変更・時間のかかる処理の開始時に絞る
- `skill-routing.md` と矛盾していた「自律的に修正する」を消す
- `CLAUDE.md` の不在の主張は、rule と重なる説明を消して参照だけにする。学習モードの節は、ADR 0073 で書き直した内容を使う
- `source-command-*` は Codex にだけ配る（Claude Code では `commands/` と二重に並ぶため）

## 検討した代替案

### ECC 由来の agent を残し、文言だけを直す

最初の案。差分は小さいが、組み込み機能や superpowers と重なったままになる。
説明文は使わなくても毎回読み込まれるので、採らなかった。

### ECC を submodule にして上流に追従する

ADR 0049 で新しい資産について却下した理由（内容の古さ、規模）が、導入済みの資産にも当てはまる。

### 公式ガイドの例文をすべて入れる

調査を絞る文はコーディングには勧められていない。ほかの例文も、該当する問題をこのリポジトリで観測していない。
検査の量などの3点も観測ではなくガイドの記述に基づくが、ユーザーが一覧で確認して承認した。

## 結果

- 重複と矛盾が減り、指示を直す場所が1か所になる
- 削除した agent は Codex からも消える。Codex での利用回数は数えていない。代わりの手段は、Codex での開発を再開するときに検討する（backlog）
- 直近60日の利用が0件だったと分かっているのは agent 6件だけである（2026-10-07 の棚卸し）。
  `code-explorer` は0件の一覧に入っておらず、使われていた可能性がある。skill 2件の利用回数は数えていない
- `CLAUDE.md` と `rules/` は Codex とも共有しているので、変更は GPT 系のモデルにも効く
- 変更の効果は測っていない。検査が足りずに不具合を見逃すことが続いたら、検査の量の目安を見直す
- 必要になった資産は `0ca0337` 以降の履歴から戻せる

## 根拠

- https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 （2026-12-22取得）
- https://claude.dev/blog/getting-the-most-out-of-opus-5-6/ （2026-12-22取得）
- https://code.claude.com/docs/en/best-practices （2026-12-22取得）
- ADR 0040、ADR 0048、ADR 0049、ADR 0070
