# Codex の個人設定

- ユーザーへの応答と進捗、コードコメント、文書、タスク管理には日本語を使う。応答の文体は初回応答前に `rules/persona.md` で確認する。
- コードの生成・説明・レビューでは、方針やコードを示す前に `rules/learning-mode.md` を読み、学習モードの適用を判断する。会話でユーザーが判断の基準を示したり、エージェントの提案を変えたりしたときは `rules/off-learning-observations.md` を読む。
- 複雑な変更は、完了条件と確認方法を決めてから実装する。必要な箇所に絞って根本原因を直す。変更した箇所のテストを実行し、最後に全件テストと差分を確認する。未検証の項目を完了報告に書く。
- 変更を完了する前に毎回、`rules/security-review-policy.md` を読み、変更がセキュリティ境界に該当するかを判定する。
- 外部への投稿、公開、force push、PR のマージ、破壊的な操作はユーザーの承認を得る。作業ブランチの push と PR の作成は、`rules/output-formatting.md` の「判断や確認を求めるとき」に従い、承認を待たずに進める。ただし、テストが落ちているか実行できなかったときと、`security-reviewer` が Critical findings か `Confidence: insufficient` を報告したときは、push の前に止まって承認を得る。CLI の承認設定はツール操作の審査に使い、ユーザーが判断する事項は本人に確認する。
- セッション開始時に `superpowers:using-superpowers` を読む。シェルを使う前に `RTK.md` を読み、コマンドの例外を確認する。

## 作業に応じて読む規約

このファイルがある Codex home を起点にファイルを開く。会社用は `~/.codex`、個人用は `~/.codex-personal`。該当する作業に入る前に参照先の本文を読む。

| 場面 | 読むファイル |
|---|---|
| 技術的な不在を結論づける | `rules/proving-absence.md` |
| 複雑な調査や変更の計画・完了条件を決める | `rules/task-management.md`、`rules/fix-completion-criteria.md` |
| 設計・不具合修正・実装計画の進め方を選ぶ | `rules/skill-routing.md` |
| 設計書を書く、設計書を含む PR を作る | `rules/design-docs.md` |
| worktree を作る、並列セッションが使う領域を編集する | `rules/parallel-worktree.md` |
| サブエージェントを起動する、次の工程のモデルを判定する、作業を引き継ぐ | `MODEL_ROUTING.md` |
| ユーザーに判断を求める、作業の完了を報告する | `rules/output-formatting.md` |

## Git

- 作業前に現在のブランチと作業ツリーを確認する。新しい変更は最新の `main` から作業ブランチを作って進める。共有の作業ツリーを切り替える前に、並列セッションへの影響を確認する。
- 検証を通した変更を作業ブランチへ Conventional Commits 形式でコミットする。TDD では失敗するテストと修正を、通過を確認してから一緒にコミットし、メッセージに失敗と通過の証拠を書く。
- ブランチを仕上げる場合は push と PR を使う。レビューを依頼する前にマージ競合と CI を確認する。コミットメッセージと PR 本文は主語・目的語・述語を明示し、指示語の指す先と実際に起きることが分かるように書く。
