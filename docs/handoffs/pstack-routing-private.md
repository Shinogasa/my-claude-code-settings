# 指示書: pstack の blast-radius と create-verification-skill を skill-routing に足す（個人アカウント用）

この指示書は、個人アカウントの Claude Code で、この設定リポジトリ（shinogasa/my-claude-code-settings）を開いて使う。
渡すときは「`docs/handoffs/pstack-routing-private.md` を読んで、その通りに進めて」とだけ伝えればよい。

## 背景

- pstack は 2026-12-09 にプラグインとして導入済みで、`rules/skill-routing.md` の基準表では bug-fix と perf-issue だけを使っている
- 2026-12-20 に、pstack の次の2つも基準表に載せて、場面に応じて提案されるようにしたいとユーザーが決めた
  - `blast-radius`: 差分の外で何が壊れるかを調べ、変更が安全である根拠の事実を、実際にコードを動かして確かめる
  - `create-verification-skill`: アプリを起動して利用者と同じ操作で動かし、証跡を取る手順書（プロジェクト用のスキル）を作る
- `create-verification-skill` が実際に役立つかは業務リポジトリでしか確かめられない。その調査は会社アカウント側で
  別の指示文を使って並行して行い、結果はユーザーが貼る。この指示書の範囲では、5の行は仮の書き方でよい

## 進め方

1. **読むだけで分析する（ファイルは変えない）**
   - pstack の2つのスキル本文（プラグインの `pstack/skills/blast-radius/SKILL.md`、`pstack/skills/create-verification-skill/SKILL.md`）
   - このリポジトリの関係しそうな資産。少なくとも次を読む
     - `rules/skill-routing.md` と ADR 0070・0072、`hooks/suggest-skill-routing.py`
     - `rules/proving-absence.md`、`rules/fix-completion-criteria.md`（完了条件を深くする4問）
     - `agents/silent-failure-hunter.md`、`agents/security-reviewer.md`、`agents/code-explorer.md`
     - ADR 0049（外部の資産を丸ごと入れない方針）と、`learning/entries/` の「影響範囲を数えずに適用を決める」
     - `tests/` のうち skill-routing と hooks の契約テスト
2. **案を出してユーザーの確認を取る**。案には次を含める
   - 既存の資産との重なりと、2つのスキルだけが持つ能力（重ならない部分）
   - 基準表に足す2行の文面（依頼の種類・Claude Code の手順・Codex の手順・理由）。5の行は「仮」と明記する
   - 注意点の扱い: blast-radius の手順6（arena）は Claude Code で実質動かないこと、create-verification-skill の出力先が
     `.cursor/skills/` と書かれていること（Claude Code なら `.claude/skills/` に読み替えるか）、どちらも自動では発火しないこと
   - Codex 側で代わりに何を提案するか（無ければ「提案しない」でよいか）
   - フック・テスト・ADR に足すものがあるか
3. **承認された内容だけを実装する**。新しいブランチで作業し、`bash tests/run.sh --all` を通してからPRを作る。マージはしない
4. **会社側の結果を待つ**。会社アカウントの調査結果をユーザーが貼ったら、それに合わせて5の行を直し、PRに追加する

## 守ること

- このリポジトリの既存のルール（確認を求めた操作は回答まで実行しない、完了条件の固定など）を優先する
- 会社側の結果に会社固有の情報（社内URL、秘密情報、顧客データなど）が混ざっていたら、PRに入れずにユーザーに伝える
