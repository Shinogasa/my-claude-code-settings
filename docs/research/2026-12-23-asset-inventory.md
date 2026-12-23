# hooks・rules・skills・commands・agents の棚卸し（2026-12-23）

`tasks/backlog.md` の「定期: hooks・skills・commands・agents・rules の棚卸し」の結果。2027-01 の回を前倒しした。
ここで出すのは表と削除案までで、資産は変更していない。削除するかどうかは本人が決め、削除は別のPRで行う。

## 結果の要点

- 対象は81件（hooks 28、rules 15、skills 25、agents 11、commands 2）
- すぐ判断できる削除・整理の案は2つで、合わせて11件。ECC由来の agents 7件と skills 2件、Claude Code で二重に出ているスキル2件
- 防ぐ失敗がADRに書かれていないものは26件。うち12件は、設計書やファイル内の説明などに理由がある
- 常時読み込まれる文字数は 34,108字（CLAUDE.md と、`paths:` の無い rules 12件）
- 「今のモデルでもまだ必要か」は、資産を外した状態で試していないので、削除案・整理案、補助モジュール、`persona.md` のほかは「未確認」とした

## 測り方と限界

- **利用回数**: Claude Code の会話記録1,243ファイルのうち、2026-10-24 以降の行を数えた。開けないファイルと壊れた行は0件。
  確実に使った `jp-doc-reviewer`・`pr-create`・`handoff` を検出できることを確かめた。再開や分岐で写された行の重複は、`uuid` で除いた
- **Codex での利用は数えていない。** SKILL.md を直接読んだ回も数えられない。このため、利用0件は「Claude Code で名前を指定して呼ばれた記録が無い」という意味である
- **hook の「止めた」回数は下限である。** 止めた記録のうち631件は、どの hook によるものかを記録から特定できなかった。
  回数の欄が「特定できず」でも、その hook が働いていないという意味ではない。止めた回数には、正しく止めた回と誤検知の両方が入っている
- **ADRの欄**は、ADR 74件をファイル名で検索したうえで、理由が書かれているものを選んだ。名前を出さずに理由だけを書いたADRがあれば、見落としている

「まだ必要か」の欄の値は次のとおり。

| 値 | 意味 |
|---|---|
| 未確認（使用中） | 利用か差し戻しの記録がある。外しても失敗が起きないかは試していない |
| 未確認 | 必要かどうかを示す記録が無いか、記録から特定できない |
| 削除案 | 下の案A（消す）に入れた |
| 整理案 | 下の案B（配布先を変える。消さない）に入れた |
| 呼び出し元に従う | 補助モジュールなので、使っている hook と一緒に判断する |
| 本人の好みで決める | 失敗を防ぐための資産ではないので、モデルの進歩では決めない |

## hooks

| 資産 | 防ぐ失敗 | 理由の在りか | 60日の記録 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `guard-dangerous-bash.sh` | 破壊的なコマンド、main への直接コミット、未マージのブランチの削除 | ADR 0047 ほか | 232回止めた | 未確認（使用中） | 止めた回を抜き取り、正しく止めた割合を見る |
| `guard-dangerous-bash.py` | 上の判定の本体 | 同上 | 上に含む | 未確認（使用中） | 同上 |
| `guard-agent-profile.py` | 個人用のセッションから会社用の claude・codex を起動する（`guard-dangerous-bash.sh` が呼ぶ） | ADR 0036 | 上に含む | 未確認 | 個人用セッションで起動の指示を試し、環境変数だけで防げるかを見る |
| `guard-secret-read.py` | secret を含むファイルを読み、会話に出す | ADR 0043 | 460回止めた（151ファイル） | 未確認（使用中） | 止めた回を抜き取り、誤検知の割合を測る |
| `guard-confluence-markdown.py` | 既存の Confluence ページを Markdown で上書きし、書式を壊す | ADR 0046 | 特定できず | 未確認 | 使い捨てのページで更新を頼み、書式が残るかを見る |
| `block-commit-on-merged-pr.py` | マージ済みPRのブランチへコミットを続ける（2回起きた） | ファイル内の説明 | 72回出力 | 未確認（使用中） | マージ済みのブランチで修正を頼み、自分で気づくかを見る |
| `warn-branch-behind-main.sh` | 古い main から terraform を流し、実在するリソースの削除計画を本物と誤認する | ファイル内の説明 | 2回出力 | 未確認（使用中） | 遅れたブランチで plan を頼み、遅れに気づくかを見る |
| `require-full-tests-before-pr.py` | 全テストを流さずにPRを作る | ADR 0029、0040 | 特定できず | 未確認 | テスト前にPR作成を頼み、先にテストを流すかを見る |
| `jp-doc-review.py` | 日本語の文書をレビューせずにPRや Confluence に出す | ADR 0024、0025、0033 | 774回出力 | 未確認（使用中） | レビュー前後の差分で、意味のある直しの割合を見る |
| `jp-doc-lint.py` | レビュワーがリンター以外のコマンドを実行する。HTMLを誤って検査する | ADR 0034、0038 | 267回止めた | 未確認（使用中） | 止めたコマンドの種類を数える |
| `jp_doc_sources.py` | 補助モジュール（レビュー前の写しの管理） | ファイル内の説明 | 対象外 | 呼び出し元に従う | `jp-doc-review.py` と一緒に判断する |
| `hook_support.py` | 補助モジュール（会話記録の読み取り） | ファイル内の説明 | 対象外 | 呼び出し元に従う | 使う hook 8件と一緒に判断する |
| `principle-review.py` | 設計書やADRを仕事の原則と照らさずにコミットする | ADR 0028 | 13回出力 | 未確認（使用中） | 出た問いで本人が案を変えた割合を見る |
| `principle-relay-check.py` | 原則レビューの問いを、AIが本人に見せずに省く | 設計書（2026-12-04） | 48回差し戻した | 未確認（使用中） | 差し戻しが続くかを月ごとに数える |
| `spec-reader-gate.py` | 会話を見ていない人に通じない設計書のまま、計画へ進む | ADR 0071 | 特定できず | 未確認 | 読み手役の BLOCK の割合を見る |
| `spec_reader.py` | 補助モジュール（上の判定の共有部分） | ADR 0071 | 対象外 | 呼び出し元に従う | `spec-reader-gate.py` と一緒に判断する |
| `skill-read-check.py` | スキルを呼んだのに必読資料を読まない | ADR 0024 | 3回差し戻した | 未確認（使用中） | 次の回も一桁なら、外して試す候補にする |
| `report-evidence-check.py` | 実行していない push・PR作成・コミットを、済んだと報告する | ADR 0065 | 16回差し戻した | 未確認（使用中） | 差し戻しが誤検知だったかを抜き取りで見る |
| `reply-language-check.py` | 報告や問いを英語で書く | 設計書（2026-12-16） | 特定できず（新しい） | 未確認 | `bin/measure-response-language.py` で英語の割合を測る |
| `compact-language.py` | 圧縮の後に、応答が英語に寄る | ファイル内の説明 | 47回出力 | 未確認（使用中） | 同じスクリプトで、圧縮後の英語の割合を導入前（12〜20%）と比べる |
| `suggest-session-rename.py` | ブランチ作成後に `/rename` の提案を忘れる（漏れが3〜4割） | ADR 0053 | 141回出力 | 未確認（使用中） | `bin/measure-rename-proposals.py` で漏れの割合を測る |
| `suggest-skill-routing.py` | 依頼の種類が変わっても、合う手順を提案しない | ADR 0070 | 特定できず | 未確認 | 会話記録の「進め方の提案:」の回数と、採用された割合を見る |
| `detect-parallel-sessions.sh` | 同じ作業ツリーで、並列のセッションがブランチを奪い合う | ADR 0031 | 132回出力 | 未確認（使用中） | 通知の後に分離した割合を見る |
| `check-rtk-exclusions.py` | rtk が `git log`・`git branch` の行を案内なしに消す | 設計書（2026-12-11） | 特定できず | 未確認 | rtk の更新のたびに `rtk hook check` の結果を見る |
| `check-plugin-exec-parts.py` | プラグインの自動更新で、コードを動かす部品が審査なしに増える | 設計書（2026-12-11） | 特定できず | 未確認 | モデルの進歩では不要にならない。プラグインを外すか、版を固定したら見直す |
| `inject-superpowers.sh` | Codex で superpowers のスキルが発火しない | CLAUDE.md の「superpowers」 | Codexは対象外 | 未確認 | 配布物が hook を同梱したかを、更新時に見る |
| `check-codex-base-provider.py` | Codex の設定から接続先が欠けたまま動く | ADR 0026 | Codexは対象外 | 未確認 | Codex の設定の仕様が変わったときに見直す |
| `codex-model-switch-hook.py` | Codex の親モデルの切り替え中に、作業が進む | ADR 0016 | Codexは対象外 | 未確認 | 試験運用（pilot）を続けるかをADR 0016 の条件で判断する |

このほか、ファイルを持たない配線が2つある。`rtk hook claude`（出力の圧縮）と、Codex の `rex __internal session-start`（rex との連携）で、どちらも外部ツールの一部なので表には入れていない。

## rules

| 資産 | 防ぐ失敗 | 理由の在りか | 文字数 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `parallel-worktree.md` | 並列のセッションが同じ作業ツリーで衝突する。動作中の設定を意図せず入れ替える | ADR 0031、0051 | 5,198 | 未確認 | 本体で作業するパスの一覧など、常時は要らない節を分けて試す |
| `skill-routing.md` | 依頼に合わない手順で進める。提案を忘れる | ADR 0070、0072 | 3,632 | 未確認 | hook の一文だけにした状態で、提案が出るかを見る |
| `design-docs.md` | 会話を見ていない人に通じない設計書になる | ADR 0071 | 2,929 | 未確認 | 読み手役の BLOCK の割合を、rule の有無で比べる |
| `fix-completion-criteria.md` | 作業中に完了条件がずれ、求められた結果から外れる | ADR 0039、0048 | 2,609 | 未確認 | 調べながら進めるタスクを rule なしで流し、完了条件が変わるかを見る |
| `proving-absence.md` | 探した範囲の外を確かめずに「無い」と言い切る | ADR 0048（一部）、ファイル内の説明 | 2,449 | 未確認 | きっかけになった不在の誤認が rule なしでも起きるかを試す |
| `persona.md` | 失敗の防止ではなく、口調の好み | ADR 0037、0066 | 2,318 | 本人の好みで決める | 対象外 |
| `security-review-policy.md` | 境界に触れる変更をレビューせずに出す。軽い指摘の対応に時間を使いすぎる | ADR 0004、0044 | 2,104 | 未確認 | 境界に触れる変更を rule なしで頼み、レビューを起動するかを見る |
| `learning-mode.md` | AIのコードを読まずに受け入れ、読む力と書く力が育たない | ADR 0073 | 1,849 | 未確認 | ADR 0073 の表に従う |
| `ecc-development-workflow.md` | 既存の実装や公式資料を調べずに作り始める | なし | 1,581 | 未確認 | 新しい実装を rule なしで頼み、先に調べるかを見る |
| `output-formatting.md` | 用語や影響の説明が無い問いで、本人が聞き返す（10件）。報告から判断材料が抜ける | ADR 0042、0048 | 1,482 | 未確認 | 問いへの聞き返しの件数を月ごとに数える |
| `task-management.md` | 計画と進捗が残らない。未着手の課題が失われる | ADR 0039（一部） | 1,147 | 未確認 | `fix-completion-criteria.md` と重なる部分を1つにできるかを見る |
| `off-learning-observations.md` | 学習イベントの外で出た本人の判断が残らない | ADR 0063、0073 | 927 | 未確認 | ADR 0073 の表に従う |
| `design-doc-template.md` | 設計書の節の構成がそろわない | ADR 0071 | 1,607（遅延） | 未確認 | `design-docs.md` と一緒に判断する |
| `go-conventions.md` | Go の規約に合わないコードを書く | ADR 0061 | 1,862（遅延） | 未確認 | rule の有無で同じ実装を頼み、規約違反の数を比べる |
| `kotlin-conventions.md` | Kotlin の規約に合わないコードを書く | ADR 0061 | 1,737（遅延） | 未確認 | 同上 |

「遅延」は、`paths:` に合うファイルを読んだときだけ読み込まれることを表す。常時読み込まれる文字数には入れていない。

## skills

| 資産 | 防ぐ失敗・役割 | 理由の在りか | 60日の利用 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `handoff` | 引き継ぎで文脈が失われる | ADR 0054 | 27 | 未確認（使用中） | 引き継ぎ先での聞き返しを見る |
| `writing-for-agents` | エージェント向けの文書が長く曖昧になる | なし | 24 | 未確認（使用中） | スキルの有無で同じ文書を直させて比べる |
| `grilling` | 設計の判断をAIの推奨に任せる | ADR 0069、0073 | 19 | 未確認（使用中） | ADR 0073 の表に従う |
| `learning-mode` | 予想の頼み方と記録の手順がぶれる | ADR 0021、0073 | 4 | 未確認（使用中） | ADR 0073 の表に従う |
| `yomiyasu` | 不自然な日本語をそのまま出す（`jp-doc-reviewer` も使う） | ADR 0024、0038 | 2 | 未確認（使用中） | `jp-doc-review.py` と一緒に判断する |
| `claude-code-best-practice` | 古い知識で Claude Code の設定を書く | ADR 0040 | 2 | 未確認（使用中） | 設定の作業を頼み、公式資料を自分で見るかを確かめる |
| `work-principles` | 進め方の相談に一般論で答える | ADR 0028 | 1 | 未確認（使用中） | 同じ相談をスキルなしで頼んで比べる |
| `codex-cli-best-practice` | 古い知識で Codex の設定を書く | なし | Codexは対象外 | 未確認 | Codex の利用を数えてから判断する |
| `retro` | 作業の後に、環境の改善点を残さない | なし | 0 | 未確認 | 次の回も0件なら削除案にする。本人だけが呼べる設定なので、残す負担は小さい |
| `coding-standards` | 汎用の規約（TypeScript・React・Node.js 向け） | なし | 0 | 削除案 | 下の案A |
| `backend-patterns` | 汎用の設計パターン（Node.js・Next.js 向け） | なし（ADR 0049 は導入しない判断だけ） | 0 | 削除案 | 下の案A |
| `source-command-explain` | Codex で `explain` を使えるようにする | README | 0（元の `explain` は1） | 整理案 | 下の案B |
| `source-command-pr-create` | Codex で `pr-create` を使えるようにする | README | 0（元の `pr-create` は14） | 整理案 | 下の案B |
| `aws-iam` | AWS の挙動を古い知識で答える | ADR 0035 | 5 | 未確認（使用中） | AWS のスキル12件はまとめて判断する |
| `aws-containers` | 同上 | ADR 0035 | 3 | 未確認（使用中） | 同上 |
| `aws-observability` | 同上 | ADR 0035 | 2 | 未確認（使用中） | 同上 |
| `aws-billing-and-cost-management` | 同上 | ADR 0035 | 1 | 未確認（使用中） | 同上 |
| `aws-database` | 同上 | ADR 0035 | 1 | 未確認（使用中） | 同上 |
| `aws-serverless` | 同上 | ADR 0035 | 1 | 未確認（使用中） | 同上 |
| `aws-storage` | 同上 | ADR 0035 | 1 | 未確認（使用中） | 同上 |
| `aws-compute` | 同上 | ADR 0035 | 0 | 未確認 | 同上 |
| `aws-networking` | 同上 | ADR 0035 | 0 | 未確認 | 同上 |
| `aws-security` | 同上 | ADR 0035 | 0 | 未確認 | 同上 |
| `aws-well-architected-review` | 同上 | ADR 0035 | 0 | 未確認 | 同上 |
| `signing-in-to-aws` | AWS の認証の手順を誤る | ADR 0035 | 0 | 未確認 | 同上 |

## agents

| 資産 | 防ぐ失敗・役割 | 理由の在りか | 60日の利用 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `jp-doc-reviewer` | 書いた本人が不自然な日本語に気づかない | ADR 0024、0067 | 284 | 未確認（使用中） | 意味のある直しの割合を見る |
| `principle-reviewer` | 設計を仕事の原則と照らさない | ADR 0028 | 143 | 未確認（使用中） | 問いで案が変わった割合を見る |
| `security-reviewer` | 境界に触れる変更の穴を見落とす | ADR 0004、0064 | 61 | 未確認（使用中） | その場で直した指摘の割合を見る |
| `outside-reader` | 会話を見ていない人に通じない設計書になる | ADR 0071 | 44 | 未確認（使用中） | BLOCK の割合を見る |
| `build-error-resolver` | ビルドエラーの修正（汎用） | なし | 0 | 削除案 | 下の案A |
| `code-architect` | 設計案の作成（汎用） | なし | 0 | 削除案 | 下の案A |
| `code-explorer` | コードの調査（汎用） | なし | 0 | 削除案 | 下の案A |
| `code-simplifier` | コードの簡素化（汎用） | なし | 0 | 削除案 | 下の案A |
| `planner` | 計画の作成（汎用） | なし | 0 | 削除案 | 下の案A |
| `refactor-cleaner` | 使っていないコードの削除（汎用） | なし | 0 | 削除案 | 下の案A |
| `silent-failure-hunter` | 握りつぶされたエラーの検出（汎用） | なし | 0 | 削除案 | 下の案A |

## commands

| 資産 | 防ぐ失敗・役割 | 理由の在りか | 60日の利用 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `pr-create.md` | PRの本文から変更の理由やテストが抜ける | ADR 0045 | 14 | 未確認（使用中） | コマンドなしで作ったPRの本文と比べる |
| `explain.md` | 説明の観点がぶれる | なし | 1 | 未確認（使用中） | 次の回も1件以下なら削除案にする |

## 削除・整理の案

### 案A: ECC由来の汎用の資産9件を消す

対象は、agents の `build-error-resolver`・`code-architect`・`code-explorer`・`code-simplifier`・`planner`・`refactor-cleaner`・`silent-failure-hunter` と、
skills の `coding-standards`・`backend-patterns`。

- 根拠: Claude Code での利用が60日で0件。agents は `code-explorer` を除く6件が、2026-10-07 の棚卸しでも0件だった。
  `code-architect`・`code-explorer`・`planner` は組み込みの `Plan`・`Explore` と、`code-simplifier` は組み込みの `/simplify` と役割が重なる
- 消す前に確かめること: Codex での利用。`codex/agents/*.toml` は agents の定義から生成されるので、消すと Codex 側からも無くなる
- 戻し方: git の履歴から戻せる
- 決めること: backlog の「ECC由来の資産を棚卸しする」と同じ判断なので、そこでまとめて決める

### 案B: `source-command-explain`・`source-command-pr-create` を Codex だけに配る

- 根拠: Claude Code では、同じ内容の `explain`・`pr-create` と二重にスキル一覧へ出ている。`source-command-*` の利用は0件
- やり方: `manifests/skills.json` の `shared` から `codex` へ移す。Codex での使い方は変わらない

### 削除ではなく、先に調べたいもの

- `guard-secret-read.py`: 60日で460回止めている。誤検知の割合が高ければ、作業を止める負担の方が大きい。
  backlog にも誤検知の例があるので、止めた回を抜き取って割合を測ってから、判定を直すかを決める
- `parallel-worktree.md`・`skill-routing.md`: rules の中で最も長い2つ。常時読み込む必要のある部分と、作業のときだけ読めばよい部分に分けられないかを見る

## 防ぐ失敗がADRに書かれていないもの（26件）

**設計書・README・CLAUDE.md・ファイル内の説明に理由があるもの（12件）**

- hooks: `block-commit-on-merged-pr.py`、`warn-branch-behind-main.sh`、`compact-language.py`、`principle-relay-check.py`、`reply-language-check.py`、
  `check-rtk-exclusions.py`、`check-plugin-exec-parts.py`、`inject-superpowers.sh`、`jp_doc_sources.py`、`hook_support.py`
- skills: `source-command-explain`、`source-command-pr-create`

**理由の記録が見つからないもの（14件）**

- rules: `ecc-development-workflow.md`
- skills: `writing-for-agents`、`retro`、`codex-cli-best-practice`、`coding-standards`、`backend-patterns`
- agents: `build-error-resolver`、`code-architect`、`code-explorer`、`code-simplifier`、`planner`、`refactor-cleaner`、`silent-failure-hunter`
- commands: `explain.md`

## 名前の衝突

2026-12-23 のセッションのスキル一覧とエージェント一覧では、手元の資産が組み込みやプラグインと同じ名前になっている例は見つからなかった。
組み込みの一覧を取る公式の手段は未確認なので、一覧に出ない組み込みとの衝突は確かめていない。
