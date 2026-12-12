#!/usr/bin/env python3
"""rtk の書き換えから git log と git branch が外れ続けているかを見張る Claude Code フック（SessionStart の startup）。

rtk は git log のマージコミットと、git branch -a でローカルにもあるリモートのブランチを、案内なしで消す。
そのため dotfiles の rtk の設定（exclude_commands）で2つを外している。rtk の更新で設定の場所や意味が変わると、
除外が知らせなく効かなくなるので、セッションの開始時に `rtk hook check` で確かめ、効いていなければ警告する。

このフックは見張るだけで、rtk の動きは変えない。警告してもセッションは止めない（終了コードは常に0）。
rtk が PATH に無いときは、書き換えそのものが起きないので何も出さない。
確かめられなかったとき（想定外の出力、時間切れ、起動の失敗）は、問題なしに含めず警告する。

設計: docs/superpowers/specs/2026-12-11-rtk-silent-elision-design.md の設計判断5
"""
import json
import shutil
import subprocess
import sys
import time

# 3つ目は、正規表現の行でしか外れない形。壊れた正規表現は rtk が前方一致へ戻すので、効かなくなっても知らせが出ない
CHECKED_COMMANDS = ("git log --oneline", "git branch -a", "git -C /tmp log --oneline")
NO_REWRITE = "No rewrite for:"
# 全体の期限。settings.json.template の timeout（10秒）より十分短くし、rtk が固まっても打ち切られる前に警告する
DEADLINE_SECONDS = 4


def check(rtk: str, command: str, deadline: float) -> str:
    """除外されていれば ""、書き換わるなら "rewritten"、見分けられなければ "unknown" を返す。"""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return "unknown"
    try:
        result = subprocess.run([rtk, "hook", "check", command],
                                capture_output=True, text=True, timeout=remaining)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    # 本物の rtk は、除外したコマンドには終了コード1で標準エラーへ No rewrite for: を出す
    if result.stderr.strip().startswith(NO_REWRITE):
        return ""
    if result.returncode == 0 and result.stdout.strip().startswith("rtk "):
        return "rewritten"
    return "unknown"


def warning_for(problems: dict) -> str:
    lines = ["rtk の確認: git log と git branch は、マージコミットやリモートのブランチを案内なしで消すので、書き換えから外している。"]
    for command, state in problems.items():
        if state == "rewritten":
            lines.append(f"- `{command}` が rtk へ書き換わる。除外が効いていない")
        else:
            lines.append(f"- `{command}` が書き換わるかを確かめられなかった（rtk hook check の出力が想定と違う）")
    lines.append("直るまで、git log と git branch で結果を確かめるときは /usr/bin/git で打ち直す。"
                 "設定は dotfiles の config/rtk/config.toml（`rtk config` で読まれている場所を確かめる）。")
    return "\n".join(lines)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except (OSError, ValueError):
        payload = {}  # 確かめる中身は入力に依らないので、読めなくても（読み取りが OSError でも）確かめる
    if isinstance(payload, dict) and payload.get("source", "startup") != "startup":
        return 0
    rtk = shutil.which("rtk")
    if rtk is None:
        return 0
    deadline = time.monotonic() + DEADLINE_SECONDS
    problems = {}
    for command in CHECKED_COMMANDS:
        state = check(rtk, command, deadline)
        if state:
            problems[command] = state
    if problems:
        message = warning_for(problems)
        print(json.dumps({
            "systemMessage": message,
            "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message},
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
