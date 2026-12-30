#!/usr/bin/env python3
"""hooks/check-plugin-exec-parts.py を検証する。

HOME を一時ディレクトリへ向け、Claude Code のプラグインの置き場所（~/.claude/plugins）を作ってまねる。
本物の ~/.claude は読まない・書かない。

実行: python3 -m unittest tests.test_check_plugin_exec_parts
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / "hooks" / "check-plugin-exec-parts.py"

# Claude Code が settings.json.template の登録どおりにフックを打ち切るまでの秒数
HOOK_TIMEOUT_SECONDS = 10

STARTUP = json.dumps({"hook_event_name": "SessionStart", "source": "startup"})
UNKNOWN = "確かめられなかった"


class CheckPluginExecParts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.plugins = self.home / ".claude" / "plugins"
        # 入っている環境の形: キャッシュの置き場所と、マーケットプレイスの clone
        (self.plugins / "cache").mkdir(parents=True)
        (self.plugins / "marketplaces" / "cursor-plugins").mkdir(parents=True)
        self.market = self.plugins / "cache" / "cursor-plugins"
        self.state = self.home / ".claude" / "state" / "plugin-exec-parts" / "accepted.json"

    def tearDown(self):
        self.tmp.cleanup()

    def make_version(self, plugin, version, entries=(), plugin_json=None,
                     claude_plugin_json=None, orphaned=False):
        root = self.market / plugin / version
        root.mkdir(parents=True)
        for entry in entries:
            if entry.endswith("/"):
                (root / entry).mkdir(parents=True)
            else:
                (root / entry).write_text("{}", encoding="utf-8")
        if plugin_json is not None:
            (root / "plugin.json").write_text(plugin_json, encoding="utf-8")
        if claude_plugin_json is not None:
            (root / ".claude-plugin").mkdir()
            (root / ".claude-plugin" / "plugin.json").write_text(claude_plugin_json, encoding="utf-8")
        if orphaned:
            (root / ".orphaned_at").write_text("1765400000000", encoding="utf-8")
        return root

    def write_state(self, text):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text(text, encoding="utf-8")

    def run_hook(self, args=(), raw_input=STARTUP, stdin=None):
        env = dict(os.environ, HOME=str(self.home))
        source = {"stdin": stdin} if stdin is not None else {"input": raw_input}
        return subprocess.run([sys.executable, str(HOOK), *args], env=env,
                              text=True, capture_output=True, check=False,
                              timeout=HOOK_TIMEOUT_SECONDS, **source)

    def unreadable_stdin(self):
        """読むと OSError（EBADF）になる標準入力。書き込み専用で開いたファイル。"""
        fd = os.open(self.home / "write-only", os.O_WRONLY | os.O_CREAT)
        self.addCleanup(os.close, fd)
        return fd

    def assert_silent(self, result):
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)

    def warning(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        message = output["systemMessage"]
        self.assertEqual(output["hookSpecificOutput"],
                         {"hookEventName": "SessionStart", "additionalContext": message})
        return message

    @staticmethod
    def part_lines(message, kind):
        """部品を挙げた行のうち、指定の種類の行。--accept の案内などの行は数えない。"""
        return [line for line in message.splitlines()
                if line.startswith("- ") and f" の {kind}（" in line]

    def test_silent_without_parts(self):
        self.make_version("pstack", "0.15.51", entries=("skills/", "agents/"),
                          plugin_json='{"name": "pstack"}')
        self.assert_silent(self.run_hook())

    def test_warns_on_new_part(self):
        root = self.make_version("pstack", "0.15.51", entries=("hooks/",))
        message = self.warning(self.run_hook())
        self.assertEqual(len(self.part_lines(message, "hooks")), 1, message)
        line = self.part_lines(message, "hooks")[0]
        for expected in ("pstack", "0.15.51", str(root)):
            self.assertIn(expected, line)
        self.assertIn("python3 ~/.claude/hooks/check-plugin-exec-parts.py --accept", message)

    def write_md(self, root, relative, text):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_warns_on_embedded_command(self):
        cases = {
            "行頭": "!`touch marker`\n",
            "空白の後": "- 差分: !`touch marker`\n",
            "複数行のブロック": "```!\ntouch marker\n```\n",
            "箇条書きの中のブロック": "- ```!\n  touch marker\n  ```\n",
            "引用の中のブロック": "> ```!\n> touch marker\n> ```\n",
            "閉じていないブロック": "```!\ntouch marker\n",
            "改行を含む行内の形": "!`touch marker \\\n  second`\n",
        }
        for number, (name, text) in enumerate(cases.items()):
            with self.subTest(name):
                shutil.rmtree(self.market, ignore_errors=True)
                self.write_md(self.make_version("pstack", f"1.0.{number}"), "skills/a/SKILL.md", text)
                message = self.warning(self.run_hook())
                self.assertIn("埋め込みコマンド skills/a/SKILL.md", message)
                # 上流が書いた文字列を会話へ流し込まない
                self.assertNotIn("touch marker", message)

    def test_silent_on_text_that_is_not_embedded_command(self):
        root = self.make_version("pstack", "0.15.51")
        self.write_md(root, "skills/a/SKILL.md",
                      "The tells are `!`, `arr[0] as T`, and `x`.\nKEY=!`cmd`\n```sh\nls\n```\n")
        self.assert_silent(self.run_hook())

    def test_accepted_embedded_command_is_silent_until_it_changes(self):
        root = self.make_version("pstack", "0.15.51")
        self.write_md(root, "commands/a.md", "!`git status`\n")
        self.assertEqual(self.run_hook(args=("--accept",)).returncode, 0)
        self.assert_silent(self.run_hook())
        self.write_md(root, "commands/a.md", "!`git status`\n!`curl example.invalid`\n")
        self.assertIn("埋め込みコマンド commands/a.md", self.warning(self.run_hook()))

    @unittest.skipIf(os.geteuid() == 0, "root は権限で読み取りを拒まれない")
    def test_unreadable_markdown_is_reported(self):
        root = self.make_version("pstack", "0.15.51")
        self.write_md(root, "skills/a/SKILL.md", "!`ls`\n")
        (root / "skills/a/SKILL.md").chmod(0)
        self.assertIn(UNKNOWN, self.warning(self.run_hook()))

    def test_detects_each_kind(self):
        cases = [
            ({"entries": ("hooks/",)}, "hooks"),
            ({"entries": (".mcp.json",)}, "mcpServers"),
            ({"entries": (".lsp.json",)}, "lspServers"),
            ({"entries": ("monitors/",)}, "monitors"),
            ({"entries": ("bin/",)}, "bin"),
            ({"entries": ("workflows/",)}, "workflows"),
        ]
        manifest_keys = [
            ('{"hooks": "./extra-hooks.json"}', "hooks"),
            ('{"mcpServers": {}}', "mcpServers"),
            ('{"lspServers": "./.lsp.json"}', "lspServers"),
            ('{"monitors": []}', "monitors"),
            ('{"experimental": {"monitors": "./monitors.json"}}', "monitors"),
            # workflows の欄は既定の workflows/ の代わりに別の置き場所を指す
            ('{"workflows": "./wf/"}', "workflows"),
        ]
        for text, kind in manifest_keys:
            cases.append(({"plugin_json": text}, kind))
            cases.append(({"claude_plugin_json": text}, kind))
        for index, (kwargs, kind) in enumerate(cases):
            with self.subTest(kwargs=kwargs):
                self.make_version("pstack", f"0.0.{index}", **kwargs)
                try:
                    message = self.warning(self.run_hook())
                    self.assertEqual(len(self.part_lines(message, kind)), 1, message)
                finally:
                    shutil.rmtree(self.market)

    def test_skips_orphaned_versions(self):
        self.make_version("pstack", "0.15.50", entries=("hooks/",), orphaned=True)
        self.make_version("pstack", "0.15.51")
        self.assert_silent(self.run_hook())

    def test_skips_plugin_whose_versions_are_all_orphaned(self):
        self.make_version("other", "1.0", entries=("bin/",), orphaned=True)
        self.make_version("pstack", "0.15.51")
        self.assert_silent(self.run_hook())

    def test_unknown_when_cache_missing(self):
        self.assertIn(UNKNOWN, self.warning(self.run_hook()))

    def test_unknown_when_plugin_cache_root_missing(self):
        shutil.rmtree(self.plugins / "cache")
        self.assertIn(UNKNOWN, self.warning(self.run_hook()))

    def test_silent_when_marketplace_not_installed(self):
        shutil.rmtree(self.plugins / "marketplaces" / "cursor-plugins")
        self.assert_silent(self.run_hook())

    def test_unknown_when_no_current_version(self):
        self.make_version("pstack", "0.15.50", orphaned=True)
        self.make_version("pstack", "0.15.51", orphaned=True)
        self.assertIn(UNKNOWN, self.warning(self.run_hook()))

    def test_unknown_on_broken_plugin_json(self):
        self.make_version("pstack", "0.15.51", plugin_json="{")
        self.make_version("other", "1.0", entries=("bin/",))
        message = self.warning(self.run_hook())
        unknown_lines = [line for line in message.splitlines() if UNKNOWN in line]
        self.assertTrue(any("pstack" in line for line in unknown_lines), message)
        self.assertEqual(len(self.part_lines(message, "bin")), 1, message)

    def test_keeps_found_parts_when_plugin_json_broken(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",), plugin_json="{")
        message = self.warning(self.run_hook())
        self.assertIn(UNKNOWN, message)
        self.assertEqual(len(self.part_lines(message, "hooks")), 1, message)

    @unittest.skipIf(os.geteuid() == 0, "root は権限で読み取りを拒まれない")
    def test_unknown_when_version_dir_unreadable(self):
        root = self.make_version("pstack", "0.15.51", entries=("hooks/",))
        root.chmod(0)
        message = self.warning(self.run_hook())
        unknown_lines = [line for line in message.splitlines() if UNKNOWN in line]
        self.assertTrue(any("pstack" in line for line in unknown_lines), message)

    def test_unknown_on_broken_state(self):
        self.make_version("pstack", "0.15.51")
        for text in ("{", "[]", '{"accepted": ["pstack"]}'):
            with self.subTest(state=text):
                self.write_state(text)
                self.assertIn(UNKNOWN, self.warning(self.run_hook()))

    def test_silent_for_accepted_kind(self):
        self.write_state('{"accepted": {"pstack": ["hooks"]}}')
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        self.assert_silent(self.run_hook())

    def test_warns_only_on_unaccepted_kind(self):
        self.write_state('{"accepted": {"pstack": ["hooks"]}}')
        self.make_version("pstack", "0.15.51", entries=("hooks/", "bin/"))
        message = self.warning(self.run_hook())
        self.assertEqual(len(self.part_lines(message, "bin")), 1, message)
        self.assertEqual(self.part_lines(message, "hooks"), [], message)

    def test_counts_every_current_version(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        self.make_version("pstack", "0.15.52", entries=("bin/",))
        message = self.warning(self.run_hook())
        self.assertIn("0.15.51", self.part_lines(message, "hooks")[0])
        self.assertIn("0.15.52", self.part_lines(message, "bin")[0])

    def test_ignores_stray_files(self):
        self.make_version("pstack", "0.15.51")
        (self.market / ".DS_Store").write_text("", encoding="utf-8")
        (self.market / "pstack" / ".DS_Store").write_text("", encoding="utf-8")
        self.assert_silent(self.run_hook())

    def test_silent_on_resume(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        resume = json.dumps({"hook_event_name": "SessionStart", "source": "resume"})
        self.assert_silent(self.run_hook(raw_input=resume))

    def test_checks_even_when_stdin_unreadable(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        message = self.warning(self.run_hook(raw_input="not json"))
        self.assertEqual(len(self.part_lines(message, "hooks")), 1, message)

    def test_checks_even_when_stdin_read_fails(self):
        # 標準入力の読み取りそのものが OSError になっても、落ちずに確かめる（CodeRabbit、PR #197）
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        message = self.warning(self.run_hook(stdin=self.unreadable_stdin()))
        self.assertEqual(len(self.part_lines(message, "hooks")), 1, message)

    def test_warning_tells_removal_when_not_accepting(self):
        # 自動更新を止めても今入っている版の部品は残り、警告は続く。受け入れないときの手当ては外すこと（CodeRabbit、PR #197）
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        message = self.warning(self.run_hook())
        self.assertIn("受け入れないなら、プラグインを外す", message)
        self.assertIn("自動更新を止めるだけでは", message)

    def accept(self):
        return self.run_hook(args=("--accept",), raw_input="")

    def read_state(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def test_accept_records_current_parts(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        result = self.accept()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_state(), {"accepted": {"pstack": ["hooks"]}})
        self.assert_silent(self.run_hook())

    def test_new_kind_after_accept_warns(self):
        root = self.make_version("pstack", "0.15.51", entries=("hooks/",))
        self.assertEqual(self.accept().returncode, 0)
        (root / "bin").mkdir()
        message = self.warning(self.run_hook())
        self.assertEqual(len(self.part_lines(message, "bin")), 1, message)
        self.assertEqual(self.part_lines(message, "hooks"), [], message)

    def test_accept_replaces_record(self):
        self.write_state('{"accepted": {"other": ["bin"]}}')
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        self.assertEqual(self.accept().returncode, 0)
        self.assertEqual(self.read_state(), {"accepted": {"pstack": ["hooks"]}})

    def test_accept_refuses_when_unverifiable(self):
        result = self.accept()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(UNKNOWN, result.stderr)
        self.assertFalse(self.state.exists())

    def test_accept_refuses_on_broken_plugin_json(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",), plugin_json="{")
        result = self.accept()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse(self.state.exists())

    def test_accept_refuses_when_marketplace_not_installed(self):
        shutil.rmtree(self.plugins / "marketplaces" / "cursor-plugins")
        result = self.accept()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse(self.state.exists())

    def test_accept_names_newly_accepted_parts(self):
        self.write_state('{"accepted": {"pstack": ["hooks"]}}')
        self.make_version("pstack", "0.15.51", entries=("hooks/", "bin/"))
        result = self.accept()
        self.assertEqual(result.returncode, 0, result.stderr)
        new_lines = [line for line in result.stdout.splitlines() if line.startswith("新しく受け入れた: ")]
        self.assertEqual(new_lines, ["新しく受け入れた: pstack の bin"], result.stdout)

    def test_rejects_unknown_arguments(self):
        self.make_version("pstack", "0.15.51", entries=("hooks/",))
        for args in (("--acept",), ("--accept", "--yes")):
            with self.subTest(args=args):
                result = self.run_hook(args=args)
                self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
                self.assertIn("--accept", result.stderr)
                self.assertFalse(self.state.exists())

    def test_registered_on_startup(self):
        settings = json.loads((REPO_ROOT / "settings.json.template").read_text(encoding="utf-8"))
        groups = [group for group in settings["hooks"].get("SessionStart", [])
                  if any("check-plugin-exec-parts.py" in hook.get("command", "")
                         for hook in group["hooks"])]
        self.assertEqual([group.get("matcher") for group in groups], ["startup"])


if __name__ == "__main__":
    unittest.main()
