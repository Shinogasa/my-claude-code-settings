# Codexサブエージェントのモデルルーティング

サブエージェントを起動するたびに、タスクの現在の状態を分類し、`model` と
`reasoning_effort` を必ず同時に指定する。片方だけを指定して、残りを実行時の既定値に任せない。

## 初期値

分類できない通常作業は `gpt-6-luna` + `medium` を使う。
`~/.codex/config.toml` の `[agents]` にも同じペアを設定し、指定し忘れたときの備えにする。

## 基準ペア

| 状況 | model | reasoning_effort |
|---|---|---|
| 手順が一意な機械作業 | `gpt-6-luna` | `low` |
| 明確で反復可能な通常作業 | `gpt-6-luna` | `medium` |
| 複雑なロジック、仮定確認、エッジケース、狭い一次確認・再レビュー | `gpt-6-luna` | `high` |
| 対象は狭いが特に難しい推論 | `gpt-6-luna` | `max` |
| 広い読み取り調査、大きなファイル、コードベース探索 | `gpt-6.2-sol` | `medium` |
| 複数レイヤーをまたぐデバッグ、統合判断、通常の意味的セキュリティレビュー | `gpt-6.2-sol` | `high` |
| 曖昧で多段の設計、アーキテクチャ、最終統合レビュー | `gpt-6.2-sol` | `high` |

custom agentを使う場合は、そのTOMLに固定された基準ペアを適用する。明示spawn値より
custom agentファイルが優先されるため、別ペアが必要なら一致するroleを選ぶか、固定roleを
使わず明示ペアで起動する。

### Solで足りないときの昇格先

特に曖昧・高難度で、`gpt-6.2-sol` + `high`では十分な根拠を揃えられない工程は、検証済みhandoffを使って
次の明示ペアへ昇格する。Astraを使えない環境があるので、`CODEX_HOME`で昇格先を分ける。

| 動いているCodex | 昇格先 |
|---|---|
| 個人用（`CODEX_HOME`が`~/.codex-personal`を指す） | `gpt-6.3-astra` + `high` |
| それ以外（`CODEX_HOME`が無いときも含む） | `gpt-6.2-sol` + `max` |

- モデル一覧にAstraが出ることを、Astraを使える根拠にしない。Astraを使えない環境でも、Astraが一覧に出ることがある
- 個人用でもAstraを使えないと分かったら、同じproviderのまま`gpt-6.2-sol` + `max`へ昇格し、Astraを使えずこのペアへ昇格したことを報告に書く
- 単価だけで自動昇格しない

## セキュリティレビュー

OpenAI公式のモデル選択指針を踏まえ、必須の通常レビューは
`security-reviewer`の`gpt-6.2-sol` + `high` + `read-only`で行う。Luna highは、対象と
確認観点が絞られた狭い一次確認・再レビューには使えるが、security boundaryに一致する変更の
必須レビューを単独では満たさない。

重大・多層・曖昧で、「Solで足りないときの昇格先」の表のペアによる追加レビューが必要な場合、またはレビューがCritical findingか
`Confidence: insufficient`を返した場合は、`rules/security-review-policy.md`に従って人間へ
確認する。人間に確認しないまま、標準レビューから上位のモデルや推論強度へ切り替えない。

## 自律的な昇降

開始時だけでなく、調査結果や失敗原因が変わるたびに再分類する。

- 推論の深さ不足: 同じモデル内で `low` → `medium` → `high` → `max` と上げる
- 探索範囲不足: effortを上げ続けず、LunaからSolへモデルを上げる
- 設計判断不足: 要件が曖昧、多段のトレードオフ、最終統合判断ならSolへ上げ、Sol highで根拠不足なら「Solで足りないときの昇格先」の表のペアを検討する
- 作業が明確・局所的・機械的になった: 後続agentをLuna mediumまたはlowへ降格する
- 失敗した: 回数だけで昇格せず、証拠から深さ不足・範囲不足・権限／環境問題を分類する

親が高いtierだからという理由だけで、子に同じtierを引き継がない。各agentへ必要最小限の文脈だけを渡し、
同じ結果をより低いペアで安全に得られる段階では降格する。

## 親セッションの工程境界

親AIも、次のいずれかに当たるときは、次工程のmodelとeffortをペアで再分類する。新しい実質的なtaskの
調査を終えたとき、承認済みの成果物から別工程へ移るとき、現在のペアの能力不足が証拠から分かったとき。
再分類の結果が同じペアなら、そのまま続行する。
単発の読み取り、同じ受入条件内の局所debugやtest再実行だけでは切替を開始しない。
降格は、検証済みhandoffだけで次工程へ着手できる安定した境界で行う。

### 親工程の標準経路

別ペアが必要なら、同一threadの親を手動変更する前に次の順で選ぶ。

1. 次工程を分離できる場合は、検証済みhandoffを明示ペアのsubagentへ渡す。親は現在ペアのまま
   orchestrationと結果回収だけを行う。
2. 親ペア自体が受入条件である、または直列の親作業を移す必要がある場合は、明示ペアのfresh sessionを
   起動する。移行先は最初にhandoffを期待ペア付きでvalidateし、固定した`INPUT_DIGEST`を指定した
   validatorの`read`でhandoffと参照文書を全行読む。

security reviewと最終integration reviewは、検証済みhandoffを渡した明示ペアのread-only agentで
行う。review runner本体は未実装であり、設計書だけを実行証拠として扱わない。
これらをsame-threadの`user-attested`だけで代替しない。

### 同一threadの新規開始停止と旧状態の復旧

新規`begin`は常に拒否する。旧grantが残っていても開始許可には使わない。同じturnでの
`UserPromptSubmit`と`PreToolUse`配送だけでは、別hookが拒否した後のgrant流用を防げないためである。
標準経路へ移行し、旧`PREPARING` / `SWITCH_PENDING` / `ACTIVE`だけ互換・復旧の対象にする。
`diagnose`の`same_thread_begin_enabled: false`はこの停止を示す。preflight receiptは診断記録であり、
現在turnのguard稼働やmodel/effort両軸の保証ではない。

利用者は「モデル切替を診断して」「切替待ちを取り消して」とCodexへ依頼できる。旧pendingでも
通常promptを受け付け、hookは対象repo・session・transitionに一致する復旧commandをcontextへ渡す。
Codexはその依頼に応じ、次のhelperをlocal shell toolから実行する。`codex diagnose`という
標準コマンドの案内ではなく、別Terminalへの手入力も前提にしない。

```bash
python3 ~/.codex/bin/codex-model-switch.py diagnose --repo <絶対repo> --session-id <ID>
python3 ~/.codex/bin/codex-model-switch.py cancel --repo <絶対repo> --session-id <ID> --transition-id <transition-id>
```

取消はmanifestを`CANCELLED`へ移し、sessionとrepoのregistry対応を解除する。通常作業へ戻す前に
結果を確認する。取消完了までは`status` / `diagnose` / transitionが完全一致する`cancel`と、
既存handoffの操作だけを許可する。`PREPARING`は指定handoff編集・validator・publish、
`SWITCH_PENDING`はvalidator readを追加で許す。通常promptの許可は通常local toolの許可を意味しない。

互換の明示promptは次のとおり。文中に含むだけでは遷移せず、厳密な一行だけを処理する。

```text
MODEL_SWITCH_RESUME <transition-id> <model> <effort>
MODEL_SWITCH_CANCEL <transition-id>
MODEL_SWITCH_OVERRIDE <transition-id> <next-phase> <reason>
```

resumeではhookが観測するmodel、申告ペア、Git鮮度、handoff digestを照合する。effortはhook入力に
無いため`user-attested`であり、`runtime-config-verified`は生成しない。作業前にvalidatorの`read`で
handoffと参照文書を全行取得する。overrideは保存task・工程・session・digestに束縛し、cancelで
失効する。新しいcheckpointは標準経路で開始する。

hookが未承認・無効・timeout・実行不能な場合や、hosted toolと特殊なtool経路では、制御を完全には強制できない。
`/hooks`の表示だけを根拠に、guardの稼働を確認済みと表示しない。manifestはrepoの
`.superpowers/model-switch/`、registryは`CODEX_HOME/model-switch-registry/`、配送記録は
`CODEX_HOME/model-switch-preflight/`へowner-onlyで保存する。pending中のrepo外cwdは拒否する。
指定handoffの編集はsymlink・hardlinkを拒否し、相対patchはrepo rootのcwdからだけ許す。
Codex CLI 0.154.0のhook拒否は終了0・空turnになる場合があるため、自動実行は終了コードだけで
成功と判定せず、hook eventとmanifestを確認する。

実測範囲、未検証事項、不具合時の採取項目は
`docs/codex-parent-routing-operations-handoff.md`、決定はADR 0016を参照する。

## モデル間handoff

実装、探索、修正、セキュリティレビュー、最終レビューを別モデルへ移す前、およびモデルや
推論強度の昇格・降格・再レビューで実行主体を変える前に、必ずMarkdownのhandoffを作る。
会話履歴だけを引き継ぎとみなさない。

Superpowersのtask briefまたはreview packageがある場合は、そのファイルを要件・差分の基準として
再利用し、handoffの`requirements_path` / `review_package_path`からSHA-256付きで参照する。内容を
handoffへ複製しない。該当する成果物が無い場合は`none`にし、
`.superpowers/handoffs/<task-id>.md`の本文を基準にする。

handoffにはschema 1のfrontmatterとして次を記録する。

- `task_id`
- `branch`、完全な`head`、`worktree_fingerprint`
- `target_model`、`target_reasoning_effort`
- `requirements_path`、`requirements_sha256`
- `review_package_path`、`review_package_sha256`

本文には次の空でないsectionを置く。

- `目的と対象外`
- `Git状態`
- `確定済み設計判断と根拠`
- `対象ファイルと作業所有範囲`
- `受入条件と検証コマンド`
- `制約`
- `未解決事項`
- `実行モデル`
- `返却レポート契約`

作成側は次でGit識別子を取得し、Markdown作成後、spawn前に`validate`を成功させる。

```bash
python3 ~/.codex/bin/validate-codex-handoff.py state --repo <repo>
python3 ~/.codex/bin/validate-codex-handoff.py validate <handoff> \
  --repo <repo> --expected-model <model> \
  --expected-reasoning-effort <effort>
```

受信側custom agentは最初の操作として`validate-codex-handoff.py validate`を実行し、handoff、
task brief、review packageを全文読む。欠落、空欄、古さ、矛盾、参照hash不一致、期待する
modelとeffortの不一致・実行不能なペア・dirty submoduleがあれば、推測で補わず
`NEEDS_CONTEXT`を返す。初回検証の`INPUT_DIGEST`を保持し、handoffと参照成果物はpathから
直接読まず、同じdigestを指定したvalidatorの`read`経由で全行を取得する。長い成果物は
`--start-line` / `--line-count`で分割し、全chunkの取得が終わる前に作業を始めない。
validatorは受信前処理で外部Git helperを実行しない。作業途中で別モデルへ再移行するときは、
現在のGit状態と未解決事項で新しいhandoffを作り直す。

## ユーザー確認の境界

通常のモデル・推論強度の昇降では確認しない。AIが作業の品質と総コストを見て自律選択する。
ユーザー確認が必要なのは、次の既存境界に一致するときだけである。

- `rules/security-review-policy.md` が人間確認を要求する重大所見または判断不能
- 不可逆・破壊的な操作
- merge、push、publishなど、規約上先に確認する外部副作用
- ユーザーが明示した予算上限、provider、モデル制約を超える必要がある場合

## providerと失敗時の扱い

モデルルーティングは接続先を変える権限ではない。現在の `model_provider` を変更しない。
tool引数が欠落する、選んだモデルをproviderが提供しない、設定ペアが拒否される場合は、
ユーザーに知らせないまま別providerへ切り替えず、fail-closedで停止する。観測した事実と代替案をユーザーへ示す。
