#!/usr/bin/env python3
"""hooks/guard-dangerous-bash.py の振る舞いを検証する。

フックの契約 (stdin に JSON、exit 0=許可 / 2=ブロック) をそのまま叩く。
関数を直接呼ばないのは、実際に Claude Code が使う経路を検証したいため。

実行: python3 tests/test_guard_dangerous_bash.py
"""
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from tests.git_fixture import git
    from tests.stub_command import write_stub
else:
    from git_fixture import git
    from stub_command import write_stub

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD = REPO_ROOT / "hooks" / "guard-dangerous-bash.py"
sys.path.insert(0, str(REPO_ROOT / "hooks"))

from hook_support import NOT_RUN_NOTE  # noqa: E402


ALLOW = 0
BLOCK = 2

# cwd を渡さないテストが、このリポジトリの git 状態に左右されないようにする。
#
# 保護ブランチ判定を入れたとき、cwd 無しの `git commit` を使うテストが
# チェックアウト中のブランチ次第で結果を変える問題が実際に起きた
# (feature ブランチでは通り、main では落ちた)。
# 既定を git 管理外のディレクトリにして、判定材料をコマンド文字列だけに絞る。
_NEUTRAL = tempfile.TemporaryDirectory(prefix="guard-test-neutral-")
atexit.register(_NEUTRAL.cleanup)
NEUTRAL_DIR = _NEUTRAL.name

# 時間制限を確かめないテストでは、git の照会の制限（既定3秒）を延ばして起動する。
# 全件テストの並列実行で負荷が高いと3秒を超え、期待と違う理由で止まって落ちていた（2026-12-26）。
# 制限を変える口をフックに足すと安全装置を緩められるので、テストの側で差し替える。
# 既定の制限と、スクリプトとしての起動は TestSlowGitFailsClosed と WrapperNoteTests が確かめる。
PATIENT_GUARD = [sys.executable, "-c", f"""
import importlib.util, sys
sys.path.insert(0, {str(GUARD.parent)!r})
spec = importlib.util.spec_from_file_location("guard", {str(GUARD)!r})
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
guard.GIT_TIMEOUT_SEC = 60
sys.exit(guard.main())
"""]


def run_guard_output(command, cwd=None):
    """フックを実行して CompletedProcess を返す。メッセージ内容を見たいとき用。"""
    target = str(cwd) if cwd is not None else NEUTRAL_DIR
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": target}
    return subprocess.run(
        PATIENT_GUARD,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=target,
    )


def run_guard_without_cwd(command, process_cwd):
    """payload に cwd を載せずに実行する。os.getcwd() フォールバックの検証用。"""
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    return subprocess.run(
        PATIENT_GUARD,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(process_cwd),
    ).returncode


def run_guard(command, cwd=None):
    """フックを実行して終了コードを返す。"""
    return run_guard_output(command, cwd).returncode


def make_repo(tmpdir, with_hooks, branch="work", with_commit=True):
    """git リポジトリを作る。

    branch の既定を main/master 以外にしているのは意図的。既存の --no-verify 判定の
    テストは保護ブランチ判定と無関係なので、init.defaultBranch の設定値によって
    結果が変わらないよう固定する。

    with_commit=False は「まだ1つもコミットが無いリポジトリ」(unborn branch) を作る。
    """
    repo = Path(tmpdir)
    git(repo, "init", "-q", "-b", branch)
    if with_commit:
        git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t",
            "commit", "-q", "--allow-empty", "-m", "init")
    if with_hooks:
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n")
        hook.chmod(0o755)
    return repo


class TestDangerousCommands(unittest.TestCase):
    """既存の「常にNG」判定の回帰テスト。"""

    def test_rm_rf_root_is_blocked(self):
        self.assertEqual(run_guard("rm -rf /"), BLOCK)

    def test_abbreviated_reset_hard_is_blocked(self):
        # git は --har を --hard として受け付ける（2026-10-23 のセキュリティレビュー F4）
        for command in ("git reset --har", "git reset --ha HEAD~3", "git -C . reset --har"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_other_reset_modes_are_allowed(self):
        for command in ("git reset --soft HEAD~1", "git reset --mixed", "git reset --keep HEAD"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), ALLOW)

    def test_rm_rf_home_is_blocked(self):
        self.assertEqual(run_guard("rm -rf ~"), BLOCK)

    def test_rm_split_and_long_flags_on_root_are_blocked(self):
        # -rf を1語にまとめた形だけを見ていた頃は、どれも素通りしていた
        for command in ("rm -r -f /", "rm -f -r /", "rm -R -f /", "rm -Rf /",
                        "rm --recursive --force /", "rm -r --force /", "rm --rec --forc /"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_rm_rf_root_and_home_spellings_are_blocked(self):
        # / と ~ との完全一致だけを見ていた頃は、別の綴りが素通りしていた
        for command in ("rm -rf ~/", "rm -rf $HOME", "rm -rf ${HOME}", "rm -rf $HOME/",
                        "rm -rf /.", "rm -rf //", "rm -rf /./", "rm -rf ~/*"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_rm_rf_parent_and_glob_of_root_or_home_is_blocked(self):
        # .. で / か ~ の上に戻る形と、/* 以外の glob（2026-10-23 のセキュリティレビュー F2）
        for command in ("rm -rf /..", "rm -rf /../*", "rm -rf /tmp/..", "rm -rf ~/..",
                        "rm -rf $HOME/..", "rm -rf ~/x/..", "rm -rf /**", "rm -rf ~/.*"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_rm_recursive_without_force_on_root_or_home_is_blocked(self):
        # エージェントの Bash には tty が無いので、-f が無くても確認なしで消える（2026-10-23 のセキュリティレビュー）
        for command in ("rm -r ~", "rm -R $HOME/", "rm --recursive /", "rm -r /*", "rm --rec ~/.."):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_rm_rf_under_root_or_home_is_allowed(self):
        for command in ("rm -rf /tmp/build", "rm -rf ~/tmp", "rm -rf $HOME/tmp",
                        "rm -r /tmp/x", "rm -f /tmp/x", "rm --recursive ./build",
                        "rm -rf /tmp/a/..", "rm -rf ~/x/../y", "rm -rf ~/tmp/*"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), ALLOW)

    def test_git_push_force_is_blocked(self):
        self.assertEqual(run_guard("git push --force origin main"), BLOCK)

    def test_git_reset_hard_is_blocked(self):
        self.assertEqual(run_guard("git reset --hard origin/main"), BLOCK)

    def test_rm_rf_of_specific_dir_is_allowed(self):
        self.assertEqual(run_guard("rm -rf ./build"), ALLOW)

    def test_quoted_dangerous_string_is_allowed(self):
        # コミットメッセージ中の文字列は実行されないため誤検知しない
        self.assertEqual(run_guard('git commit -m "never run rm -rf /"'), ALLOW)

    def test_plain_command_is_allowed(self):
        self.assertEqual(run_guard("ls -la"), ALLOW)

    def test_rm_rf_root_on_bare_second_line_is_blocked(self):
        # ; や && を介さず、裸の改行だけで区切られた2つ目のコマンドも検出する
        self.assertEqual(run_guard("echo hello\nrm -rf /"), BLOCK)

    def test_rm_rf_root_after_line_continuation_is_blocked(self):
        # `\` + 改行 (行継続) を挟んでも先頭トークンが壊れず検出できる
        self.assertEqual(run_guard("echo hello && \\\nrm -rf /"), BLOCK)

    def test_multiline_commit_message_with_quoted_newline_is_allowed(self):
        # クォート内の改行はコマンド区切りではなくメッセージの一部として扱う
        self.assertEqual(run_guard('git commit -m "line1\nline2"'), ALLOW)


class TestForcePushDetection(unittest.TestCase):
    """force push の綴り違いを漏れなく拾えるか。

    当初の実装は `"--force" in tokens or "-f" in tokens` という完全一致だったため、
    --force-with-lease / -uf / `git -C path push --force` が素通りしていた。
    フラグを接頭辞で拾う形に変えた後も、refspec の "+" (`git push origin +main`) が
    残っていた。「禁止は能力を消さず経路を変えるだけ」がそのまま出た経路。

    ここでは「force push だと認識できるか」だけを見る。対象 ref による許可/拒否は
    TestForcePushTarget を参照。保護ブランチ (main) を対象にして、
    検出できなければ ALLOW に落ちることを利用している。
    """

    def test_force_with_lease_is_detected(self):
        self.assertEqual(run_guard("git push --force-with-lease origin main"), BLOCK)

    def test_force_with_lease_with_expected_oid_is_detected(self):
        self.assertEqual(
            run_guard("git push --force-with-lease=main:abc123 origin main"), BLOCK
        )

    def test_force_if_includes_is_detected(self):
        self.assertEqual(run_guard("git push --force-if-includes origin main"), BLOCK)

    def test_bundled_short_force_flag_is_detected(self):
        self.assertEqual(run_guard("git push -uf origin main"), BLOCK)

    def test_force_after_global_option_is_detected(self):
        self.assertEqual(run_guard("git -C /tmp/repo push --force origin main"), BLOCK)

    def test_flag_after_refspec_is_detected(self):
        self.assertEqual(run_guard("git push origin main --force"), BLOCK)

    def test_plus_refspec_is_detected(self):
        # フラグを一切使わない force update。ここが最後まで空いていた。
        self.assertEqual(run_guard("git push origin +main"), BLOCK)

    def test_plus_refspec_with_source_is_detected(self):
        self.assertEqual(run_guard("git push origin +HEAD:main"), BLOCK)

    def test_plain_push_is_allowed(self):
        self.assertEqual(run_guard("git push origin main"), ALLOW)

    def test_set_upstream_without_force_is_allowed(self):
        self.assertEqual(run_guard("git push -u origin feature"), ALLOW)

    def test_dry_run_is_allowed(self):
        self.assertEqual(run_guard("git push --dry-run origin main"), ALLOW)

    def test_follow_tags_is_allowed(self):
        # `--f` で始まるが force ではないオプションを誤検知しない
        self.assertEqual(run_guard("git push --follow-tags origin main"), ALLOW)

    def test_force_spelling_inside_commit_message_is_allowed(self):
        self.assertEqual(
            run_guard('git commit -m "avoid --force-with-lease"'), ALLOW
        )


class TestForcePushTarget(unittest.TestCase):
    """force push は対象 ref で許可/拒否を分ける。

    未マージの自ブランチを rebase / amend して上書きする用途は正当であり、
    塞ぐと「履歴に残したくないものが残る」方へ倒れる。
    一方リモートの保護ブランチは、上書きすると他人のコミットが失われ、
    reflog は上書きした本人の手元にしか無いため復旧経路が無い。

    対象を特定できない形は「安全」ではなく「検査できなかった」として止める。
    """

    def test_feature_branch_is_allowed(self):
        self.assertEqual(
            run_guard("git push --force-with-lease origin feature"), ALLOW
        )

    def test_feature_branch_with_plain_force_is_allowed(self):
        self.assertEqual(run_guard("git push --force origin feature"), ALLOW)

    def test_plus_refspec_to_feature_branch_is_allowed(self):
        self.assertEqual(run_guard("git push origin +feature"), ALLOW)

    def test_master_is_blocked(self):
        self.assertEqual(run_guard("git push --force origin master"), BLOCK)

    def test_fully_qualified_protected_ref_is_blocked(self):
        self.assertEqual(
            run_guard("git push --force origin refs/heads/main"), BLOCK
        )

    def test_head_to_protected_ref_is_blocked(self):
        self.assertEqual(run_guard("git push --force origin HEAD:main"), BLOCK)

    def test_multiple_refspecs_block_if_any_is_protected(self):
        self.assertEqual(
            run_guard("git push --force origin feature main"), BLOCK
        )

    def test_omitted_refspec_outside_repo_is_blocked(self):
        # 宛先が現在のブランチ依存になる形。git 管理外では特定できないため止める。
        self.assertEqual(run_guard("git push --force"), BLOCK)

    def test_broadcast_flag_is_blocked(self):
        # --all / --mirror は対象を1つに絞れない (保護ブランチを含みうる)
        self.assertEqual(run_guard("git push --force --all origin"), BLOCK)
        self.assertEqual(run_guard("git push --mirror origin"), ALLOW)
        self.assertEqual(run_guard("git push --force --mirror origin"), BLOCK)

    def test_abbreviated_broadcast_flag_is_blocked(self):
        # git は --al を --all、--b を --branches、--mi を --mirror として受け付ける（2026-10-23 に実機で確認）。
        # refspec を省くと宛先を特定できない理由で止まるので、保護ブランチ以外の refspec を付けて
        # 略記の判定だけで止まることを確かめる。--force origin feature だけなら通る
        self.assertEqual(run_guard("git push --force origin feature"), ALLOW)
        for flag in ("--al", "--b", "--bra", "--mi", "--mirr"):
            with self.subTest(flag=flag):
                self.assertEqual(run_guard(f"git push --force {flag} origin feature"), BLOCK)

    def test_option_value_is_not_read_as_refspec(self):
        # `--receive-pack main` の値を refspec と誤読すると、対象が特定できたことに
        # なってしまう。正しく読み飛ばせば refspec 省略形として止まる。
        self.assertEqual(
            run_guard("git push --force --receive-pack main origin"), BLOCK
        )

    def test_short_option_value_is_not_read_as_refspec(self):
        # -fo x の x は push option の値。remote と読むと origin を refspec と取り違え、
        # refspec 省略形（宛先が現在のブランチ依存）を見逃す
        self.assertEqual(run_guard("git push -fo x origin"), BLOCK)


class TestForcePushAmbiguousTarget(unittest.TestCase):
    """宛先の表記ゆれは正規化せず、確定できない形として止める。

    `@`、glob、`refs/` や `heads/` で始まる省略形は、保護ブランチを指しうるのに
    名前の一致では判定できない。正規化を足すほど判定のコードが大きくなるので、止める側へ倒す。
    """

    def test_at_sign_target_is_blocked(self):
        self.assertEqual(run_guard("git push -f origin @"), BLOCK)
        self.assertEqual(run_guard("git push -f origin HEAD:@"), BLOCK)

    def test_heads_shorthand_is_blocked(self):
        self.assertEqual(run_guard("git push --force origin heads/main"), BLOCK)

    def test_glob_refspec_is_blocked(self):
        self.assertEqual(
            run_guard("git push --force origin 'refs/heads/*:refs/heads/*'"), BLOCK
        )

    def test_other_refs_namespace_is_blocked(self):
        self.assertEqual(run_guard("git push --force origin HEAD:refs/remotes/origin/main"), BLOCK)

    def test_matching_push_is_blocked(self):
        # `:` / `+:` は両側にある全ブランチ（main を含む）を push する
        self.assertEqual(run_guard("git push -f origin :"), BLOCK)
        self.assertEqual(run_guard("git push origin +:"), BLOCK)

    def test_slash_in_branch_name_is_still_allowed(self):
        self.assertEqual(run_guard("git push --force origin feat/foo"), ALLOW)

class TestRefDeletion(unittest.TestCase):
    """リモート ref の削除は force push と同じ方針で判定する。

    force push だけを見ていた頃は `git push origin --delete main` /
    `git push origin :main` が素通りしていた。どちらも ref を
    fast-forward 以外の方向へ動かすので、危険度は同じ。

    削除された ref はリモートに残らない。force push の「本人の reflog には残る」
    より復旧経路が狭いが、マージ済みブランチの片付けは日常操作なので、
    保護ブランチ以外は通す方針を揃える。
    """

    def test_delete_flag_on_protected_branch_is_blocked(self):
        self.assertEqual(run_guard("git push origin --delete main"), BLOCK)

    def test_short_delete_flag_on_protected_branch_is_blocked(self):
        self.assertEqual(run_guard("git push origin -d master"), BLOCK)

    def test_colon_refspec_on_protected_branch_is_blocked(self):
        # フラグを使わない削除。--delete を塞いでも残る経路
        self.assertEqual(run_guard("git push origin :main"), BLOCK)

    def test_fully_qualified_delete_is_blocked(self):
        self.assertEqual(run_guard("git push origin :refs/heads/main"), BLOCK)

    def test_delete_after_global_option_is_blocked(self):
        self.assertEqual(
            run_guard("git -C /tmp/repo push origin --delete main"), BLOCK
        )

    def test_delete_feature_branch_is_allowed(self):
        self.assertEqual(run_guard("git push origin --delete feature"), ALLOW)

    def test_colon_refspec_on_feature_branch_is_allowed(self):
        self.assertEqual(run_guard("git push origin :feature"), ALLOW)

    def test_delete_multiple_blocks_if_any_is_protected(self):
        self.assertEqual(
            run_guard("git push origin --delete feature main"), BLOCK
        )

    def test_delete_without_target_is_blocked(self):
        # 対象を特定できない形は「安全」ではなく「検査できなかった」として止める
        self.assertEqual(run_guard("git push origin --delete"), BLOCK)

    def test_abbreviated_delete_flag_on_protected_branch_is_blocked(self):
        # git は長いオプションを一意な接頭辞まで縮められる（gitcli(7)）。--de 以上で --delete になる
        for flag in ("--de", "--del", "--dele", "--delet"):
            with self.subTest(flag=flag):
                self.assertEqual(run_guard(f"git push origin {flag} main"), BLOCK)

    def test_abbreviated_delete_flag_on_feature_branch_is_allowed(self):
        self.assertEqual(run_guard("git push origin --del feature"), ALLOW)

    def test_push_option_value_is_not_read_as_delete_or_force(self):
        # -o は続く文字を値に取る。-od の d は push option の値で、--delete ではない
        for command in ("git push -od origin main", "git push -of origin main"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), ALLOW)

    def test_delete_or_force_before_push_option_is_blocked(self):
        # -o より前の d / f はフラグ
        for command in ("git push -do x origin main", "git push -fo x origin main"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_normal_push_with_d_in_argument_is_allowed(self):
        # `-d` を含まないブランチ名や、d で始まる長いオプションを誤検知しない
        self.assertEqual(run_guard("git push origin docs/foo"), ALLOW)
        self.assertEqual(run_guard("git push --dry-run origin main"), ALLOW)


class TestCodexPayloadCompatibility(unittest.TestCase):
    """Codex CLI の PreToolUse payload でも同じ判定になること。

    Codex の payload は Claude Code と同じキー (tool_name / tool_input.command / cwd) を
    持ち、hook_event_name・tool_use_id・turn_id・permission_mode が追加される
    (一次ドキュメント: https://developers.openai.com/codex/hooks)。

    このテストが守るのは「知らないキーが増えても壊れない」こと。
    キーが違えばフックは起動するがコマンドを読めず、
    何もブロックしないまま正常終了する (防御が黙って無効化される)。
    """

    def run_codex_guard(self, command, cwd=None):
        target = str(cwd) if cwd is not None else NEUTRAL_DIR
        payload = {
            "session_id": "sess-1",
            "turn_id": "turn-1",
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_use_id": "call-1",
            "tool_input": {"command": command},
            "permission_mode": "default",
            "cwd": target,
        }
        return subprocess.run(
            [sys.executable, str(GUARD)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=target,
        ).returncode

    def test_dangerous_command_is_blocked(self):
        self.assertEqual(self.run_codex_guard("rm -rf /"), BLOCK)

    def test_protected_force_push_is_blocked(self):
        self.assertEqual(self.run_codex_guard("git push --force origin main"), BLOCK)

    def test_safe_command_is_allowed(self):
        self.assertEqual(self.run_codex_guard("ls -la"), ALLOW)

    def test_unknown_extra_keys_do_not_break_parsing(self):
        # Codex 側が将来キーを増やしても、既知のキーだけで判定できること
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf /", "unknown_field": "x"},
            "cwd": NEUTRAL_DIR,
            "future_field": {"nested": [1, 2, 3]},
        }
        result = subprocess.run(
            [sys.executable, str(GUARD)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=NEUTRAL_DIR,
        )
        self.assertEqual(result.returncode, BLOCK)


class TestTerraformStateWrite(unittest.TestCase):
    """terraform state の書き換え操作の判定。

    state を書き換える操作は、実在するリソースと設定の対応を壊す。remote backend
    では自動バックアップが作られないため、backend の versioning が無ければ
    復旧できない。ブランチの遅れとは無関係に成立する事故なので、状況に依存せず止める。

    判定は allowlist（読み取り系だけ通す）。denylist にすると terraform が
    state サブコマンドを追加したとき、新しい書き換え操作が黙って通る。
    """

    def test_state_rm_is_blocked(self):
        self.assertEqual(run_guard("terraform state rm aws_instance.web"), BLOCK)

    def test_state_push_is_blocked(self):
        # state 全体の差し替え。rm より影響範囲が大きい
        self.assertEqual(run_guard("terraform state push new.tfstate"), BLOCK)

    def test_state_mv_is_blocked(self):
        self.assertEqual(run_guard("terraform state mv a.b a.c"), BLOCK)

    def test_state_replace_provider_is_blocked(self):
        self.assertEqual(
            run_guard("terraform state replace-provider hashicorp/aws registry/aws"), BLOCK)

    def test_unknown_state_subcommand_is_blocked(self):
        # allowlist にしている理由そのもの。将来 terraform が追加する
        # 書き換え操作も、名前を知らないまま守る側に入る
        self.assertEqual(run_guard("terraform state frobnicate x"), BLOCK)

    def test_state_write_with_chdir_is_blocked(self):
        # terraform のグローバルオプションはサブコマンドの前に置かれる
        self.assertEqual(
            run_guard("terraform -chdir=infra state rm module.db"), BLOCK)

    def test_state_write_after_cd_is_blocked(self):
        self.assertEqual(
            run_guard("cd infra && terraform state rm aws_s3_bucket.logs"), BLOCK)

    def test_state_rm_with_backup_flag_is_blocked(self):
        # -backup を付けても remote backend では意味がないため素通ししない
        self.assertEqual(
            run_guard("terraform state rm -backup=b.json aws_instance.web"), BLOCK)

    def test_push_message_names_the_whole_state(self):
        # サブコマンドごとに影響範囲が違うため、メッセージも分ける
        result = run_guard_output("terraform state push new.tfstate")
        self.assertIn("丸ごと", result.stderr)

    def test_state_list_is_allowed(self):
        self.assertEqual(run_guard("terraform state list"), ALLOW)

    def test_state_show_is_allowed(self):
        self.assertEqual(run_guard("terraform state show aws_instance.web"), ALLOW)

    def test_bare_state_is_allowed(self):
        # サブコマンド無しは usage を出すだけで state を変えない
        self.assertEqual(run_guard("terraform state"), ALLOW)

    def test_apply_is_allowed(self):
        # ブランチの遅れを見る判定は warn-branch-behind-main.sh の管轄
        self.assertEqual(run_guard("terraform apply -auto-approve"), ALLOW)

    def test_quoted_state_rm_is_allowed(self):
        self.assertEqual(
            run_guard('echo "terraform state rm は危険"'), ALLOW)

    def test_state_rm_inside_heredoc_is_allowed(self):
        command = "cat <<'EOF'\nterraform state rm aws_instance.web\nEOF"
        self.assertEqual(run_guard(command), ALLOW)


class TestTerraformSecretExposure(unittest.TestCase):
    """state の中身を平文で出す terraform 操作の判定。

    terraform の state は DB パスワード・秘密鍵・トークンを平文で保持する
    (sensitive = true は表示の抑制であって state の暗号化ではない)。
    state を壊さないため書き換え側の判定では拾えないが、出力は
    ファイル・ターミナル・会話ログに複製として残るため、実行主体は人間にする。

    フラグの判定も allowlist。denylist にすると terraform が新しい出力フラグを
    追加したとき黙って通る。
    """

    def test_state_pull_is_blocked(self):
        # state を1バイトも変えないが、中身を丸ごと出力する
        self.assertEqual(run_guard("terraform state pull"), BLOCK)

    def test_output_json_is_blocked(self):
        self.assertEqual(run_guard("terraform output -json"), BLOCK)

    def test_output_raw_is_blocked(self):
        self.assertEqual(run_guard("terraform output -raw db_password"), BLOCK)

    def test_output_double_dash_json_is_blocked(self):
        # Go のフラグは -json と --json の両方を受け付ける
        self.assertEqual(run_guard("terraform output --json"), BLOCK)

    def test_show_json_is_blocked(self):
        self.assertEqual(run_guard("terraform show -json"), BLOCK)

    def test_unknown_output_flag_is_blocked(self):
        # allowlist にしている理由。将来 terraform が追加する出力形式も止まる
        self.assertEqual(run_guard("terraform output -yaml"), BLOCK)

    def test_output_json_with_chdir_is_blocked(self):
        self.assertEqual(run_guard("terraform -chdir=infra output -json"), BLOCK)

    def test_exposure_message_explains_plaintext(self):
        result = run_guard_output("terraform state pull")
        self.assertIn("平文", result.stderr)

    def test_bare_output_is_allowed(self):
        # sensitive な値は <sensitive> に伏せられる
        self.assertEqual(run_guard("terraform output"), ALLOW)

    def test_named_output_is_allowed(self):
        self.assertEqual(run_guard("terraform output db_url"), ALLOW)

    def test_output_no_color_is_allowed(self):
        self.assertEqual(run_guard("terraform output -no-color"), ALLOW)

    def test_output_with_chdir_only_is_allowed(self):
        # グローバルオプションをサブコマンドのフラグと取り違えない
        self.assertEqual(run_guard("terraform -chdir=infra output"), ALLOW)

    def test_bare_show_is_allowed(self):
        self.assertEqual(run_guard("terraform show"), ALLOW)

    def test_quoted_output_json_is_allowed(self):
        self.assertEqual(run_guard('echo "terraform output -json"'), ALLOW)


class TestMissingCwdFallback(unittest.TestCase):
    """payload に cwd が無いときの挙動を固定する。

    ホストは通常 cwd を渡すが、フックは無ければ os.getcwd() へフォールバックする。
    この経路は「フックプロセスがたまたま居るディレクトリ」で判定するため、
    無関係なリポジトリのブランチを見る可能性がある。

    既定 cwd を中立化した結果、この経路を通るテストが1つも無くなった。
    再発防止と引き換えに観測窓を塞がないよう、ここで明示的に固定する。
    フォールバックの是非は tasks/backlog.md に課題として登録した。
    """

    def test_falls_back_to_process_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp, with_hooks=False, branch="main")
            self.assertEqual(run_guard_without_cwd('git commit -m "x"', repo), BLOCK)

    def test_fallback_outside_git_repo_allows(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(run_guard_without_cwd('git commit -m "x"', plain), ALLOW)


class TestEnvironmentIndependence(unittest.TestCase):
    """cwd を渡さないテストが、このリポジトリの git 状態に影響されないこと。"""

    def test_default_cwd_is_not_a_git_repo(self):
        result = subprocess.run(
            ["git", "-C", NEUTRAL_DIR, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)

    def test_commit_without_explicit_cwd_is_allowed_on_any_branch(self):
        # main をチェックアウトした状態でも結果が変わらないこと
        self.assertEqual(run_guard('git commit -m "x"'), ALLOW)


class TestVerificationBypass(unittest.TestCase):
    """--no-verify によるフック検証スキップの判定。

    このリポジトリの pre-commit フックは PUBLIC への機密混入を止めるために
    置かれている。AI が --no-verify で自動的に迂回できると機構が無効化される。
    ただしフックが無いリポジトリではスキップする対象が存在しないため素通しする。
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp_with = tempfile.TemporaryDirectory()
        cls._tmp_without = tempfile.TemporaryDirectory()
        cls.repo_with_hooks = make_repo(cls._tmp_with.name, with_hooks=True)
        cls.repo_without_hooks = make_repo(cls._tmp_without.name, with_hooks=False)

    @classmethod
    def tearDownClass(cls):
        cls._tmp_with.cleanup()
        cls._tmp_without.cleanup()

    def test_commit_no_verify_is_blocked_when_hooks_exist(self):
        self.assertEqual(
            run_guard('git commit --no-verify -m "x"', cwd=self.repo_with_hooks), BLOCK)

    def test_commit_short_n_is_blocked_when_hooks_exist(self):
        self.assertEqual(
            run_guard('git commit -n -m "x"', cwd=self.repo_with_hooks), BLOCK)

    def test_push_no_verify_is_blocked_when_hooks_exist(self):
        self.assertEqual(
            run_guard("git push --no-verify origin main", cwd=self.repo_with_hooks), BLOCK)

    def test_global_option_before_subcommand_is_blocked(self):
        self.assertEqual(
            run_guard('git -C . commit --no-verify -m "x"', cwd=self.repo_with_hooks), BLOCK)

    def test_no_verify_is_allowed_when_no_hooks_exist(self):
        # スキップする検証が存在しないため、ブロックする理由がない
        self.assertEqual(
            run_guard('git commit --no-verify -m "x"', cwd=self.repo_without_hooks), ALLOW)

    def test_no_verify_is_allowed_outside_git_repo(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(
                run_guard('git commit --no-verify -m "x"', cwd=plain), ALLOW)

    def test_push_dry_run_short_n_is_allowed(self):
        # git push -n は --dry-run であって --no-verify ではない
        self.assertEqual(
            run_guard("git push -n origin main", cwd=self.repo_with_hooks), ALLOW)

    def test_no_verify_inside_quoted_message_is_allowed(self):
        self.assertEqual(
            run_guard('git commit -m "do not use --no-verify"', cwd=self.repo_with_hooks),
            ALLOW)

    def test_no_verify_inside_heredoc_is_allowed(self):
        # ヒアドキュメント本体は実行されないテキスト
        command = 'git commit -F - <<\'EOF\'\nfix: --no-verify について書いた\nEOF'
        self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), ALLOW)

    def test_normal_commit_is_allowed(self):
        self.assertEqual(
            run_guard('git commit -m "normal"', cwd=self.repo_with_hooks), ALLOW)

    def test_abbreviated_no_verify_is_blocked_when_hooks_exist(self):
        # git は --no-verif を --no-verify として受け付け、検証を飛ばす（2026-10-23 に実機で確認）。
        # 接頭辞は --no-verify になるか、曖昧でエラーになるかのどちらかなので、接頭辞ごと止める
        for command in ('git commit --no-verif -m "x"', 'git commit --no-veri -m "x"',
                        "git merge --no-verif work", "git push --no-verif origin work"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), BLOCK)

    def test_bundled_short_n_on_commit_is_blocked_when_hooks_exist(self):
        # 短いフラグはまとめて書ける。-nm x は -n と -m x
        for command in ("git commit -nm x", "git commit -anm x", 'git commit -an -m "x"'):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), BLOCK)

    def test_n_inside_value_of_bundled_short_flag_is_allowed(self):
        # 値を取るフラグの後ろの文字は値になる。-minit は「init」というメッセージで、検証は動く
        for command in ("git commit -minit", "git commit -mn", 'git commit -aminit'):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), ALLOW)

    def test_message_starting_with_hyphen_is_allowed(self):
        # ハイフンで始まる値を短いフラグのまとめ書きと読まない（2026-10-23 のセキュリティレビュー F1。
        # まとめ書きの判定を足したときに生じた退行）
        for command in ('git commit -m "- Add new feature"', 'git commit -m "-n を足した"',
                        'git commit -m "-nを足した"', "git commit -m '- fix: typo'"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), ALLOW)

    def test_no_verify_is_blocked_when_hooks_path_starts_with_tilde(self):
        # git は core.hooksPath の ~ を展開する。展開せずに読むと、検証フックが無いと誤る
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as tmp:
            hook = Path(home) / "hooks" / "pre-commit"
            hook.parent.mkdir()
            hook.write_text("#!/bin/sh\nexit 0\n")
            hook.chmod(0o755)
            repo = make_repo(tmp, with_hooks=False)
            git(repo, "config", "core.hooksPath", "~/hooks")
            payload = {"tool_name": "Bash", "cwd": str(repo),
                       "tool_input": {"command": 'git commit --no-verify -m "x"'}}
            result = subprocess.run(PATIENT_GUARD, input=json.dumps(payload), capture_output=True,
                                    text=True, cwd=str(repo), env=dict(os.environ, HOME=home))
        self.assertEqual(result.returncode, BLOCK, result.stderr)

    def test_other_no_options_are_allowed(self):
        # --no- で始まっても --no-verify の接頭辞でなければ止めない。merge の -n は --no-stat
        for command in ('git commit --no-edit --amend', 'git commit --no-status -m "x"',
                        "git merge -n work", "git merge --no-ff work"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.repo_with_hooks), ALLOW)


class TestProtectedBranchMerge(unittest.TestCase):
    """保護ブランチ (main / master) 上でのローカルマージの判定。

    取り込みは必ずPRで行う（2026-10-22、ユーザーの判断）。git merge は git commit を通らずに
    コミットを作るので、直接コミットの判定では止まらなかった。
    """

    @classmethod
    def setUpClass(cls):
        cls._tmps = [tempfile.TemporaryDirectory() for _ in range(3)]
        cls.on_main = make_repo(cls._tmps[0].name, with_hooks=False, branch="main")
        cls.on_master = make_repo(cls._tmps[1].name, with_hooks=False, branch="master")
        cls.on_feature = make_repo(cls._tmps[2].name, with_hooks=False, branch="feat/x")

    @classmethod
    def tearDownClass(cls):
        for tmp in cls._tmps:
            tmp.cleanup()

    def test_merge_on_main_is_blocked(self):
        self.assertEqual(run_guard("git merge feat/x", cwd=self.on_main), BLOCK)

    def test_merge_on_master_is_blocked(self):
        self.assertEqual(run_guard("git merge --no-ff feat/x", cwd=self.on_master), BLOCK)

    def test_fast_forward_only_merge_on_main_is_blocked(self):
        # --ff-only でも、手元の作業ブランチを取り込めばPRを通らずにmainが進む
        self.assertEqual(run_guard("git merge --ff-only feat/x", cwd=self.on_main), BLOCK)

    def test_merge_with_git_c_into_main_is_blocked(self):
        self.assertEqual(run_guard(f"git -C {self.on_main} merge feat/x"), BLOCK)

    def test_merge_chained_after_checkout_is_blocked_when_cwd_is_main(self):
        self.assertEqual(run_guard("git fetch && git merge origin/feat/x", cwd=self.on_main), BLOCK)

    def test_abort_on_main_is_allowed(self):
        # 進行中のマージをやめる操作は、mainを進めない
        for command in ("git merge --abort", "git merge --quit"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), ALLOW)

    def test_abbreviated_abort_on_main_is_allowed(self):
        # git は長いオプションを一意な接頭辞まで縮められる（gitcli(7)）。--abo は --abort
        for command in ("git merge --abo", "git merge --abor"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), ALLOW)

    def test_abbreviated_abort_as_option_value_is_blocked(self):
        self.assertEqual(run_guard("git merge -m --abo feat/x", cwd=self.on_main), BLOCK)

    def test_abort_as_option_value_is_blocked(self):
        # -m の値として --abort を渡すと、マージは実行される
        self.assertEqual(run_guard("git merge -m --abort feat/x", cwd=self.on_main), BLOCK)

    def test_switch_to_main_then_merge_is_blocked(self):
        # フックは実行前のブランチしか見られない。finishing-a-development-branch の手順の形
        for command in ("git checkout main && git pull && git merge feat/x",
                        "git switch main; git merge feat/x"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_feature), BLOCK)

    def test_merge_on_feature_branch_is_allowed(self):
        # 作業ブランチに main を取り込むのは、PRの前の普通の操作
        self.assertEqual(run_guard("git merge main", cwd=self.on_feature), ALLOW)

    def test_pull_on_main_is_allowed(self):
        # main をリモートに合わせる形。オプションの値（-X theirs など）を取り込む ref と読まない
        for command in ("git pull", "git pull --ff-only", "git pull origin", "git pull origin HEAD",
                        "git pull origin main", "git pull --ff-only origin main",
                        "git pull --rebase origin main", "git pull origin refs/heads/main",
                        "git pull -X theirs origin main", "git pull --depth 1 origin main",
                        "git pull -Xtheirs origin main", "git pull --strategy=ort origin main"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), ALLOW)

    def test_pull_of_another_branch_on_protected_branch_is_blocked(self):
        # git merge feat/x と同じ結果になる
        for command in ("git pull origin feat/x", "git pull --ff-only origin feat/x",
                        "git pull . feat/x", "git pull origin main feat/x",
                        "git pull origin +feat/x", "git pull origin feat/x:main",
                        "git pull -X theirs origin feat/x", "git pull --rebase origin feat/x",
                        "git fetch && git pull origin feat/x", "rtk git pull origin feat/x"):
            for repo in (self.on_main, self.on_master):
                with self.subTest(command=command, repo=repo.name):
                    self.assertEqual(run_guard(command, cwd=repo), BLOCK)

    def test_pull_on_feature_branch_is_allowed(self):
        for command in ("git pull origin main", "git pull --rebase origin main", "git pull origin feat/x"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_feature), ALLOW)

    def test_pull_after_switch_is_judged_by_the_branch_switched_to(self):
        for command in ("git switch main && git pull origin feat/x",
                        "git checkout master && git pull origin feat/x",
                        "git switch - && git pull origin feat/x",
                        'cd "$REPO" && git pull origin feat/x'):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_feature), BLOCK)
        for command in ("git switch main && git pull --ff-only origin main",
                        "git switch feat/x && git pull origin feat/x",
                        "git switch -c feat/y main && git pull origin feat/x",
                        "git switch feat/x && git pull origin main",
                        'git switch "$B" && git pull origin "$B"',
                        'cd "$REPO" && git pull --ff-only origin main'):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), ALLOW)

    def test_checkout_that_restores_files_is_not_a_switch(self):
        # ファイルを戻す checkout はブランチを変えないので、実行前のブランチで判定する
        for repo in (self.on_main, self.on_feature):
            (repo / "lock.json").write_text("{}")
        for restore in ("git checkout .", "git checkout lock.json", "git checkout -- lock.json",
                        "git checkout HEAD -- lock.json", "git checkout feat/x -- lock.json",
                        "git checkout feat/x lock.json"):
            command = f"{restore} && git pull origin feat/x"
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), BLOCK)
        for command in ("git checkout main -- lock.json && git pull origin feat/x",
                        "git checkout main && git checkout . && git pull origin main"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_feature), ALLOW)
        for command in ("git checkout feat/x && git pull origin feat/x",
                        "git checkout -b feat/y origin/feat/x && git pull origin feat/x"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command, cwd=self.on_main), ALLOW)

    def test_pull_message_shows_how_to_update_the_branch(self):
        result = run_guard_output("git pull origin feat/x", cwd=self.on_main)
        self.assertIn("git pull --ff-only", result.stderr)


class TestProtectedBranchCommit(unittest.TestCase):
    """保護ブランチ (main / master) への直接コミットの判定。

    「作業前にブランチを切る」は CLAUDE.md の散文ルールだったが、守らなくても
    何も起きないため強制力が無かった。コミット時点で機構的に止める。
    """

    @classmethod
    def setUpClass(cls):
        cls._tmps = [tempfile.TemporaryDirectory() for _ in range(4)]
        cls.on_main = make_repo(cls._tmps[0].name, with_hooks=False, branch="main")
        cls.on_master = make_repo(cls._tmps[1].name, with_hooks=False, branch="master")
        cls.on_feature = make_repo(cls._tmps[2].name, with_hooks=False, branch="feat/x")
        cls.unborn_main = make_repo(
            cls._tmps[3].name, with_hooks=False, branch="main", with_commit=False)

    @classmethod
    def tearDownClass(cls):
        for tmp in cls._tmps:
            tmp.cleanup()

    def test_commit_on_main_is_blocked(self):
        self.assertEqual(run_guard('git commit -m "x"', cwd=self.on_main), BLOCK)

    def test_commit_on_master_is_blocked(self):
        self.assertEqual(run_guard('git commit -m "x"', cwd=self.on_master), BLOCK)

    def test_amend_on_main_is_blocked(self):
        self.assertEqual(run_guard("git commit --amend --no-edit", cwd=self.on_main), BLOCK)

    def test_heredoc_commit_on_main_is_blocked(self):
        # ヒアドキュメント本体は取り除かれるが、実行されるのは git commit なので止める
        command = "git commit -F - <<'EOF'\nfeat: x\nEOF"
        self.assertEqual(run_guard(command, cwd=self.on_main), BLOCK)

    def test_heredoc_nested_in_command_substitution_on_main_is_blocked(self):
        # CLAUDE.md が指定する `git commit -m "$(cat <<'EOF' ... EOF)"` の形。
        # ヒアドキュメント終端の直後にコマンド置換の閉じ括弧 `)"` が別行に落ちるため、
        # 行ごとに shlex へ渡す実装では引用符が閉じずパース不能になり、
        # コマンド全体の検査(保護ブランチ判定含む)が素通りしていた。
        command = (
            "git add foo && git commit -m \"$(cat <<'EOF'\n"
            "feat: x\n"
            "\n"
            "Co-Authored-By: t <t@example.com>\n"
            "EOF\n"
            ")\""
        )
        self.assertEqual(run_guard(command, cwd=self.on_main), BLOCK)

    def test_commit_chained_after_git_add_is_blocked(self):
        # && で連結されていても各サブコマンドを見るので検出できる
        self.assertEqual(
            run_guard('git add -A && git commit -m "x"', cwd=self.on_main), BLOCK)

    def test_commit_chained_with_line_continuation_is_blocked(self):
        # 実際に踏んだ形: `&& \` の行継続 + `-C` + ヒアドキュメントネストの組み合わせ。
        # 行継続を素通しすると `\ngit` のような壊れたトークンになり検出をすり抜けていた。
        command = (
            'echo x >> f && \\\n'
            f'git -C {self.on_main} add f && \\\n'
            f'git -C {self.on_main} commit -m "$(cat <<\'EOF\'\n'
            'feat: x\n'
            'EOF\n'
            ')"'
        )
        self.assertEqual(run_guard(command), BLOCK)

    def test_commit_on_feature_branch_is_allowed(self):
        self.assertEqual(run_guard('git commit -m "x"', cwd=self.on_feature), ALLOW)

    def test_initial_commit_on_main_is_allowed(self):
        # まだ1つもコミットが無いリポジトリの初回コミットはブランチを切りようがない
        self.assertEqual(run_guard('git commit -m "init"', cwd=self.unborn_main), ALLOW)

    def test_commit_outside_git_repo_is_allowed(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(run_guard('git commit -m "x"', cwd=plain), ALLOW)

    def test_commit_on_detached_head_is_allowed(self):
        # detached HEAD は名前付きブランチ上に無いため保護対象ではない
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp, with_hooks=False, branch="main")
            git(repo, "checkout", "-q", "--detach")
            self.assertEqual(run_guard('git commit -m "x"', cwd=repo), ALLOW)

    def test_dash_c_target_repo_is_used_for_judgement(self):
        # `git -C <main のリポジトリ>` は cwd ではなくそちらのブランチで判定する
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(
                run_guard(f'git -C {self.on_main} commit -m "x"', cwd=plain), BLOCK)

    def test_push_to_main_is_not_blocked(self):
        # 対象はコミットのみ。push は既存の --force 判定の管轄
        self.assertEqual(run_guard("git push origin main", cwd=self.on_main), ALLOW)

    def test_commit_word_in_other_command_is_allowed(self):
        self.assertEqual(run_guard('echo "git commit -m x"', cwd=self.on_main), ALLOW)


def run_guard_in(command, payload_cwd, process_cwd):
    """payload の cwd と hook プロセスの cwd を別々に指定して実行する。"""
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(payload_cwd)}
    return subprocess.run(
        PATIENT_GUARD,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(process_cwd),
    )


class TestNestedRepositoryTarget(unittest.TestCase):
    """コマンド内の cd と相対 -C を、payload の cwd 基準で解決して判定する。

    payload の cwd は前回までの cd に追従するが、同じコマンド内の cd は反映されない。
    親リポジトリの main を理由に、子リポジトリの作業ブランチのコミットを止めていた。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.parent_main = self.repo("parent-main", "main")
        self.child_work = self.repo("parent-main/child", "work")
        self.parent_work = self.repo("parent-work", "work")
        self.child_main = self.repo("parent-work/child", "main")
        self.elsewhere = self.base / "elsewhere"
        self.elsewhere.mkdir()

    def repo(self, relative, branch, with_hooks=False):
        path = self.base / relative
        path.mkdir(parents=True)
        return make_repo(path, with_hooks=with_hooks, branch=branch)

    def test_cd_into_child_on_work_branch_is_allowed(self):
        result = run_guard_in('cd child && git commit -m "x"', self.parent_main, self.parent_main)
        self.assertEqual(result.returncode, ALLOW, result.stderr)

    def test_cd_into_child_on_main_is_blocked(self):
        result = run_guard_in('cd child && git commit -m "x"', self.parent_work, self.parent_work)
        self.assertEqual(result.returncode, BLOCK)
        self.assertIn("保護ブランチ", result.stderr)

    def test_relative_dash_c_is_resolved_from_payload_cwd(self):
        # hook プロセスの cwd が別の場所でも、相対パスは payload の cwd を基準にする
        allowed = run_guard_in('git -C child commit -m "x"', self.parent_main, self.elsewhere)
        self.assertEqual(allowed.returncode, ALLOW, allowed.stderr)
        blocked = run_guard_in('git -C child commit -m "x"', self.parent_work, self.elsewhere)
        self.assertEqual(blocked.returncode, BLOCK)

    def test_dash_c_after_cd_is_resolved_from_moved_directory(self):
        result = run_guard_in('cd .. && git -C parent-main/child commit -m "x"',
                              self.parent_work, self.parent_work)
        self.assertEqual(result.returncode, ALLOW, result.stderr)

    def test_unresolvable_cd_before_commit_is_blocked_with_guidance(self):
        for command in ('cd "$DIR" && git commit -m "x"',
                        'cd - && git commit -m "x"',
                        'cd $(git rev-parse --show-toplevel) && git commit -m "x"',
                        'pushd child && git commit -m "x"'):
            with self.subTest(command=command):
                result = run_guard_in(command, self.parent_work, self.parent_work)
                self.assertEqual(result.returncode, BLOCK)
                self.assertIn("特定できません", result.stderr)
                self.assertIn("git -C", result.stderr)

    def test_unresolvable_cd_without_commit_is_allowed(self):
        # 止めるのは commit を含むときだけ。範囲を広げると hook ごと外される
        result = run_guard_in('cd "$DIR" && ls', self.parent_main, self.parent_main)
        self.assertEqual(result.returncode, ALLOW, result.stderr)

    def test_no_verify_after_cd_checks_moved_repository(self):
        # 検証フックの有無も、移動先のリポジトリで判定する
        hooked = self.repo("elsewhere/hooked", "work", with_hooks=True)
        result = run_guard_in(f'cd {hooked} && git commit --no-verify -m "x"',
                              self.parent_work, self.parent_work)
        self.assertEqual(result.returncode, BLOCK)
        self.assertIn("--no-verify", result.stderr)


class TrackingFixture(unittest.TestCase):
    """main のリポジトリ・その中の作業ブランチの子・作業ブランチの別リポジトリを用意する。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.main_repo = self.repo("main-repo", "main", with_hooks=True)
        self.child = self.repo("main-repo/child", "work")
        self.feature = self.repo("feature-repo", "work")
        (self.main_repo / "docs").mkdir()
        (self.feature / "docs-link").symlink_to(self.main_repo / "docs")

    def repo(self, relative, branch, with_hooks=False):
        path = self.base / relative
        path.mkdir(parents=True)
        return make_repo(path, with_hooks=with_hooks, branch=branch)

    def assert_blocked(self, command, cwd):
        result = run_guard_in(command, cwd, cwd)
        self.assertEqual(result.returncode, BLOCK, f"{command}: {result.stderr}")


class TestGitCalledByPath(unittest.TestCase):
    """git をパス付きで呼んでも、素の git と同じ判定にすること。

    check-rtk-exclusions.py が /usr/bin/git で打ち直すよう案内するので、ふだんの作業でも使う形である。
    """

    def test_judged_the_same_as_plain_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp, with_hooks=True, branch="main")
            for path in ("/usr/bin/git", "/opt/homebrew/bin/git", "command /usr/bin/git", "rtk /usr/bin/git"):
                for args in ("commit -m x", "commit --no-verify -m x", "push --force origin main",
                             "push origin --delete main", "merge feat/x", "pull origin feat/x",
                             "branch -D feat/x", "reset --hard"):
                    with self.subTest(path=path, args=args):
                        self.assertEqual(run_guard(f"{path} {args}", cwd=repo), BLOCK)
                for args in ("log --oneline", "branch -a", "status", "pull --ff-only", "push origin feat/x"):
                    with self.subTest(path=path, args=args):
                        self.assertEqual(run_guard(f"{path} {args}", cwd=repo), ALLOW)

    def test_other_commands_named_like_git_are_allowed(self):
        for command in ("/usr/local/bin/git-lfs push --force origin main", "ls /usr/bin/git"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), ALLOW)


class TestDirectoryTrackingFailsClosed(TrackingFixture):
    """cd を信じすぎて、実際のコミット先ではない場所で判定しないこと（レビュー指摘）。"""

    def test_failed_cd_keeps_previous_directory(self):
        for command in ('cd nope; git commit -m "x"',
                        'cd nope || git commit -m "x"',
                        'cd nope; git commit --no-verify -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_cd_that_may_not_take_effect_keeps_previous_directory(self):
        for command in ('cd child | git commit -m "x"',
                        'cd child & git commit -m "x"',
                        'false && cd child; git commit -m "x"',
                        'cd child; git commit -m "x"',
                        '(cd child) && git commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_physical_parent_of_symlink_is_not_resolved_textually(self):
        for command in ('cd -P docs-link/.. && git commit -m "x"',
                        'git -C docs-link/.. commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.feature)

    def test_cd_forms_the_hook_cannot_expand_are_unresolved(self):
        for command in ('cd ~- && git commit -m "x"',
                        'cd feat* && git commit -m "x"',
                        'cd {a,b} && git commit -m "x"',
                        'CDPATH=.. cd main-repo && git commit -m "x"',
                        'export CDPATH=..; cd main-repo && git commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.feature)

    def test_repeated_dash_c_is_cumulative(self):
        self.assert_blocked(f'git -C {self.base} -C main-repo commit -m "x"', self.feature)

    def test_operator_glued_to_newline_or_paren_still_splits(self):
        for command in ('git add . &&\ngit commit -m "x"',
                        'echo a;(git commit -m "x")'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_cd_into_child_with_and_is_still_allowed(self):
        result = run_guard_in('cd child && git commit -m "x"', self.main_repo, self.main_repo)
        self.assertEqual(result.returncode, ALLOW, result.stderr)

class TestPrefixesAndChains(TrackingFixture):
    """再レビューの指摘: 前置き・リダイレクト・連鎖の切れ目で判定対象を見失わないこと。"""

    def assert_allowed(self, command, cwd):
        result = run_guard_in(command, cwd, cwd)
        self.assertEqual(result.returncode, ALLOW, f"{command}: {result.stderr}")

    def test_directory_created_in_same_command_is_unresolved(self):
        for command in (f'ln -s {self.main_repo} m && cd m && git commit -m "x"',
                        f'ln -s {self.main_repo} m && git -C m commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.feature)

    def test_dash_c_forms_the_hook_cannot_expand_are_unresolved(self):
        for command in (f'git -C {self.base}/main-rep? commit -m "x"',
                        f'git -C {{x,{self.main_repo}}} commit -m "x"',
                        'git -C ~- commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.feature)

    def test_broken_and_chain_restores_earlier_directories(self):
        for command in ('cd child && true; git commit -m "x"',
                        'cd child && true || git commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_prefixes_and_redirections_do_not_hide_commit(self):
        for command in ('echo a;>/dev/null git commit -m "x"',
                        '2>/dev/null git commit -m "x"',
                        'time git commit -m "x"',
                        'exec git commit -m "x"',
                        'nohup git commit -m "x"',
                        '! git commit -m "x"',
                        'if git commit -m "x"; then :; fi',
                        '{ git commit -m "x"; }',
                        'command git commit -m "x"',
                        'env X=1 git commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_builtin_cd_is_tracked(self):
        self.assert_blocked(f'builtin cd {self.main_repo} && git commit -m "x"', self.feature)

    def test_intended_forms_are_not_over_blocked(self):
        for command in ('git status && cd child && git commit -m "x"',
                        'cd child 2>/dev/null && git commit -m "x"',
                        f'cd "$X" && git -C {self.child} commit -m "x"'):
            with self.subTest(command=command):
                self.assert_allowed(command, self.main_repo)

class TestRtkWrapper(TrackingFixture):
    """設定が使わせている rtk の形（codex/RTK.md）で、git の判定を見失わないこと。

    RTK.md は「Always prefix shell commands with `rtk`」と指示し、`rtk proxy <cmd>` も載せている。
    それ以外のラッパーと rtk のサブコマンド（err / summary / run など）は対象外。
    """

    def assert_allowed(self, command, cwd):
        result = run_guard_in(command, cwd, cwd)
        self.assertEqual(result.returncode, ALLOW, f"{command}: {result.stderr}")

    def test_rtk_forms_taught_by_rtk_md_do_not_hide_git(self):
        for command in ('rtk git commit -m "x"',
                        'rtk -v git commit -m "x"',
                        'rtk --ultra-compact git commit -m "x"',
                        'rtk proxy git commit -m "x"',
                        'rtk git push --no-verify origin work'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_ordinary_rtk_commands_are_not_over_blocked(self):
        for command, cwd in (('rtk git status', self.main_repo),
                             ('rtk git commit -m "x"', self.feature),
                             ('rtk env', self.main_repo),
                             ('rtk gain', self.main_repo)):
            with self.subTest(command=command):
                self.assert_allowed(command, cwd)


class TestFinalReviewFindings(TrackingFixture):
    """最終確認の指摘: 実行されない cd、リダイレクト除去の副作用、引用符付きの演算子。"""

    def test_cd_that_may_be_skipped_does_not_replace_candidates(self):
        for command in ('true || cd child && git commit -m "x"',
                        'echo | cd child && git commit -m "x"'):
            with self.subTest(command=command):
                self.assert_blocked(command, self.main_repo)

    def test_cd_after_semicolon_still_replaces(self):
        result = run_guard_in('git status; cd child && git commit -m "x"',
                              self.main_repo, self.main_repo)
        self.assertEqual(result.returncode, ALLOW, result.stderr)

    def test_redirect_to_block_device_is_still_blocked(self):
        for command in ("dd if=/dev/zero > /dev/sda", "echo x >/dev/sda"):
            with self.subTest(command=command):
                self.assertEqual(run_guard(command), BLOCK)

    def test_quoted_operator_in_message_does_not_hide_flags(self):
        # 作業ブランチ・検証フックありのリポジトリで、--no-verify だけが判定材料になる形にする
        hooked_work = self.repo("hooked-work", "work", with_hooks=True)
        for command in ('git commit -m ">" --no-verify',
                        "git commit -m '>>' -n",
                        'git commit -m "<" --no-verify',
                        "git commit -m ';' --no-verify",
                        'git commit -m "a && b" --no-verify',
                        r'git commit -m x\; --no-verify'):
            with self.subTest(command=command):
                result = run_guard_in(command, hooked_work, hooked_work)
                self.assertEqual(result.returncode, BLOCK, f"{command}: {result.stderr}")
                self.assertIn("--no-verify", result.stderr)

class TestCommentsAndParseFailures(TrackingFixture):
    """最終確認の指摘: コメント内の引用符、語の途中の #、パース失敗で素通ししないこと。"""

    def setUp(self):
        super().setUp()
        self.hooked_work = self.repo("hooked-work", "work", with_hooks=True)

    def assert_no_verify_blocked(self, command):
        result = run_guard_in(command, self.hooked_work, self.hooked_work)
        self.assertEqual(result.returncode, BLOCK, f"{command}: {result.stderr}")

    def test_quote_inside_comment_does_not_desync_operators(self):
        for command in ("# don't skip the hooks\ngit add . && git commit --no-verify -m x",
                        '# say "hi\ngit add . ; git commit --no-verify -m x'):
            with self.subTest(command=command):
                self.assert_no_verify_blocked(command)

    def test_hash_in_middle_of_word_is_not_a_comment(self):
        self.assert_no_verify_blocked("curl http://h/p#frag; git commit --no-verify -m x")

    def test_hash_inside_quotes_is_not_a_comment(self):
        self.assert_no_verify_blocked('git commit -m "fix #12" --no-verify')

    def test_unparseable_command_with_commit_fails_closed(self):
        for command in ("echo $'\\''; git commit --no-verify -m x",
                        'echo "$(printf \'"\')"; git commit --no-verify -m x'):
            with self.subTest(command=command):
                self.assert_no_verify_blocked(command)

    def test_hash_after_escaped_space_is_not_a_comment(self):
        for command in ("git commit -m fix\\ #12 --no-verify",
                        "echo a\\ #x; git commit --no-verify -m y"):
            with self.subTest(command=command):
                self.assert_no_verify_blocked(command)

    def test_backslash_newline_does_not_continue_a_comment(self):
        self.assert_no_verify_blocked("echo x # note \\\ngit commit --no-verify -m y")

    def test_hash_after_closing_paren_is_not_a_comment(self):
        self.assert_no_verify_blocked("echo $(pwd)#x; git commit --no-verify -m y")

    def test_unparseable_command_with_git_or_device_fails_closed(self):
        for command in ("echo $'\\''; git \"com\"mit -m x",
                        "echo $'\\'' ; echo x >/dev/sda"):
            with self.subTest(command=command):
                self.assert_no_verify_blocked(command)

    def test_comment_only_and_unrelated_parse_failure_are_allowed(self):
        for command in ("# just a comment", 'echo "unterminated'):
            with self.subTest(command=command):
                result = run_guard_in(command, self.main_repo, self.main_repo)
                self.assertEqual(result.returncode, ALLOW, result.stderr)

class TestDestructivePushTarget(TrackingFixture):
    """force push / 削除の宛先ブランチも、commit と同じ候補集合から判定する。"""

    def assert_result(self, command, cwd, expected):
        result = run_guard_in(command, cwd, cwd)
        self.assertEqual(result.returncode, expected, f"{command}: {result.stderr}")

    def test_force_push_after_cd_uses_moved_repository(self):
        self.assert_result("cd child && git push --force", self.main_repo, ALLOW)
        self.assert_result(f"cd {self.main_repo} && git push --force", self.feature, BLOCK)

    def test_force_push_with_dash_c_uses_that_repository(self):
        self.assert_result(f"git -C {self.main_repo} push --force", self.feature, BLOCK)

    def test_force_push_with_unresolved_directory_and_implicit_branch_is_blocked(self):
        self.assert_result('cd "$X" && git push --force', self.feature, BLOCK)

    def test_push_option_value_ending_in_o_does_not_hide_the_remote(self):
        # -oxo は値 "xo" の push option。次のトークンを値として読み飛ばすと origin を見失い、
        # main を現在のブランチ（work）への push と読んで通す（2026-10-23 のセキュリティレビュー）
        for command in ("git push -f -oxo origin main", "git push -d -oxo origin main"):
            with self.subTest(command=command):
                self.assert_result(command, self.feature, BLOCK)

    def test_digit_flags_in_cluster_still_count_as_force_or_delete(self):
        # git push は -4 / -6 もまとめ書きできる。-4f は force push（2026-10-23 に実機で確認）
        for command in ("git push -4f origin main", "git push -f6 origin main", "git push -4d origin main"):
            with self.subTest(command=command):
                self.assert_result(command, self.feature, BLOCK)

    def test_abbreviated_long_option_value_is_not_read_as_remote(self):
        # --push-o は --push-option の略記で、次のトークンを値に取る（2026-10-23 に実機で確認）
        for command in ("git push --force --push-o x origin", "git push --force --rece x origin"):
            with self.subTest(command=command):
                self.assert_result(command, self.main_repo, BLOCK)

    def test_explicit_refspec_does_not_need_the_directory(self):
        self.assert_result('cd "$X" && git push --force origin feature-x', self.feature, ALLOW)

    def git_config(self, repo, *args):
        subprocess.run(["git", "-C", str(repo), "config", *args], check=True)

    def test_omitted_refspec_with_non_default_push_default_is_blocked(self):
        # upstream / matching では、同名のブランチ以外へ push されうる
        for value in ("upstream", "matching", "tracking"):
            with self.subTest(value=value):
                self.git_config(self.feature, "push.default", value)
                self.assert_result("git push --force", self.feature, BLOCK)

    def test_omitted_refspec_with_simple_push_default_is_allowed(self):
        self.git_config(self.feature, "push.default", "simple")
        self.assert_result("git push --force", self.feature, ALLOW)

    def test_matching_push_inside_repository_is_blocked(self):
        # 現在のブランチを特定できても、`:` / `+:` は main を含む全ブランチへ向かう
        self.assert_result("git push -f origin :", self.feature, BLOCK)
        self.assert_result("git push origin +:", self.feature, BLOCK)

    def test_omitted_refspec_with_command_line_config_is_blocked(self):
        # `git -c` で渡した設定は、フックが読む git config には現れない
        self.assert_result("git -c push.default=upstream push --force", self.feature, BLOCK)
        self.assert_result(f"git -C {self.feature} -c push.default=upstream push --force", self.feature, BLOCK)

    def test_omitted_refspec_with_mirror_remote_is_blocked(self):
        self.git_config(self.feature, "remote.origin.mirror", "true")
        self.assert_result("git push --force origin", self.feature, BLOCK)

    def test_omitted_refspec_with_remote_push_config_is_blocked(self):
        self.git_config(self.feature, "remote.origin.push", "refs/heads/work:refs/heads/main")
        self.assert_result("git push --force origin", self.feature, BLOCK)
        self.assert_result("git push --force", self.feature, BLOCK)


class TestSlowGitFailsClosed(unittest.TestCase):
    """git の照会が時間内に終わらないとき、「検査できなかった」を「問題なし」に畳まないこと。

    全件テストを並列に流したときに、main へのコミットが通る失敗が1回だけ出て気づいた。
    git を遅くする shim を PATH の先頭に置き、引数が SLOW_GIT_MATCH を含む呼び出しだけを遅らせる。
    遅らせた呼び出しがあったことは、shim の隣の git.matched で分かる。
    """

    SLOW_SEC = "5"  # guard の GIT_TIMEOUT_SEC（3秒）を確実に超える

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        shim_dir = base / "bin"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        write_stub(
            shim,
            'case " $* " in *"$SLOW_GIT_MATCH"*) : > "$0.matched"; sleep "$SLOW_GIT_SEC" ;; esac\n'
            f'exec "{shutil.which("git")}" "$@"\n')
        self.shim_dir = shim_dir
        self.matched = shim_dir / "git.matched"
        for name in ("main", "hooks", "custom", "feature"):
            (base / name).mkdir()
        self.on_main = make_repo(base / "main", with_hooks=False, branch="main")
        self.with_hooks = make_repo(base / "hooks", with_hooks=True)
        self.custom_hooks = make_repo(base / "custom", with_hooks=False)
        self.feature = make_repo(base / "feature", with_hooks=False)
        hooks = self.custom_hooks / "githooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        (hooks / "pre-commit").chmod(0o755)
        git(self.custom_hooks, "config", "core.hooksPath", "githooks")

    def run_slow(self, command, cwd, match, path=None, guard=(sys.executable, str(GUARD))):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        env = dict(os.environ, PATH=path or f"{self.shim_dir}:{os.environ['PATH']}",
                   SLOW_GIT_MATCH=match, SLOW_GIT_SEC=self.SLOW_SEC)
        return subprocess.run(guard, input=json.dumps(payload),
                              capture_output=True, text=True, cwd=str(cwd), env=env)

    def assert_blocked_as_unchecked(self, command, cwd, match, path=None):
        result = self.run_slow(command, cwd, match, path)
        self.assertEqual(result.returncode, BLOCK, f"{command} ({match}): {result.stderr}")
        # 判定できないときの止め方はほかにもあるので、git の照会の失敗で止めたことまで確かめる
        self.assertIn("終わらないか、起動できなかった", result.stderr)

    def test_slow_branch_lookup_blocks_commit(self):
        self.assert_blocked_as_unchecked('git commit -m "x"', self.on_main, "symbolic-ref")

    def test_slow_ancestor_check_blocks_branch_delete(self):
        # 祖先判定が時間内に終わらなければ、マージ済みかどうか分からないので止める
        head = git(self.feature, "rev-parse", "HEAD").stdout.strip()
        git(self.feature, "update-ref", "refs/remotes/origin/main", head)
        git(self.feature, "branch", "merged")
        self.assert_blocked_as_unchecked("git branch -d merged", self.feature, "merge-base")

    def test_slow_head_lookup_blocks_commit(self):
        self.assert_blocked_as_unchecked('git commit -m "x"', self.on_main, "--verify")

    def test_slow_git_dir_lookup_blocks_no_verify(self):
        self.assert_blocked_as_unchecked(
            'git commit --no-verify -m "x"', self.with_hooks, "--absolute-git-dir")
        # 下の「照会しない」テストが頼る記録が、照会したときには残ることを確かめる
        self.assertTrue(self.matched.exists())

    def test_slow_hooks_path_lookup_blocks_no_verify(self):
        self.assert_blocked_as_unchecked(
            'git commit --no-verify -m "x"', self.custom_hooks, "core.hooksPath")

    def test_git_that_cannot_start_blocks_commit(self):
        empty = Path(self.tmp.name) / "empty-bin"
        empty.mkdir()
        self.assert_blocked_as_unchecked('git commit -m "x"', self.on_main, "", path=str(empty))

    def test_slow_lookup_the_commit_does_not_need_is_not_blocked(self):
        # 作業ブランチへの --no-verify の無いコミットは git-dir を照会しない。遅くても通る。
        # 負荷が高いと、必要なほうの照会が3秒を超えて止まるので、制限を延ばし、照会しなかったことは記録で確かめる
        result = self.run_slow('git commit -m "x"', self.feature, "--absolute-git-dir", guard=PATIENT_GUARD)
        self.assertEqual(result.returncode, ALLOW, result.stderr)
        self.assertFalse(self.matched.exists(), "必要の無い git-dir を照会している")

    def test_commands_without_git_lookup_are_not_slowed_or_blocked(self):
        result = self.run_slow("ls", self.on_main, " ")
        self.assertEqual(result.returncode, ALLOW, result.stderr)


class TestUnexpectedErrorFailsClosed(unittest.TestCase):
    """想定していない例外で落ちたとき、判定の対象になりうるコマンドを通さないこと。

    Python は例外で落ちると 1 で終わる。PreToolUse が止めるのは 2 だけなので、1 では通ってしまう。
    すべて止めるとフックに不具合があるときに Bash を使えなくなるので、対象になりうる語があるときに限る。
    """

    def run_raw(self, payload, cwd=NEUTRAL_DIR):
        return subprocess.run(PATIENT_GUARD, input=json.dumps(payload), capture_output=True, text=True, cwd=cwd)

    def run_in_removed_directory(self, command):
        """作業ディレクトリが消えた状態で起動する。os.getcwd() が FileNotFoundError を投げる。"""
        with tempfile.TemporaryDirectory() as base:
            gone = Path(base) / "gone"
            gone.mkdir()
            script = 'cd "$1" && rmdir "$1" && shift && exec "$@"'
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            return subprocess.run(["/bin/sh", "-c", script, "sh", str(gone), *PATIENT_GUARD],
                                  input=json.dumps(payload), capture_output=True, text=True)

    def test_risky_command_is_blocked(self):
        for command in ("git commit -m x", "git push --force origin main", "rm -rf /"):
            with self.subTest(command=command):
                result = self.run_in_removed_directory(command)
                self.assertEqual(result.returncode, BLOCK, result.stderr)
                self.assertIn("FileNotFoundError", result.stderr)

    def test_other_command_is_allowed(self):
        result = self.run_in_removed_directory("ls -la")
        self.assertEqual(result.returncode, ALLOW, result.stderr)

    def test_unexpected_payload_shape_is_judged_by_its_text(self):
        for payload, expected in ((["git commit -m x"], BLOCK), (["ls"], ALLOW),
                                  ({"tool_name": "Bash", "tool_input": None}, ALLOW),
                                  ({"tool_input": {"command": ["git", "commit"]}}, BLOCK)):
            with self.subTest(payload=payload):
                result = self.run_raw(payload)
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_invalid_utf8_is_judged_by_the_rest_of_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp, with_hooks=False, branch="main")
            body = json.dumps({"tool_input": {"command": "git commit -m X"}, "cwd": str(repo)}).encode()
            result = subprocess.run(PATIENT_GUARD, input=body.replace(b"X", b"\xff"), capture_output=True,
                                    cwd=str(repo), env=dict(os.environ, LC_ALL="en_US.UTF-8"))
        self.assertEqual(result.returncode, BLOCK, result.stderr)

    def test_risky_word_outside_the_command_does_not_block(self):
        # cwd などのパスに git という語があるだけで、すべての Bash を止めない
        with tempfile.TemporaryDirectory() as base:
            missing = str(Path(base) / "git")
            result = self.run_raw({"tool_input": {"command": "ls"}, "cwd": [missing]})
        self.assertEqual(result.returncode, ALLOW, result.stderr)


class TestUnmergedBranchDeletion(unittest.TestCase):
    """origin/main（無ければ origin/master）に取り込まれていないローカルブランチの削除を止めること。

    `git branch -d` は upstream に取り込まれていれば消せるため、main に未マージでも
    push 済みなら通ってしまう（2026-11-03 に実際に起きた）。upstream ではなく
    origin/main の祖先かどうかで判定する。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        (self.base / "repo").mkdir()
        self.repo = make_repo(self.base / "repo", with_hooks=False, branch="work")
        head = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "update-ref", "refs/remotes/origin/main", head)
        # merged は origin/main と同じコミット、merged2 も同じ。unmerged はその先に1コミット進む
        git(self.repo, "branch", "merged")
        git(self.repo, "branch", "merged2")
        git(self.repo, "switch", "-q", "-c", "unmerged")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "unmerged work")
        git(self.repo, "switch", "-q", "work")

    def assert_blocked(self, command, cwd=None):
        result = run_guard_output(command, cwd or self.repo)
        self.assertEqual(result.returncode, BLOCK, f"{command}: {result.stderr}")
        return result

    def assert_allowed(self, command, cwd=None):
        result = run_guard_output(command, cwd or self.repo)
        self.assertEqual(result.returncode, ALLOW, f"{command}: {result.stderr}")

    def test_delete_flags_on_unmerged_branch_are_blocked(self):
        for command in ("git branch -d unmerged",
                        "git branch -D unmerged",
                        "git branch --delete unmerged",
                        "git branch --delete --force unmerged",
                        "git branch -df unmerged",
                        "git branch -fd unmerged",
                        "git branch --del unmerged",
                        "git branch -d -- unmerged",
                        "rtk git branch -D unmerged"):
            with self.subTest(command=command):
                self.assert_blocked(command)

    def test_delete_merged_branch_is_allowed(self):
        for command in ("git branch -d merged",
                        "git branch -D merged",
                        "git branch -d merged merged2"):
            with self.subTest(command=command):
                self.assert_allowed(command)

    def test_multiple_branches_block_if_any_is_unmerged(self):
        self.assert_blocked("git branch -d merged unmerged")

    def test_other_branch_commands_are_allowed(self):
        for command in ("git branch", "git branch -v", "git branch -a",
                        "git branch new-branch", "git branch --list 'd*'",
                        "git branch -m unmerged renamed"):
            with self.subTest(command=command):
                self.assert_allowed(command)

    def test_remote_tracking_branch_deletion_is_allowed(self):
        # リモート追跡ブランチは fetch で戻せる
        for command in ("git branch -dr origin/unmerged", "git branch -d -r origin/unmerged",
                        "git branch --delete --remotes origin/unmerged"):
            with self.subTest(command=command):
                self.assert_allowed(command)

    def test_other_directory_is_checked(self):
        outside = self.base / "outside"
        outside.mkdir()
        for command in (f"git -C {self.repo} branch -d unmerged",
                        f"cd {self.repo} && git branch -d unmerged"):
            with self.subTest(command=command):
                self.assert_blocked(command, outside)
        self.assert_allowed(f"git -C {self.repo} branch -d merged", outside)

    def test_unresolved_directory_is_blocked(self):
        self.assert_blocked('cd "$REPO" && git branch -d merged')

    def test_falls_back_to_origin_master(self):
        head = git(self.repo, "rev-parse", "origin/main").stdout.strip()
        git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        git(self.repo, "update-ref", "refs/remotes/origin/master", head)
        self.assert_allowed("git branch -d merged")
        self.assert_blocked("git branch -d unmerged")

    def test_missing_origin_main_and_master_is_blocked(self):
        git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        result = self.assert_blocked("git branch -d merged")
        self.assertIn("origin/main", result.stderr)

    def test_unknown_branch_is_blocked(self):
        self.assert_blocked("git branch -d no-such-branch")

    def test_outside_git_repository_is_blocked(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.assert_blocked("git branch -d merged", outside)

    def test_update_ref_delete_of_local_branch_is_checked(self):
        self.assert_blocked("git update-ref -d refs/heads/unmerged")
        self.assert_allowed("git update-ref -d refs/heads/merged")
        # ローカルブランチ以外の ref は対象外
        self.assert_allowed("git update-ref -d refs/remotes/origin/unmerged")

    def test_delete_merged_is_blocked(self):
        # git 2.56 の --delete-merged は upstream に取り込まれていれば消す。-d と同じ穴で、
        # 消す対象は git が実行時にパターンから決めるため、フックでは列挙できない
        for command in ("git branch --delete-merged 'origin/*'",
                        "git branch --delete-merged=origin/main",
                        "git branch --delete-m origin 'topic-*'"):
            with self.subTest(command=command):
                result = self.assert_blocked(command)
                self.assertIn("--dry-run", result.stderr)

    def test_delete_merged_dry_run_is_allowed(self):
        self.assert_allowed("git branch --dry-run --delete-merged 'origin/*'")

    def test_message_explains_how_to_check(self):
        result = self.assert_blocked("git branch -d unmerged")
        for expected in ("unmerged", "gh pr view", "git fetch --prune", "端末"):
            with self.subTest(expected=expected):
                self.assertIn(expected, result.stderr)


class WrapperNoteTests(unittest.TestCase):
    """ラッパー（guard-dangerous-bash.sh）が止めたとき、つないだコマンドも走っていないと伝える。

    後ろの push まで走ったと誤読すると、していない push を「した」と報告する（ADR 0080）。
    """

    def run_wrapper(self, command, cwd):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        return subprocess.run(["bash", str(GUARD.with_suffix(".sh"))], input=json.dumps(payload),
                              capture_output=True, text=True, cwd=str(cwd))

    def test_blocked_commit_says_the_whole_command_did_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp), with_hooks=False, branch="main")
            result = self.run_wrapper('git commit -m "x" && git push', repo)
        self.assertEqual(result.returncode, BLOCK, result.stderr)
        self.assertIn("保護ブランチ", result.stderr)
        self.assertTrue(result.stderr.rstrip().endswith(NOT_RUN_NOTE), result.stderr)

    def test_allowed_command_has_no_note(self):
        result = self.run_wrapper("git status", NEUTRAL_DIR)
        self.assertEqual((result.returncode, result.stderr), (ALLOW, ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
