---
adr: 84
date: 2026-12-30
status: accepted
---

# 会社用の接続トークンを、settings.json に平文のまま残す

## 背景

会社用の設定では、`~/.claude/settings.json` の `env` に、接続に使うトークン `ANTHROPIC_AUTH_TOKEN` が平文で入っている。
`setup.sh` が、リポジトリの `.env` にある値から書き込む。
ADR 0043 は、このファイルの読み取りを `permissions.deny` とフック `guard-secret-read.py` で止めることを決めた。
ただし、このフックには止められない読み方が残る（ADR 0043 の既知の限界）。漏れる危険をさらに減らすために、トークンをこのファイルの外へ移すかを決める。

## 決定

トークンは `~/.claude/settings.json` に平文のまま残す。`settings.json` の読み取りは、今までどおり `permissions.deny` とフックの両方で止める。

AI が案を並べ、Shinogasa が「今のまま受け入れる」を選んだ（2026-12-30）。

## 検討した代替案

- **`apiKeyHelper` で、キーチェーンからトークンを渡す**: `settings.json` からトークンが消える。採らなかった。
  `setup.sh` の元データの `.env` にも同じ値があるので、`settings.json` から消すだけでは平文が残る。
  また、`statusline.js` は環境変数 `ANTHROPIC_AUTH_TOKEN` の有無で会社用の設定かを見分け、利用額の取得にもこの値を使っている。環境変数が無くなると、ここも直すことになる
- **`.env` の値もキーチェーンへ移し、平文のトークンを両方のファイルから無くす**: 漏れる危険は最も減る。採らなかった。
  上の案で直す所に加えて、`setup.sh` が `.env` からトークンを読んで確かめる処理も作り直すことになる。
  この案は、決めた後の 2026-12-30 に、仕事の原則と照らすレビューの問いを受けて足した。採らない理由は AI が書いた

## 結果

- 諦めること: `permissions.deny` とフックが止めない方法で `settings.json` の中身が読まれると、トークンが漏れる
- 見直す条件: 次のどれかに当たったら、上の2つの案を検討し直す（漏れる前の条件を足すことは Shinogasa が選び、条件の中身は AI が決めた）
  - 普段の作業で使う書き方で、`permissions.deny` とフックが止めない `settings.json` か `.env` の読み方が見つかったとき
  - 2027-03 の棚卸しのとき
  - `settings.json` か `.env` からトークンが出た事例が1件でも見つかったとき

## 根拠

- `setup.sh`、`env.json.template`、`statusline.js`（2026-12-30 の時点）
- ADR 0043
