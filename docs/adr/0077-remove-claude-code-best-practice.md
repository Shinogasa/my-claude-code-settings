---
adr: 77
date: 2026-12-23
status: accepted
---

# submodule `claude-code-best-practice` を外し、Claude Code の仕様は公式ドキュメントで確かめる

## 背景

Claude Code の設定を書くときに、今のバージョンで正しい仕様を、手間をかけずに確かめられるようにしたい。
しかし、そのために置いた資料は古く、ほとんど使われていなかった。

2026-04-06 から、Claude Code の設定を書くときの参考として `shanraisshan/claude-code-best-practice` を submodule で固定し、
同名の skill から読ませていた。内容が古くないか、superpowers と食い違わないかをユーザーが尋ねたので、2026-12-23 に実態を調べた。

- **ほとんど使われていない。** 会話記録（2026-08-20 以降の622セッション）で、skill の起動は1回、submodule の中身を参照したのは15セッションだった。
  参照の多くは、フックの入出力と設定キーを Bash で検索したものだった
- **古い。** 固定した版は v2.1.308 相当で、手元の Claude Code は 2.1.356 だった。
  上流の最新版でも、サブエージェントの資料（`best-practice/claude-subagents.md`）は公式と食い違う。
  `Explore` のモデルを haiku としていて、frontmatter の表には `omitClaudeMd` と `autoCompactWindow` が無い
- **指示がぶつかりうる。** submodule 直下の `CLAUDE.md` は、1ファイルごとのコミットや、公式より先にこのリポジトリを調べることを求める。
  ただし、会話記録の `nested_memory` を数えた範囲では、自動で読み込まれた例は無かった

## 決定

submodule と skill `claude-code-best-practice` を削除する。Claude Code の仕様は公式ドキュメントで確かめ、
Context7 の `/websites/code_claude` を検索の入口にする。決めたのは Shinonome（AIとの会話、2026-12-23）。

`codex-cli-best-practice` は対象にしない。Codex 側の skill とテストが参照していて、代わりになる手段もまだ試していない。

## 検討した代替案

### フックと設定キーの早見表として残す

AIの当初の案。手元で検索でき、キー名を知らなくても探しやすい。
しかし、過去に調べた内容を中心に3件（`stop_hook_active`、`modelPicker`、`worktree.baseRef`）を Context7 で引くと、
すべて公式ページを出典に答えが出た。

早見表のほうが有利になりそうな例として、キー名を伏せ、やりたいことを英文で書いた検索も3件試した。

| やりたいこと（答えになるキー） | Context7 | 公式サイトの検索 | 公式ページの本文 |
|---|---|---|---|
| ほかのチームの指示ファイルを読み込まない（`claudeMdExcludes`） | 認証エラーで未確認 | 出た | ある |
| フックを裏で動かし、終わったら Claude を起こす（`asyncRewake`） | `async` だけが出た | 出なかった | ある |
| 選べる effort の上限を決める（`maxEffortLevel`） | 認証エラーで未確認 | 出た | ある |

検索だけでは漏れることがある。一方、公式ページの本文には3件とも載っていたので、ページを直接調べれば足りる。
早見表を残すと、更新の手間と、古い情報を信じる危険が残るため、採らなかった。

### 最新版に更新して使い続ける

サブエージェントの表のように、上流の最新版でも古い箇所があるので、更新では解決しない。

## 結果

- submodule を更新する手間と、古い記述を信じる危険が無くなる
- Context7 と公式サイトの両方に届かない環境では、仕様を調べられない
- 検索の結果に出ないキーがある。見つからないことを「無い」と読まず、公式ページの本文を直接調べる
- Context7 は公式の写しで、反映の遅れは測っていない
- 過去の ADR や設計書が挙げる submodule のパスは、当時の出典として残す。
  最後に固定していた版は `cd8e296b06dd1dea732ec15e39645b4edba09bcf` で、上流のリポジトリで読める
- `setup.sh` は skill のリンクを片付けるが、`~/.claude/claude-code-best-practice` のリンクは消さない。
  導入済みの環境で一度だけ要る片付けの処理を、残し続けないためである。導入済みの環境では `rm ~/.claude/claude-code-best-practice` で消す

## 根拠

- https://code.claude.com/docs/en/sub-agents （2026-12-23取得）
- https://code.claude.com/docs/en/memory （2026-12-23取得）
- https://code.claude.com/docs/en/settings-reference （2026-12-23取得）
- https://code.claude.com/docs/en/hooks （2026-12-23取得）
- https://github.com/shanraisshan/claude-code-best-practice （`1e4fd2a`、2026-12-22 の版）
- ADR 0040、ADR 0076
