#!/usr/bin/env python3
"""Codex の動的モデルルーティング契約を検証する。"""
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROUTING = ROOT / "codex" / "MODEL_ROUTING.md"


class CodexModelRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = ROUTING.read_text(encoding="utf-8")

    def test_astra_is_used_only_in_personal_codex_home(self):
        """Astra を使えない環境があるので、昇格先を CODEX_HOME で分ける。"""
        section = self.text.split('### Solで足りないときの昇格先', 1)[1].split('\n## ', 1)[0]
        self.assertRegex(section, r"\| 個人用[^\n]*`~/\.codex-personal`[^\n]*`gpt-6\.3-astra` \+ `high`")
        self.assertRegex(section, r"\| それ以外[^\n]*`gpt-6\.2-sol` \+ `max`")

    def test_provider_failure_is_fail_closed(self):
        self.assertIn('`model_provider` を変更しない', self.text)
        self.assertIn('fail-closed', self.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
