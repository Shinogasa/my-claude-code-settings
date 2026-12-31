#!/usr/bin/env python3
"""学習記録store CLIの境界を実Gitと一時HOMEで検証する。"""

import hashlib
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
from learning_store import schema  # noqa: E402

CLI = ROOT / "bin" / "learning-store.py"
FRONTMATTER_KEYS = (
    "schema_version", "id", "event_id", "observed_at", "kind", "mode",
    "capability_id", "scope", "initial_result", "retry_result",
    "transfer_result", "supersedes",
)
# 新規のcode recordは版2で言語とヒント数を持つ（ADR 0059）。decisionの版2とはキーが違う
CODE_V2_KEYS = FRONTMATTER_KEYS[:11] + ("language", "hints", "supersedes")
# 新規のdecision recordは版2で軸を持つ（ADR 0058）
DECISION_V2 = {
    "schema_version": 2,
    "axes": {"tradeoff": "met", "failure_mode": "missing", "assumption_check": "met"},
}


class StoreFixture(unittest.TestCase):
    """一時HOMEと実Gitのstoreを用意するヘルパー。テストは持たない。"""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.env = os.environ.copy()
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.base / "xdg"))
        self.event_id = str(uuid.uuid4())

    def tearDown(self):
        self.temporary.cleanup()

    def cli(self, *arguments, env=None):
        return subprocess.run(
            [sys.executable, str(CLI), *arguments],
            text=True,
            capture_output=True,
            env=env or self.env,
            check=False,
        )

    def cli_with_json(self, value, *record_arguments):
        input_path = self.base / f"input-{uuid.uuid4()}.json"
        input_path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return self.cli("record", *record_arguments, "--input", str(input_path))

    def error_code(self, result):
        self.assertEqual(result.returncode, 2, result.stdout)
        return json.loads(result.stderr)["error"]["code"]

    def binding_path(self):
        return Path(self.env["XDG_CONFIG_HOME"]) / "agent-learning" / "config.json"

    def init_store(self, name="store"):
        repo = self.base / name
        repo.mkdir()
        result = self.cli("init", "--repo", str(repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        return repo

    def make_prepared_store(self):
        self.store = self.init_store()
        return self.store

    def marker(self):
        return json.loads((self.store / ".learning-store.json").read_text(encoding="utf-8"))

    def make_active_store(self):
        self.make_prepared_store()
        source = self.make_legacy_source(with_records=False)
        result = self.cli("import", "--source", str(source))
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.store

    def force_active_marker(self):
        marker = self.marker()
        marker["state"] = "active"
        (self.store / ".learning-store.json").write_text(
            json.dumps(marker, sort_keys=True) + "\n", encoding="utf-8"
        )

    def observation_payload(self, **overrides):
        """学習外の観測（kind=observation、版2）の保存入力を作る（ADR 0063）。"""
        value = {
            "schema_version": 2,
            "id": str(uuid.uuid4()),
            "event_id": str(uuid.uuid4()),
            "observed_at": "2026-12-05T00:00:00+00:00",
            "kind": "observation",
            "mode": "overturn",
            "verdict": "valid",
            "work_type": "design",
            "layer": "L2",
            "project": "my-claude-code-settings",
            "session_id": str(uuid.uuid4()),
            "supersedes": [],
            "body": "## 本人の発言\n別の案にしたい\n\n## 覆されたAIの案\n案A\n\n"
                    "## 本人の基準\n戻しやすさ\n\n## AIの穴\n戻し方を見ていなかった",
        }
        value.update(overrides)
        return value

    def record_payload(self, *, record_id=None, event_id=None, supersedes=(),
                       body="## 担当範囲\n仮説を区別する", capability_id=None,
                       scope="競合する仮説を観測で区別する", schema_version=2,
                       language="go", hints=0, observed_at="2026-09-23T00:00:00+00:00"):
        value = {
            "schema_version": schema_version,
            "id": record_id or str(uuid.uuid4()),
            "event_id": event_id or self.event_id,
            "observed_at": observed_at,
            "kind": "code",
            "mode": "investigate",
            "capability_id": capability_id or "diagnosis.distinguish-competing-hypotheses",
            "scope": scope,
            "initial_result": "unverified",
            "retry_result": "not_attempted",
            "transfer_result": "not_attempted",
            "supersedes": list(supersedes),
            "body": body,
        }
        if schema_version == 2:
            # 版2のcodeは、言語（null可）とevent全体のヒント数を持つ
            value.update(language=language, hints=hints)
        return value

    def write_record_fixture(self, value, *, filename_id=None):
        if value["schema_version"] == 2:
            keys = CODE_V2_KEYS if value["kind"] == "code" else DecisionAxesTests.AXES_V2_KEYS
        else:
            keys = FRONTMATTER_KEYS
        target_id = filename_id or value["id"]
        observed = value["observed_at"]
        target = self.store / "records" / value["kind"] / observed[:4] / f"{observed[:10]}-{target_id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = ["---"]
        lines.extend(
            f"{key}: {json.dumps(value[key], ensure_ascii=False)}"
            for key in keys
        )
        lines.extend(["---", "", value["body"], ""])
        target.write_text("\n".join(lines), encoding="utf-8")
        return target

    def branch_fixture(self):
        self.make_active_store()
        first = self.record_payload()
        left = self.record_payload(event_id=first["event_id"], supersedes=[first["id"]])
        right = self.record_payload(event_id=first["event_id"], supersedes=[first["id"]])
        for value in (first, left, right):
            self.write_record_fixture(value)
        return first, left, right

    def list_event(self, event_id):
        result = self.cli("list", "--capability", "diagnosis.distinguish-competing-hypotheses")
        self.assertEqual(result.returncode, 0, result.stderr)
        return [item for item in json.loads(result.stdout)["records"] if item["event_id"] == event_id]

    def operation_payload(self, *, record_id=None, event_id=None):
        return {
            "schema_version": 1,
            "id": record_id or str(uuid.uuid4()),
            "event_id": event_id or self.event_id,
            "observed_at": "2026-09-23T00:00:00+00:00",
            "kind": "operation",
            "capability_id": "diagnosis.distinguish-competing-hypotheses",
            "end_reason": "completed",
            "wait_count": 1,
        }

    def make_legacy_source(self, *, with_records=True):
        source = self.base / "settings"
        source.mkdir()
        if with_records:
            decision = source / "learning/entries/decision.md"
            code = source / "learning/code/entries/code.md"
            decision.parent.mkdir(parents=True)
            code.parent.mkdir(parents=True)
            decision.write_bytes(b"decision original\n")
            code.write_bytes(b"code original\n")
        empty_hooks = self.base / "empty-hooks"
        empty_hooks.mkdir(exist_ok=True)
        subprocess.run(["git", "init", "-b", "main", str(source)], check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "-C", str(source), "config", "user.name", "Fixture"], check=True, env=self.env)
        subprocess.run(["git", "-C", str(source), "config", "user.email", "fixture@example.invalid"], check=True, env=self.env)
        subprocess.run(["git", "-C", str(source), "add", "."], check=True, env=self.env)
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={empty_hooks}",
             "-C", str(source), "commit", "--allow-empty", "-m", "fixture"],
            check=True, capture_output=True, env=self.env,
        )
        return source

    def file_hash(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()


class LearningStoreCliTests(StoreFixture):

    def test_init_creates_prepared_git_store_and_binding(self):
        repo = self.init_store()

        marker = json.loads((repo / ".learning-store.json").read_text(encoding="utf-8"))
        binding = json.loads(self.binding_path().read_text(encoding="utf-8"))
        self.assertEqual(marker["schema_version"], 2)
        self.assertEqual(marker["state"], "prepared")
        self.assertEqual(uuid.UUID(marker["store_id"]).version, 4)
        self.assertEqual(binding, {
            "schema_version": 1,
            "store_id": marker["store_id"],
            "store_root": str(repo),
        })
        branch = subprocess.check_output(
            ["git", "-C", str(repo), "branch", "--show-current"], text=True
        ).strip()
        self.assertEqual(branch, "learning-records")

        status = self.cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout), {
            "ok": True,
            "root": str(repo),
            "state": "prepared",
            "store_id": marker["store_id"],
            "writable": False,
        })

    def test_init_requires_empty_real_canonical_absolute_directory(self):
        missing = self.base / "missing"
        self.assertEqual(self.error_code(self.cli("init", "--repo", str(missing))), "INVALID_REPO")

        nonempty = self.base / "nonempty"
        nonempty.mkdir()
        (nonempty / "keep").write_text("unchanged", encoding="utf-8")
        before = self.file_hash(nonempty / "keep")
        self.assertEqual(self.error_code(self.cli("init", "--repo", str(nonempty))), "REPO_NOT_EMPTY")
        self.assertEqual(self.file_hash(nonempty / "keep"), before)

        relative = self.cli("init", "--repo", "relative-store")
        self.assertEqual(self.error_code(relative), "INVALID_REPO")

        target = self.base / "target"
        target.mkdir()
        link = self.base / "store-link"
        link.symlink_to(target, target_is_directory=True)
        self.assertEqual(self.error_code(self.cli("init", "--repo", str(link))), "INVALID_REPO")

    def test_active_marker_requires_one_verified_import_manifest(self):
        self.make_prepared_store()
        self.force_active_marker()

        self.assertEqual(self.error_code(self.cli("status")), "INCOMPLETE_IMPORT")
        self.assertEqual(
            self.error_code(self.cli_with_json(self.record_payload())),
            "INCOMPLETE_IMPORT",
        )

        marker = self.marker()
        marker["state"] = "prepared"
        (self.store / ".learning-store.json").write_text(
            json.dumps(marker, sort_keys=True) + "\n", encoding="utf-8"
        )
        source = self.make_legacy_source()
        imported = self.cli("import", "--source", str(source))
        self.assertEqual(imported.returncode, 0, imported.stderr)
        (self.store / "legacy/decision/decision.md").write_bytes(b"tampered\n")
        self.assertEqual(self.error_code(self.cli("status")), "INCOMPLETE_IMPORT")

    def test_active_store_rejects_legacy_file_missing_from_manifest(self):
        self.make_active_store()
        extra = self.store / "legacy/decision/extra.md"
        extra.parent.mkdir(parents=True)
        extra.write_bytes(b"not imported\n")

        self.assertEqual(self.error_code(self.cli("status")), "INCOMPLETE_IMPORT")

    def test_existing_binding_blocks_other_init_without_mutating_target(self):
        first = self.init_store("first")
        binding_hash = self.file_hash(self.binding_path())
        marker_hash = self.file_hash(first / ".learning-store.json")
        other = self.base / "other"
        other.mkdir()

        result = self.cli("init", "--repo", str(other))

        self.assertEqual(self.error_code(result), "BINDING_CONFLICT")
        self.assertEqual(list(other.iterdir()), [])
        self.assertEqual(self.file_hash(self.binding_path()), binding_hash)
        self.assertEqual(self.file_hash(first / ".learning-store.json"), marker_hash)

    def test_bind_is_idempotent_and_replace_is_explicit(self):
        first = self.init_store("first")
        same = self.cli("bind", "--repo", str(first))
        self.assertEqual(same.returncode, 0, same.stderr)
        self.assertFalse(json.loads(same.stdout)["binding_changed"])

        second = self.base / "second"
        second.mkdir()
        subprocess.run(["git", "init", "-b", "learning-records", str(second)], check=True, capture_output=True)
        second_id = str(uuid.uuid4())
        (second / ".learning-store.json").write_text(
            json.dumps({"schema_version": 2, "state": "prepared", "store_id": second_id}) + "\n",
            encoding="utf-8",
        )
        binding_hash = self.file_hash(self.binding_path())

        refused = self.cli("bind", "--repo", str(second))
        self.assertEqual(self.error_code(refused), "BINDING_CONFLICT")
        self.assertEqual(self.file_hash(self.binding_path()), binding_hash)

        replaced = self.cli("bind", "--repo", str(second), "--replace-binding")
        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertTrue(json.loads(replaced.stdout)["binding_changed"])
        self.assertEqual(json.loads(self.binding_path().read_text())["store_id"], second_id)

    def test_bind_rejects_git_child_and_marker_mismatch(self):
        outer = self.base / "outer"
        outer.mkdir()
        subprocess.run(["git", "init", "-b", "learning-records", str(outer)], check=True, capture_output=True)
        child = outer / "child"
        child.mkdir()
        (child / ".learning-store.json").write_text(
            json.dumps({"schema_version": 2, "state": "prepared", "store_id": str(uuid.uuid4())}) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(self.error_code(self.cli("bind", "--repo", str(child))), "GIT_ROOT_MISMATCH")

        valid = self.init_store("valid")
        binding = json.loads(self.binding_path().read_text())
        marker = json.loads((valid / ".learning-store.json").read_text())
        marker["store_id"] = str(uuid.uuid4())
        (valid / ".learning-store.json").write_text(json.dumps(marker) + "\n", encoding="utf-8")
        self.assertNotEqual(binding["store_id"], marker["store_id"])
        self.assertEqual(self.error_code(self.cli("status")), "STORE_ID_MISMATCH")

    def test_status_distinguishes_unconfigured_unreadable_and_moved_store(self):
        self.assertEqual(self.error_code(self.cli("status")), "NOT_CONFIGURED")

        self.binding_path().parent.mkdir(parents=True)
        self.binding_path().write_text("not json\n", encoding="utf-8")
        self.assertEqual(self.error_code(self.cli("status")), "INVALID_BINDING")

        self.binding_path().write_text(
            json.dumps({
                "schema_version": 1,
                "store_id": str(uuid.uuid4()),
                "store_root": str(self.base / "moved"),
            }) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(self.error_code(self.cli("status")), "STORE_NOT_FOUND")

    def test_binding_uses_home_fallback_without_xdg(self):
        env = self.env.copy()
        env.pop("XDG_CONFIG_HOME")
        repo = self.base / "fallback-store"
        repo.mkdir()

        result = self.cli("init", "--repo", str(repo), env=env)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".config/agent-learning/config.json").is_file())

    def test_git_calls_ignore_poisoned_path_and_git_environment(self):
        self.make_active_store()
        fake_bin = self.base / "fake-bin"
        fake_bin.mkdir()
        sentinel = self.base / "fake-git-ran"
        fake_git = fake_bin / "git"
        fake_git.write_text(
            "#!/bin/sh\nprintf invoked > \"$FAKE_GIT_SENTINEL\"\nexit 91\n",
            encoding="utf-8",
        )
        fake_git.chmod(0o755)
        poisoned = self.env.copy()
        poisoned.update(
            PATH=f"{fake_bin}{os.pathsep}{poisoned['PATH']}",
            GIT_DIR=str(self.base / "attacker-git-dir"),
            GIT_WORK_TREE=str(self.base / "attacker-work-tree"),
            FAKE_GIT_SENTINEL=str(sentinel),
        )

        result = self.cli("status", env=poisoned)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["root"], str(self.store))
        self.assertFalse(sentinel.exists())

    def test_list_distinguishes_empty_store_and_returns_capability_scope(self):
        self.make_active_store()
        empty = self.cli("list")
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertEqual(json.loads(empty.stdout), {"ok": True, "capabilities": [], "count": 0})

        first = self.record_payload(scope="仮説Aと仮説Bを観測で区別する")
        self.write_record_fixture(first)
        listed = self.cli("list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout)["capabilities"], [{
            "capability_id": first["capability_id"],
            "count": 1,
            "scopes": [first["scope"]],
        }])

    def test_list_returns_only_the_effective_correction(self):
        self.make_active_store()
        first = self.record_payload(body="初版")
        corrected = self.record_payload(
            event_id=first["event_id"], supersedes=[first["id"]], body="訂正版"
        )
        self.write_record_fixture(first)
        self.write_record_fixture(corrected)

        result = self.cli("list", "--capability", first["capability_id"])

        self.assertEqual(result.returncode, 0, result.stderr)
        records = json.loads(result.stdout)["records"]
        self.assertEqual([item["id"] for item in records], [corrected["id"]])
        self.assertEqual(records[0]["observed_at"], "2026-09-23T00:00:00+00:00")

    def test_branch_is_an_explicit_event_conflict(self):
        first, left, right = self.branch_fixture()

        result = self.cli("list", "--capability", first["capability_id"])

        self.assertEqual(self.error_code(result), "EVENT_CONFLICT")
        detail = json.loads(result.stderr)["error"]["conflicts"]
        self.assertEqual(set(detail[first["event_id"]]), {left["id"], right["id"]})

    def test_invalid_history_rejects_missing_parent(self):
        self.make_active_store()
        self.write_record_fixture(self.record_payload(supersedes=[str(uuid.uuid4())]))
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_HISTORY")

    def test_invalid_history_rejects_cross_event_parent(self):
        self.make_active_store()
        first = self.record_payload()
        cross = self.record_payload(event_id=str(uuid.uuid4()), supersedes=[first["id"]])
        self.write_record_fixture(first)
        self.write_record_fixture(cross)
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_HISTORY")

    def test_invalid_history_rejects_cycle(self):
        self.make_active_store()
        left_id = str(uuid.uuid4())
        right_id = str(uuid.uuid4())
        self.write_record_fixture(self.record_payload(record_id=left_id, supersedes=[right_id]))
        self.write_record_fixture(self.record_payload(record_id=right_id, supersedes=[left_id]))
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_HISTORY")

    def test_list_rejects_malformed_record(self):
        self.make_active_store()
        target = self.store / "records/code/2026/broken.md"
        target.parent.mkdir(parents=True)
        target.write_text("---\nid: not-json\n---\n", encoding="utf-8")
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_RECORD")

    def test_list_rejects_unknown_record_schema(self):
        self.make_active_store()
        value = self.record_payload()
        # 版3は未知。fixtureは版2のキーで置く
        target = self.write_record_fixture(value)
        target.write_text(target.read_text(encoding="utf-8").replace(
            "schema_version: 2", "schema_version: 3", 1), encoding="utf-8")
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_RECORD")

    def test_list_rejects_record_filename_id_mismatch(self):
        self.make_active_store()
        self.write_record_fixture(self.record_payload(), filename_id=str(uuid.uuid4()))
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_RECORD")

    def test_list_rejects_symlinked_record_tree_and_broken_operation(self):
        self.make_active_store()
        outside = self.base / "outside"
        outside.mkdir()
        records = self.store / "records"
        records.symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.error_code(self.cli("list")), "UNSAFE_PATH")

        records.unlink()
        operation = self.store / "operations/2026/broken.json"
        operation.parent.mkdir(parents=True)
        operation.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_OPERATION")

    def test_record_is_exclusive_and_idempotent_by_generated_bytes(self):
        self.make_active_store()
        value = self.record_payload()

        first = self.cli_with_json(value)
        repeated = self.cli_with_json(value)
        changed = dict(value, body="異なる本文")
        conflict = self.cli_with_json(changed)

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertTrue(json.loads(first.stdout)["created"])
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertFalse(json.loads(repeated.stdout)["created"])
        self.assertEqual(json.loads(first.stdout)["path"], json.loads(repeated.stdout)["path"])
        self.assertEqual(self.error_code(conflict), "RECORD_ID_CONFLICT")
        self.assertEqual(len(tuple((self.store / "records").rglob("*.md"))), 1)

    def test_record_id_cannot_be_reused_with_another_date_or_event(self):
        self.make_active_store()
        first = self.record_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        reused = dict(first, event_id=str(uuid.uuid4()), observed_at="2026-09-24T00:00:00+00:00")

        self.assertEqual(self.error_code(self.cli_with_json(reused)), "RECORD_ID_CONFLICT")
        self.assertEqual(len(tuple((self.store / "records").rglob("*.md"))), 1)
        self.assertEqual(self.cli("list").returncode, 0)

    def test_same_id_in_different_kinds_has_independent_revision_history(self):
        self.make_active_store()
        code = self.record_payload(capability_id="code.skill")
        decision = dict(self.record_payload(record_id=code["id"], event_id=str(uuid.uuid4()),
                                            capability_id="decision.skill", schema_version=1),
                        kind="decision", mode="predict", **DECISION_V2)
        # 版2のdecisionはlanguage/hintsを持たない
        decision["schema_version"] = 2
        for value in (code, decision):
            result = self.cli_with_json(value)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cli("list").returncode, 0)
        for value in (code, decision):
            revised = dict(value, id=str(uuid.uuid4()), supersedes=[value["id"]], body="訂正後")
            result = self.cli_with_json(revised)
            self.assertEqual(result.returncode, 0, result.stderr)
            listed = self.cli("list", "--capability", value["capability_id"])
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertEqual([item["id"] for item in json.loads(listed.stdout)["records"]],
                             [revised["id"]])

    def test_revision_cannot_change_record_kind_and_corrupt_history(self):
        self.make_active_store()
        first = self.record_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        revised = dict(self.record_payload(supersedes=[first["id"]], schema_version=1),
                       kind="decision", mode="predict", **DECISION_V2)
        self.assertEqual(self.error_code(self.cli_with_json(revised)), "INVALID_HISTORY")
        self.assertEqual(self.cli("list").returncode, 0)
        self.assertEqual(len(tuple((self.store / "records").rglob("*.md"))), 1)

    def test_external_merge_cannot_mix_record_kinds_in_one_event(self):
        self.make_active_store()
        code = self.record_payload()
        decision = dict(self.record_payload(schema_version=1, record_id=code["id"],
                                            event_id=code["event_id"]),
                        kind="decision", mode="predict")
        self.write_record_fixture(code)
        self.write_record_fixture(decision)

        self.assertEqual(self.error_code(self.cli("list")), "INVALID_HISTORY")
        resolved = self.record_payload(
            event_id=code["event_id"], supersedes=[code["id"]],
            body="## 統合理由\n二つの末尾を統合する",
        )
        self.assertEqual(
            self.error_code(self.cli_with_json(resolved, "--resolve-conflict")),
            "INVALID_HISTORY",
        )
        self.assertEqual(len(tuple((self.store / "records").rglob("*.md"))), 2)

    def test_code_record_accepts_read_mode_but_not_explain(self):
        # Readは予測と実行の照合を証拠にするので保存できる。Explainだけの回は保存しない
        self.make_active_store()
        accepted = dict(self.record_payload(capability_id="code.read-skill"), mode="read")
        result = self.cli_with_json(accepted)
        self.assertEqual(result.returncode, 0, result.stderr)
        rejected = dict(self.record_payload(event_id=str(uuid.uuid4()),
                                            capability_id="code.explain-skill"),
                        mode="explain")
        self.assertEqual(self.error_code(self.cli_with_json(rejected)), "INVALID_RECORD")

    def test_unhashable_record_fields_return_structured_error(self):
        self.make_active_store()
        for field in ("kind", "mode", "initial_result", "retry_result", "transfer_result"):
            with self.subTest(field=field):
                malformed = self.record_payload()
                malformed[field] = []
                result = self.cli_with_json(malformed)
                self.assertEqual(self.error_code(result), "INVALID_RECORD")
                self.assertNotIn("Traceback", result.stderr)

    def test_list_returns_structured_error_for_unhashable_record_field(self):
        self.make_active_store()
        value = self.record_payload()
        target = self.write_record_fixture(value)
        target.write_text(target.read_text(encoding="utf-8").replace(
            'kind: "code"', 'kind: []', 1
        ), encoding="utf-8")

        result = self.cli("list")
        self.assertEqual(self.error_code(result), "INVALID_RECORD")
        self.assertNotIn("Traceback", result.stderr)

    def test_status_returns_structured_error_for_unhashable_marker_state(self):
        self.make_active_store()
        marker = self.marker()
        marker["state"] = []
        (self.store / ".learning-store.json").write_text(json.dumps(marker), encoding="utf-8")

        self.assertEqual(self.error_code(self.cli("status")), "INVALID_MARKER")

    def test_status_returns_structured_error_for_unhashable_manifest_kind(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        self.assertEqual(self.cli("import", "--source", str(source)).returncode, 0)
        path = next((self.store / "imports").glob("*.json"))
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["files"][0]["kind"] = []
        path.write_text(json.dumps(manifest), encoding="utf-8")

        self.assertEqual(self.error_code(self.cli("status")), "IMPORT_CONFLICT")

    def test_record_rejects_prepared_store_and_duplicate_initial_event(self):
        self.make_prepared_store()
        self.assertEqual(self.error_code(self.cli_with_json(self.record_payload())), "STORE_NOT_ACTIVE")

        source = self.make_legacy_source(with_records=False)
        activated = self.cli("import", "--source", str(source))
        self.assertEqual(activated.returncode, 0, activated.stderr)
        first = self.record_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        duplicate = self.record_payload(event_id=first["event_id"])
        self.assertEqual(self.error_code(self.cli_with_json(duplicate)), "INVALID_SUPERSEDES")

    def assert_generated_uuid4(self, value):
        parsed = uuid.UUID(value)
        self.assertEqual(str(parsed), value)
        self.assertEqual(parsed.version, 4)

    def test_record_generates_ids_when_omitted(self):
        self.make_active_store()
        value = self.record_payload()
        del value["id"], value["event_id"]

        result = self.cli_with_json(value)

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assertTrue(response["created"])
        self.assert_generated_uuid4(response["id"])
        self.assert_generated_uuid4(response["event_id"])
        self.assertTrue(response["path"].endswith(f"-{response['id']}.md"))
        saved = (self.store / response["path"]).read_text(encoding="utf-8")
        self.assertIn(f'event_id: "{response["event_id"]}"', saved)

    def assert_observed_now(self, value, before, after):
        # 手書きの時刻ではなく、保存した瞬間のUTC時刻が入っていること
        observed = datetime.fromisoformat(value)
        self.assertEqual(observed.utcoffset(), timedelta(0))
        self.assertLessEqual(before, observed)
        self.assertLessEqual(observed, after)

    def test_record_fills_observed_at_when_omitted(self):
        self.make_active_store()
        value = self.record_payload()
        del value["id"], value["event_id"], value["observed_at"]

        before = datetime.now(timezone.utc).replace(microsecond=0)
        result = self.cli_with_json(value)
        after = datetime.now(timezone.utc)

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assert_observed_now(response["observed_at"], before, after)
        saved = (self.store / response["path"]).read_text(encoding="utf-8")
        self.assertIn(f'observed_at: "{response["observed_at"]}"', saved)

    def test_operation_fills_observed_at_when_omitted(self):
        self.make_active_store()
        operation = self.operation_payload()
        del operation["id"], operation["event_id"], operation["observed_at"]

        before = datetime.now(timezone.utc).replace(microsecond=0)
        result = self.cli_with_json(operation)
        after = datetime.now(timezone.utc)

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assert_observed_now(response["observed_at"], before, after)
        saved = json.loads((self.store / response["path"]).read_text(encoding="utf-8"))
        self.assertEqual(saved["observed_at"], response["observed_at"])

    def test_record_rejects_future_observed_at(self):
        self.make_active_store()
        future = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        record = dict(self.record_payload(), observed_at=future)
        operation = dict(self.operation_payload(), observed_at=future)

        within = (datetime.now(timezone.utc) + timedelta(minutes=4)).isoformat()
        accepted = self.cli_with_json(dict(self.record_payload(), observed_at=within))
        self.assertEqual(accepted.returncode, 0, accepted.stderr)  # 許容幅の中の時計のずれは受け入れる
        self.assertEqual(self.error_code(self.cli_with_json(record)), "FUTURE_OBSERVED_AT")
        self.assertEqual(self.error_code(self.cli_with_json(operation)), "FUTURE_OBSERVED_AT")
        self.assertEqual(len(list(self.store.glob("records/**/*.md"))), 1)  # 許容幅の中の1件だけ
        self.assertEqual(list(self.store.glob("operations/**/*.json")), [])

    def test_record_keeps_supplied_event_id_when_only_id_is_omitted(self):
        self.make_active_store()
        first = json.loads(self.cli_with_json(self.record_payload()).stdout)
        corrected = self.record_payload(event_id=first["event_id"], supersedes=[first["id"]])
        del corrected["id"]

        result = self.cli_with_json(corrected)

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response["event_id"], first["event_id"])
        self.assertNotEqual(response["id"], first["id"])
        self.assertEqual([item["id"] for item in self.list_event(first["event_id"])], [response["id"]])

    def test_operation_generates_ids_when_omitted(self):
        self.make_active_store()
        operation = self.operation_payload()
        del operation["id"], operation["event_id"]

        result = self.cli_with_json(operation)

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assertTrue(response["created"])
        self.assert_generated_uuid4(response["id"])
        self.assert_generated_uuid4(response["event_id"])
        saved = json.loads((self.store / response["path"]).read_text(encoding="utf-8"))
        self.assertEqual((saved["id"], saved["event_id"]), (response["id"], response["event_id"]))

    def test_record_allows_idempotent_resend_of_non_head_revision(self):
        self.make_active_store()
        first = self.record_payload(body="初版")
        corrected = self.record_payload(
            event_id=first["event_id"], supersedes=[first["id"]], body="訂正版"
        )
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        self.assertEqual(self.cli_with_json(corrected).returncode, 0)

        repeated = self.cli_with_json(first)

        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertFalse(json.loads(repeated.stdout)["created"])
        self.assertEqual([item["id"] for item in self.list_event(first["event_id"])], [corrected["id"]])

    def test_branch_requires_all_current_heads_and_integration_reason(self):
        first, left, right = self.branch_fixture()
        incomplete = self.record_payload(
            event_id=first["event_id"], supersedes=[left["id"]],
            body="## 統合理由\n一方だけを採用",
        )
        self.assertEqual(
            self.error_code(self.cli_with_json(incomplete, "--resolve-conflict")),
            "INVALID_SUPERSEDES",
        )
        no_reason = self.record_payload(
            event_id=first["event_id"], supersedes=[left["id"], right["id"]],
            body="理由見出しなし",
        )
        self.assertEqual(
            self.error_code(self.cli_with_json(no_reason, "--resolve-conflict")),
            "INVALID_SUPERSEDES",
        )
        complete = self.record_payload(
            event_id=first["event_id"], supersedes=[left["id"], right["id"]],
            body="## 統合理由\n両枝の証拠を照合し未確定はunverified",
        )

        result = self.cli_with_json(complete, "--resolve-conflict")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([item["id"] for item in self.list_event(first["event_id"])], [complete["id"]])

    def test_normal_record_rejects_branch_and_resolve_rejects_single_head(self):
        first, left, right = self.branch_fixture()
        correction = self.record_payload(
            event_id=first["event_id"], supersedes=[left["id"], right["id"]],
            body="## 統合理由\n統合する",
        )
        self.assertEqual(self.error_code(self.cli_with_json(correction)), "EVENT_CONFLICT")

        fresh_event = self.record_payload(event_id=str(uuid.uuid4()))
        self.assertEqual(self.error_code(self.cli_with_json(fresh_event, "--resolve-conflict")), "INVALID_SUPERSEDES")

    def test_operation_is_idempotent_and_excluded_from_capability_list(self):
        self.make_active_store()
        operation = self.operation_payload()
        first = self.cli_with_json(operation)
        repeated = self.cli_with_json(operation)

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertTrue(json.loads(first.stdout)["created"])
        self.assertFalse(json.loads(repeated.stdout)["created"])
        listed = self.cli("list")
        self.assertEqual(json.loads(listed.stdout)["count"], 0)
        self.assertEqual(len(tuple((self.store / "operations").rglob("*.json"))), 1)

    def test_operation_id_cannot_be_reused_with_another_date(self):
        self.make_active_store()
        first = self.operation_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        reused = dict(first, observed_at="2026-09-24T00:00:00+00:00")

        self.assertEqual(self.error_code(self.cli_with_json(reused)), "RECORD_ID_CONFLICT")
        self.assertEqual(len(tuple((self.store / "operations").rglob("*.json"))), 1)

    def test_list_rejects_operation_id_duplicate_from_external_merge(self):
        self.make_active_store()
        first = self.operation_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        duplicate = dict(first, observed_at="2026-09-24T00:00:00+00:00")
        path = self.store / "operations/2026" / f"2026-09-24-{first['id']}.json"
        path.write_text(json.dumps(duplicate), encoding="utf-8")
        self.assertEqual(self.error_code(self.cli("list")), "INVALID_OPERATION")

    def test_two_processes_publish_one_record(self):
        self.make_active_store()
        value = self.record_payload()
        input_path = self.base / "concurrent.json"
        input_path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        command = [sys.executable, str(CLI), "record", "--input", str(input_path)]
        processes = [
            subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
            for _ in range(2)
        ]
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            results.append(json.loads(stdout))
        self.assertEqual(sorted(item["created"] for item in results), [False, True])
        self.assertEqual(len(tuple((self.store / "records").rglob("*.md"))), 1)

    def test_directory_lock_survives_git_clean(self):
        self.make_active_store()
        input_path = self.base / "operation.json"
        input_path.write_text(json.dumps(self.operation_payload()), encoding="utf-8")
        descriptor = os.open(str(self.store), os.O_RDONLY)
        process = None
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            subprocess.run(
                ["git", "-C", str(self.store), "clean", "-fdX"],
                capture_output=True, check=True, env=self.env,
            )
            process = subprocess.Popen(
                [sys.executable, str(CLI), "record", "--input", str(input_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env,
            )
            with self.assertRaises(subprocess.TimeoutExpired):
                process.communicate(timeout=0.5)
        finally:
            os.close(descriptor)
        self.assertIsNotNone(process)
        stdout, stderr = process.communicate(timeout=15)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertTrue(json.loads(stdout)["created"])

    def test_marker_identifies_directory_lock_protocol(self):
        self.make_active_store()
        marker = self.marker()
        self.assertEqual(marker["schema_version"], 2)
        marker["schema_version"] = 1
        (self.store / ".learning-store.json").write_text(
            json.dumps(marker) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.error_code(self.cli("status")), "INVALID_MARKER")

    def test_save_record_rechecks_the_store_binding_not_process_environment(self):
        self.make_active_store()
        sys.path.insert(0, str(ROOT / "bin"))
        try:
            from learning_store.store import load_store, save_record

            store = load_store(self.env)
            result = save_record(store, self.record_payload())
        finally:
            sys.path.remove(str(ROOT / "bin"))

        self.assertTrue(result["created"])
        self.assertEqual(result["event_id"], self.event_id)

    def test_record_rejects_symlink_input_and_symlinked_destination(self):
        self.make_active_store()
        value = self.record_payload()
        real_input = self.base / "real-input.json"
        real_input.write_text(json.dumps(value), encoding="utf-8")
        input_link = self.base / "input-link.json"
        input_link.symlink_to(real_input)
        self.assertEqual(
            self.error_code(self.cli("record", "--input", str(input_link))),
            "INVALID_INPUT",
        )

        outside = self.base / "outside-records"
        outside.mkdir()
        (self.store / "records").symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.error_code(self.cli_with_json(value)), "UNSAFE_PATH")

    def test_record_rejects_oversized_input_before_json_decode(self):
        input_path = self.base / "oversized-input.json"
        input_path.write_bytes(b" " * (1024 * 1024 + 1))

        result = self.cli("record", "--input", str(input_path))

        self.assertEqual(self.error_code(result), "INVALID_INPUT")
        self.assertIn("size上限", json.loads(result.stderr)["error"]["message"])

    def test_list_rejects_oversized_record_before_parse(self):
        self.make_active_store()
        value = self.record_payload()
        target = self.write_record_fixture(value)
        target.write_bytes(b"x" * (1024 * 1024 + 1))

        result = self.cli("list")
        self.assertEqual(self.error_code(result), "INVALID_RECORD")
        self.assertIn("size上限", json.loads(result.stderr)["error"]["message"])

    def test_active_store_rejects_oversized_manifest_and_legacy(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        imported = self.cli("import", "--source", str(source))
        self.assertEqual(imported.returncode, 0, imported.stderr)
        manifest = next((self.store / "imports").glob("*.json"))
        manifest.write_bytes(manifest.read_bytes() + b" " * (1024 * 1024))
        oversized_manifest = self.cli("status")
        self.assertEqual(self.error_code(oversized_manifest), "IMPORT_CONFLICT")
        self.assertIn(
            "size上限",
            json.loads(oversized_manifest.stderr)["error"]["message"],
        )

        manifest.write_text(
            json.dumps(json.loads(manifest.read_text(encoding="utf-8")), sort_keys=True) + "\n",
            encoding="utf-8",
        )
        legacy = self.store / "legacy/decision/decision.md"
        legacy.write_bytes(b"x" * (8 * 1024 * 1024 + 1))
        oversized_legacy = self.cli("status")
        self.assertEqual(self.error_code(oversized_legacy), "INCOMPLETE_IMPORT")
        self.assertIn(
            "size上限",
            json.loads(oversized_legacy.stderr)["error"]["message"],
        )

    def test_store_and_write_directories_reject_group_or_other_writes(self):
        self.make_active_store()
        original_root_mode = self.store.stat().st_mode & 0o777
        self.store.chmod(0o777)
        try:
            self.assertEqual(
                self.error_code(self.cli("status")),
                "UNSAFE_PERMISSIONS",
            )
        finally:
            self.store.chmod(original_root_mode)

        records = self.store / "records"
        records.mkdir()
        records.chmod(0o777)
        self.assertEqual(
            self.error_code(self.cli("status")),
            "UNSAFE_PERMISSIONS",
        )
        self.assertEqual(
            self.error_code(self.cli_with_json(self.record_payload())),
            "UNSAFE_PERMISSIONS",
        )

    def test_import_copies_tracked_legacy_bytes_and_activates_after_manifest(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        source_commit = subprocess.check_output(
            ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
        ).strip()

        result = self.cli("import", "--source", str(source))

        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout)
        self.assertTrue(response["created"])
        self.assertEqual(response["count"], 2)
        self.assertEqual(self.marker()["state"], "active")
        self.assertEqual(
            (self.store / "legacy/decision/decision.md").read_bytes(),
            (source / "learning/entries/decision.md").read_bytes(),
        )
        self.assertEqual(
            (self.store / "legacy/code/code.md").read_bytes(),
            (source / "learning/code/entries/code.md").read_bytes(),
        )
        manifests = tuple((self.store / "imports").glob("*.json"))
        self.assertEqual(len(manifests), 1)
        manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_commit"], source_commit)
        self.assertEqual(manifest["count"], 2)
        self.assertEqual(
            {item["source_path"] for item in manifest["files"]},
            {"learning/entries/decision.md", "learning/code/entries/code.md"},
        )
        for item in manifest["files"]:
            source_bytes = (source / item["source_path"]).read_bytes()
            self.assertEqual(item["sha256"], hashlib.sha256(source_bytes).hexdigest())

    def test_partial_import_conflict_never_activates_and_can_resume(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        decision = source / "learning/entries/decision.md"
        code = source / "learning/code/entries/code.md"
        legacy_decision = self.store / "legacy/decision/decision.md"
        legacy_code = self.store / "legacy/code/code.md"
        legacy_decision.parent.mkdir(parents=True)
        legacy_code.parent.mkdir(parents=True)
        legacy_decision.write_bytes(decision.read_bytes())
        legacy_code.write_bytes(b"conflicting existing bytes\n")

        failed = self.cli("import", "--source", str(source))

        self.assertEqual(self.error_code(failed), "LEGACY_CONFLICT")
        self.assertEqual(self.marker()["state"], "prepared")
        self.assertEqual(legacy_decision.read_bytes(), decision.read_bytes())
        self.assertFalse((self.store / "imports").exists())

        legacy_code.write_bytes(code.read_bytes())
        resumed = self.cli("import", "--source", str(source))
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(self.marker()["state"], "active")
        self.assertEqual(legacy_code.read_bytes(), code.read_bytes())

    def test_empty_import_writes_manifest_and_is_idempotent(self):
        self.make_prepared_store()
        source = self.make_legacy_source(with_records=False)

        first = self.cli("import", "--source", str(source))
        repeated = self.cli("import", "--source", str(source))

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertTrue(json.loads(first.stdout)["created"])
        self.assertEqual(json.loads(first.stdout)["count"], 0)
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertFalse(json.loads(repeated.stdout)["created"])
        self.assertEqual(len(tuple((self.store / "imports").glob("*.json"))), 1)
        self.assertEqual(self.marker()["state"], "active")
        status = self.cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertTrue(json.loads(status.stdout)["writable"])

    def test_import_does_not_activate_with_unlisted_legacy_file(self):
        self.make_prepared_store()
        source = self.make_legacy_source(with_records=False)
        extra = self.store / "legacy/decision/extra.md"
        extra.parent.mkdir(parents=True)
        extra.write_bytes(b"not imported\n")

        result = self.cli("import", "--source", str(source))

        self.assertEqual(self.error_code(result), "INCOMPLETE_IMPORT")
        self.assertEqual(self.marker()["state"], "prepared")
        extra.unlink()
        resumed = self.cli("import", "--source", str(source))
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(self.marker()["state"], "active")

    def test_import_rejects_symlink_source_and_uncommitted_target_changes(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        source_link = self.base / "settings-link"
        source_link.symlink_to(source, target_is_directory=True)
        self.assertEqual(
            self.error_code(self.cli("import", "--source", str(source_link))),
            "INVALID_SOURCE",
        )
        (source / "learning/entries/decision.md").write_bytes(b"dirty change\n")
        failed = self.cli("import", "--source", str(source))
        self.assertEqual(self.error_code(failed), "SOURCE_NOT_CLEAN")
        self.assertEqual(self.marker()["state"], "prepared")

    def test_active_import_rejects_changed_source(self):
        self.make_prepared_store()
        source = self.make_legacy_source()
        first = self.cli("import", "--source", str(source))
        self.assertEqual(first.returncode, 0, first.stderr)
        (source / "learning/entries/new.md").write_bytes(b"new legacy\n")
        subprocess.run(["git", "-C", str(source), "add", "."], check=True, env=self.env)
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={self.base / 'empty-hooks'}",
             "-C", str(source), "commit", "-m", "changed"],
            check=True, capture_output=True, env=self.env,
        )

        changed = self.cli("import", "--source", str(source))

        self.assertEqual(self.error_code(changed), "IMPORT_CONFLICT")
        self.assertEqual(len(tuple((self.store / "imports").glob("*.json"))), 1)


class DecisionAxesTests(StoreFixture):
    """設計Predictの固定3軸（schema版2）と、軸ごとの集計を検証する。"""

    AXES_V2_KEYS = FRONTMATTER_KEYS[:11] + ("axes", "supersedes")

    def decision_payload(self, *, axes=None, schema_version=2, event_id=None,
                         supersedes=(), body="## 判断点\nどちらを採るか",
                         observed_at="2026-09-23T00:00:00+00:00"):
        value = self.record_payload(event_id=event_id or str(uuid.uuid4()), supersedes=supersedes,
                                    body=body, schema_version=1)
        value.update(
            schema_version=schema_version, kind="decision", mode="predict",
            capability_id="decision.sample", scope="二つの案から選ぶ",
            initial_result="partial", observed_at=observed_at,
        )
        if schema_version == 2:
            value["axes"] = axes or {
                "tradeoff": "missing", "failure_mode": "missing", "assumption_check": "met",
            }
        return value

    def write_decision_fixture(self, value):
        keys = self.AXES_V2_KEYS if value["schema_version"] == 2 else FRONTMATTER_KEYS
        target = (self.store / "records" / "decision" / value["observed_at"][:4]
                  / f"{value['observed_at'][:10]}-{value['id']}.md")
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = ["---"]
        lines.extend(f"{key}: {json.dumps(value[key], ensure_ascii=False)}" for key in keys)
        lines.extend(["---", "", value["body"], ""])
        target.write_text("\n".join(lines), encoding="utf-8")
        return target

    def axes_output(self):
        result = self.cli("axes")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        return output, {item["axis"]: item for item in output["axes"]}

    def test_decision_v2_round_trips_axes(self):
        self.make_active_store()
        value = self.decision_payload(axes={
            "tradeoff": "not_applicable", "failure_mode": "partial", "assumption_check": "missing",
        })
        saved = self.cli_with_json(value)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        listed = json.loads(self.cli("list", "--capability", "decision.sample").stdout)["records"]
        self.assertEqual(listed[0]["axes"], value["axes"])
        text = (self.store / json.loads(saved.stdout)["path"]).read_text(encoding="utf-8")
        self.assertIn('axes: {"tradeoff": "not_applicable", "failure_mode": "partial", '
                      '"assumption_check": "missing"}', text)

    def test_new_decision_requires_schema_v2(self):
        self.make_active_store()
        result = self.cli_with_json(self.decision_payload(schema_version=1))
        self.assertEqual(self.error_code(result), "INVALID_RECORD")

    def test_v1_decision_fixture_is_still_readable(self):
        self.make_active_store()
        self.write_decision_fixture(self.decision_payload(schema_version=1))
        result = self.cli("list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["count"], 1)

    def test_axes_reject_invalid_values(self):
        self.make_active_store()
        base = {"tradeoff": "met", "failure_mode": "met", "assumption_check": "met"}
        cases = {
            "assumption_not_applicable": {**base, "assumption_check": "not_applicable"},
            "missing_key": {"tradeoff": "met", "failure_mode": "met"},
            "unknown_key": {**base, "observability": "met"},
            "unknown_value": {**base, "tradeoff": "判定保留"},
        }
        for name, axes in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.error_code(self.cli_with_json(self.decision_payload(axes=axes))),
                                 "INVALID_RECORD")
        code_v2 = self.record_payload()
        code_v2.update(axes=base)
        self.assertEqual(self.error_code(self.cli_with_json(code_v2)), "INVALID_RECORD")

    def test_unhashable_axes_and_schema_version_are_invalid_record(self):
        # 型が違う値はトレースバックではなく INVALID_RECORD で返す
        self.make_active_store()
        for name, value in {
            "axis_list": self.decision_payload(axes={
                "tradeoff": [], "failure_mode": "met", "assumption_check": "met"}),
            "axis_dict": self.decision_payload(axes={
                "tradeoff": "met", "failure_mode": {}, "assumption_check": "met"}),
            "schema_list": dict(self.decision_payload(), schema_version=[]),
            "schema_dict": dict(self.decision_payload(), schema_version={}),
        }.items():
            with self.subTest(case=name):
                self.assertEqual(self.error_code(self.cli_with_json(value)), "INVALID_RECORD")

    def test_v1_decision_exact_replay_stays_idempotent(self):
        # 更新前に保存した版1を同じ内容で再送したら、新規保存ではなく既存として返す
        self.make_active_store()
        value = self.decision_payload(schema_version=1)
        self.write_decision_fixture(value)
        result = self.cli_with_json(value)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["created"])

    def test_axes_counts_independent_success_per_axis(self):
        self.make_active_store()
        for failure in ("met", "missing", "met"):
            self.write_decision_fixture(self.decision_payload(axes={
                "tradeoff": "missing", "failure_mode": failure, "assumption_check": "partial",
            }))
        _output, axes = self.axes_output()
        self.assertTrue(axes["failure_mode"]["independent_success"])
        self.assertFalse(axes["failure_mode"]["waiting"])
        self.assertEqual(axes["failure_mode"]["met_count"], 2)
        self.assertTrue(axes["tradeoff"]["waiting"])
        self.assertEqual(len(axes["tradeoff"]["missing"]), 3)

    def test_axes_counts_only_effective_heads_and_unassessed_v1(self):
        self.make_active_store()
        old = self.decision_payload(schema_version=1)
        self.write_decision_fixture(old)
        self.write_decision_fixture(self.decision_payload(
            event_id=old["event_id"], supersedes=[old["id"]],
            observed_at="2026-12-01T00:00:00+00:00",
            axes={"tradeoff": "met", "failure_mode": "not_applicable", "assumption_check": "met"},
        ))
        self.write_decision_fixture(self.decision_payload(schema_version=1))
        output, axes = self.axes_output()
        self.assertEqual(output["unassessed"], 1)
        self.assertEqual(axes["tradeoff"]["met_count"], 1)
        self.assertEqual(axes["failure_mode"]["not_applicable_count"], 1)
        self.assertEqual(len(axes["assumption_check"]["recent"]), 1)
        self.assertEqual(axes["tradeoff"]["recent"][0]["date"], "2026-09-23")

    def test_axes_extracts_next_question_or_null(self):
        self.make_active_store()
        self.write_decision_fixture(self.decision_payload(
            body="## 判断点\nA\n\n## 次に同種の判断で確認する問い\n\n誰が気づくか。\n",
            observed_at="2026-09-24T00:00:00+00:00",
        ))
        self.write_decision_fixture(self.decision_payload(body="## 判断点\n見出しなし"))
        _output, axes = self.axes_output()
        questions = [item["next_question"] for item in axes["tradeoff"]["missing"]]
        self.assertEqual(questions, ["誰が気づくか。", None])

    def test_axes_on_empty_store(self):
        self.make_active_store()
        output, axes = self.axes_output()
        self.assertEqual([item["axis"] for item in output["axes"]],
                         ["tradeoff", "failure_mode", "assumption_check"])
        self.assertEqual(output["unassessed"], 0)
        for item in axes.values():
            self.assertTrue(item["waiting"])
            self.assertEqual(item["met_count"], 0)


class CodeSchemaV2Tests(StoreFixture):
    """code recordの版2（言語とヒント数）を検証する（ADR 0059）。"""

    def test_code_v2_round_trips_language_and_hints(self):
        self.make_active_store()
        value = self.record_payload(language="go", hints=2)
        saved = self.cli_with_json(value)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        listed = json.loads(self.cli("list", "--capability", value["capability_id"]).stdout)["records"]
        self.assertEqual((listed[0]["language"], listed[0]["hints"]), ("go", 2))
        lines = (self.store / json.loads(saved.stdout)["path"]).read_text(encoding="utf-8").splitlines()
        keys = [line.split(": ", 1)[0] for line in lines[1:lines.index("---", 1)]]
        self.assertEqual(tuple(keys), CODE_V2_KEYS)
        self.assertIn('language: "go"', lines)
        self.assertIn("hints: 2", lines)

    def test_code_v2_accepts_null_language(self):
        self.make_active_store()
        saved = self.cli_with_json(self.record_payload(language=None))
        self.assertEqual(saved.returncode, 0, saved.stderr)
        text = (self.store / json.loads(saved.stdout)["path"]).read_text(encoding="utf-8")
        self.assertIn("language: null", text)

    def test_new_code_requires_schema_v2(self):
        self.make_active_store()
        result = self.cli_with_json(self.record_payload(schema_version=1))
        self.assertEqual(self.error_code(result), "INVALID_RECORD")

    def test_v1_code_fixture_is_still_readable(self):
        self.make_active_store()
        self.write_record_fixture(self.record_payload(schema_version=1))
        result = self.cli("list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["count"], 1)

    def test_v1_code_exact_replay_stays_idempotent(self):
        # 更新前に保存した版1を同じ内容で再送したら、新規保存ではなく既存として返す
        self.make_active_store()
        value = self.record_payload(schema_version=1)
        self.write_record_fixture(value)
        result = self.cli_with_json(value)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["created"])

    def test_code_v2_rejects_invalid_language_and_hints(self):
        self.make_active_store()
        missing_language = self.record_payload()
        del missing_language["language"]
        missing_hints = self.record_payload()
        del missing_hints["hints"]
        with_axes = dict(self.record_payload(), axes={
            "tradeoff": "met", "failure_mode": "met", "assumption_check": "met"})
        cases = {
            "unknown_language": self.record_payload(language="golang"),
            "missing_language": missing_language,
            "negative_hints": self.record_payload(hints=-1),
            "bool_hints": self.record_payload(hints=True),
            "string_hints": self.record_payload(hints="1"),
            "missing_hints": missing_hints,
            "axes_on_code": with_axes,
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.error_code(self.cli_with_json(value)), "INVALID_RECORD")


class ObservationSchemaTests(StoreFixture):
    """学習外の観測 observation の schema を検証する（ADR 0063 決定1・4・5）。"""

    def test_observation_round_trips_fields(self):
        self.make_active_store()
        value = self.observation_payload()
        saved = self.cli_with_json(value)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        path = json.loads(saved.stdout)["path"]
        self.assertTrue(path.startswith("records/observation/2026/"), path)
        lines = (self.store / path).read_text(encoding="utf-8").splitlines()
        keys = [line.split(": ", 1)[0] for line in lines[1:lines.index("---", 1)]]
        self.assertEqual(tuple(keys), schema.OBSERVATION_KEYS)
        self.assertIn('verdict: "valid"', lines)
        self.assertIn('layer: "L2"', lines)

    def test_observation_accepts_null_session_id(self):
        self.make_active_store()
        saved = self.cli_with_json(self.observation_payload(session_id=None))
        self.assertEqual(saved.returncode, 0, saved.stderr)
        text = (self.store / json.loads(saved.stdout)["path"]).read_text(encoding="utf-8")
        self.assertIn("session_id: null", text)

    def test_observation_rejects_invalid_fields(self):
        self.make_active_store()
        no_hole = self.observation_payload(
            body="## 本人の発言\nx\n\n## 覆されたAIの案\nx\n\n## 本人の基準\nx")
        cases = {
            "unknown_mode": self.observation_payload(mode="defer"),
            "verdict": self.observation_payload(verdict="maybe"),
            "work_type": self.observation_payload(work_type="coding"),
            "layer": self.observation_payload(layer="L5"),
            "empty_project": self.observation_payload(project=""),
            "empty_session_id": self.observation_payload(session_id=""),
            "schema_version_1": self.observation_payload(schema_version=1),
            "missing_heading": no_hole,
            "extra_capability_id": self.observation_payload(capability_id="x.y"),
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.error_code(self.cli_with_json(value)), "INVALID_RECORD")

    def test_observation_key_error_names_missing_and_extra_keys(self):
        self.make_active_store()
        value = self.observation_payload(capability_id="x.y")
        del value["layer"]
        result = self.cli_with_json(value)
        self.assertEqual(self.error_code(result), "INVALID_RECORD")
        message = json.loads(result.stderr)["error"]["message"]
        self.assertIn("layer", message)
        self.assertIn("capability_id", message)

    def test_observation_correction_replaces_head(self):
        self.make_active_store()
        first = self.observation_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        fix = self.observation_payload(event_id=first["event_id"], supersedes=[first["id"]],
                                       verdict="invalid")
        saved = self.cli_with_json(fix)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        # 末尾でなくなった最初のidをもう一度訂正元にすると拒否される
        stale = self.observation_payload(event_id=first["event_id"], supersedes=[first["id"]])
        self.assertEqual(self.error_code(self.cli_with_json(stale)), "INVALID_SUPERSEDES")


class ObservationsListTests(StoreFixture):
    """observations: 学習外の観測の一覧と集計（ADR 0063 決定9）。"""

    # axes・formsを呼ぶ確認のために、ほかのクラスのヘルパーを借りる
    axes_output = DecisionAxesTests.axes_output

    def save_observation(self, **overrides):
        saved = self.cli_with_json(self.observation_payload(**overrides))
        self.assertEqual(saved.returncode, 0, saved.stderr)

    def observations_output(self, *arguments):
        result = self.cli("observations", *arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def seed(self):
        self.make_active_store()
        self.save_observation(mode="overturn", verdict="valid", layer="L2",
                              observed_at="2026-11-30T00:00:00+00:00")
        self.save_observation(mode="articulate", verdict="invalid", layer="L1",
                              observed_at="2026-12-01T00:00:00+00:00")
        self.save_observation(mode="critiqued", verdict="undetermined", layer="unknown",
                              observed_at="2026-12-05T00:00:00+00:00")

    def test_observations_lists_heads_and_counts(self):
        self.seed()
        output = self.observations_output()
        self.assertEqual(output["count"], 3)
        self.assertEqual(output["by_month"], {
            "2026-11": {"overturn": 1, "articulate": 0, "critiqued": 0},
            "2026-12": {"overturn": 0, "articulate": 1, "critiqued": 1},
        })
        self.assertEqual(output["by_verdict"], {"valid": 1, "invalid": 1, "undetermined": 1})
        self.assertEqual(output["by_layer"],
                         {"L1": 1, "L2": 1, "L3": 0, "L4": 0, "unknown": 1})
        self.assertEqual({item["kind"] for item in output["records"]}, {"observation"})

    def test_observations_filters_by_mode_and_period(self):
        self.seed()
        critiqued = self.observations_output("--mode", "critiqued")
        self.assertEqual(critiqued["count"], 1)
        self.assertEqual(critiqued["by_verdict"]["undetermined"], 1)
        # 両端を含む
        period = self.observations_output("--since", "2026-12-01", "--until", "2026-12-05")
        self.assertEqual(period["count"], 2)
        self.assertEqual(list(period["by_month"]), ["2026-12"])
        edge = self.observations_output("--since", "2026-11-30", "--until", "2026-11-30")
        self.assertEqual(edge["count"], 1)
        combined = self.observations_output("--mode", "articulate", "--since", "2026-12-02")
        self.assertEqual(combined["count"], 0)

    def test_observations_counts_correction_once(self):
        self.make_active_store()
        first = self.observation_payload(observed_at="2026-11-30T00:00:00+00:00")
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        fix = self.observation_payload(event_id=first["event_id"], supersedes=[first["id"]],
                                       verdict="invalid", observed_at="2026-12-03T00:00:00+00:00")
        self.assertEqual(self.cli_with_json(fix).returncode, 0)
        output = self.observations_output()
        self.assertEqual(output["count"], 1)
        self.assertEqual(output["by_verdict"]["invalid"], 1)
        self.assertEqual(output["by_verdict"]["valid"], 0)
        # 月は最初のrecordの日
        self.assertEqual(list(output["by_month"]), ["2026-11"])
        self.assertTrue(output["records"][0]["observed_at"].startswith("2026-11-30"))

    def test_list_axes_forms_ignore_observations(self):
        self.seed()
        self.write_record_fixture(self.record_payload())
        listing = json.loads(self.cli("list").stdout)
        self.assertEqual(listing["count"], 1)
        self.assertEqual(self.cli("list", "--capability", "x.y").returncode, 0)
        # seedした3件のobservationを数えていれば、下の値が変わる
        output, axes = self.axes_output()
        self.assertEqual(output["unassessed"], 0)
        for item in axes.values():
            self.assertEqual(item["met_count"], 0)
            self.assertTrue(item["waiting"])
        forms = self.forms_output()
        self.assertEqual([g["language"] for g in forms["languages"]], ["go"])
        self.assertEqual(forms["unassessed"], 0)

    def test_observations_rejects_bad_arguments(self):
        self.seed()
        for arguments in (("--mode", "defer"), ("--since", "2026-13-01"),
                          ("--until", "20261201"), ("--since", "2026-12-05", "--until", "2026-12-01")):
            with self.subTest(arguments=arguments):
                result = self.cli("observations", *arguments)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertEqual(self.error_code(result), "INVALID_INPUT")


class FormsTests(StoreFixture):
    """forms: コード学習の言語×形式ごとの独立した成功とヒント数。"""

    # decisionのfixtureはDecisionAxesTestsのものを借りる
    AXES_V2_KEYS = DecisionAxesTests.AXES_V2_KEYS
    decision_payload = DecisionAxesTests.decision_payload
    write_decision_fixture = DecisionAxesTests.write_decision_fixture

    def form_payload(self, *, mode="write", language="go", hints=0, initial="pass",
                     transfer="pass", event_id=None, **extra):
        value = self.record_payload(event_id=event_id or str(uuid.uuid4()), language=language,
                                    hints=hints, **extra)
        value.update(mode=mode, initial_result=initial, transfer_result=transfer)
        return value

    def forms_output(self):
        result = self.cli("forms")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def forms_of(self, output, language):
        groups = [g for g in output["languages"] if g["language"] == language]
        self.assertEqual(len(groups), 1, output)
        return {item["mode"]: item for item in groups[0]["forms"]}

    def test_forms_counts_independent_success_per_language_and_mode(self):
        """goのwriteは成功条件を満たす2件を数え、hints=1の1件は数えない。"""
        self.make_active_store()
        for hints in (0, 0, 1):
            self.write_record_fixture(self.form_payload(hints=hints))
        forms = self.forms_of(self.forms_output(), "go")
        self.assertEqual(forms["write"]["success_count"], 2)
        self.assertTrue(forms["write"]["independent_success"])
        self.assertEqual(forms["write"]["count"], 3)
        self.assertEqual(forms["read"]["count"], 0)
        self.assertFalse(forms["read"]["independent_success"])

    def test_forms_success_requires_pass_zero_hints_and_transfer(self):
        """初回partial・転移なし・ヒントありのどれも成功に数えない。"""
        self.make_active_store()
        self.write_record_fixture(self.form_payload(initial="partial"))
        self.write_record_fixture(self.form_payload(transfer="not_attempted"))
        self.write_record_fixture(self.form_payload(hints=1))
        forms = self.forms_of(self.forms_output(), "go")
        self.assertEqual(forms["write"]["success_count"], 0)
        self.assertEqual(forms["write"]["count"], 3)

    def test_forms_groups_null_language_separately(self):
        """language=nullはnullのグループに入り、goには数えない。"""
        self.make_active_store()
        for _ in range(2):
            self.write_record_fixture(self.form_payload(language=None))
        output = self.forms_output()
        self.assertEqual([g["language"] for g in output["languages"]], [None])
        self.assertEqual(self.forms_of(output, None)["write"]["success_count"], 2)

    def test_forms_counts_only_effective_heads_and_unassessed_v1(self):
        """訂正は有効な末尾だけ数え、日付は最初のrecord。版1は未判定に数える。"""
        self.make_active_store()
        old = self.record_payload(schema_version=1)
        self.write_record_fixture(old)
        fixed = self.form_payload(event_id=old["event_id"], supersedes=[old["id"]],
                                  observed_at="2026-12-01T00:00:00+00:00")
        self.write_record_fixture(fixed)
        self.write_record_fixture(self.record_payload(schema_version=1, event_id=str(uuid.uuid4())))
        output = self.forms_output()
        self.assertEqual(output["unassessed"], 1)
        write = self.forms_of(output, "go")["write"]
        self.assertEqual(write["count"], 1)
        self.assertEqual(write["success_count"], 1)
        self.assertEqual(write["recent"][0]["date"], "2026-09-23")
        self.assertEqual(write["recent"][0]["hints"], 0)

    def test_forms_orders_languages_and_ignores_decisions(self):
        """言語はgo・swift・nullの順で、decisionは数えない。"""
        self.make_active_store()
        for language in ("swift", None, "go"):
            self.write_record_fixture(self.form_payload(language=language))
        decision = self.decision_payload()
        self.write_decision_fixture(decision)
        output = self.forms_output()
        self.assertEqual([g["language"] for g in output["languages"]], ["go", "swift", None])
        self.assertEqual(output["unassessed"], 0)

    def test_forms_on_empty_store(self):
        """空のstoreは言語なし・未判定0を返す。"""
        self.make_active_store()
        output = self.forms_output()
        self.assertEqual(output["languages"], [])
        self.assertEqual(output["unassessed"], 0)



class GapSchemaTests(StoreFixture):
    """予想とのずれ gap の schema を検証する（ADR 0073）。"""

    def gap_payload(self, **overrides):
        value = {
            "schema_version": 2,
            "id": str(uuid.uuid4()),
            "event_id": str(uuid.uuid4()),
            "observed_at": "2026-12-19T00:00:00+00:00",
            "kind": "gap",
            "mode": "generate",
            "language": "kotlin",
            "supersedes": [],
            "body": "## 予想\n関数を2つに分ける\n\n## 実際\n1つの関数で拡張関数を使った\n\n"
                    "## ずれ\n拡張関数を候補に入れていなかった\n\n## 本人の一言\n知らなかった",
        }
        value.update(overrides)
        return value

    def test_gap_round_trips_fields(self):
        self.make_active_store()
        saved = self.cli_with_json(self.gap_payload())
        self.assertEqual(saved.returncode, 0, saved.stderr)
        path = json.loads(saved.stdout)["path"]
        self.assertTrue(path.startswith("records/gap/2026/"), path)
        lines = (self.store / path).read_text(encoding="utf-8").splitlines()
        keys = [line.split(": ", 1)[0] for line in lines[1:lines.index("---", 1)]]
        self.assertEqual(tuple(keys), schema.GAP_KEYS)
        self.assertIn('mode: "generate"', lines)

    def test_gap_accepts_every_mode_and_new_languages(self):
        self.make_active_store()
        for mode in schema.GAP_MODES:
            for language in ("ruby", "typescript", "go", None):
                with self.subTest(mode=mode, language=language):
                    saved = self.cli_with_json(self.gap_payload(mode=mode, language=language))
                    self.assertEqual(saved.returncode, 0, saved.stderr)

    def test_gap_accepts_scene_modes(self):
        """実作業の出題の場面（設計・原因・書く）を、区分として保存できる（ADR 0086）。"""
        self.make_active_store()
        for mode in ("design", "debug", "write"):
            for language in (None, "go"):
                with self.subTest(mode=mode, language=language):
                    saved = self.cli_with_json(self.gap_payload(mode=mode, language=language))
                    self.assertEqual(saved.returncode, 0, saved.stderr)

    def test_gap_accepts_pass_in_reason(self):
        """本人の一言はパスしてよいので、見出しの中身が「（パス）」でも保存できる。"""
        self.make_active_store()
        body = "## 予想\nx\n\n## 実際\ny\n\n## ずれ\nz\n\n## 本人の一言\n（パス）"
        self.assertEqual(self.cli_with_json(self.gap_payload(body=body)).returncode, 0)

    def test_gap_rejects_invalid_fields(self):
        self.make_active_store()
        missing = self.gap_payload(body="## 予想\nx\n\n## 実際\ny\n\n## 本人の一言\nz")
        cases = {
            "unknown_mode": self.gap_payload(mode="predict"),
            "language": self.gap_payload(language="cobol"),
            "schema_version_1": self.gap_payload(schema_version=1),
            "missing_heading": missing,
            "empty_body": self.gap_payload(body=" "),
            "extra_hints": self.gap_payload(hints=0),
            "extra_capability_id": self.gap_payload(capability_id="x.y"),
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.error_code(self.cli_with_json(value)), "INVALID_RECORD")

    def test_gap_correction_replaces_head(self):
        self.make_active_store()
        first = self.gap_payload()
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        fix = self.gap_payload(event_id=first["event_id"], supersedes=[first["id"]], mode="read")
        self.assertEqual(self.cli_with_json(fix).returncode, 0)
        stale = self.gap_payload(event_id=first["event_id"], supersedes=[first["id"]])
        self.assertEqual(self.error_code(self.cli_with_json(stale)), "INVALID_SUPERSEDES")

    def test_code_record_accepts_ruby_and_typescript(self):
        """言語を足しても、版2のcode recordの書式は変わらない（追加だけ）。"""
        self.make_active_store()
        for language in ("ruby", "typescript"):
            with self.subTest(language=language):
                value = self.record_payload(event_id=str(uuid.uuid4()), language=language)
                saved = self.cli_with_json(value)
                self.assertEqual(saved.returncode, 0, saved.stderr)


class GapsListTests(StoreFixture):
    """gaps: 予想とのずれの一覧と、月・mode・言語ごとの件数（ADR 0073）。"""

    gap_payload = GapSchemaTests.gap_payload

    def save_gap(self, **overrides):
        saved = self.cli_with_json(self.gap_payload(**overrides))
        self.assertEqual(saved.returncode, 0, saved.stderr)

    def gaps_output(self, *arguments):
        result = self.cli("gaps", *arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def seed(self):
        self.make_active_store()
        self.save_gap(mode="generate", language="kotlin", observed_at="2026-11-30T00:00:00+00:00")
        self.save_gap(mode="read", language="go", observed_at="2026-12-01T00:00:00+00:00")
        self.save_gap(mode="handwrite", language="ruby", observed_at="2026-12-05T00:00:00+00:00")

    def test_gaps_lists_heads_and_counts(self):
        self.seed()
        output = self.gaps_output()
        self.assertEqual(output["count"], 3)
        zero = {name: 0 for name in schema.GAP_MODES}
        self.assertEqual(output["by_month"], {
            "2026-11": dict(zero, generate=1),
            "2026-12": dict(zero, read=1, handwrite=1),
        })
        self.assertEqual(output["by_language"], {"kotlin": 1, "go": 1, "ruby": 1})
        self.assertEqual({item["kind"] for item in output["records"]}, {"gap"})

    def test_gaps_filters_by_mode_language_and_period(self):
        self.seed()
        self.assertEqual(self.gaps_output("--mode", "read")["count"], 1)
        self.assertEqual(self.gaps_output("--language", "ruby")["count"], 1)
        period = self.gaps_output("--since", "2026-12-01", "--until", "2026-12-05")
        self.assertEqual(period["count"], 2)
        self.assertEqual(self.gaps_output("--since", "2026-11-30", "--until", "2026-11-30")["count"], 1)

    def test_gaps_filters_by_scene_mode(self):
        self.seed()
        self.save_gap(mode="write", language="go", observed_at="2026-12-20T00:00:00+00:00")
        output = self.gaps_output("--mode", "write")
        self.assertEqual(output["count"], 1)
        self.assertEqual(output["by_month"]["2026-12"]["write"], 1)

    def test_gaps_counts_correction_once(self):
        self.make_active_store()
        first = self.gap_payload(observed_at="2026-11-30T00:00:00+00:00")
        self.assertEqual(self.cli_with_json(first).returncode, 0)
        fix = self.gap_payload(event_id=first["event_id"], supersedes=[first["id"]],
                               mode="review", observed_at="2026-12-03T00:00:00+00:00")
        self.assertEqual(self.cli_with_json(fix).returncode, 0)
        output = self.gaps_output()
        self.assertEqual(output["count"], 1)
        self.assertEqual(list(output["by_month"]), ["2026-11"])
        self.assertEqual(output["records"][0]["mode"], "review")

    def test_other_listings_ignore_gaps(self):
        """list・axes・forms・observations は gap を数えない（能力IDも採点の値も持たない）。"""
        self.seed()
        self.write_record_fixture(self.record_payload())
        listing = self.cli("list")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertEqual(json.loads(listing.stdout)["count"], 1)
        self.assertEqual(self.cli("list", "--capability", "x.y").returncode, 0)
        forms = json.loads(self.cli("forms").stdout)
        self.assertEqual([g["language"] for g in forms["languages"]], ["go"])
        self.assertEqual(json.loads(self.cli("axes").stdout)["unassessed"], 0)
        self.assertEqual(json.loads(self.cli("observations").stdout)["count"], 0)

    def test_gaps_rejects_bad_arguments(self):
        self.seed()
        for arguments in (("--mode", "predict"), ("--language", "cobol"),
                          ("--since", "2026-13-01"), ("--since", "2026-12-05", "--until", "2026-12-01")):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.error_code(self.cli("gaps", *arguments)), "INVALID_INPUT")

ObservationsListTests.forms_output = FormsTests.forms_output


if __name__ == "__main__":
    unittest.main()
