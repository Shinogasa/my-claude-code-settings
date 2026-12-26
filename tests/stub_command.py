"""PATH に置く偽コマンドを、新しい実行ファイルを作らずに用意する。

macOS は新しい実行ファイルの初回起動を、システム全体で1つずつ検査する（1個あたり約0.13秒）。
テストごとに実行ファイルを作ると、並列に流してもこの検査の順番待ちで全体が遅くなる。
偽コマンドは追跡済みの起動役への symlink にし、中身は実行ビットの無い隣のファイルに置く。
"""
from pathlib import Path


LAUNCHER = Path(__file__).resolve().with_name("stub_launcher.sh")


def write_stub(path: Path, script: str) -> None:
    """path を、sh のスクリプト script を実行するコマンドにする。既にあれば置き換える。"""
    # path への write_text は symlink をたどって、全テストが共有する起動役を書き換える。その場で失敗させる
    LAUNCHER.chmod(0o555)
    path.with_name(f"{path.name}.stub").write_text(script, encoding="utf-8")
    path.unlink(missing_ok=True)
    path.symlink_to(LAUNCHER)
