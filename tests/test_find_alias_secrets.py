"""bin/find-alias-secrets.py が、秘密らしい値を直接書いたエイリアスを、値を出さずに知らせることを確かめる。"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "find-alias-secrets.py"
SECRET = "dummy-value-for-test"


class FindAliasSecretsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)

    def find(self, text, name=".zshrc.local"):
        (self.home / name).write_text(text, encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True,
                                env={**os.environ, "HOME": str(self.home)}, check=True, timeout=10)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_alias_with_literal_secret_is_reported_without_the_value(self):
        token = "sk-" + SECRET
        for text in (
            'alias my-tool="claude --settings \'{\\"env\\":{\\"ANTHROPIC_AUTH_TOKEN\\":\\"' + SECRET + '\\"}}\'"',
            "alias my-tool='claude --settings {\"env\":{\"ANTHROPIC_AUTH_TOKEN\":\"" + SECRET + "\"}}'",
            f"alias my-tool='GITHUB_TOKEN={SECRET} gh api user'",
            f"alias my-tool='deploy --api-key {SECRET}'",
            f"alias my-tool='deploy --password={SECRET}'",
            f"alias my-tool='curl -H \"Authorization: Bearer {SECRET}\" https://example.invalid'",
            f"alias my-tool='deploy {token}'",
            f"[[ -n $CLAUDECODE ]] || alias my-tool='TOKEN={SECRET} deploy'",
            f"alias ll='ls -l' my-tool='TOKEN={SECRET} deploy'",
            f"alias -g my-tool='TOKEN={SECRET}'",
        ):
            with self.subTest(text=text):
                shown = self.find(text + "\n")
                self.assertEqual(len(shown.splitlines()), 1, shown)
                self.assertIn("my-tool", shown)
                self.assertIn("~/.zshrc.local", shown)
                self.assertNotIn(SECRET, shown)

    def test_alias_without_literal_secret_is_not_reported(self):
        for text in (
            "alias ll='ls -l'",
            "alias my-tool='claude --settings ~/.claude/settings.my-tool.json'",
            "alias my-tool='GITHUB_TOKEN=$MY_TOKEN gh api user'",
            'alias my-tool="GITHUB_TOKEN=\\$MY_TOKEN gh api user"',
            "alias my-tool='GITHUB_TOKEN=$(cat ~/.config/my-tool/token) gh api user'",
            "alias my-tool='ssh-add --key ~/.ssh/id_ed25519'",
            "alias my-tool='ANTHROPIC_AUTH_TOKEN=ollama claude'",
            f"# alias my-tool='TOKEN={SECRET} deploy'",
            f"export GITHUB_TOKEN={SECRET}",
            f"export GITHUB_TOKEN={SECRET}\nalias ll='ls -l'",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.find(text + "\n"), "")

    def test_text_outside_the_alias_is_not_shown_as_its_name(self):
        """対にならない引用符があると、次の引用符までの行が1語に見える。その中身を名前として出さない。"""
        other_line = f'curl -H "Authorization: Bearer {SECRET}" https://example.invalid\n'
        for first_line in ("alias k='kubectl' # k8s's shortcut\n", "alias k='kubectl' it's\n"):
            with self.subTest(first_line=first_line):
                shown = self.find(first_line + other_line + "alias my-tool='TOKEN=another-dummy-value deploy'\n")
                self.assertIn("~/.zshrc.local", shown)
                self.assertNotIn(SECRET, shown)
                self.assertNotIn("another-dummy-value", shown)

    def test_alias_after_a_trailing_comment_with_an_apostrophe_is_reported(self):
        shown = self.find(f"alias ll='ls -l' # don't\nalias my-tool='deploy --api-key {SECRET}'\n")
        self.assertIn("エイリアス my-tool ", shown)

    def test_hash_inside_a_word_is_not_a_comment(self):
        shown = self.find(f"alias my-tool='echo \"# a\"; TOKEN={SECRET} deploy' other=a#b\n")
        self.assertIn("エイリアス my-tool ", shown)

    def test_very_long_word_is_searched_in_time(self):
        self.assertEqual(self.find("alias my-tool='" + "x" * 100_000 + "'\n"), "")

    def test_each_startup_file_is_searched(self):
        for name in (".zshenv", ".zprofile", ".zshrc", ".bashrc", ".bash_profile", ".profile"):
            with self.subTest(name=name):
                self.assertIn(f"~/{name}", self.find(f"alias my-tool='TOKEN={SECRET} deploy'\n", name))
                (self.home / name).unlink()

    @unittest.skipIf(os.geteuid() == 0, "root は権限に関係なく読める")
    def test_unreadable_file_is_reported_as_not_checked(self):
        path = self.home / ".zshrc.local"
        path.write_text("alias ll='ls -l'\n", encoding="utf-8")
        path.chmod(0)
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True,
                                env={**os.environ, "HOME": str(self.home)}, check=True)
        self.assertIn("~/.zshrc.local", result.stdout)
        self.assertIn("調べられませんでした", result.stdout)


if __name__ == "__main__":
    unittest.main()
