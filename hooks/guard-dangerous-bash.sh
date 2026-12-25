#!/bin/bash
# PreToolUse(Bash)フック: 確定的に危険なコマンドをブロックする。
# 対象は「状況に依存せず常にNG」なパターンと、「実行環境を見れば確定的に有害」なパターン。
# 後者の例が git の --no-verify で、検証フックが設定されたリポジトリでのみブロックする。
# 判定の詳細と経緯は guard-dangerous-bash.py の docstring を参照。

set -euo pipefail

# 個人用のセッションから会社用の claude / codex を起動させない検査も、ここから呼ぶ（ADR 0036）。
# このラッパーは Claude Code と Codex（codex/hooks.json）の両方から呼ばれるので、設定を変えずに両方へ効く。
hook_dir="$(dirname "$0")"
payload="$(cat)"
# 片方が落ちても（exit 1 は Claude Code では「通す」）、もう片方の判定は走らせる。どちらかが 2 なら止める
dangerous=0
profile=0
printf '%s' "$payload" | python3 "$hook_dir/guard-dangerous-bash.py" || dangerous=$?
printf '%s' "$payload" | python3 "$hook_dir/guard-agent-profile.py" || profile=$?
if [ "$dangerous" -eq 2 ] || [ "$profile" -eq 2 ]; then
  # hook_support.py の NOT_RUN_NOTE と同じ文。書き出しに失敗しても必ず 2 で止める
  echo "このコマンドは丸ごと実行していない。&& や ; でつないだ前後のコマンド（git add や git push など）も走っていない。" >&2 || true
  exit 2
fi
exit $((dangerous > profile ? dangerous : profile))
