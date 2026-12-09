---
adr: 70
date: 2026-12-09
status: accepted
---

# 依頼の種類に応じた手順の提案を、rule と UserPromptSubmit フックで促す

## 背景

解く問題: 会話の途中で依頼の種類が変わったときに、エージェントが手順を切り替える区切りを見逃す。

別のセッションで、会話が「止まっている → 原因は？ → どう直す？ → 設計書にしよう → PRにしよう」と少しずつ広がった。
エージェントは設計に入った区切りに気づかず、brainstorming も Planモードも完了条件ファイルも使わなかった。
設計書の goals / non-goals を決めないまま別モデルのレビューを全部反映しようとし、ユーザーに止められて書き直した（287行 → 186行）。
superpowers の `using-superpowers` は SessionStart で会話の先頭に注入されて届いていたが、途中の依頼の変化では守られなかった。

手順の選択肢は2つある。superpowers（brainstorming・writing-plans・systematic-debugging など）と pstack（poteto-mode と playbook）。
pstack 0.15.51 の skill は60個で、`setup-pstack` 以外の59個が `disable-model-invocation: true` なので、エージェントは起動できない。
pstack は Claude Code にだけ入っている。

2026-12-09 に、記録だけを行う使い捨てのフックを `.claude/settings.local.json` に登録して実測した。

- UserPromptExpansion は `/pstack:poteto-help` で発火し、`command_name` は `pstack:poteto-help` の形で、matcher `pstack:.*` が当たった。
  スラッシュコマンドでは、UserPromptSubmit が展開前の1行で先に発火する
- バックグラウンドの完了通知で自動で始まるターンでも UserPromptSubmit が発火し、`prompt` は `<task-notification>` で始まった
- `CLAUDE_CODE_ENTRYPOINT` は、CLI と Rex（中で CLI を動かす端末アプリ）のどちらでも `cli` だった
- ローカル設定に足したフックは、すでに動いていたセッションにも再起動なしで効いた

## 決定

「ユーザー決定」の印が無い項目はAIが決め、設計書としてユーザーが承認した（2026-12-09）。
ユーザー決定の項目の理由は、ユーザーが設計書のままでよいとした（2026-12-09）ので、設計書の記述から写した。

1. 基準を `rules/skill-routing.md`（常時読み込み）に書く。依頼の種類ごとの手順はユーザーと合意した基準表に従う
   （原因が特定済みの不具合 → pstack bug-fix、性能 → pstack perf-issue、設計・作り直し → brainstorming、設計済みの実装 → writing-plans。
   Codex は pstack の行を `systematic-debugging` に置き換える）
2. 提案するのは、提案対象の種類で、現在のタスクでその種類の手順がまだ採否されていないとき（ユーザー決定）。採否とタスクの区切りはエージェントが判断する
3. 原因が未特定の不具合は、skill を起動せずに読み取りと再現で原因を特定し、編集の前に提案する。編集が要る時点でも止まって bug-fix を提案する（ユーザー決定）
4. 提案の行は `進め方の提案: <手順> — <理由>` に固定する。pstack の提案は対話ツールを使わず、コマンドの案内を書いてターンを終える（ユーザー決定）。
   書式を固定するのは、提案が出た回を会話記録から拾えるようにするため。pstack で対話ツールを使わないのは、回答欄からスラッシュコマンドを実行できないため
   書く場所は、応答の本文の1行か、確認の問いの書き出しとする（ユーザー決定）。受け入れ確認で、本文に書かせる指示を2回強めても（本文に書くと明記、見本を足す）、新しい会話の最初の依頼では問いの中にしか書かれなかったため
5. `hooks/suggest-skill-routing.py` を UserPromptSubmit に登録し、発言のたびに3行以内の行動の制約を差し込む（ユーザー決定。2026-12-09 の学習モードの予測で選んだ）
6. 同じフックを UserPromptExpansion（matcher `pstack:.*`）にも登録し、`/pstack:*` の展開時に、pstack で進める間の優先順位を差し込む
   完了条件の対象のタスクでは、計測や編集を始める前に完了条件を確認すると書く（読み取りは先にしてよい。ユーザー決定）。受け入れ確認で、pstack が完了条件に触れずに計測を続けたため。範囲を付けたのは、明確な依頼（`rules/fix-completion-criteria.md` の対象外）や、使い方を聞くだけのコマンドで止めないため
7. 差し込まないのは、先頭がスラッシュコマンドの形の発言（`^/[A-Za-z0-9_:-]+(?:\s|$)` 相当。ユーザー決定）、`<task-notification>` で始まる自動のターン、
   `CLAUDE_CODE_ENTRYPOINT` が `sdk` で始まる非対話（ADR 0065 と同じ判定）のとき。
   スラッシュコマンドのターンを飛ばすのは、ユーザーがすでに手順を明示しているため。名前の文字を英数字と `:`・`-`・`_` に限るのは、
   `/tmp/foo/bar を読んで` のようなパスに当たったり、`/pstack:poteto-mode` の `:` や `-` が漏れたりしないようにするため
8. フックは状態を持たず、発言の内容を判定しない。入力が読めないときは発言を止めずに `systemMessage` で知らせる（ユーザー決定）。
   状態ファイルと会話記録の解析を持たせないのは設計書の non-goals、発言を止めずに促すだけにするのは anti-goals のとおり。
   内容を判定しないのは、キーワード判定が取りこぼしと誤検知を持ち込むため

## 検討した代替案

| 案 | 採らなかった理由 |
|---|---|
| rule の文面だけ | 会話の先頭に置かれる。事例では、同じ位置にある `using-superpowers` が途中で効かなかった |
| PostToolUse フック（ADR 0053 型。初回編集・ブランチ作成の後に促す） | 促しが brainstorming の問いより後になる |
| Stop フック（ADR 0065 型。宣言行が無ければ差し戻す） | 宣言行と会話記録の形式に依存する |
| 発言のキーワードで種類を判定する | 取りこぼしと誤検知を持ち込む。種類の判断は文脈を持つエージェントに任せる |
| 直前の発言と種類が変わったときに提案する | 境目の1ターンを逃すと、以後は「同じ種類の続き」になって提案が出なくなる |
| 採否を会話単位にする | 前のタスクが完了した後に来た別件の不具合や別の機能に、提案が出なくなる（ユーザー決定で却下） |
| 調査のための編集（ログの追加など）を例外にする | ユーザー決定で却下。設計書に理由の記述は無く、ユーザーは設計書のままでよいとした。AIの整理では、例外を置くと調査の名目で編集が進み、手順を選ぶ区切りを飛ばしてしまう |
| 原因が未特定の不具合で `systematic-debugging` の1〜3段階を自動で使う | 第4段階（修正）へ自動で進むのと、2つの手順の文脈が混ざるのを防げない（当初の案。ユーザーの改訂指示で却下） |

## 結果

- 依頼の種類が変わる区切りの1ターンを逃しても、採否が済むまでは、次の発言で再び提案の指示が届く
- 発言ごとに336文字（`/pstack:*` の展開時は別に256文字）が文脈に積まれる。確実に届くことを優先し、文脈が増えることを受け入れた（ユーザー決定）
- 届くことは確実だが、従うことは保証しない。提案が出ずに終わる回（無音の不発・無視）は画面に跡が残らない。
  提案の行は書式を固定したので、出た回は会話記録から数えられる。ただし、提案すべきだったターン（分母）を抜き出す方法が無いので、無視された割合は出せない。測定方法は backlog で後日設計する
- Codex には UserPromptSubmit のフックを入れていない。Codex では rule だけで動く（backlog）
- 未確認: Remote Control・VS Code・デスクトップでの `CLAUDE_CODE_ENTRYPOINT` の値。`sdk` で始まっていたら、対話なのに差し込みが止まる
- 本体の作業ツリーのブランチで `setup.sh` を実行すると、動作中のセッションにもすぐ効く可能性がある（ローカル設定での観測から。全体の設定では確かめていない）

## 根拠

- 設計書: `docs/superpowers/specs/2026-12-09-skill-routing-suggest-design.md`（前提になる事実の表）
- Claude Code 公式の hooks リファレンス（2026-12-09 取得）: UserPromptSubmit・UserPromptExpansion の入力と出力
- 2026-12-09 の実測: 背景の4点（`hooks/suggest-skill-routing.py` の docstring に転記）
- 非対話の判定: `hooks/report-evidence-check.py` の docstring、ADR 0065
- pstack 0.15.51 の `poteto-mode/SKILL.md`（Principles と Autonomy）、`docs/harness/claude-code.md`
- superpowers の `systematic-debugging/SKILL.md`（When to Use に Performance problems）
