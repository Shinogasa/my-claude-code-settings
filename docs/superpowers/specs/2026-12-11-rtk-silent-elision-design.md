# rtk が黙って消す出力を、確かめるコマンドから外す

## 背景

Claude Code では、PreToolUse フック `rtk hook claude` がシェルのコマンドを `rtk <cmd>` へ書き換え、出力を縮める（`settings.json.template` の Bash の PreToolUse）。
縮め方には2種類ある。

- 案内付きで縮める: 伏せた件数と復元の手段（`[+N hidden: rtk recall <id>]` など）を出力に残す。伏せたことは出力から分かる
- 黙って消す: 伏せたことが出力に残らない。終了コードも0のまま

黙って消すと、確かめるために打ったコマンドで「無い」と「伏せられた」を見分けられない。
`rules/proving-absence.md` が禁じる「検査できなかったことを、問題なしに含める」が、エージェントの気づかないうちに起きる。
2026-12-11 には、マージ後に main へ入ったものを `git log --first-parent --since=...` で確かめようとして、空の出力が返った（計測と出典の1）。

rtk 1.0.1 と、2026-12-11 時点で最新の安定版の 1.3.0 で、黙って消すと分かったのは次の2つである（計測と出典の1〜3）。この設計を書く途中で 1.3.0 へ上げ、測り直した。

- `git log`: 件数を付けないと、マージコミットを落とす（`--no-merges` を足す）。50件で切ったことは、1.0.1 では黙っていたが、1.3.0 では案内を出す。マージを落とすことには、1.3.0 でも案内が無い
- `git branch -a`: ローカルにも同名のブランチがあるリモートのブランチ（`remotes/origin/main` など）を消す

上流の rtk では、マージを落とす件が未解決である（計測と出典の6）。

制約が2つある。

- rtk の設定ファイルは dotfiles リポジトリが管理している。ただし、リンク先が `~/.config/rtk/config.toml` で、Mac の rtk が読む `~/Library/Application Support/rtk/config.toml` と違う。そのため、dotfiles の設定は今まで一度も読まれていない（計測と出典の4・5）
- Codex CLI には書き換えのフックが無い。`codex/RTK.md` が「常に `rtk` を付ける」と指示し、エージェントが自分で付けている（計測と出典の7）

## 利用ケース

- Claude Code と Codex CLI のエージェントが、作業の結果を確かめる。たとえば、マージ後に main へ入ったコミットを `git log --first-parent` で並べる。ブランチを push できたかを `git branch -a` で見る
- エージェントがほかのコマンド（`git status`、`ls`、`find`、`grep` など）を打つ。これらは今までどおり縮めて、トークンを節約する

## 成功の条件

1. Claude Code で `git log` と `git branch` を打っても、rtk が書き換えない。`git -C <dir> log` のように、`git` の後にオプションが入る形も含む。`rtk hook check "git log --oneline"`、`rtk hook check "git branch -a"`、`rtk hook check "git -C /tmp log --oneline"` が `No rewrite for:` を返す
2. 件数を付けない `git log --oneline` の行数が、rtk を通さない git の行数と一致する
3. `git status` などのほかのコマンドは、今までどおり書き換えられる。`rtk hook check "git status"` が `rtk git status` を返す
4. `rtk config` の表示が、dotfiles の設定ファイルを読んだ内容になっている（`exclude_commands` に、設計判断2の3つの値が入っている）
5. `codex/RTK.md` に、`git log` と `git branch` には `rtk` を付けないことが書いてある
6. Claude Code のセッションを始めたとき、除外が効いていなければ警告が出る。効いていれば何も出ない（設計判断5）

## やらないこと

- 案内付きで縮めるもの（`ls`、`find`、`grep`、`gh pr list` など）は外さない。例外は `git log` で、件数を付けて案内付きで縮む場合も、設計判断2のとおりサブコマンドごと外す
- 失敗とみなすこと: `git log` と `git branch` 以外のコマンドまで縮まなくなること

## 設計判断

### 1. 黙って消す場合があるコマンドだけを外し、案内付きで縮めるだけのコマンドは残す

- 決定: 外す単位はコマンドで、伏せたことが出力に残らない縮め方をする場合があるコマンドだけを外す。そのため `git log` では、案内付きで縮む打ち方（`git log -3` など）も一緒に外れる（設計判断2）
- 比べた案: 確かめるときは、案内付きのものも含めて加工をすべて外す案。案内があれば「伏せられた」と見分けられるので、外しても節約が減るだけになる。そのため退けた
- 失敗するケース: 案内を読み飛ばして「無い」と結論する。この場合は、出力に案内が残っているので、読み返せば気づける。防ぐのは `rules/proving-absence.md` の形式（探索範囲を書く）である
- 決めた人と日付: Shinogasa、2026-12-11、Claude Code のセッション

### 2. rtk の設定 `[hooks] exclude_commands` で `git log` と `git branch` を外す

- 決定: dotfiles の `config/rtk/config.toml` の `exclude_commands` に、次の3つの値を書く
  - 2-1. `"git log"` と `"git branch"`。件数を付けた `git log -N` は黙って消さないが、サブコマンドごと外す。条件を付けて外し分けると、設定が複雑になるわりに得が小さいため
  - 2-2. `git` の後にオプション（`-C <dir>`、`-c <key=value>`、`--no-pager` など）が入る形を拾う、`^` で始まる正規表現の行。rtk は素の値を `^git\ log($|\s)` の形に変換して照合するので、`git -C <dir> log` は 2-1 の値では外れない（計測と出典の8・9）
- 比べた案:
  - rules に「確かめるときは `RTK_DISABLED=1` を付ける」と書く案。付け忘れても出力から分からない。`rules/proving-absence.md` が「守ったかどうかが成果物に跡を残さない」として退けた順序の指示と同じ形なので、退けた
  - rtk を上げて直るのを待つ案。1.3.0 に上げて測り直しても、2つとも黙って消すままだった（計測と出典の1・2）。マージを落とす件は上流で未解決なので、退けた
  - 2-2. 正規表現の行を足さず、オプションが入る形の漏れを受け入れる案。エージェントは `git -C <dir> log` をよく打つので、黙って消すことが残る。そのため退けた
- 失敗するケース:
  - rtk を上げたときに、設定ファイルの場所や `exclude_commands` の意味が変わり、知らないうちに加工が戻る。設計判断5のフックが次のセッションの開始時に警告する
  - rtk の更新で、ほかのコマンドが黙って消すようになる。この設計の範囲では気づけない
  - `git log` は縮まなくなる。件数を付けずに打つと全件（このリポジトリでは1626件）が出る。Claude Code は長い出力をファイルに書き出すので、作業は止まらない
  - 2-2. 正規表現として読めなくなると、rtk は警告を出して前方一致へ戻り、この行は何にも当たらなくなる（計測と出典の8）。設計判断5のフックが `git -C /tmp log --oneline` で確かめて警告する
  - 2-2. `git -C log status` のように、ディレクトリ名がちょうど `log` か `branch` のときも外れる。そのコマンドが縮まなくなるだけなので、受け入れる
- 決めた人と日付:
  - 2-1: AI が提案し、Shinogasa が了承、2026-12-11、Claude Code のセッション
  - 2-2: AI が提案し、Shinogasa が了承、2026-12-11、実装の後にブランチ全体を読んだコードレビューの指摘を受けた確認

### 3. dotfiles のリンク先を Mac の場所へ直し、効いていなかった `[tee]` 節を消す

- 決定:
  - 3-1. dotfiles の `setup.sh` の `TARGETS` と `README.md` の表で、rtk の設定のリンク先を `~/Library/Application Support/rtk/config.toml` にする。古いリンク `~/.config/rtk/config.toml` は手で消す
  - 3-2. 設定ファイルの `[tee]` 節を消す。今の復元の方式（rtk の既定の `[retriever] mode = "sqlite"`）のままにする
- 比べた案:
  - 3-1. 両方の場所にリンクを張る案。dotfiles はすでに Mac 専用のパス（ghostty の設定）を持ち、Linux では使っていない。そのため退けた
  - 3-2. `[tee]` 節を残す案。一度も読まれていない設定なので、読まれた時点で復元の方式が tee へ移るおそれがある（計測と出典の5）。今の動きを変えないため退けた
- 失敗するケース: リンクを張り直す前に古いリンクだけを消すと、rtk は既定の設定で動き続けるので、何も変わらない。成功の条件の4で気づく
- 決めた人と日付: AI が提案し、Shinogasa が了承、2026-12-11、Claude Code のセッション

### 4. Codex CLI 向けには、`codex/RTK.md` に例外を書き足す

- 決定: `codex/RTK.md` の「常に `rtk` を付ける」に、`git log` と `git branch` には付けないという例外を足す。理由（黙って消すため）も1行書く
- 比べた案: Codex 向けに書き換えのフックを作る案。Codex は書き換えのフックを持たず、エージェントが自分で `rtk` を付けている。`exclude_commands` は自動の書き換えだけを止めるので、明示した `rtk git log` には効かない（計測と出典の5）。フックを作っても、エージェントが付ける `rtk` は止められない。そのため退けた
- 失敗するケース: Codex のエージェントが例外を読み落として `rtk git log` と打つ。出力からは分からない。Codex で残るリスクとして受け入れる
- 決めた人と日付: AI が提案し、Shinogasa が了承、2026-12-11、Claude Code のセッション

### 5. 除外が効き続けているかを、Claude Code の SessionStart フックで見張る

- 決定: `hooks/check-rtk-exclusions.py` を足し、セッションの開始時（`source` が `startup`）に、`git log --oneline`・`git branch -a`・`git -C /tmp log --oneline` を `rtk hook check` へ渡す。3つ目は設計判断2-2の正規表現の行でしか外れない形である。
  どれかが書き換えを返したとき、または確かめられなかったとき（出力の形が想定と違う、時間切れ、起動の失敗）は、警告を出す。セッションは止めない。
  終了コードではなく出力の中身で見分ける。rtk は除外したコマンドにも終了コード1を返すため。
  全体の期限は4秒にし、登録の `timeout`（10秒）より前に必ず結果を出す。rtk が固まっても、打ち切られて何も出ないことはない。
  `rtk` が PATH に無いときは、書き換えそのものが起きないので何も出さない。このフックは除外を見張るだけで、rtk の動きは変えない
- 比べた案:
  - 成功の条件の1〜4を一度だけ手で確かめて終える案。除外が効かなくなっても知らせが出ず、今回直す「黙って消す」がそのまま戻る。そのため退けた
  - dotfiles の `setup.sh` の最後で確かめる案。`setup.sh` を流したときしか確かめないので、`brew upgrade` での変化を拾えない。そのため退けた
- 失敗するケース:
  - rtk の更新で `rtk hook check` の出力の形が変わると、効いていても毎回警告する。警告の文面に「確かめられなかった」と出るので気づける。何も出さなくなることはない
  - 上流が直り、除外を外すときに、このフックを消し忘れると毎回警告する。除外を外す変更で一緒に消す
- 決めた人と日付: AI が提案し、Shinogasa が了承、2026-12-11、実装計画のコミットの前のレビュー（`hooks/principle-review.py` が起動する、仕事の原則と照らすレビュー）の問い

## 未決のこと

- dotfiles の設定と README の書き方の細部は、作る人に任せる

## 計測と出典

1. 2026-12-11、このリポジトリで rtk を通した結果と、`/usr/bin/git` を直接実行した結果を比べた。
   - rtk 1.0.1: `git log --oneline` は rtk が50行、素が1626行（`--no-merges` を付けると1409行）。`git log --since=2026-12-05 --oneline` は rtk が50行、素が186行。どちらも伏せた案内は無かった
   - rtk 1.3.0: `git log --oneline` は rtk が50件と `[rtk] capped at 50 commits; pass -n <count> for more` の1行。50件にマージコミットは1つも無かった。`git log --since=2026-12-05 --first-parent --oneline main` は、素が20行、rtk が空行1つで、伏せた案内は無かった
   - どちらの版でも、`git log -40 --oneline` は rtk と素で同じコミットの集合だった
2. 同じ日に、一時リポジトリで `git branch -a` を比べた。rtk 1.0.1 と 1.3.0 で同じ結果だった。素は `remotes/origin/HEAD`・`remotes/origin/both`・`remotes/origin/main`・`remotes/origin/only-remote` を出す。rtk はローカルにも同名がある `both` と `main` のリモート側を出さず、`remote-only (1): only-remote` だけを出した。伏せた案内は無かった
3. 同じ日に、rtk 1.0.1 と 1.3.0 の両方で、`ls -la docs/adr`、`find docs -type f`、`grep -rn`、`gh pr list -L 30`、`git log -3` が案内付きで縮まることを確かめた。`cat`（`rtk read` に書き換わる）、`git status`、`git diff`、`wc -l` は欠けなかった
4. `rtk config` の出力（1.0.1 と 1.3.0 で同じ）: `Config: /Users/<user>/Library/Application Support/rtk/config.toml (default config, file not created)`。dotfiles の `setup.sh` はリンク先を `$HOME/.config/rtk/config.toml` にしている
5. rtk の公式ドキュメント（設定）https://www.rtk-ai.app/docs/getting-started/configuration/ 。設定ファイルの場所は Linux が `~/.config/rtk/config.toml`、macOS が `~/Library/Application Support/rtk/config.toml`。`exclude_commands` は「自動で書き換えないコマンド」で、`"git push"` は `git push origin main` を外し `git status` は外さない、と例がある。`[tee]` は旧式の節で、復元の方式を設定すると `[retriever]` へ移す、とある
6. 上流の issue https://github.com/rtk-ai/rtk/issues/1853 （`--no-merges` を黙って足す件、2026-12-11 時点で open）。重複の #3459・#3661 は閉じられ、#3792 は not planned で閉じられた。修正の PR #3460・#3662 はマージされずに閉じられた
7. `codex/RTK.md` の「Always prefix shell commands with `rtk`.」。Codex の `codex/hooks.json` に rtk の書き換えは無い
8. rtk のソース https://github.com/rtk-ai/rtk/blob/develop/src/discover/registry.rs の `compile_exclude_patterns`。素の値は `^{エスケープした値}($|\s)` の正規表現に変換し、`^` で始まる値はそのまま正規表現として使う。正規表現として読めなければ、標準エラーに警告を出して前方一致に戻す。2026-12-11 に Context7 経由で読んだ（開発中のブランチの版で、1.3.0 と同じかは実測の9で裏を取った）
9. 2026-12-11、rtk 1.3.0 で `rtk hook check` を比べた。素の2つの値だけを書いた時点では、`git -C /tmp log --oneline` と `git --no-pager log -5` が書き換わった。正規表現の行を足した後は、`git -C <dir> log`・`git --no-pager log`・`git -c core.pager=cat log`・`git --git-dir=.git log`・`git -C /tmp branch -a` がすべて `No rewrite for:` になり、`git status`・`git diff`・`git -C /tmp status`・`ls -la` は書き換わったままだった
