"""Synthetic approval/runtime regressions. No future official data or activation.

Subprocess tests bind an already validated synthetic future context before any
adapter is imported. The test clock/fixture cannot enter a publisher CLI.
"""
from copy import deepcopy
from dataclasses import FrozenInstanceError
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kvl_vleague_runtime as runtime

NOW = datetime.fromisoformat("2027-11-01T12:00:00+09:00")


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def put(self, path, value):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return hashlib.sha256(target.read_bytes()).hexdigest()

    def synthetic_binding(self):
        """Only an integrity fixture; its minimal archive must fail final gate."""
        old_policy = json.loads((ROOT / runtime.RuntimeContext().policy_path).read_text())
        archive_path = "data/automation/archive/vleague-2026-27-regular/verified_v1/manifest_v1.json"
        archive = {"schema_version": 1, "season": "2026-27", "automation_id": "vleague-2026-27-regular",
                   "phase_scope": "season_through_championship", "created_at": "2027-05-01T12:00:00+09:00"}
        old_policy["archive_manifest_path"] = archive_path
        previous = {"path": archive_path, "sha256": self.put(archive_path, archive), "season": "2026-27",
                    "policy_path": runtime.RuntimeContext().policy_path,
                    "policy_sha256": self.put(runtime.RuntimeContext().policy_path, old_policy)}
        # Same reviewed format, expressly synthetic years/source code. No claim
        # is made that KOVO has published the next season or uses this code.
        new_policy = json.loads(json.dumps(old_policy).replace("2026", "NEXTSTART").replace("2027", "2028")
                                .replace("NEXTSTART", "2027").replace("2027-27", "2027-28"))
        new_policy["archive_manifest_path"] = None
        new_policy["season"] = "2027-28"
        new_policy["automation_id"] = "vleague-2027-28-regular"
        new_policy["identity_state_path"] = "data/kovo/vleague/2027-28/state_v1.json"
        for item in new_policy["competitions"]:
            item["competition_id"] = item["competition_id"].replace("2027-27", "2027-28")
            item["slug"] = item["slug"].replace("2027-27", "2027-28")
            item["data_path"] = item["data_path"].replace("2027-27", "2027-28")
        config = {"schema_version": 1, "season": "2027-28", "season_id": "024", "format": "kovo-vleague-7x6-v1",
                  "master": {"spreadsheet_id": runtime.LEGACY_MASTER[0], "sheet_id": 202728,
                             "sheet_name": "경기일정_MASTER_2027_28"},
                  "policy_path": "config/automation/vleague-2027-28_v1.json"}
        config["policy_sha256"] = self.put(config["policy_path"], new_policy)
        pointer = {"schema_version": 1, "status": "ACTIVE",
                   "runtime_path": "config/automation/vleague-2027-28-runtime_v1.json",
                   "approval_path": "data/automation/approvals/vleague-2027-28.json"}
        pointer["runtime_sha256"] = self.put(pointer["runtime_path"], config)
        receipt = {"schema_version": 1, "status": "APPROVED", "season": config["season"],
                   "runtime_sha256": pointer["runtime_sha256"], "package_sha256": "c" * 64,
                   "approved_by": "kvolleylab", "approved_at": "2027-05-02T12:00:00+09:00",
                   "approval_run_url": "https://github.com/kvolleylab/kvolleylab/actions/runs/123456789",
                   "master_readback_verified": True, "master_seed_sha256": "d" * 64,
                   "previous_archive": previous}
        pointer["approval_sha256"] = self.put(pointer["approval_path"], receipt)
        self.put(runtime.POINTER_PATH, pointer)
        return pointer, config, receipt

    def rebind(self, pointer, config, receipt):
        pointer["runtime_sha256"] = self.put(pointer["runtime_path"], config)
        receipt["runtime_sha256"] = pointer["runtime_sha256"]
        pointer["approval_sha256"] = self.put(pointer["approval_path"], receipt)
        self.put(runtime.POINTER_PATH, pointer)

    def test_absent_pointer_is_exact_legacy_immutable_context(self):
        context = runtime.load_runtime(self.root)
        self.assertEqual(context, runtime.RuntimeContext())
        self.assertEqual(context.match_prefix, "VL2627")
        self.assertEqual(context.master_range, "'경기일정_MASTER'!A1:S600")
        self.assertEqual(context.data_paths, {"MALE": "data/competitions/v-league-men-2026-27/data.json",
                                             "FEMALE": "data/competitions/v-league-women-2026-27/data.json"})
        with self.assertRaises(FrozenInstanceError):
            context.season = "2027-28"
        mapping = context.data_paths
        mapping.clear()
        self.assertEqual(len(context.data_paths), 2)

    def test_valid_binding_keeps_old_master_separate_and_derives_ids(self):
        self.synthetic_binding()
        context = runtime.load_runtime(self.root, now=NOW)
        self.assertEqual((context.season, context.season_id, context.match_prefix), ("2027-28", "024", "VL2728"))
        self.assertEqual(context.master_sheet_name, "경기일정_MASTER_2027_28")
        self.assertEqual(context.master_sheet_id, 202728)
        self.assertEqual(context.master_spreadsheet_id, runtime.LEGACY_MASTER[0])
        self.assertNotEqual(context.state_path, runtime.RuntimeContext().state_path)

    def test_tampered_policy_receipt_runtime_and_archive_fail_closed(self):
        for label in ("policy", "receipt", "runtime", "archive", "old_policy"):
            with self.subTest(label=label):
                pointer, config, receipt = self.synthetic_binding()
                path = {"policy": config["policy_path"], "runtime": pointer["runtime_path"],
                        "receipt": pointer["approval_path"], "archive": receipt["previous_archive"]["path"],
                        "old_policy": receipt["previous_archive"]["policy_path"]}[label]
                with (self.root / path).open("a") as stream:
                    stream.write(" ")
                with self.assertRaisesRegex(runtime.RuntimeConfigError, "HASH_MISMATCH"):
                    runtime.load_runtime(self.root, now=NOW)

    def test_rehashed_unapproved_owner_missing_readback_and_scope_changes_fail(self):
        mutations = (
            lambda c, r: r.update(approved_by="untrusted-user"),
            lambda c, r: r.update(master_readback_verified=False),
            lambda c, r: r.update(status="PREPARED"),
            lambda c, r: r.update(approval_run_url="https://github.com/other/repo/actions/runs/1"),
            lambda c, r: c.update(format="kovo-vleague-8x6-v1"),
            lambda c, r: c.update(season_id="023"),
            lambda c, r: c["master"].update(sheet_id=runtime.LEGACY_MASTER[1]),
            lambda c, r: c["master"].update(sheet_name=runtime.LEGACY_MASTER[2]),
            lambda c, r: c.update(season="2027-29"),
            lambda c, r: r["previous_archive"].update(season="2025-26"),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                pointer, config, receipt = self.synthetic_binding()
                mutate(config, receipt)
                self.rebind(pointer, config, receipt)
                with self.assertRaises(runtime.RuntimeConfigError):
                    runtime.load_runtime(self.root, now=NOW)

    def test_active_current_season_cannot_be_displaced_early(self):
        self.synthetic_binding()
        with self.assertRaises(runtime.RuntimeConfigError):
            runtime.load_runtime(self.root, now=datetime.fromisoformat("2026-11-29T19:00:00+09:00"))

    def test_rehashed_runtime_policy_cannot_change_publisher_competition_scope(self):
        for field, value in (("competition_id", "UNRELATED-COMPETITION"), ("gender", "UNKNOWN"),
                             ("slug", "v-league-men-2026-27"), ("expected_regular_matches", 125),
                             ("data_path", "data/competitions/v-league-men-2026-27/data.json")):
            with self.subTest(field=field):
                pointer, config, receipt = self.synthetic_binding()
                policy = json.loads((self.root / config["policy_path"]).read_text())
                policy["competitions"][0][field] = value
                config["policy_sha256"] = self.put(config["policy_path"], policy)
                self.rebind(pointer, config, receipt)
                with self.assertRaisesRegex(runtime.RuntimeConfigError, "RUNTIME_POLICY_SCOPE_INVALID"):
                    runtime.load_runtime(self.root, now=NOW)

    def test_archive_policy_copy_does_not_require_mutating_previous_active_policy(self):
        pointer, config, receipt = self.synthetic_binding()
        previous = receipt["previous_archive"]
        original_path = previous["policy_path"]
        archived = json.loads((self.root / original_path).read_text())
        original = dict(archived, archive_manifest_path=None)
        original_bytes_sha = self.put(original_path, original)
        previous["policy_path"] = str(Path(previous["path"]).with_name("policy_v1.json"))
        previous["policy_sha256"] = self.put(previous["policy_path"], archived)
        self.rebind(pointer, config, receipt)
        context = runtime.load_runtime(self.root, now=NOW)
        self.assertEqual(context.previous_policy_path, previous["policy_path"])
        self.assertEqual(hashlib.sha256((self.root / original_path).read_bytes()).hexdigest(), original_bytes_sha)
        archived["update_window"]["ends_at"] = "2027-04-29T00:00:00+09:00"
        previous["policy_sha256"] = self.put(previous["policy_path"], archived)
        self.rebind(pointer, config, receipt)
        with self.assertRaisesRegex(runtime.RuntimeConfigError, "PREVIOUS_POLICY_CHANGED"):
            runtime.load_runtime(self.root, now=NOW)

    def test_invalid_pointer_never_falls_back_or_escapes_checkout(self):
        pointer, _, _ = self.synthetic_binding()
        pointer["runtime_path"] = "../outside.json"
        self.put(runtime.POINTER_PATH, pointer)
        with self.assertRaises(runtime.RuntimeConfigError):
            runtime.load_runtime(self.root, now=NOW)
        (self.root / runtime.POINTER_PATH).write_text('{"status":"ACTIVE","status":"ACTIVE"}')
        with self.assertRaisesRegex(runtime.RuntimeConfigError, "DUPLICATE_KEY"):
            runtime.load_runtime(self.root, now=NOW)

    def test_all_adapters_consume_same_context_and_old_source_ids_are_rejected(self):
        self.synthetic_binding()
        sys.path.insert(0, str(ROOT / "tests"))
        from test_kovo_vleague_update import fixture_bundle
        from test_kovo_vleague_source import FIXTURE
        replacements = {"2025-26": "2026-27", "2026-27": "2027-28", "VL2627": "VL2728",
                        "023": "024", "2026": "2027", "2027": "2028"}
        def next_fixture(value):
            if isinstance(value, dict):
                return {next_fixture(k): next_fixture(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [next_fixture(v) for v in value]
            if isinstance(value, str):
                if value == "023":
                    return "024"
                return re.sub(r"2025-26|2026-27|VL2627|023(?=:)|(?<=seasonCode=)023|2026|2027",
                              lambda m: replacements[m[0]], value)
            return value
        self.put("synthetic-input.json", {"bundle": next_fixture(fixture_bundle()),
                                           "raw": next_fixture(FIXTURE["schedules"])})
        code = r'''
import sys, json
from pathlib import Path
from datetime import datetime
sys.path.insert(0, sys.argv[1])
import kvl_vleague_runtime as runtime
# Synthetic test-only initialization before adapter imports; no production flag.
runtime.CONTEXT = runtime.load_runtime(sys.argv[2], now=datetime.fromisoformat("2027-11-01T12:00:00+09:00"))
import kovo_vleague_source as source
import kovo_vleague_update as update
import kovo_vleague_master as master
import kovo_vleague_standings as standings
import kovo_vleague_ops as ops
import kvl_competition_lifecycle as lifecycle
assert update.SEASON == source.CONTEXT.season == "2027-28"
assert update.DATA_PATHS == runtime.CONTEXT.data_paths
assert ops.DATA_PATHS == tuple(update.DATA_PATHS.values())
assert update.STATE_PATH == runtime.CONTEXT.state_path
assert lifecycle.DEFAULT_POLICY == runtime.CONTEXT.policy_path
url = source.schedule_url("2027-28", "MALE")
assert "seasonCode=024" in url
source.validate_request_url(url)
try: source.validate_request_url(url.replace("seasonCode=024", "seasonCode=023"))
except source.SourceError: pass
else: raise AssertionError("prior-season source admitted")
assert master._identity("VL2728-M-001") == ("M", None, None)
assert master._identity("VL2728-W-CH-005") == ("W", "CH", 5)
try: master._identity("VL2627-M-001")
except master.MasterError: pass
else: raise AssertionError("prior-season MASTER identity admitted")
assert master.MASTER_RANGE == "'경기일정_MASTER_2027_28'!A1:S600"
assert master.MASTER_SHEET_ID == 202728
rank_url = source.standings_url("2027-28", "FEMALE")
standings._official_source_url({"source_url": rank_url})
try: standings._official_source_url({"source_url": rank_url.replace("seasonCode=024", "seasonCode=023")})
except standings.StandingsError: pass
else: raise AssertionError("prior-season rank admitted")
assert source.collect_season.__defaults__ == ("2027-28",)
fixture = json.loads((Path(sys.argv[2]) / "synthetic-input.json").read_text())
originals, snapshot, values = fixture["bundle"]
for gender, tag in (("MALE", "m"), ("FEMALE", "w")):
    normalized = source.normalize_match(fixture["raw"][tag]["rows"][0], season="2027-28", gender=gender,
        source_url=source.schedule_url("2027-28", gender), observed_at="2027-10-31T09:00:00+00:00")
    assert normalized["source_key"].startswith("024:001:" + gender)
    assert normalized["status"] == "final"
plan = update.prepare_update(originals, snapshot, None, values)
assert plan["report"]["season"] == "2027-28" and plan["report"]["status"] == "READY"
assert plan["master_plan"]["sheet_name"] == "경기일정_MASTER_2027_28"
assert plan["master_plan"]["sheet_id"] == 202728
assert set(plan["candidates"]) == update.ALLOWED_OUTPUTS
assert all("2026-27" not in path for path in plan["changed_files"])
for gender in ("MALE", "FEMALE"):
    candidate = plan["candidates"][update.DATA_PATHS[gender]]
    assert candidate["participants"] == originals[gender]["participants"]
    assert candidate["rosterNote"] == originals[gender]["rosterNote"]
    match = candidate["matches"][0]
    assert match["id"].startswith("VL2728-") and match["status"] == "final"
    assert len(match["score"]["sets"]) == match["score"]["home"] + match["score"]["away"]
# An already saved result is idempotent under the very same context.
replayed = {g: plan["candidates"][p] for g, p in update.DATA_PATHS.items()}
recheck = update.prepare_update(replayed, snapshot, plan["candidates"][update.STATE_PATH], None)
assert recheck["changed_files"] == []
# The tiny integrity fixture does not have final old data/receipts. Full
# lifecycle verification must reject it before a MASTER mutation is possible.
try: lifecycle.require_update_window(Path(sys.argv[2]))
except (lifecycle.LifecycleError, FileNotFoundError): pass
else: raise AssertionError("minimal archive treated as verified")
print("PASS synthetic next-season adapter binding; no publish")
'''
        completed = subprocess.run([sys.executable, "-c", code, str(ROOT / "scripts"), str(self.root)],
                                   text=True, capture_output=True, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("PASS synthetic", completed.stdout)


if __name__ == "__main__":
    unittest.main()
