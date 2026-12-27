"""テストが読んだ文書を記録する（ADR 0081）。

tests/run.sh --all が PYTHONPATH にこのフォルダを足すので、テストを動かす Python と、環境変数を引き継いだ
子プロセスの Python が、起動時に自動で読み込む。DOC_READ_WATCH_* の環境変数が無ければ何もしない。
bash や git など Python 以外からの読み取りと、-I か -S を付けて起動した Python の読み取りは記録できない。
"""
import os
import sys


def _install(directories, log_path):
    log = os.open(log_path, os.O_WRONLY | os.O_APPEND)
    busy = False

    def write(kind, path, where):
        # 並列のプロセスの行が混ざらないよう、1行を1回の書き込みで足す
        os.write(log, f"{kind}\t{path}\t{where}\n".encode("utf-8", "backslashreplace"))

    def reader():
        test = os.environ.get("PYTEST_CURRENT_TEST")
        if test:
            return test
        frame = sys._getframe(1)
        while frame is not None:
            name = os.path.basename(frame.f_code.co_filename)
            if name.startswith("test_") and name.endswith(".py"):
                return f"{name}:{frame.f_lineno}"
            frame = frame.f_back
        return "不明"

    def hook(event, arguments):
        # 外せないフックで、Python のあらゆる動作で呼ばれる。関係の無いイベントは最初に返す
        if event != "open" and event != "os.listdir" and event != "os.scandir":
            return
        nonlocal busy
        if busy:
            return
        busy = True
        try:
            target = arguments[0]
            if target is None:  # os.listdir() は今のフォルダを見る
                target = "."
            if not isinstance(target, (str, bytes)):
                return  # ファイル記述子。ファイルは開いたときに記録しているが、フォルダの一覧は記録できない
            path = os.path.abspath(os.fsdecode(target))
            if not any(path == directory or path.startswith(directory + "/") for directory in directories):
                return
            # shutil.rmtree は、消す先のフォルダの名前だけを相対パスで開く。フォルダを開いただけでは読み取りにしない
            if event == "open" and not os.path.isfile(path):
                return
            write("read", path, reader())
        except Exception as error:  # テストの動作は変えず、見張れなかったことを残す
            write("error", type(error).__name__, reader())
        finally:
            busy = False

    write("started", os.getpid(), "")
    sys.addaudithook(hook)


if os.environ.get("DOC_READ_WATCH_DIRS") and os.environ.get("DOC_READ_WATCH_LOG"):
    _install(os.environ["DOC_READ_WATCH_DIRS"].split(":"), os.environ["DOC_READ_WATCH_LOG"])
