#!/usr/bin/env python3
"""rtk の自動の書き換え（rtk hook claude）のうち、結果が変わる2つの形を元に戻す Claude Code フック（PreToolUse の Bash）。

- ls・find・grep を tail か、40行までの head へ渡す形: rtk は見出しと、伏せた件数の案内を足す。head・tail は、それを中身の行として切り出す。
  `ls docs | tail -1` は、最後のファイル名ではなく `[+37 hidden: ...]` を返す
- command を付けた形: rtk を避けるために付けても、rtk は `command rtk grep ...` に書き換える

どちらも rtk の設定（exclude_commands）では外せない。設定の照合は、パイプの後ろと、先頭の command を見ないためである（1.4.0 で確かめた）。
ほかの書き換えと、rtk の終了コード・標準エラーは、そのまま渡す。
"""
import json
import re
import subprocess
import sys

# 1つのコマンドの引数。引用符の中の | や ; で切らない。2>&1 は引数に含める
ARGUMENTS = r"""(?:[^|;&\n()'"\\`]|\\.|'[^']*'|"(?:[^"\\]|\\.)*"|>&\d)*"""
REWRITTEN_LISTING = re.compile(
    rf"\brtk (?P<plain>(?:ls|find|grep)\b{ARGUMENTS}\|\s*(?P<cut>head|tail)\b(?:\s+(?:-n\s*|-)(?P<lines>\d+))?)", re.DOTALL)
REWRITTEN_COMMAND = re.compile(rf"\bcommand rtk (?P<plain>[a-z]{ARGUMENTS})", re.DOTALL)
# head がこの行数を超えるときは、rtk に任せる。過去のコマンド660件で比べると、rtk が減らす文字数は40行までで2〜11%、41行からは38%だった
MAX_HEAD_LINES_AS_WRITTEN = 40


def keep_as_written(original: str, rewritten: str) -> str:
    """rewritten のうち、2つの形だけを original の書き方に戻す。エージェントが自分で書いた rtk（original にあるもの）は残す。"""
    def plain_listing(match: "re.Match[str]") -> str:
        long_head = match["cut"] == "head" and int(match["lines"] or 10) > MAX_HEAD_LINES_AS_WRITTEN
        if long_head or match[0] in original or match["plain"] not in original:
            return match[0]
        return match["plain"]

    rewritten = REWRITTEN_LISTING.sub(plain_listing, rewritten)
    for match in REWRITTEN_COMMAND.finditer(rewritten):
        # cat・head・tail は引数の形まで変わるので、rtk を外しても元に戻らない。コマンド全体を元のまま通す
        if match[0] not in original and f"command {match['plain']}" not in original:
            return original
    return REWRITTEN_COMMAND.sub(
        lambda match: match[0] if match[0] in original else f"command {match['plain']}", rewritten)


def main() -> int:
    payload = sys.stdin.read()
    try:
        result = subprocess.run(["rtk", "hook", "claude"], input=payload, capture_output=True, text=True)
    except FileNotFoundError:
        return 0
    sys.stderr.write(result.stderr)
    output = result.stdout
    try:
        original = json.loads(payload)["tool_input"]["command"]
        decision = json.loads(output)
        updated = decision["hookSpecificOutput"]["updatedInput"]
        command = keep_as_written(original, updated["command"])
    except (ValueError, KeyError, TypeError):
        sys.stdout.write(output)
        return result.returncode
    if command == original:
        return result.returncode
    if command != updated["command"]:
        updated["command"] = command
        output = json.dumps(decision, ensure_ascii=False)
    sys.stdout.write(output)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
