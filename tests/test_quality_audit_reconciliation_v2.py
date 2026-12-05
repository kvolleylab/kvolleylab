"""Read-only review preparation must never become an implicit migration or PASS."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.quality_audit.identity_review_v2 import (
    ReviewError, SOURCES, build_plan, digest, external_records, repository_plan, strict_json, records,
)
from scripts.quality_audit.roster_review_v2 import free_agent_candidate, preview_roster


def identity(ident, name, dob, source=SOURCES[0], external=False):
    return dict(id=ident, name=name, dob=dob, source=source, external=external,
                ordinal=0, row_digest=digest([ident, name, dob]))


class IdentityReviewTests(unittest.TestCase):
    def test_corrected_repository_has_no_raw_conflicts_but_external_review_still_blocks(self):
        plan = repository_plan(ROOT)
        self.assertEqual(plan["counts"], {"NAME_REVIEW": 0, "DIFFERENT_IDENTITY": 0})
        self.assertEqual(plan["external_observation"], "NOT VERIFIED")
        self.assertEqual(plan["release_gate"], "BLOCKED")
        self.assertFalse(plan["applied"])
        self.assertEqual(plan["cases"], [])

    def test_actual_pre_correction_snapshot_retains_all_original_conflict_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for source in SOURCES:
                path = root / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(subprocess.check_output(['git', 'show',
                    '22cc3df84997b619eebfa062bf6ebbf4df968a60:' + source], cwd=ROOT))
            rows, _ = records(root)
            plan = build_plan(rows, [], {row['id'] for row in rows})
        self.assertEqual(plan["counts"], {"NAME_REVIEW": 1, "DIFFERENT_IDENTITY": 26})
        self.assertEqual(plan["release_gate"], "BLOCKED")
        self.assertFalse(plan["applied"])
        self.assertEqual({c["old_id"] for c in plan["cases"]},
                         {"KVL-P-000009"} | {f"KVL-P-{i:06d}" for i in range(1620, 1646)})

    def test_external_reserved_ids_are_never_reassigned_or_disclosed(self):
        pro = identity("KVL-P-000001", "공개선수", "1990-01-01", SOURCES[-1])
        private = identity("KVL-P-000001", "비공개원장선수", "2010-02-03", "external-registry", True)
        plan = build_plan([pro], [private], {"KVL-P-000100"})
        self.assertEqual(plan["cases"][0]["candidate_id"], "KVL-P-000101")
        self.assertEqual(plan["external_only_conflicts"], 1)
        text = json.dumps(plan, ensure_ascii=False)
        for forbidden in ("비공개원장선수", "2010-02-03", "1990-01-01"):
            self.assertNotIn(forbidden, text)
        self.assertTrue(plan["candidate_ids_are_not_reserved"])

    def test_existing_exact_identity_is_reviewed_instead_of_allocated(self):
        rows = [identity("KVL-P-000001", "원래선수", "1970-01-01"),
                identity("KVL-P-000001", "새선수", "1990-01-01", SOURCES[-1]),
                identity("KVL-P-000077", "새선수", "1990-01-01")]
        plan = build_plan(rows, [], set())
        self.assertEqual(plan["cases"][0]["existing_identity_candidate_ids"], ["KVL-P-000077"])
        self.assertIsNone(plan["cases"][0]["candidate_id"])
        self.assertEqual(plan["status"], "REVIEW_REQUIRED")

    def test_unknown_dob_and_alias_do_not_allocate(self):
        rows = [identity("KVL-P-000001", "원래선수", "1970-01-01"),
                identity("KVL-P-000001", "새선수", None, SOURCES[-1]),
                identity("KVL-P-000002", "기존이름", "1990-01-01"),
                identity("KVL-P-000002", "정정이름", "1990-01-01", SOURCES[1])]
        plan = build_plan(rows, [], set())
        self.assertTrue(all(row["candidate_id"] is None for row in plan["cases"]))
        self.assertEqual(plan["cases"][1]["kind"], "NAME_REVIEW")

    def test_duplicate_or_missing_external_metadata_is_rejected(self):
        good = dict(source_file_id="fixture", file_sha256="a"*64,
                    records=[dict(id="KVL-P-000001", name="가나다", dob="2000-01-01")])
        self.assertEqual(len(external_records(good)), 1)
        for bad in ({}, dict(good, file_sha256=""), dict(good, records=good["records"]*2)):
            with self.subTest(bad=bool(bad)), self.assertRaises(ReviewError):
                external_records(bad)
        for dob in ("2000-02-30", "2000-13-01", "2001-02-29", "2000-1-1"):
            bad = deepcopy(good)
            bad["records"][0]["dob"] = dob
            with self.subTest(dob=dob), self.assertRaises(ReviewError):
                external_records(bad)
        with self.assertRaises(ReviewError):
            repository_plan(ROOT, {})

    def test_duplicate_json_and_nonfinite_values_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"input.json"
            for text in ('{"x":1,"x":2}', '{"x":NaN}'):
                p.write_text(text)
                with self.assertRaises(ReviewError):
                    strict_json(p)

    def test_exhausted_id_space_is_blocked(self):
        rows = [identity("KVL-P-000001", "원래선수", "1970-01-01"),
                identity("KVL-P-000001", "새선수", "1990-01-01", SOURCES[-1])]
        with self.assertRaisesRegex(ReviewError, "ID_SPACE_EXHAUSTED"):
            build_plan(rows, [], {"KVL-P-999999"})

    def test_cli_cannot_write_to_repository(self):
        destination = ROOT / "data" / "never-created-review.json"
        self.assertFalse(destination.exists())
        result = subprocess.run([sys.executable, "-B", "-m", "scripts.quality_audit.identity_review_v2",
            "--root", str(ROOT), "--output", str(destination)], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("OUTPUT_MUST_BE_NEW_AND_OUTSIDE_REPOSITORY", result.stderr)
        self.assertFalse(destination.exists())


def fixture():
    source = "https://kovo.co.kr/news/official-notices/120"
    event = dict(event_id="120-01", notice_id=120, kind="free_agent", season="2026-27", gender="남",
                 source_url=source, confidence="review", player_name="가나다, 라마바(수련선수)",
                 effective_date="2026-11-02", notice_date="2026-11-02", effective_date_basis="notice_date_fallback")
    parent = dict(id=120, kind="free_agent", gender="남", team="대한항공", source_url=source,
                  published_at="2026-11-02T10:00:00", title="2026-2027시즌 대한항공 자유신분선수 공시",
                  html_sha256="a"*64, events=[event])
    initial = dict(id=100, gender="남", team="대한항공", source_url="https://kovo.co.kr/news/official-notices/100",
                   published_at="2026-06-30T10:00:00", players=[dict(player_name="가나다", number="1"),
                                                             dict(player_name="라마바", number="2")])
    detail = dict(parent, is_deleted=False, public_lines=["자유신분선수로 공시합니다.",
                       "선수명 : 가나다, 라마바(수련선수)"], target_mentions=["가나다", "라마바"])
    observed = dict(schema_version=1, source="https://user-api.kovo.co.kr/contents/news/official-notices",
        read_only=True, listing_unique=True, listing_head_stable=True, listing_total=1, listing_pages=1,
        listing=[{k:parent[k] for k in ("id","title","published_at")}], notices=[detail], notice_details_checked=1,
        retrieved_at="2026-12-02T16:00:00+00:00", completed_at="2026-12-02T16:01:00+00:00",
        searched_names=["가나다","라마바"])
    current = dict(source_url="https://user-api.kovo.co.kr/teams/1001/players", team_name="대한항공",
        observed_at="2026-12-02T16:02:00+00:00", players=[dict(playerCode="official-99", teamCode="1001", name="사아자")])
    roster = dict(KAL=dict(players=[dict(name="가나다", playerId="KVL-P-000001", number=1,
        registrationSource=initial["source_url"], position="OH"), dict(name="라마바", playerId="KVL-P-000002", number=2,
        registrationSource=initial["source_url"], position="MB"), dict(name="사아자", playerId="KVL-P-000003", number=3)]))
    return [initial,parent], observed, current, roster


class FreeAgentReviewTests(unittest.TestCase):
    def candidate(self, args):
        return free_agent_candidate(*args, notice_id=120, as_of="2026-12-03")

    def test_plan_retains_original_and_requires_approval(self):
        args = fixture(); before = digest(args)
        plan = self.candidate(args)
        candidate, history = preview_roster(args[3], plan)
        self.assertEqual(digest(args), before)
        self.assertEqual([p["playerId"] for p in candidate["KAL"]["players"]], ["KVL-P-000003"])
        self.assertEqual(history, args[3]["KAL"]["players"][:2])
        self.assertEqual(plan["release_gate"], "BLOCKED")
        self.assertFalse(plan["applied"])
        self.assertTrue(all(x["verified_effective_date"] is None for x in plan["candidates"]))
        self.assertTrue(plan["original_event_retained"])

    def test_incomplete_and_mixed_capture_is_blocked(self):
        mutations = [lambda a:a[1].update(listing_head_stable=False),
            lambda a:a[1].update(listing_total=2), lambda a:a[1].update(listing_pages=2),
            lambda a:a[1].update(searched_names=[]),
            lambda a:a[1]["notices"][0].update(html_sha256="b"*64),
            lambda a:a[1]["notices"][0].update(is_deleted=True),
            lambda a:a[1].update(completed_at="2026-12-01T16:01:00+00:00"),
            lambda a:a[1]["listing"].append(dict(id=130,title="new",published_at="2026-12-01T10:00:00"))]
        for mutate in mutations:
            args=fixture();mutate(args)
            with self.subTest(mutation=mutations.index(mutate)), self.assertRaises((ReviewError,ValueError)):
                self.candidate(args)

    def test_later_notice_and_current_registration_block_departure(self):
        args=fixture()
        args[2]["players"].append(dict(playerCode="official-01",teamCode="1001",name="가나다"))
        with self.assertRaisesRegex(ReviewError,"CURRENT_REGISTRATION_CONFLICT"):
            self.candidate(args)
        args=fixture(); later=deepcopy(args[1]["notices"][0])
        later.update(id=130,published_at="2026-11-10T10:00:00",source_url="https://kovo.co.kr/news/official-notices/130")
        args[1]["notices"].append(later);args[1]["notice_details_checked"]=2
        args[1]["listing"].append({k:later[k] for k in ("id","title","published_at")});args[1]["listing_total"]=2
        with self.assertRaisesRegex(ReviewError,"LATER_PLAYER_NOTICE_REQUIRES_REVIEW"):
            self.candidate(args)

    def test_ambiguous_name_team_duplicate_and_old_source_are_blocked(self):
        mutations=[lambda a:a[3]["KAL"]["players"].append(deepcopy(a[3]["KAL"]["players"][0])),
            lambda a:a[2].update(team_name="우리카드"),
            lambda a:a[2]["players"][0].update(teamCode="1009"),
            lambda a:a[3]["KAL"]["players"][0].update(registrationSource="unknown"),
            lambda a:a[0][1]["events"][0].update(player_name="가나다, 가나다"),
            lambda a:a[0][1]["events"].append(deepcopy(a[0][1]["events"][0])),
            lambda a:a[2].update(observed_at="2026-12-01T16:00:00+00:00")]
        for mutate in mutations:
            args=fixture();mutate(args)
            with self.subTest(mutation=mutations.index(mutate)), self.assertRaises(ReviewError):
                self.candidate(args)

    def test_preview_refuses_changed_base_duplicate_and_approval_forgery(self):
        args=fixture();plan=self.candidate(args)
        changed=deepcopy(args[3]);changed["KAL"]["players"][0]["number"]=9
        with self.assertRaisesRegex(ReviewError,"ROSTER_BASE_CHANGED"):
            preview_roster(changed,plan)
        dup=deepcopy(plan);dup["candidates"].append(deepcopy(dup["candidates"][0]))
        with self.assertRaises(ReviewError):preview_roster(args[3],dup)
        for key,value in (("status","APPROVED"),("release_gate","PASS"),("applied",True)):
            forged=deepcopy(plan);forged[key]=value
            with self.assertRaises(ReviewError):preview_roster(args[3],forged)


if __name__ == "__main__":
    unittest.main()
