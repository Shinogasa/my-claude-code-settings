#!/usr/bin/env python3
"""hooks/check-rtk-exclusions.py と、その登録を検証する。

偽の rtk を PATH の先頭に置いて、本物の `rtk hook check` の出力の形をまねる。
本物（1.3.0）は、除外されたコマンドには終了コード1で標準エラーへ `No rewrite for: <cmd>` を出し、
書き換えるコマンドには終了コード0で標準出力へ `rtk <cmd>` を出す。

実行: python3 -m unittest tests.test_check_rtk_exclusions
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

if __package__:
    from tests.stub_command import write_stub
else:
    from stub_command import write_stub

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "check-rtk-exclusions.py"
SETTINGS = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))

# FAKE_RTK_MODE で振る舞いを切り替える。$3 は hook check に渡されたコマンド
FAKE_RTK = """#!/bin/sh
case "$FAKE_RTK_MODE" in
  excluded)
    echo "No rewrite for: $3" >&2; exit 1 ;;
  rewrite_log)
    case "$3" in
      "git log"*) echo "rtk $3"; exit 0 ;;
      *) echo "No rewrite for: $3" >&2; exit 1 ;;
    esac ;;
  fail)
    echo "error: config parse failed" >&2; exit 1 ;;
  garbage)
    echo "something unexpected"; exit 0 ;;
  rewrite_option_form)
    # 素の "git log" "git branch" は外れるが、正規表現の行が効かず git -C <dir> の形だけ書き換わる
    case "$3" in
      "git -C "*) echo "rtk $3"; exit 0 ;;
      *) echo "No rewrite for: $3" >&2; exit 1 ;;
    esac ;;
  hang)
    # sh ごと置き換えて、打ち切られたときに子が残らないようにする
    exec sleep 30 ;;
esac
"""

# Claude Code が settings.json.template の登録どおりにフックを打ち切るまでの秒数
HOOK_TIMEOUT_SECONDS = 10

# 期限を確かめないテストでは、フックの期限（既定4秒）を延ばして起動する。
# 全件テストの並列実行で負荷が高いと4秒を使い切り、「確かめられなかった」に変わって落ちていた（2026-12-18）。
# 既定の期限と、スクリプトとしての起動は test_warns_before_hook_timeout_when_rtk_hangs が確かめる。
PATIENT_HOOK = [sys.executable, "-c", f"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location("hook", {str(HOOK)!r})
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)
hook.DEADLINE_SECONDS = 60
sys.exit(hook.main())
"""]
PATIENT_TIMEOUT_SECONDS = 90

STARTUP = json.dumps({"hook_event_name": "SessionStart", "source": "startup"})


class CheckRtkExclusions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fake = Path(self.tmp.name) / "rtk"
        write_stub(fake, FAKE_RTK)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, mode, raw_input=STARTUP, with_rtk=True, stdin=None, default_deadline=False):
        env = dict(os.environ, FAKE_RTK_MODE=mode)
        if with_rtk:
            env["PATH"] = self.tmp.name + os.pathsep + "/usr/bin:/bin"  # 偽の rtk は sleep などを使う
        else:
            # システムのディレクトリを残すと、そこに本物の rtk があれば見つかってしまう（CodeRabbit、PR #197）
            empty = tempfile.TemporaryDirectory()
            self.addCleanup(empty.cleanup)
            env["PATH"] = empty.name
        source = {"stdin": stdin} if stdin is not None else {"input": raw_input}
        command = [sys.executable, str(HOOK)] if default_deadline else PATIENT_HOOK
        timeout = HOOK_TIMEOUT_SECONDS if default_deadline else PATIENT_TIMEOUT_SECONDS
        return subprocess.run(command, env=env, text=True, capture_output=True, check=False,
                              timeout=timeout, **source)

    def unreadable_stdin(self):
        """読むと OSError（EBADF）になる標準入力。書き込み専用で開いたファイル。"""
        fd = os.open(Path(self.tmp.name) / "write-only", os.O_WRONLY | os.O_CREAT)
        self.addCleanup(os.close, fd)
        return fd

    def warning(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["systemMessage"]

    def test_silent_when_both_excluded(self):
        result = self.run_hook("excluded")
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)

    def test_warns_when_git_log_rewritten(self):
        message = self.warning(self.run_hook("rewrite_log"))
        self.assertIn("git log --oneline", message)
        self.assertIn("除外が効いていない", message)

    def test_warns_when_check_fails(self):
        # 検査できなかったことを、問題なしに含めない
        self.assertIn("確かめられなかった", self.warning(self.run_hook("fail")))

    def test_warns_on_unexpected_output(self):
        self.assertIn("確かめられなかった", self.warning(self.run_hook("garbage")))

    def test_warns_when_option_form_rewritten(self):
        # 正規表現の行が効かなくなる（壊れた正規表現は前方一致へ戻る）と、git -C <dir> log だけが書き換わる
        message = self.warning(self.run_hook("rewrite_option_form"))
        self.assertIn("git -C", message)
        self.assertIn("除外が効いていない", message)

    def test_warns_before_hook_timeout_when_rtk_hangs(self):
        # rtk が固まっても、Claude Code に打ち切られる前に「確かめられなかった」を出す
        started = time.monotonic()
        message = self.warning(self.run_hook("hang", default_deadline=True))
        self.assertIn("確かめられなかった", message)
        self.assertLess(time.monotonic() - started, HOOK_TIMEOUT_SECONDS - 3)

    def test_silent_without_rtk(self):
        # rtk が無ければ書き換えそのものが起きない
        result = self.run_hook("rewrite_log", with_rtk=False)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)

    def test_checks_even_when_stdin_read_fails(self):
        # 標準入力の読み取りそのものが OSError になっても、落ちずに確かめる（CodeRabbit、PR #197）
        message = self.warning(self.run_hook("rewrite_log", stdin=self.unreadable_stdin()))
        self.assertIn("除外が効いていない", message)

    def test_silent_on_resume(self):
        raw = json.dumps({"hook_event_name": "SessionStart", "source": "resume"})
        result = self.run_hook("rewrite_log", raw_input=raw)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)

    def test_registered_on_startup(self):
        groups = [group for group in SETTINGS["hooks"].get("SessionStart", [])
                  if any("check-rtk-exclusions.py" in hook.get("command", "")
                         for hook in group["hooks"])]
        self.assertEqual([group.get("matcher") for group in groups], ["startup"])


if __name__ == "__main__":
    unittest.main()
