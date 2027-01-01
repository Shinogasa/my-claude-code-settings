#!/usr/bin/env python3
"""setup.sh の選択子とホスト別配布境界を検証する。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_fixture import git  # noqa: E402
from repository_copy import copy_repository  # noqa: E402
from stub_command import write_stub  # noqa: E402

# setup.sh の refuse_worktree が git -C <repository> の後ろに渡す引数列
GUARD_REV_PARSE = "rev-parse --path-format=absolute --git-dir --git-common-dir"
# SETUP_CHILD_ENV_LOG があれば、スタブは起動されたコマンドと、受け取った環境を書き残す
RECORD_CHILD_ENV = (
    "if [ -n \"${SETUP_CHILD_ENV_LOG:-}\" ]; then "
    "printf -- '--- %s %s\\n' \"${0##*/}\" \"$*\" >> \"$SETUP_CHILD_ENV_LOG\"; env >> \"$SETUP_CHILD_ENV_LOG\"; fi\n"
)


def make_stub_commands(base: Path) -> Path:
    bindir = base / "bin"
    bindir.mkdir(exist_ok=True)
    claude = bindir / "claude"
    write_stub(
        claude,
        RECORD_CHILD_ENV + "printf 'claude %s\\n' \"$*\" >> \"$SETUP_COMMAND_LOG\"\n"
        "if [ \"$1 $2\" = 'plugin list' ]; then printf '%s' \"${CLAUDE_PLUGIN_LIST:-[]}\"; exit 0; fi\n"
        "if [ \"$1 $2\" = 'plugin install' ] && [ \"${CLAUDE_FAIL_PLUGIN:-}\" = \"$3\" ]; then exit 9; fi\n"
        # 再適用の記録（state の保存）だけを失敗させるため、install のついでに state のディレクトリを書き込み禁止にする
        "if [ \"$1 $2\" = 'plugin install' ] && [ -n \"${CLAUDE_LOCK_STATE_ON_INSTALL:-}\" ]; then "
        "chmod 500 \"$HOME/.claude/.my-claude-code-settings\"; fi\n"
        # CLI の実行中に、別のプロセスが壊れた settings.json を保存した状態を作る
        "if [ \"$1 $2\" = 'plugin install' ] && [ -n \"${CLAUDE_BREAK_SETTINGS_ON_INSTALL:-}\" ]; then "
        "printf '{broken' > \"$HOME/.claude/settings.json\"; fi\n"
        # CLI の実行中に、利用者が個人用の設定を編集した状態を作る
        "if [ \"$1 $2\" = 'plugin install' ] && [ -n \"${CLAUDE_EDIT_PERSONAL_ON_INSTALL:-}\" ]; then "
        "printf '{\"mine\": true}\\n' > \"$HOME/.claude/settings.personal.json\"; fi\n"
        "if [ \"$1 $2 $3\" = 'plugin marketplace add' ] && [ \"${CLAUDE_FAIL_MARKETPLACE:-}\" = \"$4\" ]; then exit 9; fi\n"
        # 本物の CLI は、足したマーケットプレイスを user 設定へ自分の形（autoUpdate なし）で書き直す（2026-12-09 に実機で確認）
        "if [ \"$1 $2 $3\" = 'plugin marketplace add' ] && [ -f \"$HOME/.claude/settings.json\" ]; then python3 -c '\n"
        "import json, sys\n"
        "path = sys.argv[1]\n"
        "settings = json.load(open(path))\n"
        "for entry in settings.get(\"extraKnownMarketplaces\", {}).values():\n"
        "    entry.pop(\"autoUpdate\", None)\n"
        "json.dump(settings, open(path, \"w\"))\n"
        "' \"$HOME/.claude/settings.json\"; fi\n"
        # 本物の CLI と同じく、手元に無いマーケットプレイスのプラグインは導入できない。公式は登録済みとみなす
        "if [ \"$1 $2\" = 'plugin install' ]; then case \"${3##*@}\" in\n"
        "  claude-plugins-official) ;;\n"
        "  *) grep -q '^claude plugin marketplace add ' \"$SETUP_COMMAND_LOG\" || exit 9 ;;\n"
        "esac; fi\n"
        "exit 0\n",
    )
    codex = bindir / "codex"
    write_stub(
        codex,
        RECORD_CHILD_ENV + "printf 'codex %s\\n' \"$*\" >> \"$SETUP_COMMAND_LOG\"\n"
        "if [ -n \"${CODEX_PLUGIN_LIST:-}\" ]; then printf '%s' \"$CODEX_PLUGIN_LIST\"; "
        "else printf '%s' '{\"installed\":[]}'; fi\n",
    )
    ssh_add = bindir / "ssh-add"
    write_stub(ssh_add, "exit 0\n")
    git = bindir / "git"
    write_stub(
        git,
        RECORD_CHILD_ENV +
        # worktreeの判定（読み取りだけ）は、ガードが渡す引数列と完全に一致するときだけ別のログに分ける。
        # SETUP_REAL_GITがあれば本物のgitに渡し、無ければGitの作業ツリーでないときと同じ128を返す。
        # 一致しないrev-parseは、ほかのgit操作と同じくコマンドログに残る
        f"if [ \"$*\" = \"-C $SETUP_SUBMODULE_REPOSITORY {GUARD_REV_PARSE}\" ]; then\n"
        "  printf '%s\\n' \"$*\" >> \"$SETUP_GUARD_LOG\"\n"
        "  if [ -n \"${SETUP_REAL_GIT:-}\" ]; then exec \"$SETUP_REAL_GIT\" \"$@\"; fi\n"
        "  exit 128\n"
        "fi\n"
        "printf '%s\\n' \"$*\" >> \"$SETUP_COMMAND_LOG\"\n"
        "if [ \"${SETUP_GIT_EXIT:-0}\" != 0 ]; then exit \"$SETUP_GIT_EXIT\"; fi\n"
        # submodule初期化の代わりに、skills/ のsymlinkが指す先（submodule内のスキル）も作る
        "if [ \"$*\" = \"-C $SETUP_SUBMODULE_REPOSITORY submodule update --init --recursive\" ]; then mkdir -p \"$SETUP_SUBMODULE_ROOT/codex-cli-best-practice\"; for l in \"$SETUP_SUBMODULE_ROOT\"/skills/*; do if [ -L \"$l\" ] && [ ! -e \"$l\" ]; then mkdir -p \"$SETUP_SUBMODULE_ROOT/skills/$(readlink \"$l\")\" && : > \"$l/SKILL.md\"; fi; done; fi\n"
        "exit 0\n",
    )
    return bindir


def run_setup(repository: Path, home: Path, *args: str, extra_env=None) -> subprocess.CompletedProcess[str]:
    bindir = make_stub_commands(home.parent)
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    env["SETUP_COMMAND_LOG"] = str(home.parent / "commands.log")
    env["SETUP_GUARD_LOG"] = str(home.parent / "guard.log")
    env["SETUP_SUBMODULE_REPOSITORY"] = str(repository)
    env["SETUP_SUBMODULE_ROOT"] = str(repository)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(repository / "setup.sh"), *args],
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


class SetupCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        # macOSのtempfileは`/var`を返すが、`/var`は`/private/var`へのsymlink。
        # setup対象HOMEの安全検査が中間symlinkを正しく拒否するため、fixtureは実体パスで作る。
        self.base = Path(self.temporary.name).resolve()
        self.repository = copy_repository(self.base)
        self.home = self.base / "home"
        self.home.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def make_worktree_repository(self) -> Path:
        main = self.base / "main-repository"
        main.mkdir()
        git(main, "init", "-q")
        git(main, "-c", "user.name=test", "-c", "user.email=test@example.invalid",
            "commit", "-q", "--allow-empty", "-m", "init")
        worktree = self.base / "worktree-repository"
        git(main, "worktree", "add", "-q", "--detach", str(worktree))
        for entry in self.repository.iterdir():
            shutil.move(str(entry), worktree / entry.name)
        return worktree

    def assert_stopped_before_any_change(self):
        # ガードより前に、配布もコマンドの実行も起きていない
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertFalse((self.base / "commands.log").exists())

    def test_refuses_to_run_in_worktree(self):
        worktree = self.make_worktree_repository()
        # ほかの前提検査で止まらないようにし、止まる理由をworktreeの判定だけにする
        (self.home / ".claude").mkdir()
        result = run_setup(worktree, self.home, "--claude",
                           extra_env={"SETUP_REAL_GIT": shutil.which("git")})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("worktree", result.stderr)
        self.assert_stopped_before_any_change()

    def test_refuses_worktree_even_with_git_dir_env(self):
        worktree = self.make_worktree_repository()
        (self.home / ".claude").mkdir()
        main_git_dir = str(self.base / "main-repository" / ".git")
        result = run_setup(worktree, self.home, "--claude",
                           extra_env={"SETUP_REAL_GIT": shutil.which("git"),
                                      "GIT_DIR": main_git_dir, "GIT_COMMON_DIR": main_git_dir})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("worktree", result.stderr)
        self.assert_stopped_before_any_change()

    def test_usage_is_shown_in_worktree(self):
        # 使い方の表示は何も変更しないので、worktreeでも止めない
        worktree = self.make_worktree_repository()
        result = run_setup(worktree, self.home, "--help",
                           extra_env={"SETUP_REAL_GIT": shutil.which("git")})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Usage:", result.stderr)
        self.assertNotIn("worktree", result.stderr)

    def test_stops_when_worktree_check_fails(self):
        # .git があるのに判定できない（古いgit、safe.directory違反など）。stubのrev-parseは128を返す
        git(self.repository, "init", "-q")
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("判定できません", result.stderr)
        self.assert_stopped_before_any_change()

    def test_main_working_tree_passes_guard(self):
        git(self.repository, "init", "-q")
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude",
                           extra_env={"SETUP_REAL_GIT": shutil.which("git")})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("worktree", result.stderr)
        # 判定がrev-parseまで進んだ（.git が無いとみなして素通りしたのではない）
        guard_log = (self.base / "guard.log").read_text(encoding="utf-8")
        self.assertEqual(guard_log, f"-C {self.repository} {GUARD_REV_PARSE}\n")

    def test_selector_is_required_without_mutating_home(self):
        result = run_setup(self.repository, self.home)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Usage:", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_fixture_excludes_submodule_contents(self):
        self.assertTrue((self.repository / "setup.sh").is_file())
        self.assertFalse((self.repository / "codex-cli-best-practice").exists())

    def test_unknown_or_multiple_selectors_fail_before_mutation(self):
        for arguments in (("--unknown",), ("--claude", "--codex")):
            with self.subTest(arguments=arguments):
                result = run_setup(self.repository, self.home, *arguments)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Usage:", result.stderr)
                self.assertEqual(list(self.home.iterdir()), [])

    def test_claude_installs_only_claude_assets(self):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertTrue((self.home / ".claude" / "skills" / "learning-mode").is_symlink())
        self.assertFalse((self.home / ".codex" / "AGENTS.md").exists())
        self.assertFalse((self.home / ".agents").exists())

    def test_codex_installs_only_codex_and_agent_skill_assets(self):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".codex" / "AGENTS.md").is_symlink())
        self.assertTrue((self.home / ".agents" / "skills" / "learning-mode").is_symlink())
        self.assertTrue((self.home / ".agents" / "skills" / "codex-cli-best-practice").is_symlink())
        self.assertFalse((self.home / ".codex" / "prompts").exists())
        self.assertFalse((self.home / ".claude" / "CLAUDE.md").exists())

    def test_codex_setup_completes_without_claude_directory(self):
        # Codexだけを入れたマシンでは ~/.claude が無い。
        (self.home / ".codex").mkdir()
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / ".claude").exists())
        self.assertTrue((self.home / ".codex" / "AGENTS.md").is_symlink())
        self.assertTrue((self.home / ".codex" / "bin").is_symlink())
        self.assertTrue((self.home / ".codex" / "hooks").is_symlink())

    def test_codex_links_same_shared_assets_into_personal_home(self):
        # ADR 0026: 個人用の CODEX_HOME にも、会社用と同じ共有資産を配る
        company = self.home / ".codex"
        personal = self.home / ".codex-personal"
        company.mkdir()
        personal.mkdir()
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)

        def shared_links(root):
            return {p.name: os.readlink(p) for p in root.iterdir() if p.is_symlink()}

        self.assertIn("AGENTS.md", shared_links(personal))
        self.assertEqual(shared_links(personal), shared_links(company))
        self.assertEqual((company / "AGENTS.md").resolve(), self.repository / "codex" / "AGENTS.md")

    def test_codex_migrates_legacy_agents_links_in_both_homes(self):
        homes = [self.home / ".codex", self.home / ".codex-personal"]
        old_source = self.repository / "CLAUDE.md"
        new_source = self.repository / "codex" / "AGENTS.md"
        for home in homes:
            home.mkdir()
            (home / "AGENTS.md").symlink_to(old_source)

        preview = run_setup(self.repository, self.home, "--codex", "--dry-run")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        guidance_preview = [line for line in preview.stdout.splitlines() if "/AGENTS.md source=" in line]
        self.assertEqual(len(guidance_preview), 2)
        for host, home in zip(("codex", "codex-personal"), homes):
            self.assertIn(
                f"migrate: host={host} destination={home / 'AGENTS.md'} source={new_source}",
                guidance_preview,
            )
        for home in homes:
            self.assertEqual((home / "AGENTS.md").resolve(), old_source)

        migrated = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(migrated.returncode, 0, migrated.stderr)
        for home in homes:
            self.assertEqual((home / "AGENTS.md").resolve(), new_source)

        repeated = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(repeated.returncode, 0, repeated.stderr)

    def test_codex_preserves_other_conflicts_when_legacy_agents_are_present(self):
        company = self.home / ".codex"
        personal = self.home / ".codex-personal"
        company.mkdir()
        personal.mkdir()
        old_source = self.repository / "CLAUDE.md"
        (company / "AGENTS.md").symlink_to(old_source)
        (personal / "AGENTS.md").write_text("個人用の指示\n", encoding="utf-8")

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual((company / "AGENTS.md").readlink(), old_source)
        self.assertEqual((personal / "AGENTS.md").read_text(encoding="utf-8"), "個人用の指示\n")
        self.assertFalse((personal / "backups").exists())

    def test_codex_dry_run_only_migrates_exact_legacy_agents_link(self):
        company = self.home / ".codex"
        company.mkdir()
        guidance = company / "AGENTS.md"
        custom_source = self.repository / "CLAUDE.md\n"
        custom_source.write_text("独自の指示\n", encoding="utf-8")
        guidance.symlink_to(custom_source)

        preview = run_setup(self.repository, self.home, "--codex", "--dry-run")

        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn(f"conflict: host=codex destination={guidance} ", preview.stdout)
        self.assertEqual(guidance.readlink(), custom_source)

    def test_codex_legacy_agents_rename_failure_keeps_readable_guidance(self):
        company = self.home / ".codex"
        company.mkdir()
        guidance = company / "AGENTS.md"
        old_source = self.repository / "CLAUDE.md"
        guidance.symlink_to(old_source)
        old_text = guidance.read_text(encoding="utf-8")
        (self.base / "sitecustomize.py").write_text(
            "import ctypes\n"
            "import errno\n"
            "real_cdll = ctypes.CDLL\n"
            "def deny_swap(*args):\n"
            "    ctypes.set_errno(errno.EACCES)\n"
            "    return -1\n"
            "def load_library(name, *args, **kwargs):\n"
            "    library = real_cdll(name, *args, **kwargs)\n"
            "    if name is None and kwargs.get('use_errno'):\n"
            "        library.renamex_np = deny_swap\n"
            "        library.renameat2 = deny_swap\n"
            "    return library\n"
            "ctypes.CDLL = load_library\n",
            encoding="utf-8",
        )
        failed = run_setup(
            self.repository, self.home, "--codex",
            extra_env={"PYTHONPATH": str(self.base)},
        )
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertIn("旧 AGENTS.md の移行に失敗", failed.stderr)
        self.assertEqual(guidance.read_text(encoding="utf-8"), old_text)

        retried = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertEqual(guidance.readlink(), self.repository / "codex" / "AGENTS.md")

    def test_codex_legacy_agents_preserves_concurrent_save(self):
        company = self.home / ".codex"
        company.mkdir()
        guidance = company / "AGENTS.md"
        guidance.symlink_to(self.repository / "CLAUDE.md")
        (self.base / "sitecustomize.py").write_text(
            "import os\n"
            "from pathlib import Path\n"
            "real_readlink = os.readlink\n"
            "def read_before_concurrent_save(path, *args, **kwargs):\n"
            "    target = real_readlink(path, *args, **kwargs)\n"
            "    guidance = Path(os.environ['TEST_GUIDANCE_PATH'])\n"
            "    if Path(path) == guidance and list(guidance.parent.glob('.AGENTS.md.setup-*')):\n"
            "        saved = guidance.with_suffix('.saved')\n"
            "        saved.write_text('custom guidance\\n', encoding='utf-8')\n"
            "        os.replace(saved, guidance)\n"
            "    return target\n"
            "os.readlink = read_before_concurrent_save\n",
            encoding="utf-8",
        )
        result = run_setup(
            self.repository, self.home, "--codex",
            extra_env={"PYTHONPATH": str(self.base), "TEST_GUIDANCE_PATH": str(guidance)},
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        preserved, = company.glob(".AGENTS.md.setup-*/AGENTS.md")
        self.assertIn(str(preserved), result.stderr)
        self.assertEqual(preserved.read_text(encoding="utf-8"), "custom guidance\n")
        self.assertTrue(guidance.is_file())

    def test_codex_no_longer_generates_personal_profile(self):
        # ADR 0026: 個人用は CODEX_HOME を分けるので、会社用に重ねるプロファイルは作らない
        (self.home / ".codex").mkdir()
        config = self.home / ".codex" / "config.toml"
        config.write_text('[mcp_servers.a]\nurl = "https://a.example"\n')
        config.chmod(0o600)
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / ".codex" / "personal.config.toml").exists())

    def test_codex_keeps_old_personal_profile_and_tells_to_move_it(self):
        # 既存のプロファイルは消さずに残し、退避を案内する
        (self.home / ".codex").mkdir()
        old = self.home / ".codex" / "personal.config.toml"
        old.write_text('model_provider = "openai"\n')
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(old.read_text(), 'model_provider = "openai"\n')
        self.assertIn("personal.config.toml", result.stdout + result.stderr)

    def test_codex_skips_personal_home_when_missing(self):
        # 会社用だけのマシンでは個人用を作らず、配らなかったことを通知する
        (self.home / ".codex").mkdir()
        result = run_setup(self.repository, self.home, "--codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / ".codex-personal").exists())
        self.assertIn(".codex-personal", result.stdout + result.stderr)

    def test_rerun_removes_only_repository_skill_links_missing_from_manifest(self):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        self.assertEqual(run_setup(self.repository, self.home, "--all").returncode, 0)
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        claude_skills = self.home / ".claude" / "skills"
        agent_skills = self.home / ".agents" / "skills"
        # manifest から外した skill のリンク（リンク先が消えて壊れている）
        for skills in (claude_skills, agent_skills):
            (skills / "removed-skill").symlink_to(self.repository / "skills" / "removed-skill")
        # 利用者が別の場所から張ったリンクは残す
        (claude_skills / "user-skill").symlink_to(elsewhere)
        (claude_skills / "find-skills").symlink_to(agent_skills / "learning-mode")

        result = run_setup(self.repository, self.home, "--all")

        self.assertEqual(result.returncode, 0, result.stderr)
        for skills in (claude_skills, agent_skills):
            with self.subTest(skills=skills):
                self.assertFalse((skills / "removed-skill").is_symlink())
                self.assertTrue((skills / "learning-mode").is_symlink())
        self.assertTrue((claude_skills / "user-skill").is_symlink())
        self.assertTrue((claude_skills / "find-skills").is_symlink())

    def test_both_profiles_carry_explicit_markers(self):
        # 個人プロファイルで起動したセッションから claude -p を起動するとき、目印で --settings を付け分ける
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        personal = json.loads((self.home / ".claude" / "settings.personal.json").read_text(encoding="utf-8"))
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(personal["env"]["CLAUDE_PROFILE"], "personal")
        # 既定のプロファイルにも明示の目印を置く。引き継いだ personal を上書きし、目印の脱落も検出できるようにする
        self.assertEqual(settings["env"]["CLAUDE_PROFILE"], "default")

    def test_personal_overlay_carries_non_env_keys_from_env_template(self):
        # 個人プロファイルだけの設定（modelPicker など）は env.json.template に書き、overlay へそのまま通す。
        # コンテナ側の生成（cw-workspace-local の claude_snapshot.py）と同じ扱いにそろえる
        (self.home / ".claude").mkdir()
        template_path = self.repository / "env.json.template"
        template = json.loads(template_path.read_text(encoding="utf-8"))
        template["modelPicker"] = {"options": []}
        template_path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        personal = json.loads((self.home / ".claude" / "settings.personal.json").read_text(encoding="utf-8"))
        self.assertEqual(personal["modelPicker"], {"options": []})
        # env は今までどおり setup.sh が組み立てる（テンプレートの ${...} をそのまま写さない）
        self.assertEqual(personal["env"]["CLAUDE_PROFILE"], "personal")
        self.assertEqual(personal["env"]["ANTHROPIC_BASE_URL"], "")

    def test_secret_reads_are_denied_without_dropping_existing_permissions(self):
        # テンプレートの permissions で、利用者が足した defaultMode や allow・deny を上書きしない
        (self.home / ".claude").mkdir()
        existing = {"permissions": {"defaultMode": "auto", "allow": ["Bash(ls)"], "deny": ["Bash(curl *)"]}}
        (self.home / ".claude" / "settings.json").write_text(json.dumps(existing), encoding="utf-8")
        # 手で書き換えた settings.json は衝突になるので、--replace-conflicts で取り込む（退避したうえで中身を引き継ぐ）
        for _ in range(2):  # 2回目で拒否のルールが重複しないことも確かめる
            result = run_setup(self.repository, self.home, "--claude", "--replace-conflicts")
            self.assertEqual(result.returncode, 0, result.stderr)
        permissions = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
        self.assertEqual(permissions["defaultMode"], "auto")
        self.assertIn("Bash(ls)", permissions["allow"])
        for rule in ("Bash(curl *)", "Read(~/.ssh/**)", "Read(~/.aws/credentials)", "Read(//**/.env)",
                     "Read(//**/*.tfstate)", "Read(//**/.env.local)", "Read(//**/.envrc)",
                     "Read(~/.git-credentials)", "Read(~/.zsh_history)", "Read(~/.claude.json)"):
            with self.subTest(rule=rule):
                self.assertEqual(permissions["deny"].count(rule), 1)

    def _drop_from_template(self, key):
        template_path = self.repository / "settings.json.template"
        template = json.loads(template_path.read_text(encoding="utf-8"))
        template.pop(key)
        template_path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def test_key_removed_from_template_is_removed_from_settings(self):
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self._drop_from_template("theme")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("theme", settings)
        # 実際に消したキーも知らせる
        self.assertIn("theme", result.stderr)

    def test_key_removed_from_template_keeps_value_changed_after_apply(self):
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings_path = self.home / ".claude" / "settings.json"
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings["theme"] = "user-chosen"
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
        self._drop_from_template("theme")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertEqual(settings["theme"], "user-chosen")
        self.assertIn("theme", result.stderr)
        # 基準を記録し直すので、同じキーの通知は次の1回だけで止まる
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("の theme は", result.stderr)

    def test_rerun_keeps_keys_claude_code_wrote_after_apply(self):
        # Claude Code は setup の後も settings.json に書く（出力スタイル、/plugin marketplace add など）
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings_path = self.home / ".claude" / "settings.json"
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings["outputStyle"] = "Learning"
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("conflict:", result.stderr)
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertEqual(settings["outputStyle"], "Learning")

    def test_rerun_backs_up_settings_changed_after_apply(self):
        # テンプレートのキー（hooks など）に足した中身や、壊れた JSON は置き換えで消えるので、写しを残す
        for written in ('{"hooks": {"Stop": []}, "mine": true}', "{broken"):
            with self.subTest(written=written):
                home = self.base / f"home-{len(written)}"
                (home / ".claude").mkdir(parents=True)
                result = run_setup(self.repository, home, "--claude")
                self.assertEqual(result.returncode, 0, result.stderr)
                (home / ".claude" / "settings.json").write_text(written, encoding="utf-8")
                result = run_setup(self.repository, home, "--claude")
                self.assertEqual(result.returncode, 0, result.stderr)
                backups = list((home / ".claude" / "backups").glob("*/settings.json"))
                self.assertEqual([path.read_text(encoding="utf-8") for path in backups], [written])
                self.assertIn(str(backups[0]), result.stderr)

    def test_rerun_without_changes_keeps_no_backup(self):
        (self.home / ".claude").mkdir()
        for _ in range(2):
            result = run_setup(self.repository, self.home, "--claude")
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list((self.home / ".claude").glob("backups/*/settings.json")), [])

    def test_rerun_stops_when_personal_settings_were_edited(self):
        # 個人用は毎回テンプレートから作り直すので、編集を黙って消さないよう衝突として止める
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        personal_path = self.home / ".claude" / "settings.personal.json"
        personal = json.loads(personal_path.read_text(encoding="utf-8"))
        personal["mine"] = True
        personal_path.write_text(json.dumps(personal), encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conflict: host=claude destination=" + str(personal_path), result.stderr)
        self.assertTrue(json.loads(personal_path.read_text(encoding="utf-8"))["mine"])

    def test_settings_declare_repository_as_mod_marketplace(self):
        # mod のマーケットプレイスは、このリポジトリのフォルダそのもの（ADR 0059）
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(
            settings["extraKnownMarketplaces"]["my-claude-code-settings"],
            {"source": {"source": "directory", "path": str(self.repository)}},
        )

    def test_settings_allow_reading_rules_through_link_and_real_path(self):
        # acceptEdits では作業フォルダの外を読むのに許可が要る。symlink は、リンクと実体の両方が許可に当たらないと通らない
        (self.home / ".claude").mkdir()
        wanted = ["Read(~/.claude/rules/**/*.md)", f"Read(/{self.repository}/rules/**/*.md)"]
        path = self.home / ".claude" / "settings.json"
        path.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}}), encoding="utf-8")
        for _ in range(2):  # 2回流しても増えない
            result = run_setup(self.repository, self.home, "--claude", "--replace-conflicts")
            self.assertEqual(result.returncode, 0, result.stderr)
            allow = json.loads(path.read_text(encoding="utf-8"))["permissions"]["allow"]
            self.assertEqual(allow, ["Bash(ls)", *wanted])

    def test_settings_allow_real_rules_path_when_run_through_link(self):
        (self.home / ".claude").mkdir()
        link = self.home.parent / "repository-link"
        link.symlink_to(self.repository)
        result = run_setup(link, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIn(f"Read(/{self.repository}/rules/**/*.md)", settings["permissions"]["allow"])

    def test_profiles_pin_codex_home_for_child_codex(self):
        # 個人プロファイルのセッションから素の codex を起動しても、個人用の CODEX_HOME で動くようにする（ADR 0036）
        (self.home / ".claude").mkdir()
        # setup.sh を個人プロファイルのセッションから実行しても、引き継いだ CODEX_HOME ではなく HOME から決める
        result = run_setup(self.repository, self.home, "--claude", extra_env={"CODEX_HOME": "/inherited/codex"})
        self.assertEqual(result.returncode, 0, result.stderr)
        personal = json.loads((self.home / ".claude" / "settings.personal.json").read_text(encoding="utf-8"))
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        # 設定ファイルの env は ~ を展開しないので、絶対パスで書く
        self.assertEqual(personal["env"]["CODEX_HOME"], str(self.home / ".codex-personal"))
        # 既定のプロファイルにも置き、紛れ込んだ個人用の値を会社用へ戻す
        self.assertEqual(settings["env"]["CODEX_HOME"], str(self.home / ".codex"))

    def test_env_file_values_reach_settings_but_not_child_commands(self):
        self.assert_env_file_values_stay_out_of_stubbed_commands({})

    def test_env_file_values_stay_out_even_if_caller_exports_setup_env_json(self):
        self.assert_env_file_values_stay_out_of_stubbed_commands({"SETUP_ENV_JSON": "{}"})

    def assert_env_file_values_stay_out_of_stubbed_commands(self, caller_env):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        token = "token-must-not-reach-child-commands"
        (self.repository / ".env").write_text(
            f"ANTHROPIC_AUTH_TOKEN={token}\n"
            "ANTHROPIC_BASE_URL=https://example.invalid\n"
            "ANTHROPIC_MODEL=test\n"
            "CLAUDE_CODE_SUBAGENT_MODEL=sub\n"
            "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1\n",
            encoding="utf-8",
        )
        child_env_log = self.base / "child-env.log"

        result = run_setup(
            self.repository, self.home, "--all", extra_env={**caller_env, "SETUP_CHILD_ENV_LOG": str(child_env_log)}
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        # plugin の導入の後に settings.json を当て直すので、最後に残る settings.json は2回目の生成の結果
        self.assertIn("claude plugin install ", (self.home.parent / "commands.log").read_text(encoding="utf-8"))
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["env"]["ANTHROPIC_AUTH_TOKEN"], token)
        # 記録が空なら何も見ていないことになるので、3つのスタブが起動されたことを先に確かめる。
        # 記録には親の環境（実行した人の秘密情報を含みうる）も入るので、失敗しても全文を出さない
        child_env = child_env_log.read_text(encoding="utf-8")
        for command in ("--- claude plugin install ", "--- git ", "--- codex "):
            with self.subTest(command=command):
                self.assertTrue(command in child_env, f"{command.strip()} が起動されていない")
        self.assertFalse(token in child_env, "子プロセスの環境に .env の値が入っている")

    def run_claude_setup_with_personal_home(self, prepare):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        prepare(self.home / ".codex-personal")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        personal = json.loads((self.home / ".claude" / "settings.personal.json").read_text(encoding="utf-8"))
        return result.stdout + result.stderr, personal["env"]["CODEX_HOME"]

    def test_warns_when_personal_codex_home_is_missing(self):
        output, codex_home = self.run_claude_setup_with_personal_home(lambda path: None)
        self.assertIn("CODEX_HOME", output)
        self.assertIn("見つかりません", output)
        # 無い場所を指したままにする。子の codex はエラーで止まり、会社用へ黙って落ちない
        self.assertEqual(codex_home, str(self.home / ".codex-personal"))

    def test_warns_when_personal_codex_home_is_not_private(self):
        output, codex_home = self.run_claude_setup_with_personal_home(lambda path: path.mkdir(mode=0o755))
        self.assertIn("CODEX_HOME", output)
        self.assertIn("700", output)
        self.assertEqual(codex_home, str(self.home / ".codex-personal"))

    def test_warns_when_personal_codex_home_is_company_home(self):
        output, codex_home = self.run_claude_setup_with_personal_home(lambda path: path.symlink_to(self.home / ".codex"))
        self.assertIn("CODEX_HOME", output)
        self.assertIn("会社用", output)
        # 会社用の実体を指すなら、存在しない番兵を書いて子の codex を止める（fail-closed）
        self.assertNotEqual(codex_home, str(self.home / ".codex-personal"))
        self.assertFalse(Path(codex_home).exists())

    def test_no_codex_home_warning_for_private_personal_home(self):
        output, codex_home = self.run_claude_setup_with_personal_home(lambda path: path.mkdir(mode=0o700))
        self.assertNotIn("CODEX_HOME", output)
        self.assertEqual(codex_home, str(self.home / ".codex-personal"))

    def test_warns_about_alias_with_literal_secret_without_failing(self):
        (self.home / ".claude").mkdir()
        (self.home / ".zshrc.local").write_text("alias my-tool='TOKEN=dummy-value-for-test deploy'\n", encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stderr, r"注意: .*my-tool")
        self.assertNotIn("dummy-value-for-test", result.stdout + result.stderr)

    def test_says_so_when_aliases_cannot_be_checked(self):
        (self.home / ".claude").mkdir()
        (self.repository / "bin" / "find-alias-secrets.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stderr, r"注意: .*エイリアス.*調べられませんでした")

    def test_learning_mode_skill_is_linked_and_code_learning_is_gone(self):
        # コード学習のskillとruleは ADR 0073 で退役した。学習モードのskillだけを両ホストへ配る
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--all")

        self.assertEqual(result.returncode, 0, result.stderr)
        source = (self.repository / "skills" / "learning-mode").resolve()
        for root in (self.home / ".claude" / "skills", self.home / ".agents" / "skills"):
            with self.subTest(root=root):
                self.assertTrue((root / "learning-mode").is_symlink())
                self.assertEqual((root / "learning-mode").resolve(), source)
                self.assertFalse((root / "code-learning").exists())
        for rules in (self.home / ".claude" / "rules", self.home / ".codex" / "rules"):
            with self.subTest(rules=rules):
                self.assertFalse((rules / "code-learning.md").exists())

    def test_learning_store_is_distributed_without_initializing(self):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--all")

        self.assertEqual(result.returncode, 0, result.stderr)
        source = (self.repository / "bin" / "learning-store.py").resolve()
        self.assertEqual(
            (self.home / ".claude/bin/learning-store.py").resolve(),
            source,
        )
        self.assertEqual(
            (self.home / ".codex/bin/learning-store.py").resolve(),
            source,
        )
        self.assertFalse(
            (self.home / ".config/agent-learning/config.json").exists()
        )
        self.assertFalse((self.repository / ".learning-store.json").exists())

    def test_creates_default_persona_when_missing(self):
        # 新しくcloneした環境では、追跡しない rules/persona.md が無い
        active = self.repository / "rules" / "persona.md"
        active.unlink(missing_ok=True)
        (self.home / ".claude").mkdir()

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(active.is_symlink())
        self.assertEqual(
            active.read_bytes(),
            (self.repository / "personas" / "casual.md").read_bytes(),
        )

    def test_keeps_the_chosen_persona(self):
        active = self.repository / "rules" / "persona.md"
        active.write_bytes((self.repository / "personas" / "polite.md").read_bytes())
        (self.home / ".claude").mkdir()

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            active.read_bytes(),
            (self.repository / "personas" / "polite.md").read_bytes(),
        )

    def test_codex_installs_global_rtk_instructions(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        installed = self.home / ".codex" / "RTK.md"
        self.assertTrue(installed.is_symlink())
        self.assertEqual(
            installed.resolve(),
            (self.repository / "codex" / "RTK.md").resolve(),
        )

    def test_codex_installs_model_routing_instructions(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        installed = self.home / ".codex" / "MODEL_ROUTING.md"
        self.assertTrue(installed.is_symlink())
        self.assertEqual(
            installed.resolve(),
            (self.repository / "codex" / "MODEL_ROUTING.md").resolve(),
        )

    def test_codex_installs_runnable_handoff_validator_at_agent_path(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        installed = self.home / ".codex" / "bin" / "validate-codex-handoff.py"
        self.assertTrue(installed.is_file())
        self.assertEqual(
            installed.resolve(),
            (self.repository / "bin" / "validate-codex-handoff.py").resolve(),
        )
        help_result = subprocess.run(
            ["python3", str(installed), "--help"],
            cwd=self.repository,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("モデル間handoff", help_result.stdout)

    def test_codex_installs_model_switch_cli_and_hook(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        for source, installed in (
            ("bin/codex-model-switch.py", ".codex/bin/codex-model-switch.py"),
            ("bin/codex_model_switch.py", ".codex/bin/codex_model_switch.py"),
            ("hooks/codex-model-switch-hook.py", ".codex/hooks/codex-model-switch-hook.py"),
        ):
            with self.subTest(source=source):
                self.assertEqual(
                    (self.home / installed).resolve(),
                    (self.repository / source).resolve(),
                )

    def test_codex_setup_configures_default_subagent_pair(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.home / ".codex" / "config.toml").open("rb") as config_file:
            agents = tomllib.load(config_file)["agents"]
        self.assertEqual(agents["default_subagent_model"], "gpt-6-luna")
        self.assertEqual(agents["default_subagent_reasoning_effort"], "medium")

    def test_codex_setup_reports_signing_skip_without_config(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SSH署名設定をスキップ", result.stderr)

    def test_codex_setup_audits_without_mutating_plugin_state(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertIn("codex plugin list --json", commands)
        self.assertNotIn("codex plugin add", commands)
        self.assertNotIn("codex plugin remove", commands)

    def test_codex_policy_violation_is_reported_apart_from_failures(self):
        (self.home / ".codex").mkdir()
        installed = (
            '{"installed":[{"pluginId":"security-guidance@claude-plugins-official",'
            '"marketplaceName":"claude-plugins-official","enabled":true}]}'
        )

        result = run_setup(self.repository, self.home, "--codex", extra_env={"CODEX_PLUGIN_LIST": installed})

        self.assertEqual(result.returncode, 1)
        self.assertIn("Codex plugin policy violations:", result.stderr)
        self.assertIn("security-guidance@claude-plugins-official", result.stderr)
        self.assertNotIn("setup completed with failures", result.stderr)

    def test_codex_audit_error_is_reported_as_failure(self):
        (self.home / ".codex").mkdir()

        result = run_setup(self.repository, self.home, "--codex", extra_env={"CODEX_PLUGIN_LIST": "not json"})

        self.assertEqual(result.returncode, 1)
        self.assertIn("setup completed with failures", result.stderr)
        self.assertIn("operation=audit", result.stderr)

    def test_codex_setup_preserves_config_when_bitwarden_agent_is_unavailable(self):
        (self.home / ".codex").mkdir()
        config = self.home / ".codex" / "config.toml"
        original = (
            'model = "gpt-test"\n'
            '[private]\n'
            'token = "must-stay-local"\n'
            '[shell_environment_policy.set]\n'
            'SSH_AUTH_SOCK = "/tmp/old-agent.sock"\n'
        )
        config.write_text(original, encoding="utf-8")
        config.chmod(0o600)

        result = run_setup(self.repository, self.home, "--codex")

        self.assertEqual(result.returncode, 0, result.stderr)
        updated = config.read_text(encoding="utf-8")
        self.assertIn('token = "must-stay-local"', updated)
        self.assertIn('SSH_AUTH_SOCK = "/tmp/old-agent.sock"', updated)
        parsed = tomllib.loads(updated)
        self.assertEqual(parsed["model"], "gpt-test")
        self.assertEqual(parsed["private"]["token"], "must-stay-local")
        self.assertEqual(parsed["agents"]["default_subagent_model"], "gpt-6-luna")
        self.assertEqual(
            parsed["agents"]["default_subagent_reasoning_effort"],
            "medium",
        )
        self.assertIn("agentの鍵を確認できない", result.stderr)

    def test_codex_setup_preserves_metadata_when_signing_update_succeeds(self):
        xattr = shutil.which("xattr")
        chmod = shutil.which("chmod")
        ls = shutil.which("ls")
        if sys.platform != "darwin" or None in {xattr, chmod, ls}:
            self.skipTest("macOSのsetup metadata保持検査ではない")
        codex_dir = self.home / ".codex"
        codex_dir.mkdir()
        config = codex_dir / "config.toml"
        config.write_text(
            'model = "gpt-test"\n'
            '[private]\n'
            'token = "must-stay-local"\n',
            encoding="utf-8",
        )
        config.chmod(0o600)
        subprocess.run(
            [xattr, "-w", "com.example.codex-setup-test", "preserve-me", config],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [chmod, "+a", "everyone deny write", config],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        socket_path = (
            self.home
            / "Library/Containers/com.bitwarden.desktop/Data/.bitwarden-ssh-agent.sock"
        )
        socket_path.parent.mkdir(parents=True)
        host_socket = Path(os.environ.get("SSH_AUTH_SOCK", ""))
        if not host_socket.is_absolute() or not host_socket.is_socket():
            self.skipTest("実socketが無いためsetup成功分岐を検証できない")
        try:
            socket_path.symlink_to(host_socket)
            result = run_setup(self.repository, self.home, "--codex")
        finally:
            socket_path.unlink(missing_ok=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = tomllib.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(parsed["private"]["token"], "must-stay-local")
        self.assertEqual(
            parsed["shell_environment_policy"]["set"]["SSH_AUTH_SOCK"],
            str(socket_path),
        )
        self.assertEqual(parsed["agents"]["default_subagent_model"], "gpt-6-luna")
        attribute = subprocess.run(
            [xattr, "-p", "com.example.codex-setup-test", config],
            check=True,
            capture_output=True,
            text=True,
        )
        acl = subprocess.run(
            [ls, "-le", config],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(attribute.stdout.rstrip("\n"), "preserve-me")
        self.assertIn("deny write", acl.stdout)

    def test_all_requires_both_host_directories_before_any_mutation(self):
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--all")
        self.assertEqual(result.returncode, 1)
        self.assertIn(".codex", result.stderr)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertFalse((self.home / ".agents").exists())

    def test_invalid_template_or_env_stops_before_home_apply(self):
        (self.home / ".claude").mkdir()
        template = self.repository / "settings.json.template"
        template.write_text("{broken", encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertFalse((self.home.parent / "commands.log").exists())

        template.write_text((ROOT / "settings.json.template").read_text(encoding="utf-8"), encoding="utf-8")
        (self.repository / ".env").write_text("ANTHROPIC_AUTH_TOKEN=your-token-here\n", encoding="utf-8")
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])

    def test_invalid_enabled_plugins_stops_before_home_apply(self):
        (self.home / ".claude").mkdir()
        template = self.repository / "settings.json.template"
        document = json.loads(template.read_text(encoding="utf-8"))
        document["enabledPlugins"] = []
        template.write_text(json.dumps(document), encoding="utf-8")

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertFalse((self.home.parent / "commands.log").exists())

    def test_invalid_settings_env_stops_before_home_apply(self):
        (self.home / ".claude").mkdir()
        template = self.repository / "settings.json.template"
        document = json.loads(template.read_text(encoding="utf-8"))
        document["env"] = []
        template.write_text(json.dumps(document), encoding="utf-8")
        (self.repository / ".env").write_text(
            "ANTHROPIC_AUTH_TOKEN=token\n"
            "ANTHROPIC_BASE_URL=https://example.invalid\n"
            "ANTHROPIC_MODEL=test\n"
            "CLAUDE_CODE_SUBAGENT_MODEL=sub\n"
            "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1\n",
            encoding="utf-8",
        )

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertFalse((self.home.parent / "commands.log").exists())

    def test_invalid_settings_permissions_stops_before_home_apply(self):
        (self.home / ".claude").mkdir()
        template = self.repository / "settings.json.template"
        document = json.loads(template.read_text(encoding="utf-8"))
        document["permissions"] = {"deny": "Read(~/.ssh/**)"}  # リストでない
        template.write_text(json.dumps(document), encoding="utf-8")

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])

    def test_submodule_and_git_hooks_run_after_preflight_before_home_apply(self):
        (self.home / ".claude").mkdir()
        (self.repository / ".githooks" / "patterns-local.txt").unlink(missing_ok=True)
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertIn("submodule update --init --recursive", commands)
        self.assertIn("config core.hooksPath .githooks", commands)
        self.assertTrue((self.repository / ".githooks" / "patterns-local.txt").is_file())

    def test_missing_git_hook_template_stops_before_repository_mutation(self):
        (self.home / ".claude").mkdir()
        (self.repository / ".githooks" / "patterns-local.txt").unlink(
            missing_ok=True,
        )
        (self.repository / ".githooks" / "patterns-local.txt.example").unlink()

        result = run_setup(self.repository, self.home, "--claude")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("patterns-local.txt.example", result.stderr)
        self.assertFalse((self.home.parent / "commands.log").exists())
        self.assertEqual(list((self.home / ".claude").iterdir()), [])

    def test_missing_agent_defaults_helper_stops_before_home_mutation(self):
        (self.home / ".codex").mkdir()
        (self.repository / "bin" / "configure_codex_agent_defaults.py").unlink()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("configure_codex_agent_defaults.py", result.stderr)
        self.assertEqual(list((self.home / ".codex").iterdir()), [])

    def test_missing_handoff_validator_stops_before_home_mutation(self):
        (self.home / ".codex").mkdir()
        (self.repository / "bin" / "validate-codex-handoff.py").unlink(missing_ok=True)

        result = run_setup(self.repository, self.home, "--codex")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("validate-codex-handoff.py", result.stderr)
        self.assertEqual(list((self.home / ".codex").iterdir()), [])

    def test_missing_model_switch_hook_stops_before_home_mutation(self):
        (self.home / ".codex").mkdir()
        (self.repository / "hooks" / "codex-model-switch-hook.py").unlink()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("codex-model-switch-hook.py", result.stderr)
        self.assertEqual(list((self.home / ".codex").iterdir()), [])

    def test_missing_config_io_helper_stops_before_home_mutation(self):
        (self.home / ".codex").mkdir()
        (self.repository / "bin" / "codex_config_io.py").unlink()

        result = run_setup(self.repository, self.home, "--codex")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("codex_config_io.py", result.stderr)
        self.assertEqual(list((self.home / ".codex").iterdir()), [])

    def test_declared_missing_submodule_is_initialized_after_preflight(self):
        (self.home / ".codex").mkdir()
        missing = self.repository / "codex-cli-best-practice"
        self.assertFalse(missing.exists())
        result = run_setup(
            self.repository, self.home, "--codex",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(missing.is_dir())
        self.assertTrue((self.home / ".codex" / "codex-cli-best-practice").is_symlink())

    def test_git_failure_is_reported_before_home_apply(self):
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude", extra_env={"SETUP_GIT_EXIT": "23"})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])

    def test_claude_plugin_list_skips_installed_and_aggregates_independent_failures(self):
        (self.home / ".claude").mkdir()
        installed = '[{"id":"code-review@claude-plugins-official"}]'
        failed = "context7@claude-plugins-official"
        result = run_setup(
            self.repository, self.home, "--claude",
            extra_env={"CLAUDE_PLUGIN_LIST": installed, "CLAUDE_FAIL_PLUGIN": failed},
        )
        self.assertEqual(result.returncode, 1)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertIn("claude plugin list --json", commands)
        self.assertNotIn("claude plugin install code-review@claude-plugins-official", commands)
        self.assertNotIn("claude plugin install learning-output-style@claude-plugins-official", commands)
        self.assertIn("claude plugin install context7@claude-plugins-official", commands)
        self.assertIn(f"plugin={failed} operation=install", result.stderr)
        self.assertIn(f"retry: claude plugin install {failed}", result.stderr)

    def test_declared_marketplace_is_added_before_its_plugin_is_installed(self):
        # extraKnownMarketplaces はセッション開始後にしか取得されないので、setup が install の前に足す
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = (self.home.parent / "commands.log").read_text(encoding="utf-8").splitlines()
        add = lines.index("claude plugin marketplace add cursor/plugins")
        install = lines.index("claude plugin install pstack@cursor-plugins")
        self.assertLess(add, install)

    def test_mod_marketplace_is_added_before_mods_are_installed(self):
        # 新しいマシンでも、手で登録せずに mod まで入る
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = (self.home.parent / "commands.log").read_text(encoding="utf-8").splitlines()
        add = lines.index(f"claude plugin marketplace add {self.repository}")
        for mod in ("paste-blocks", "auto-rename"):
            with self.subTest(mod=mod):
                self.assertLess(add, lines.index(f"claude plugin install {mod}@my-claude-code-settings"))

    def test_marketplace_is_not_added_when_its_plugins_are_installed(self):
        (self.home / ".claude").mkdir()
        installed = json.dumps([
            {"id": "pstack@cursor-plugins"},
            {"id": "paste-blocks@my-claude-code-settings"},
            {"id": "auto-rename@my-claude-code-settings"},
        ])
        result = run_setup(self.repository, self.home, "--claude", extra_env={"CLAUDE_PLUGIN_LIST": installed})
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertNotIn("plugin marketplace add", commands)

    def test_failed_marketplace_add_skips_its_plugins_and_reports_once(self):
        (self.home / ".claude").mkdir()
        result = run_setup(self.repository, self.home, "--claude",
                           extra_env={"CLAUDE_FAIL_MARKETPLACE": "cursor/plugins"})
        self.assertEqual(result.returncode, 1)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertNotIn("claude plugin install pstack@cursor-plugins", commands)
        # 同じマーケットプレイスの別プラグインは導入を続ける
        self.assertIn("claude plugin install code-review@claude-plugins-official", commands)
        self.assertIn("marketplace=cursor-plugins operation=add", result.stderr)
        self.assertIn("retry: claude plugin marketplace add cursor/plugins", result.stderr)
        self.assertNotIn("plugin=pstack@cursor-plugins operation=install", result.stderr)

    def test_unsupported_marketplace_source_stops_before_home_apply(self):
        (self.home / ".claude").mkdir()
        template = self.repository / "settings.json.template"
        document = json.loads(template.read_text(encoding="utf-8"))
        document["extraKnownMarketplaces"]["cursor-plugins"]["source"] = {"source": "npm", "package": "x"}
        template.write_text(json.dumps(document), encoding="utf-8")

        result = run_setup(self.repository, self.home, "--claude")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(list((self.home / ".claude").iterdir()), [])
        self.assertIn("extraKnownMarketplaces", result.stderr)

    def test_claude_plugin_list_rejects_invalid_json_without_installing(self):
        (self.home / ".claude").mkdir()

        result = run_setup(
            self.repository,
            self.home,
            "--claude",
            extra_env={"CLAUDE_PLUGIN_LIST": "{not-json"},
        )

        self.assertEqual(result.returncode, 1)
        commands = (self.home.parent / "commands.log").read_text(encoding="utf-8")
        self.assertIn("claude plugin list --json", commands)
        self.assertNotIn("claude plugin install", commands)
        self.assertIn("plugin=all operation=list", result.stderr)
        self.assertIn("retry: claude plugin list --json", result.stderr)


def snapshot_tree(root: Path) -> dict:
    """root 配下の全エントリの種類・リンク先・内容を集める。dry-run の前後で比べる。"""
    result = {}
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        if path.is_symlink():
            result[relative] = ("symlink", os.readlink(path))
        elif path.is_dir():
            result[relative] = ("directory", None)
        else:
            result[relative] = ("file", path.read_bytes())
    return result


class SetupDryRunTests(unittest.TestCase):
    """--dry-run は配布先の分類とplugin導入予定を列挙し、何も変えない。"""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()
        self.repository = copy_repository(self.base)
        self.home = self.base / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.enabled = [
            plugin_id for plugin_id, enabled in json.loads(
                (ROOT / "settings.json.template").read_text(encoding="utf-8"))["enabledPlugins"].items()
            if enabled
        ]

    def tearDown(self):
        self.temporary.cleanup()

    def commands(self) -> str:
        log = self.base / "commands.log"
        return log.read_text(encoding="utf-8") if log.exists() else ""

    def dry_run(self, *extra, extra_env=None):
        before_home = snapshot_tree(self.home)
        before_repository = snapshot_tree(self.repository)
        result = run_setup(self.repository, self.home, "--claude", "--dry-run", *extra, extra_env=extra_env)
        # 測定の対照: 何も変わらないことを、前後の全エントリで比べる
        self.assertEqual(snapshot_tree(self.home), before_home)
        self.assertEqual(snapshot_tree(self.repository), before_repository)
        return result

    def test_lists_missing_targets_and_plugin_plan_without_changes(self):
        installed = json.dumps([{"id": self.enabled[0]}])
        result = self.dry_run(extra_env={"CLAUDE_PLUGIN_LIST": installed})
        self.assertEqual(result.returncode, 0, result.stderr)
        claude = self.home / ".claude"
        self.assertIn(f"missing: host=claude destination={claude / 'CLAUDE.md'} source={self.repository / 'CLAUDE.md'}",
                      result.stdout)
        self.assertIn(f"missing: host=claude destination={claude / 'settings.json'}", result.stdout)
        self.assertIn(f"plugin installed: host=claude plugin={self.enabled[0]}", result.stdout)
        for plugin_id in self.enabled[1:]:
            self.assertIn(f"plugin install: host=claude plugin={plugin_id}", result.stdout)
        # 外部への副作用（plugin導入、git設定、submodule初期化）を起こさない。plugin一覧の照会だけはする
        self.assertIn("marketplace add: host=claude marketplace=cursor-plugins source=cursor/plugins", result.stdout)
        self.assertNotIn("plugin install", self.commands())
        self.assertNotIn("plugin marketplace add", self.commands())
        self.assertNotIn("config core.hooksPath", self.commands())
        self.assertNotIn("submodule", self.commands())
        self.assertIn("plugin list --json", self.commands())

    def test_lists_conflicts_without_backup(self):
        conflict = self.home / ".claude" / "CLAUDE.md"
        conflict.write_text("mine\n", encoding="utf-8")
        result = self.dry_run("--replace-conflicts")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"conflict: host=claude destination={conflict}", result.stdout)

    def test_plugin_cli_rewrite_of_settings_is_reconciled_with_template(self):
        # marketplace add が settings.json を書き直しても、テンプレートの値に戻し、次回の conflict にしない
        applied = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("claude plugin marketplace add cursor/plugins", self.commands())
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIs(settings["extraKnownMarketplaces"]["cursor-plugins"].get("autoUpdate"), True)
        result = self.dry_run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("conflict:", result.stdout)
        self.assertIn(f"managed-update: host=claude destination={self.home / '.claude' / 'settings.json'}",
                      result.stdout)

    def test_failed_reconcile_after_plugins_is_reported(self):
        # 再適用の記録に失敗したら、成功に畳まずに報告する。一時ファイルも残さない
        state_dir = self.home / ".claude" / ".my-claude-code-settings"
        self.addCleanup(lambda: state_dir.exists() and state_dir.chmod(0o700))
        result = run_setup(self.repository, self.home, "--claude",
                           extra_env={"CLAUDE_LOCK_STATE_ON_INSTALL": "1"})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("operation=reconcile-after-plugins", result.stderr)
        self.assertEqual(list((self.home / ".claude").glob(".settings*.setup.*")), [])

    def test_reconcile_keeps_unparsable_settings_and_reports(self):
        # 再適用で、解析できない settings.json を空の設定から作り直さない。利用者の設定が退避なしで消えるため
        result = run_setup(self.repository, self.home, "--claude",
                           extra_env={"CLAUDE_BREAK_SETTINGS_ON_INSTALL": "1"})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("operation=reconcile-after-plugins", result.stderr)
        self.assertEqual((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"), "{broken")
        self.assertEqual(list((self.home / ".claude").glob(".settings*.setup.*")), [])

    def test_reconcile_leaves_personal_settings_to_next_conflict_check(self):
        # 再適用は settings.json だけを扱う。CLI の実行中に編集された個人用の設定は消さず、次回の conflict 判定に残す
        applied = run_setup(self.repository, self.home, "--claude",
                            extra_env={"CLAUDE_EDIT_PERSONAL_ON_INSTALL": "1"})
        self.assertEqual(applied.returncode, 0, applied.stderr)
        personal = self.home / ".claude" / "settings.personal.json"
        self.assertEqual(personal.read_text(encoding="utf-8"), '{"mine": true}\n')
        settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIs(settings["extraKnownMarketplaces"]["cursor-plugins"].get("autoUpdate"), True)
        self.assertEqual(list((self.home / ".claude").glob(".settings*.setup.*")), [])
        result = self.dry_run()
        self.assertIn(f"conflict: host=claude destination={personal}", result.stdout)

    def test_lists_linked_after_real_setup(self):
        applied = run_setup(self.repository, self.home, "--claude")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        result = self.dry_run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"linked: host=claude destination={self.home / '.claude' / 'CLAUDE.md'}", result.stdout)
        self.assertIn(f"managed-update: host=claude destination={self.home / '.claude' / 'settings.json'}",
                      result.stdout)

    def test_unknown_plugin_plan_fails_loudly(self):
        # 一覧を取れないとき、導入予定を「無し」に畳まない
        result = self.dry_run(extra_env={"CLAUDE_PLUGIN_LIST": "{not-json"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("retry: claude plugin list --json", result.stderr)
        self.assertNotIn("plugin install:", result.stdout)

    def test_usage_mentions_dry_run(self):
        result = run_setup(self.repository, self.home)
        self.assertIn("--dry-run", result.stderr)

    def add_external_skill_link(self, name: str, target: str, declare: bool = True):
        """宣言済みsubmoduleの中を指す、未初期化（先が無い）のskill symlinkを置く。"""
        if declare:
            with (self.repository / ".gitmodules").open("a", encoding="utf-8") as gitmodules:
                gitmodules.write(
                    '[submodule "ext-toolkit"]\n'
                    "\tpath = ext-toolkit\n"
                    "\turl = https://example.invalid/ext-toolkit.git\n"
                )
        (self.repository / "skills" / name).symlink_to(target)
        manifest_path = self.repository / "manifests" / "skills.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["shared"] = sorted(manifest["shared"] + [name])
        manifest_path.write_text(json.dumps(manifest, indent=4) + "\n", encoding="utf-8")

    def test_skill_link_into_uninitialized_declared_submodule_passes_preflight(self):
        self.add_external_skill_link("ext-skill", "../ext-toolkit/skills/ext-skill")
        result = self.dry_run()
        self.assertEqual(result.returncode, 0, result.stderr)
        # 「エラーが出ない」ではなく、検査を通って分類まで進んだことを根拠にする
        self.assertIn(
            f"missing: host=claude destination={self.home / '.claude' / 'skills' / 'ext-skill'}",
            result.stdout,
        )

    def test_skill_link_into_undeclared_path_is_rejected(self):
        self.add_external_skill_link("ext-skill", "../not-declared/skills/ext-skill")
        result = self.dry_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source が存在しません", result.stderr)

    def test_absolute_skill_link_is_rejected_even_into_declared_submodule(self):
        target = self.repository / "ext-toolkit" / "skills" / "ext-skill"
        self.add_external_skill_link("ext-skill", str(target))
        result = self.dry_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source が存在しません", result.stderr)

    def test_skill_link_escaping_repository_is_rejected(self):
        self.add_external_skill_link("ext-skill", "../../ext-toolkit/skills/ext-skill")
        result = self.dry_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source が存在しません", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
