# 依頼文の表示 mod（paste-blocks）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `paste-muse` / `paste-claudeai` のフェンスを、貼る先ごとの色の枠と `▶ <AI> ／ <いつ>` の見出しで描く mod を、設定リポジトリから毎回のセッションで読み込めるようにする。

**Architecture:** `AssistantMessage` の描画用 text だけを書き換え、フェンス直前の `▶ … ／ <いつ>` の行を、印を付けてフェンスの1行目へ移す。`CodeBlock` の hook が、その印から見出しを作る。保存された本文と `/copy` は元のまま。リポジトリ直下の `.claude-plugin/marketplace.json` を、手元のフォルダのマーケットプレイスとして入れる。

**Tech Stack:** Claude Code mods（TSX の hooks module、`claude-code/testing`）

**Spec:** `docs/superpowers/specs/2026-12-03-paste-blocks-mod-design.md`

## Global Constraints

- Claude Code 2.1.334 以上。`CodeBlock` はターミナル専用で、型定義にだけある
- 対象の言語名は `paste-muse`（表示名 `Muse`）と `paste-claudeai`（表示名 `Claude.ai`）
- 見出しの形は `▶ <表示名> ／ <いつ>`。「いつ」が無ければ `▶ <表示名>`。「貼る先：」「いつ：」の文字は出さない
- 保存された本文と `/copy` に、見出し・印を混ぜない
- ES module。import は `claude-code` と、プラグイン内の相対パスだけ
- `plugin test` / `plugin validate` は素の `claude` で呼ぶ。`claude-headless` では `--settings` が `plugin` の前に入って断られるため、`hooks/guard-agent-profile.py` の許可リストにこの2つを足す（実装中にユーザーが承認）

## Review Focus

1. `▶` の行とフェンスの間に空行が1つある → 移す。空行が2つ以上か、別の文がはさまる → 移さず、行は枠の外にそのまま残る（効かないときと同じ見た目）。Task 1 のテストで固定する。空行1つまで許すのは Claude の判断（書く側の負担を減らすため。原則レビューの指摘で、作る側の都合だけの制約だったので直した）
2. 1つの返答に `paste-*` のブロックが3つある → 3つとも見出しが付く。Task 1 のテストで固定する
3. `paste-*` 以外のフェンス（`bash` など）と、`paste-` を含まない返答 → 書き換えない。Task 1 のテストで固定する
4. フェンスがまだ閉じていない（ストリーム中） → 元の描画のまま流す。Task 1 のテストで固定する
5. 本文の1行目が偶然 `▶ ` で始まる（印が無い） → 見出しに取り込まず、本文として出す。Task 1 のテストで固定する

---

### Task 1: mod 本体とテスト

**Files:**
- Create: `mods/paste-blocks/.claude-plugin/plugin.json`（`name: "paste-blocks"`, `version: "0.1.0"`, `description` は日本語1行）
- Create: `mods/paste-blocks/hooks/hooks.json`（`{ "modules": ["./register.tsx"] }`）
- Create: `mods/paste-blocks/hooks/register.tsx`
- Test: `mods/paste-blocks/hooks/register.test.tsx`

**Interfaces:**
- Produces: `export const register: Register`。`TARGETS`（言語名・表示名・色）と `MARK`（U+2063 で囲んだ `when`）はモジュール内に閉じる
- 試作 `~/.claude/dev-mods/<試作したセッションのID>/paste-blocks/hooks/register.tsx` が、動くことを確かめた実装。これを写して始めてよい

- [ ] **Step 1: 失敗するテストを書く**

`register.test.tsx` で、`$.ui.mount({ plugin: 'paste-blocks', surface: 'terminal', component, props })` を使う。エンジンの代わりに、`on('ui.render', …)` で `e.props.text` または `e.props.source` をそのまま `<Text>` で返すスタブを置く。

- `CodeBlock`（`language: 'paste-claudeai'`, `isClosed: true`, `source: MARK + '木曜 14:20 より前\n本文'`）→ `find({ type: 'Text', text: /^▶ Claude\.ai ／ 木曜 14:20 より前$/ })` があり、`find({ type: 'Text', text: '本文' })` がある
- `CodeBlock`（`paste-muse`、印なし、`source: '本文'`）→ 見出しが `▶ Muse` だけ
- `CodeBlock`（`paste-muse`、`source: '▶ 偽 ／ 見出し\n本文'`）→ 見出しは `▶ Muse` で、`▶ 偽 ／ 見出し` は本文側に残る（Review Focus 5）
- `CodeBlock`（`paste-muse`, `isClosed: false`, `source: ''`）→ スタブの描画（`engine` などの印）が出る（Review Focus 4）
- `CodeBlock`（`language: 'bash'`）→ スタブの描画が出る（Review Focus 3）
- `AssistantMessage`（`text: '前置き\n▶ Claude.ai ／ 今すぐ\n```paste-claudeai\nX\n```'`）→ スタブに渡った text が `'前置き\n```paste-claudeai\n' + MARK + '今すぐ\nX\n```'`
- `AssistantMessage` にブロックが3つ → 3つとも移る（Review Focus 2）
- `AssistantMessage` で `▶` の行とフェンスの間に空行1つ → 移る。空行2つ → text が変わらない（Review Focus 1）
- `AssistantMessage` に `paste-` が無い → text が変わらない（Review Focus 3）

保存された本文と `/copy` に印が混ざらないことは、ここでは固定しない。保存された本文を変えないのは mod ではなくエンジンの約束で（型定義: `A rewrite changes the drawing and leaves the stored message alone`）、テスト環境では `/copy` を動かせない。確かめるのは Task 4 Step 3 の実画面である。

- [ ] **Step 2: 失敗を確かめる**

Run: `claude plugin test mods/paste-blocks`
先に、何も描き替えない空の `register`（`export const register: Register = () => {}`）を置く。
Expected: 振る舞いのテスト（見出し・text の書き換え）が FAIL し、素通りのテスト（`bash`、開いたフェンス、`paste-` なし）は PASS する。「ファイルが無い」で落ちるだけの RED にしない

- [ ] **Step 3: `register.tsx` を書く**

試作の実装を写す。`AssistantMessage` の hook は `paste-` を含まない text なら `next(e)` だけを返す（毎回の返答で動くので、軽くする）。

- [ ] **Step 4: 通ることを確かめる**

Run: `claude plugin test mods/paste-blocks` → 全件 PASS
Run: `claude plugin validate mods/paste-blocks` → `Validation passed`

- [ ] **Step 5: コミット**（RED と GREEN をそれぞれコミットする。CLAUDE.md の TDD の決まり）

### Task 2: マーケットプレイス、ルール、ADR

**Files:**
- Create: `.claude-plugin/marketplace.json`（`name: "my-claude-code-settings"`、プラグインは `paste-blocks` の1件、`source: "./mods/paste-blocks"`）
- Modify: `rules/parallel-worktree.md:91-93`（「本体で作業するパス」に `mods/` と `.claude-plugin/` を足す。`setup.sh` のリンクではなく、マーケットプレイスがフォルダを直接読むためだと1行で書く）
- Create: `docs/adr/0059-mods-in-settings-repo-folder-marketplace.md`（0058 は別ブランチで使われているので 0059 にする。番号は Claude の判断。書式は `docs/adr/README.md`。却下案 P2・P3 と理由、手間、mod が効かないときの振る舞いを、設計書から写す）

- [ ] **Step 1:** `claude plugin validate .` → マーケットプレイスの検査が通る
- [ ] **Step 2: コミット**

### Task 3: keiba のメモリを書き換える（リポジトリの外。コミットしない）

**Files:**
- Modify: `~/.claude/projects/<keiba-yosou-infra の作業ディレクトリ由来の名前>/memory/paste-texts-clearly-marked.md`

本文を、設計書の「返答の書き方」に合わせる。`▶ <AI> ／ <いつ>` の行、```` ```paste-muse ```` / ```` ```paste-claudeai ````、最後の「貼ったか」のチェックリスト、予約を変える依頼のときの突き合わせの1行を書く。artifact の案は外す（ユーザーが 2026-12-03、設計書の原則レビューへの答えで決めた）。**Why:** は今のまま残す。

- [ ] **Step 1:** 書き換えた全文をユーザーに見せる

### Task 4: 入れて、実際のセッションで確かめる

- [ ] **Step 1:** PR を作る（push → `gh pr create`）
- [ ] **Step 2:** ユーザーがセッションで打つ: `/plugin marketplace add ~/garage/my-claude-code-settings`、続けて `/plugin install paste-blocks`。試作の dev-mod と二重に描かないよう、試作のフォルダは消すかを先に聞く。この手間は、ほかの入れ方と比べたうえで受け入れた（設計書の「検討した案」の、mod の置き場所の行）
- [ ] **Step 3:** 新しいセッションで見本を出し、見た目と `/copy` をユーザーが確かめる
