#!/usr/bin/env python3
"""テストが読んだ文書の記録を、範囲ファイル（tests/full-run-scope.json）の例外と照らす（ADR 0081）。

使い方:
  report.py dirs <リポジトリ>            見張るフォルダの絶対パスを : でつないで出力する
  report.py check <リポジトリ> <記録>    例外に無い読み取りか、見張りの失敗があれば、並べて終了コード1で終わる
"""
import json
import os
import sys
from pathlib import Path

SCOPE_FILE = "tests/full-run-scope.json"


def load_scope(root):
    return json.loads((root / SCOPE_FILE).read_text(encoding="utf-8"))


def check(root, log):
    rows = [line.split("\t", 2) for line in log.read_text(encoding="utf-8").splitlines()]
    errors = sorted({f"{name}\t{where}" for kind, name, where in rows if kind == "error"})
    if errors or not any(kind == "started" for kind, _, _ in rows):
        print("失敗: テストが読んだ文書の見張りが動かなかったので、全件の通過は記録しない。", *errors,
              sep="\n", file=sys.stderr)
        return 1
    listed = load_scope(root)["read_by_tests"]
    reads = {(os.path.relpath(path, root), where) for kind, path, where in rows if kind == "read"}
    unlisted = sorted((path, where) for path, where in reads
                      if not any(path == entry or path.startswith(f"{entry}/") for entry in listed))
    if not unlisted:
        return 0
    paths = sorted({*listed, *(path for path, _ in unlisted)})
    print(f"失敗: {SCOPE_FILE} の read_by_tests に無い文書を、テストが読んだ。全件の通過は記録しない。",
          *(f"  {path}\t{where}" for path, where in unlisted),
          "読むのが意図どおりなら、read_by_tests の行を次に置き換えてコミットし、全件テストを流し直す。",
          f'  "read_by_tests": {json.dumps(paths, ensure_ascii=False)}',
          sep="\n", file=sys.stderr)
    return 1


def main(arguments):
    root = Path(arguments[1]).resolve()
    if arguments[0] == "dirs":
        print(":".join(str(root / directory) for directory in load_scope(root)["skip_dirs"]))
        return 0
    return check(root, Path(arguments[2]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
