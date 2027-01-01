#!/usr/bin/env python3
"""秘密らしい値を直接書いたエイリアスを、シェルの設定ファイルから探して知らせる。setup.sh が最後に呼ぶ。

出すのはエイリアス名とファイル名だけで、値は出さない。1件を1行で出し、見つからなければ何も出さない。
シェルの関数と、STARTUP_FILES から読み込まれるほかのファイルは調べない。
"""
import importlib.util
import re
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
STARTUP_FILES = (
    ".zshenv", ".zprofile", ".zshrc", ".zshrc.local", ".zlogin",
    ".profile", ".bash_profile", ".bashrc", ".bash_aliases",
)
# シェルの1語。引用符の中の空白と区切りは、語の一部として扱う
WORD = r"""(?:[^\s;&|()'"\\]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")+"""
ALIAS_COMMAND = re.compile(rf"(?:^|[;&|{{]|\b(?:then|do|else)\b)[ \t]*alias((?:[ \t]+{WORD})+)", re.MULTILINE | re.DOTALL)
# 語の先頭にある # から行末まで。語を先に読み終えるので、引用符や語の途中の # はコメントとみなさない
COMMENT_OR_WORD = re.compile(rf"#[^\n]*|({WORD})", re.DOTALL)
# 引用符が対になっていないと、ほかの行まで名前に見える。この形に合うものだけを名前として出す
ALIAS_NAME = re.compile(r"[\w.:+@%,!?~-]{1,64}")
VALUE = r"""["'\\]*([^\s"'\\,;&|{}]+)"""
# TOKEN=値、"TOKEN":"値"、--token 値。値は読み進めずに見て、値の中にある次の名前も調べる
NAMED_VALUE = re.compile(rf"""(?:(?<![\w-])-*(\w[\w-]*)["'\\]*[ \t]*[=:]|--([A-Za-z][\w-]*)[ \t])(?=[ \t]*{VALUE})""")
BEARER_VALUE = re.compile(rf"\bBearer[ \t]+{VALUE}", re.IGNORECASE)
TOKEN_SHAPE = re.compile(r"\b(?:sk-|gh[pousr]_|xox[baprs]-|AKIA)[A-Za-z0-9_-]{16,}")
# ローカルのサービスに渡す ollama のような短いダミーを知らせない
MIN_SECRET_LENGTH = 8


def load_guard():
    """秘密らしい名前の一覧を、secret 読み取りガードと共有する。"""
    spec = importlib.util.spec_from_file_location("guard_secret_read", HOOKS / "guard-secret-read.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard


def is_literal(value: str) -> bool:
    """その場に書かれた値か。変数の参照・コマンド置換・ファイルのパスは、秘密そのものではない。"""
    return len(value) >= MIN_SECRET_LENGTH and not value.startswith(("$", "`", "/", "~", "."))


def has_literal_secret(text: str, is_secret_name) -> bool:
    named = (m.group(3) for m in NAMED_VALUE.finditer(text)
             if is_secret_name((m.group(1) or m.group(2)).replace("-", "_").upper()))
    bearer = (m.group(1) for m in BEARER_VALUE.finditer(text))
    return bool(TOKEN_SHAPE.search(text)) or any(map(is_literal, (*named, *bearer)))


def alias_definitions(text: str):
    """(エイリアス名, 書かれたままの値) を順に返す。"""
    for command in ALIAS_COMMAND.finditer(COMMENT_OR_WORD.sub(lambda m: m.group(1) or "", text)):
        for word in re.findall(WORD, command.group(1), re.DOTALL):
            name, separator, value = word.partition("=")
            if separator:
                yield name.lstrip("'\""), value


def main() -> None:
    guard = load_guard()
    for file_name in STARTUP_FILES:
        path = Path.home() / file_name
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            print(f"~/{file_name} を読めないため、秘密らしい値を書いたエイリアスがあるかを調べられませんでした。")
            continue
        for name, value in alias_definitions(text):
            if has_literal_secret(value, guard.is_secret_name):
                shown = name if ALIAS_NAME.fullmatch(name) else "（名前を読み取れませんでした）"
                print(f"~/{file_name} のエイリアス {shown} に、秘密らしい値が直接書かれています。"
                      "値は、alias の一覧と、Claude Code が ~/.claude/shell-snapshots/ に保存する写しに残ります。"
                      "値を設定ファイルへ移し、エイリアスではファイルのパスを渡してください。")


if __name__ == "__main__":
    main()
