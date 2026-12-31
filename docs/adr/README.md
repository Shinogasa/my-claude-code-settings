# ADR（Architecture Decision Record）

**採用した設計判断と、採用しなかった選択肢とその理由**を残す。

## なぜ spec / plan と別に置くか

`docs/superpowers/` には既に設計文書がある。役割が違う。

| 置き場 | 何が書いてあるか | 寿命 |
|---|---|---|
| `docs/superpowers/specs/` | **どう作るか**。実装対象の構造・インタフェース | 実装が終われば参照されなくなる |
| `docs/superpowers/plans/` | **どの順で作るか**。手順とタスク分解 | 実装完了で役目を終える |
| `docs/adr/` | **なぜそう決めたか**。捨てた選択肢と、捨てた理由 | **永続。次の判断の入力になる** |

spec は「現在の姿」を書くため、変更されると過去の姿が消える。ADR は
**判断の時点で何が分かっていて何が分かっていなかったか**を凍結する。

ブラッシュアップのたびに前提を再調査するのを避けるのが目的。
「なぜこの制約があるのか」を ADR で辿れれば、既に否決した案を
もう一度検討し直す無駄が消える。

## 書く条件

次の3つをすべて満たすときだけ書く。1つでも欠けたら、理由はコミットメッセージかPRの本文に書く。

1. **後から変えるのが高くつく**: 戻すのに、データの移行や複数箇所の作り直しが要る
2. **理由を知らないと不思議に見える**: 後の人が「なぜこうしたのか」と思い、善意で元に戻しかねない
3. **現実的な代替案があった**: 比べたうえで、理由があって選んだ

## 書く量

50行以内を目安にする。今の動作はコードと設定を基準とし、ADRには「なぜ」だけを書く。

| 書く | 書かない（置き場所） |
|---|---|
| 決定と、その理由 | 実装の構造・手順（コード、設計書） |
| 却下した案と、その理由 | レビューで直した経緯（PR） |
| 判断を左右した測定値 | 測定の手順と全結果（PR） |
| 諦めたこと、見直す条件 | 導入後の効果測定（PR。決定が変わるなら新しいADR） |

## 書式

```
docs/adr/NNNN-kebab-case-title.md
```

`NNNN` は 4桁のゼロ埋め連番。**欠番を作らない。取り下げても番号は再利用しない**
（他の ADR からの参照が壊れるため）。

```markdown
---
adr: 1
date: YYYY-MM-DD
status: accepted        # proposed | accepted | superseded by NNNN | deprecated
---

# タイトル（判断の対象を名詞句で）

## 背景

何が問題で、なぜ今決める必要があるのか。**判断を左右した測定値があれば入れる。**

## 決定

決めたこと。断定形で書く。

## 検討した代替案

採らなかった案と、**採らなかった理由**。ここが ADR の本体。

## 結果

この判断で何が良くなり、何を諦めたか。既知のリスクも書く。

## 根拠

参照した一次資料。**実在を確認したものだけ**を書く。
```

## 運用

- **状態を書き換えず、新しい ADR で上書きする。** 判断が変わったら
  新しい番号で書き、古い方の `status` を `superseded by NNNN` に変える。
  本文は消さない（当時の前提が次の判断材料になる）
- **マージした後は本文に書き足さない。** 直すのは誤字・リンク切れ・`status` だけにする。ただし、`rules/security-review-policy.md` が求める既知の限界の追記は除く
- **却下した案を必ず書く。** 決定だけの ADR は、次に同じ案を検討し直す無駄を防げない
- **判断を左右した測定値を書く。** 「なんとなく良くなかった」は再検証できない。詳細はPRに置いてリンクする
- このリポジトリは **PUBLIC**。業務固有情報は書かない
  （`rules/learning-mode.md` の抽象化ルールと同じ基準）

## 一覧

| # | タイトル | 日付 | 状態 |
|---|---|---|---|
| [0001](0001-learning-mode-prediction-format.md) | 学習モードの予測フェーズを再認から生成へ変える | 2026-08-14 | accepted（発火・正答率の解釈・記録先は0017で部分置換。予測の形式は0073で置換） |
| [0002](0002-host-specific-activation-adapters.md) | 共有ポリシーをホスト別アダプターで発火させる | 2026-08-18 | superseded by 0003 |
| [0003](0003-codex-native-first-activation-policy.md) | Codex移行をnative-firstなallowlistで管理する | 2026-08-18 | accepted |
| [0004](0004-codex-runtime-enforcement-policy.md) | Codexの起動時規約とセキュリティレビューを段階的に強制する | 2026-08-20 | accepted（モデル選択は0010で部分置換） |
| [0005](0005-codex-personal-profile-mcp-inheritance.md) | 個人プロファイルが会社設定の MCP サーバを継承する既定 | 2026-08-31 | superseded by 0026 |
| [0006](0006-codex-personal-profile-standalone-mcp-transport.md) | Codex個人プロファイルのMCP定義を単体検証可能にする | 2026-09-01 | superseded by 0026 |
| [0007](0007-learning-mode-decision-layer-gate.md) | 判断点を層で選別し、実装レベルの経験は定石欄で供給する | 2026-08-21 | superseded by 0073 |
| [0008](0008-codex-rtk-prompt-integration.md) | CodexのRTK統合を指示アダプターで管理する | 2026-09-02 | accepted |
| [0009](0009-codex-bitwarden-signing-agent.md) | Codex子プロセスへBitwarden SSH agentを配布する | 2026-09-03 | accepted |
| [0010](0010-codex-adaptive-model-routing.md) | Codexサブエージェントのモデルと推論強度を適応的に選ぶ | 2026-09-14 | accepted（親sessionは0014→0015→0016、基準ペアは0018で部分置換） |
| [0011](0011-codex-cross-model-handoff.md) | Codexのモデル間移行を検証可能なMarkdown handoffで行う | 2026-09-15 | accepted |
| [0012](0012-code-learning-mode.md) | 実作業でコード理解を鍛える学習モードを独立させる | 2026-09-17 | superseded by 0073 |
| [0013](0013-codex-review-runner.md) | Codexレビュー実行と出力回収を専用runnerへ分離する | 2026-09-18 | accepted |
| [0014](0014-codex-primary-session-model-routing.md) | Codex親セッションを工程境界で手動切替する | 2026-09-18 | superseded by 0015 |
| [0015](0015-codex-parent-routing-runtime-boundary.md) | Codex親工程の標準経路を明示agentとfresh sessionにする | 2026-09-22 | superseded by 0016 |
| [0016](0016-codex-parent-routing-pilot.md) | Codex親モデル切替の実運用pilotを限定的に行う | 2026-09-22 | accepted |
| [0017](0017-programming-learning-integration.md) | 本人による実課題の完遂と専用リポジトリへの学習記録集約 | 2026-09-22 | accepted（上限の運用値は0027で変更。実課題の完遂は0073で退役、専用storeは継続） |
| [0018](0018-codex-gpt6-routing-baseline.md) | Codexサブエージェントの基準ペアをGPT-6へ移す | 2026-09-28 | accepted |
| [0019](0019-learning-store-lock-outside-git.md) | 学習storeの排他lockをGit metadataの外に置く | 2026-09-29 | superseded by 0020 |
| [0020](0020-learning-store-directory-lock.md) | 学習store directoryを排他し旧CLIと書込方式を分離する | 2026-09-29 | accepted |
| [0021](0021-learning-mode-rule-skill-split.md) | learning-mode を常時ruleと詳細skillに分ける | 2026-09-30 | accepted |
| [0022](0022-legacy-skills-parent-link-migration.md) | 旧形式の skills 親symlinkを setup.sh が自動移行する | 2026-09-30 | accepted |
| [0023](0023-codex-personal-profile-key-ownership.md) | Codex個人プロファイルの所有をキー単位で分ける | 2026-10-01 | superseded by 0026 |
| [0024](0024-jp-doc-review-hook.md) | 日本語文書のレビューとスキルの読み込み確認をフックで行う | 2026-10-01 | accepted |
| [0025](0025-jp-doc-review-at-pr-creation.md) | 日本語文書のレビューの時機をPR作成時に移す | 2026-10-04 | accepted（レビュワーと対象は0078で部分置換） |
| [0026](0026-codex-separate-personal-home.md) | Codexの個人用に `CODEX_HOME` を分ける | 2026-10-04 | accepted |
| [0027](0027-code-learning-focus-area-cap.md) | 本人が宣言した重点学習領域だけコード学習の上限を上げる | 2026-10-08 | superseded by 0068 |
| [0028](0028-work-principles-delivery.md) | 仕事の原則集を、書き出したコピーと独立したレビュワーで届ける | 2026-10-08 | accepted |
| [0029](0029-test-runner-split-and-parallel.md) | テストを遅い組と分けて、uvの一時環境で並列に実行する | 2026-10-09 | accepted（テストが読まない `docs/`・`tasks/` の文書だけの変更での流し直しは0081で部分置換） |
| [0030](0030-setup-state-batch-invocation.md) | setup.sh から setup-state.py を対象ごとではなく一括で呼ぶ | 2026-10-09 | accepted |
| [0031](0031-config-repo-worktree-scope.md) | 設定リポジトリでworktreeを使ってよい範囲を、動作中の設定に効かない作業へ広げる | 2026-10-09 | accepted |
| [0032](0032-jp-doc-review-pr-target-from-cd.md) | 日本語文書のレビューで、PRを作るリポジトリを cd の移動先から決める | 2026-10-09 | accepted |
| [0033](0033-jp-doc-review-confluence-permit-on-success.md) | Confluence投稿のレビューで、許可を投稿の成功時に消し、レビュワーの完了を確かめる | 2026-10-13 | accepted（決定2の「終わっていれば、何も表示せずに通す」は0083で部分置換） |
| [0034](0034-jp-doc-review-lint-wrapper.md) | jp-doc-reviewerのリンターを、HTMLをテキストに直すラッパー経由で呼ぶ | 2026-10-13 | accepted |
| [0035](0035-aws-skills-via-upstream-submodule.md) | AWSスキルを上流submoduleへのsymlinkとmanifestで配布する | 2026-10-14 | accepted |
| [0036](0036-child-codex-follows-session-profile.md) | 個人プロファイルのセッションから起動する `codex` を、環境変数で個人用に固定する | 2026-10-14 | accepted |
| [0037](0037-persona-switch-by-copy.md) | ペルソナの版を `personas/` に置き、使う版を `rules/persona.md` へ書き写して切り替える | 2026-10-22 | accepted |
| [0038](0038-yomiyasu-v2-review-report.md) | yomiyasu v2をsymlinkで配り、差分の検査をラッパー経由で記録なしに使う | 2026-10-22 | accepted |
| [0039](0039-fix-completion-criteria-rule.md) | 作業のぶれを、並列化ではなく完了条件の固定と仕分けで防ぐ | 2026-10-22 | accepted |
| [0040](0040-align-with-official-best-practices.md) | 運用方針を公式の best-practices ページに合わせる | 2026-10-27 | accepted |
| [0041](0041-setup-removes-dropped-template-keys.md) | テンプレートから消したキーを、前回の記録との3-wayで settings.json から消す | 2026-10-27 | accepted |
| [0042](0042-retire-review-and-design-style.md) | ReviewAndDesignスタイルを廃止し、完了報告の3点をruleへ移す | 2026-10-28 | accepted |
| [0043](0043-secret-read-guard.md) | secret を含むファイルの読み取りを、deny・場所と権限のフック・構造だけの読み口で止める | 2026-10-30 | accepted |
| [0044](0044-security-finding-triage.md) | セキュリティレビューの指摘を、レビュワーの重さではなく2つの条件で仕分ける | 2026-10-30 | accepted（backlog に積む範囲と報告の書式は `rules/security-review-policy.md` で変更） |
| [0045](0045-allow-model-invocation-of-pr-create.md) | `pr-create` をモデルから呼べるように戻す | 2026-10-30 | accepted |
| [0046](0046-confluence-markdown-overwrite-guard.md) | 既存の Confluence ページを Markdown で上書きする呼び出しを、フックで送る前に止める | 2026-11-02 | accepted |
| [0047](0047-unmerged-branch-delete-guard.md) | origin/main に取り込まれていないローカルブランチの削除を、フックで止める | 2026-11-03 | accepted |
| [0048](0048-depth-questions-and-instruments.md) | 完了条件を深くする4問と、道具で測ったかの区別を既存のruleに足す | 2026-11-04 | accepted |
| [0049](0049-no-new-assets-from-ecc.md) | ECC（affaan-m/ECC）からは、新しい資産を導入しない | 2026-11-06 | accepted |
| [0050](0050-code-learning-judgment-line-hook.md) | コード学習の判定を、開示の前に一行で残させ、Stopフックで有無を確かめる（学習storeの `observed_at` の自動化を含む） | 2026-11-12 | accepted（判定の一行とStopフックは0068で廃止） |
| [0051](0051-unify-worktree-location.md) | worktreeの置き場所を、ホストごとにrepoの中の1か所へ固定する | 2026-11-17 | accepted |
| [0052](0052-code-learning-read-form.md) | AIが書いた正しいコードの読解を、コード学習の形式「Read」として切り出す | 2026-11-17 | superseded by 0073 |
| [0053](0053-session-rename-nudge-hook.md) | ブランチ作成後の /rename 提案を、PostToolUse フックで促す | 2026-11-18 | superseded by 0079 |
| [0054](0054-handoff-fork-into-repo-tasks.md) | handoff skill を上流からフォークし、引き継ぎ資料を作業repoの `tasks/handoff/` に置く | 2026-11-19 | accepted |
| [0055](0055-transcript-retention-one-year.md) | Claude Code のセッションログの保持期間 | 2026-11-19 | accepted |
| [0056](0056-personal-overlay-non-env-keys.md) | 個人プロファイルのoverlayに、`env` 以外のキーも通す | 2026-11-19 | accepted |
| [0057](0057-grilling-fork-without-recommendation.md) | grilling skill を上流からフォークし、推奨回答を外す | 2026-11-25 | superseded by 0069 |
| [0058](0058-design-predict-fixed-axes.md) | 設計Predictを固定3軸で数え、欠落したときだけ追加で問う | 2026-12-03 | superseded by 0073 |
| [0059](0059-mods-in-settings-repo-folder-marketplace.md) | Claude Code の mod を設定リポジトリに置き、手元のフォルダのマーケットプレイスとして入れる | 2026-12-03 | accepted（マーケットプレイスの登録は0082で部分置換） |
| [0060](0060-pattern-catalog-for-any-language.md) | パターンカタログを、重点学習中でない言語にも使う | 2026-12-03 | accepted（カタログの用途は0073で、ずれの補足に変更） |
| [0061](0061-language-conventions-from-primary-sources.md) | 言語の規約を、一次資料に基づく短い rule と出典つき参照資料に分けて入れる | 2026-12-04 | accepted |
| [0062](0062-code-learning-count-by-form.md) | コード学習を形式ごとに数え、ヒントの数を記録に持たせる | 2026-12-03 | superseded by 0073 |
| [0063](0063-off-learning-observations.md) | 学習イベントの外で出た観測を、学習store に1件ずつ記録する | 2026-12-05 | accepted（毎ターンの一行・Stopフック・H1は0068で部分置換） |
| [0064](0064-security-reviewer-cross-model-in-workspace.md) | security-reviewer を、作業リポジトリが同名の定義で別系列のモデルへ上書きできるようにする | 2026-12-05 | accepted |
| [0065](0065-report-evidence-stop-hook.md) | push・PR作成・コミットの報告を、成功したコマンドで裏付ける Stop フック | 2026-12-05 | superseded by 0080 |
| [0066](0066-persona-source-check-record.md) | ペルソナと原作との照合結果を `docs/research/` に残し、違和感が出たら読み直して追記する | 2026-11-03 | accepted（旧番号0047。0047の重複を2026-12-07に解消） |
| [0067](0067-jp-doc-reviewer-launch-guard.md) | jp-doc-reviewer の起動時に、直せるファイルと差分を確かめて渡す | 2026-12-07 | accepted |
| [0068](0068-learning-mode-subtraction.md) | 学習モードから測定アーティファクトと過剰な統制を取り除く | 2026-12-09 | accepted（決定1〜3・5は0073で置換。operationとStopフックの廃止、決定6は継続） |
| [0069](0069-grilling-three-tier-triage.md) | grilling の問いを、不可逆性と重要度で3段階に仕分ける | 2026-12-09 | accepted |
| [0070](0070-skill-routing-suggest-hook.md) | 依頼の種類に応じた手順の提案を、rule と UserPromptSubmit フックで促す | 2026-12-09 | accepted（基準表の行と「原因が特定済み」の範囲は0074で追加。pstack の優先順位を rule に書く点は0085で部分置換） |
| [0071](0071-spec-outside-reader.md) | 設計書を、会話を見ていない読み手役で確かめてから計画と PR に進む | 2026-12-10 | accepted（`rules/design-docs.md` を常に読み込む点は0085で部分置換） |
| [0072](0072-plan-mode-as-edit-gate.md) | plan mode を、編集を止めたい段階で使う任意の道具にする | 2026-12-16 | accepted |
| [0073](0073-learning-by-prediction-gaps.md) | 学習の仕組みを、採点つきの出題から「予想とのずれ」の記録に置き換える | 2026-12-19 | accepted（「出題しない」と生成前の予想は0086で部分置換） |
| [0074](0074-pstack-blast-radius-and-verification-routing.md) | pstack の blast-radius と create-verification-skill を、進め方の提案の基準表に足す | 2026-12-20 | accepted |
| [0075](0075-no-red-commit.md) | TDDのREDではコミットせず、証拠をGREENのコミットメッセージに残す | 2026-12-22 | accepted |
| [0076](0076-retire-ecc-assets-for-opus-5-6.md) | ECC由来の資産を `security-reviewer` だけにし、指示を Opus 5.6 の挙動に合わせる | 2026-12-22 | accepted |
| [0077](0077-remove-claude-code-best-practice.md) | submodule `claude-code-best-practice` を外し、Claude Code の仕様は公式ドキュメントで確かめる | 2026-12-23 | accepted |
| [0078](0078-pr-review-with-light-reviewer.md) | PR作成時の日本語レビューを、規範を埋め込んだ軽いレビュワーで行う | 2026-12-24 | accepted |
| [0079](0079-auto-rename-mod.md) | セッション名を、提案ではなく mod が自動で付ける | 2026-12-25 | accepted |
| [0080](0080-remove-report-evidence-hook.md) | 報告の裏付けを確かめる Stop フックを外す | 2026-12-25 | accepted |
| [0081](0081-full-test-record-survives-doc-changes.md) | テストが読まない文書だけの変更では、全件テストの通過記録を無効にしない | 2026-12-27 | accepted |
| [0082](0082-setup-tolerates-claude-code-writes-and-registers-mod-marketplace.md) | setup の後に Claude Code が書いた settings.json を衝突にせず、mod のマーケットプレイスを setup が登録する | 2026-12-28 | accepted |
| [0083](0083-confluence-post-compared-with-reviewed-draft.md) | Confluenceへの2回目の投稿で、本文をレビュー後の下書きと比べ、文章が違えばユーザーに確かめる | 2026-12-28 | accepted |
| [0084](0084-keep-auth-token-in-settings.md) | 会社用の接続トークンを、settings.json に平文のまま残す | 2026-12-30 | accepted |
| [0085](0085-load-scene-specific-rules-on-demand.md) | 使う場面が限られる規約と AWS の skill を、起動時の読み込みから外す | 2026-12-31 | accepted |
| [0086](0086-learning-scenes-with-periodic-tuning.md) | 実作業の出題を4つの場面で戻し、回数と本人の感触をもとに定期的に見直す | 2026-12-31 | accepted |
