#!/usr/bin/env python3
"""専用学習記録storeを安全に操作するCLI。"""

import argparse
import json
import os
from pathlib import Path
import sys

from learning_store.store import (
    StoreError,
    bind_store,
    import_legacy,
    init_store,
    list_axes,
    list_forms,
    list_gaps,
    list_observations,
    list_records,
    load_store,
    read_record_input,
    save_record,
    status,
)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="専用学習記録storeを操作します")
    subcommands = result.add_subparsers(dest="command", required=True)
    init = subcommands.add_parser("init")
    init.add_argument("--repo", required=True)
    bind = subcommands.add_parser("bind")
    bind.add_argument("--repo", required=True)
    bind.add_argument("--replace-binding", action="store_true")
    subcommands.add_parser("status")
    listing = subcommands.add_parser("list")
    listing.add_argument("--capability")
    subcommands.add_parser("axes", help="設計Predictの軸ごとの独立した成功と再挑戦待ちを返す")
    subcommands.add_parser("forms", help="コード学習の言語×形式ごとの独立した成功とヒント数を返す")
    observations = subcommands.add_parser("observations", help="学習外の観測の一覧と、月・verdict・layerごとの件数を返す")
    observations.add_argument("--mode")
    observations.add_argument("--since", help="YYYY-MM-DD（この日を含む）")
    observations.add_argument("--until", help="YYYY-MM-DD（この日を含む）")
    gaps = subcommands.add_parser("gaps", help="予想とのずれの一覧と、月・mode・言語ごとの件数を返す")
    gaps.add_argument("--mode")
    gaps.add_argument("--language")
    gaps.add_argument("--since", help="YYYY-MM-DD（この日を含む）")
    gaps.add_argument("--until", help="YYYY-MM-DD（この日を含む）")
    record = subcommands.add_parser("record")
    record.add_argument("--input", required=True)
    record.add_argument("--resolve-conflict", action="store_true")
    importing = subcommands.add_parser("import")
    importing.add_argument("--source", required=True)
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if arguments.command == "init":
            response = init_store(Path(arguments.repo), os.environ)
        elif arguments.command == "bind":
            response = bind_store(Path(arguments.repo), arguments.replace_binding, os.environ)
        elif arguments.command == "status":
            response = status(os.environ)
        elif arguments.command == "list":
            response = list_records(os.environ, arguments.capability)
        elif arguments.command == "axes":
            response = list_axes(os.environ)
        elif arguments.command == "forms":
            response = list_forms(os.environ)
        elif arguments.command == "observations":
            response = list_observations(os.environ, arguments.mode, arguments.since, arguments.until)
        elif arguments.command == "gaps":
            response = list_gaps(
                os.environ, arguments.mode, arguments.language, arguments.since, arguments.until)
        elif arguments.command == "record":
            value = read_record_input(Path(arguments.input))
            response = save_record(load_store(os.environ), value, arguments.resolve_conflict)
        else:
            response = import_legacy(load_store(os.environ), Path(arguments.source))
    except StoreError as error:
        error_value = {"code": error.code, "message": error.message}
        error_value.update(error.details)
        json.dump(
            {"ok": False, "error": error_value},
            sys.stderr,
            ensure_ascii=False,
            sort_keys=True,
        )
        sys.stderr.write("\n")
        return 2
    json.dump(response, sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
