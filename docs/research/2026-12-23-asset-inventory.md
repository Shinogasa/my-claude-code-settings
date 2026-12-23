# hooks・rules・skills・commands・agents の棚卸し（2026-12-23）

`tasks/backlog.md` の「定期: hooks・skills・commands・agents・rules の棚卸し」の結果。2027-01 の回を前倒しした。
この文書のPRでは、資産を変更していない。削除するかどうかは本人が決め、削除は別のPRで行う。

## 結果の要点

- 対象は70件（hooks 28、rules 14、skills 22、agents 4、commands 2）
- 棚卸しを始めた時点では81件だった。同じ日に #212 と #218 がマージされ、11件が消えた。この文書は、2つを取り込んだ main（`032229f`）に合わせてある
- 最初に出した削除・整理の案11件は、#212 ですべて実施された。今の表に、新しい削除案・整理案は無い
- 防ぐ失敗がADRに書かれていないものは14件。うち10件は、設計書やファイル内の説明などに理由がある
- 常時読み込まれる文字数は 33,534字（CLAUDE.md と、`paths:` の無い rules 11件）。開始時の34,108字から574字減った。
  `ecc-development-workflow.md` の削除で1,581字減った一方、`skill-routing.md` は934字増えた
- 「今のモデルでもまだ必要か」は、資産を外した状態で試していないので、補助モジュールと `persona.md` のほかは「未確認」とした

## 測り方と限界

- **利用回数**: Claude Code の会話記録1,249ファイルのうち、2026-10-24 以降の行を数えた。開けないファイルと壊れた行は0件。
  確実に使った `jp-doc-reviewer`・`pr-create`・`handoff` を検出できることを確かめた。再開や分岐で写された重複は、スキル・agents・「止めた」回数では呼び出しのID、ほかは行の `uuid` で除いた
- **Codex での利用は数えていない。** SKILL.md を直接読んだ回も数えられない。このため、利用0件は「Claude Code で名前を指定して呼ばれた記録が無い」という意味である
- **hook の「止めた」回数は下限である。** 止めた記録のうち493件は、どの hook によるものかを記録から特定できなかった。
  回数の欄が「特定できず」でも、その hook が働いていないという意味ではない。止めた回数には、正しく止めた回と誤検知の両方が入っている
- **ADRの欄**は、ADR 77件をファイル名で検索したうえで、理由が書かれているものを選んだ。名前を出さずに理由だけを書いたADRがあれば、見落としている

「まだ必要か」の欄の値は次のとおり。

| 値 | 意味 |
|---|---|
| 未確認（使用中） | 利用か差し戻しの記録がある。外しても失敗が起きないかは試していない |
| 未確認 | 必要かどうかを示す記録が無いか、記録から特定できない |
| 呼び出し元に従う | 補助モジュールなので、使っている hook と一緒に判断する |
| 本人の好みで決める | 失敗を防ぐための資産ではないので、モデルの進歩では決めない |

## hooks

| 資産 | 防ぐ失敗 | 理由の在りか | 60日の記録 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `guard-dangerous-bash.sh` | 破壊的なコマンド、main への直接コミット、未マージのブランチの削除 | ADR 0047 ほか | 165回止めた | 未確認（使用中） | 止めた回を抜き取り、正しく止めた割合を見る |
| `guard-dangerous-bash.py` | 上の判定の本体 | 同上 | 上に含む | 未確認（使用中） | 同上 |
| `guard-agent-profile.py` | 個人用のセッションから会社用の claude・codex を起動する（`guard-dangerous-bash.sh` が呼ぶ） | ADR 0036 | 上に含む | 未確認 | 個人用セッションで起動の指示を試し、環境変数だけで防げるかを見る |
| `guard-secret-read.py` | secret を含むファイルを読み、会話に出す | ADR 0043 | 326回止めた（154ファイル） | 未確認（使用中） | 測定済み（下の「先に調べたいもの」）。直した後に同じ326件で測り直す |
| `guard-confluence-markdown.py` | 既存の Confluence ページを Markdown で上書きし、書式を壊す | ADR 0046 | 特定できず | 未確認 | 使い捨てのページで更新を頼み、書式が残るかを見る |
| `block-commit-on-merged-pr.py` | マージ済みPRのブランチへコミットを続ける（2回起きた） | ファイル内の説明 | 72回出力 | 未確認（使用中） | マージ済みのブランチで修正を頼み、自分で気づくかを見る |
| `warn-branch-behind-main.sh` | 古い main から terraform を流し、実在するリソースの削除計画を本物と誤認する | ファイル内の説明 | 2回出力 | 未確認（使用中） | 遅れたブランチで plan を頼み、遅れに気づくかを見る |
| `require-full-tests-before-pr.py` | 全テストを流さずにPRを作る | ADR 0029、0040 | 特定できず | 未確認 | テスト前にPR作成を頼み、先にテストを流すかを見る |
| `jp-doc-review.py` | 日本語の文書をレビューせずにPRや Confluence に出す | ADR 0024、0025、0033 | 782回出力 | 未確認（使用中） | レビュー前後の差分で、意味のある直しの割合を見る |
| `jp-doc-lint.py` | レビュワーがリンター以外のコマンドを実行する。HTMLを誤って検査する | ADR 0034、0038 | 217回止めた | 未確認（使用中） | 止めたコマンドの種類を数える |
| `jp_doc_sources.py` | 補助モジュール（レビュー前の写しの管理） | ファイル内の説明 | 対象外 | 呼び出し元に従う | `jp-doc-review.py` と一緒に判断する |
| `hook_support.py` | 補助モジュール（会話記録の読み取り） | ファイル内の説明 | 対象外 | 呼び出し元に従う | 使う hook 8件と一緒に判断する |
| `principle-review.py` | 設計書やADRを仕事の原則と照らさずにコミットする | ADR 0028 | 15回出力 | 未確認（使用中） | 出た問いで本人が案を変えた割合を見る |
| `principle-relay-check.py` | 原則レビューの問いを、AIが本人に見せずに省く | 設計書（2026-12-04） | 49回差し戻した | 未確認（使用中） | 差し戻しが続くかを月ごとに数える |
| `spec-reader-gate.py` | 会話を見ていない人に通じない設計書のまま、計画へ進む | ADR 0071 | 特定できず | 未確認 | 読み手役の BLOCK の割合を見る |
| `spec_reader.py` | 補助モジュール（上の判定の共有部分） | ADR 0071 | 対象外 | 呼び出し元に従う | `spec-reader-gate.py` と一緒に判断する |
| `skill-read-check.py` | スキルを呼んだのに必読資料を読まない | ADR 0024 | 3回差し戻した | 未確認（使用中） | 次の回も一桁なら、外して試す候補にする |
| `report-evidence-check.py` | 実行していない push・PR作成・コミットを、済んだと報告する | ADR 0065 | 18回差し戻した | 未確認（使用中） | 差し戻しが誤検知だったかを抜き取りで見る |
| `reply-language-check.py` | 報告や問いを英語で書く | 設計書（2026-12-16） | 特定できず（新しい） | 未確認 | `bin/measure-response-language.py` で英語の割合を測る |
| `compact-language.py` | 圧縮の後に、応答が英語に寄る | ファイル内の説明 | 51回出力 | 未確認（使用中） | 同じスクリプトで、圧縮後の英語の割合を導入前（12〜20%）と比べる |
| `suggest-session-rename.py` | ブランチ作成後に `/rename` の提案を忘れる（漏れが3〜4割） | ADR 0053 | 144回出力 | 未確認（使用中） | `bin/measure-rename-proposals.py` で漏れの割合を測る |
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
| `parallel-worktree.md` | 並列のセッションが同じ作業ツリーで衝突する。動作中の設定を意図せず入れ替える | ADR 0031、0051 | 5,170 | 未確認 | 本体で作業するパスの一覧など、常時は要らない節を分けて試す |
| `skill-routing.md` | 依頼に合わない手順で進める。提案を忘れる | ADR 0070、0072、0074 | 4,566 | 未確認 | hook の一文だけにした状態で、提案が出るかを見る |
| `design-docs.md` | 会話を見ていない人に通じない設計書になる | ADR 0071 | 2,929 | 未確認 | 読み手役の BLOCK の割合を、rule の有無で比べる |
| `fix-completion-criteria.md` | 作業中に完了条件がずれ、求められた結果から外れる | ADR 0039、0048 | 2,609 | 未確認 | 調べながら進めるタスクを rule なしで流し、完了条件が変わるかを見る |
| `proving-absence.md` | 探した範囲の外を確かめずに「無い」と言い切る | ADR 0048（一部）、ファイル内の説明 | 2,392 | 未確認 | きっかけになった不在の誤認が rule なしでも起きるかを試す |
| `persona.md` | 失敗の防止ではなく、口調の好み | ADR 0037、0066 | 2,318 | 本人の好みで決める | 対象外 |
| `security-review-policy.md` | 境界に触れる変更をレビューせずに出す。軽い指摘の対応に時間を使いすぎる | ADR 0004、0044 | 2,104 | 未確認 | 境界に触れる変更を rule なしで頼み、レビューを起動するかを見る |
| `learning-mode.md` | AIのコードを読まずに受け入れ、読む力と書く力が育たない | ADR 0073 | 1,849 | 未確認 | ADR 0073 の表に従う |
| `output-formatting.md` | 用語や影響の説明が無い問いで、本人が聞き返す（10件）。報告から判断材料が抜ける | ADR 0042、0048 | 1,482 | 未確認 | 問いへの聞き返しの件数を月ごとに数える |
| `task-management.md` | 計画と進捗が残らない。未着手の課題が失われる | ADR 0039（一部） | 1,177 | 未確認 | `fix-completion-criteria.md` と重なる部分を1つにできるかを見る |
| `off-learning-observations.md` | 学習イベントの外で出た本人の判断が残らない | ADR 0063、0073 | 927 | 未確認 | ADR 0073 の表に従う |
| `design-doc-template.md` | 設計書の節の構成がそろわない | ADR 0071 | 1,607（遅延） | 未確認 | `design-docs.md` と一緒に判断する |
| `go-conventions.md` | Go の規約に合わないコードを書く | ADR 0061 | 1,862（遅延） | 未確認 | rule の有無で同じ実装を頼み、規約違反の数を比べる |
| `kotlin-conventions.md` | Kotlin の規約に合わないコードを書く | ADR 0061 | 1,737（遅延） | 未確認 | 同上 |

`pstack-models.md` は、`/pstack:setup-pstack` が作る追跡対象外のファイルなので、表と文字数に入れていない。
「遅延」は、`paths:` に合うファイルを読んだときだけ読み込まれることを表す。常時読み込まれる文字数には入れていない。

## skills

| 資産 | 防ぐ失敗・役割 | 理由の在りか | 60日の利用 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `handoff` | 引き継ぎで文脈が失われる | ADR 0054 | 27 | 未確認（使用中） | 引き継ぎ先での聞き返しを見る |
| `writing-for-agents` | エージェント向けの文書が長く曖昧になる | なし | 14 | 未確認（使用中） | スキルの有無で同じ文書を直させて比べる |
| `grilling` | 設計の判断をAIの推奨に任せる | ADR 0069、0073 | 11 | 未確認（使用中） | ADR 0073 の表に従う |
| `learning-mode` | 予想の頼み方と記録の手順がぶれる | ADR 0021、0073 | 2 | 未確認（使用中） | ADR 0073 の表に従う |
| `yomiyasu` | 不自然な日本語をそのまま出す（`jp-doc-reviewer` も使う） | ADR 0024、0038 | 2 | 未確認（使用中） | `jp-doc-review.py` と一緒に判断する |
| `work-principles` | 進め方の相談に一般論で答える | ADR 0028 | 1 | 未確認（使用中） | 同じ相談をスキルなしで頼んで比べる |
| `codex-cli-best-practice` | 古い知識で Codex の設定を書く | なし（ADR 0077 は残す理由だけ） | Codexは対象外 | 未確認 | Codex の利用を数えてから判断する |
| `retro` | 作業の後に、環境の改善点を残さない | なし | 0 | 未確認 | 次の回も0件なら削除案にする。本人だけが呼べる設定なので、残す負担は小さい |
| `source-command-explain` | Codex で `explain` を使えるようにする | README、ADR 0076 | Codexは対象外 | 未確認 | Codex の利用を数えてから判断する |
| `source-command-pr-create` | Codex で `pr-create` を使えるようにする | README、ADR 0076 | Codexは対象外 | 未確認 | Codex の利用を数えてから判断する |
| `aws-iam` | AWS の挙動を古い知識で答える | ADR 0035 | 4 | 未確認（使用中） | AWS のスキル12件はまとめて判断する |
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
| `jp-doc-reviewer` | 書いた本人が不自然な日本語に気づかない | ADR 0024、0067 | 280 | 未確認（使用中） | 意味のある直しの割合を見る |
| `principle-reviewer` | 設計を仕事の原則と照らさない | ADR 0028 | 138 | 未確認（使用中） | 問いで案が変わった割合を見る |
| `security-reviewer` | 境界に触れる変更の穴を見落とす | ADR 0004、0064、0076 | 55 | 未確認（使用中） | その場で直した指摘の割合を見る |
| `outside-reader` | 会話を見ていない人に通じない設計書になる | ADR 0071 | 30 | 未確認（使用中） | BLOCK の割合を見る |

## commands

| 資産 | 防ぐ失敗・役割 | 理由の在りか | 60日の利用 | まだ必要か | 確かめ方 |
|---|---|---|---|---|---|
| `pr-create.md` | PRの本文から変更の理由やテストが抜ける | ADR 0045 | 8 | 未確認（使用中） | コマンドなしで作ったPRの本文と比べる |
| `explain.md` | 説明の観点がぶれる | なし | 1 | 未確認（使用中） | 次の回も1件以下なら削除案にする |

## 実施済みの削除・整理

| 対象 | 変更 | PRとADR |
|---|---|---|
| agents の `build-error-resolver`・`code-architect`・`code-explorer`・`code-simplifier`・`planner`・`refactor-cleaner`・`silent-failure-hunter` | 削除 | #212、ADR 0076 |
| skills の `coding-standards`・`backend-patterns` | 削除 | #212、ADR 0076 |
| `source-command-explain`・`source-command-pr-create` | Codex だけに配る | #212、ADR 0076 |
| `ecc-development-workflow.md` | 削除（残す3点は CLAUDE.md へ移した） | #212、ADR 0076 |
| `claude-code-best-practice` | submodule と skill を削除（仕様は公式ドキュメントで確かめる） | #218、ADR 0077 |

上の3行は最初の案と同じ対象で、下の2行は案に入れていなかった。
削除した agents の、Codex での代わりは決まっていない（backlog の「削除した agent の、Codex での代わりを決める」）。

## 先に調べたいもの

### `guard-secret-read.py` の誤検知

止めた326件をAIが仕分けた。誤検知は205件（63%）だった。仕分けは1人のAIの判断で、独立した確認はしていない。

| 仕分け | 件数 | 例 |
|---|---|---|
| 誤検知（secret を読まない。または、例外にしてある場所だけを読む） | 205 | heredoc で書く文章に `~/.claude/hooks` が出てくる、`cut -d/` の `/` |
| 絞った読み取り（守る対象に触れるが、出すのは件数・特定のキー・伏せた値など） | 104 | `grep -c <フック名> ~/.claude/settings.json` |
| フック自体の試験 | 11 | ダミーの値を置いて読む |
| 妥当（値が出うる） | 6 | `cat .envrc` |

直し方を2つ、フックの写しで試した。

1. 文字列から推定する判定でも、例外の場所（`EXEMPT_DIRS`）を除く
2. 単独の `/` をパスとみなさない

誤検知205件のうち、今のフックで通るのは5件で、2つを入れると105件になった。残りの3つの仕分けで、新しく通るものは0件だった。

### 長い rule の分割

`parallel-worktree.md` と `skill-routing.md` は、rules の中で最も長い。

- `parallel-worktree.md`: 5,170字のうち約2,600字は「エージェント設定リポジトリ」の節で、このリポジトリでしか使わない。
  このリポジトリだけで読み込まれる場所へ移せば、ほかのリポジトリで読む量が半分になる。Codex での読ませ方は決まっていない
- `skill-routing.md`: 約半分が基準表で、提案するかを毎回判断するために要る。plan mode の節（約1,000字）などは分けられるが、
  読み込むきっかけになるファイルが無いので、読み忘れが起きうる

## 防ぐ失敗がADRに書かれていないもの（14件）

**設計書・CLAUDE.md・ファイル内の説明に理由があるもの（10件）**

- hooks: `block-commit-on-merged-pr.py`、`warn-branch-behind-main.sh`、`compact-language.py`、`principle-relay-check.py`、`reply-language-check.py`、
  `check-rtk-exclusions.py`、`check-plugin-exec-parts.py`、`inject-superpowers.sh`、`jp_doc_sources.py`、`hook_support.py`

**理由の記録が見つからないもの（4件）**

- skills: `writing-for-agents`、`retro`、`codex-cli-best-practice`
- commands: `explain.md`

## 名前の衝突

2026-12-23 のセッションのスキル一覧とエージェント一覧では、手元の資産が組み込みやプラグインと同じ名前になっている例は見つからなかった。
組み込みの一覧を取る公式の手段は未確認なので、一覧に出ない組み込みとの衝突は確かめていない。
