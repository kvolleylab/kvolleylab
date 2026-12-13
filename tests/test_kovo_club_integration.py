"""Run recorded public inputs through the normal commands in an isolated tree."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kovo_official_notices as collector
import kovo_team_roster_public_verify as verifier
from kovo_club_view import OUTPUT
from kovo_official_change_events import explicit_season
import kovo_team_roster_publish as publisher

LEDGER = Path("data/kovo/official-notices/2026-27")
UPDATES = Path("data/player-updates")
MEN = Path("data/competitions/v-league-men-2026-27/rosters.json")
WOMEN = Path("data/competitions/v-league-women-2026-27/rosters.json")


def change(nid, name, before, after, season="2026-2027"):
    title = season + "시즌 우리카드 선수 배번 변경 공시"
    html = f"<p>선수명 : {name}</p><p>변경전/변경후 : {before}번 → {after}번</p>"
    return {"id": nid, "titles": [{"title": title}], "createdAt": "2026-12-13T10:00:00",
            "bodies": [{"body": html}]}


class Refresh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for path in (LEDGER, UPDATES, Path("data/team-rosters/v-league")):
            shutil.copytree(ROOT / path, self.root / path)
        for path in (MEN, WOMEN):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.root / path)

    def read(self, relative):
        return json.loads((self.root / relative).read_bytes())

    def collect(self, *details):
        args = SimpleNamespace(max_pages=1, max_details=8, delay=0.5, output_dir=self.root / LEDGER,
                               season="2026-27", notice_id=None, from_date="2026-04-01")
        by_id = {row["id"]: row for row in details}
        with patch.object(collector, "list_page", return_value=details), \
             patch.object(collector, "detail", side_effect=by_id.__getitem__), \
             patch.object(collector.time, "sleep"), redirect_stdout(StringIO()):
            collector.collect(args)

    def command(self, name, *args):
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts" / name, *args],
                                cwd=self.root, text=True, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr[-400:])

    def refresh(self):
        self.command("kovo_verify_roster_contracts.py", "--input", LEDGER / "index.json",
                     "--output", LEDGER / "roster_projection.json",
                     "--review-output", LEDGER / "roster_review_queue.json")
        self.command("kovo_team_roster_publish.py", "--root", self.root, "--publish", "--report", "report.json")
        self.command("kvl_player_updates.py", "--index", LEDGER / "index.json", "--output-dir", UPDATES)
        self.command("kvl_player_master_plan.py", "--ledger", UPDATES / "official_candidates.json",
                     "--events", UPDATES / "reviewed_events.json", "--output", UPDATES / "master_change_plan.json")
        self.command("kvl_player_updates.py", "--validate-public", "--index", LEDGER / "index.json",
                     "--output-dir", UPDATES)
        return self.read("report.json")

    def test_baseline_and_readback(self):
        self.collect()
        report = self.refresh()
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["club_display_counts"], {"KAL": 20, "WRC": 22, "KBI": 24, "SFB": 23})
        for path in (MEN, WOMEN, OUTPUT, LEDGER / "index.json", LEDGER / "roster_projection.json",
                     LEDGER / "roster_review_queue.json", UPDATES / "reviewed_events.json"):
            self.assertTrue((self.root / path).read_bytes() == (ROOT / path).read_bytes(), str(path))
        self.assertEqual(self.read(OUTPUT)["return"]["noticeId"], 158242)
        def fetch(url):
            return self.read(url.split("kvolleylab.com/")[1].split("?")[0])
        with patch.object(verifier, "fetch_json", side_effect=fetch):
            result = verifier.verify(self.root, "a"*40, attempts=1)
            self.assertEqual(set(result["verified_files"]), {str(MEN), str(WOMEN), OUTPUT})
        with patch.object(verifier, "fetch_json", side_effect=lambda url: {} if OUTPUT in url else fetch(url)):
            with self.assertRaisesRegex(RuntimeError, "ROSTER_PUBLIC_READBACK_FAILED"):
                verifier.verify(self.root, "a"*40, attempts=1)

    def test_two_changes_arrive_out_of_order_and_repeat(self):
        details = [change(900102, "마틴", 97, 96, "2026-27"), change(900101, "마틴 아흐마디", 22, 97)]
        original = self.read(MEN)
        self.collect(*details)
        report = self.refresh()
        self.assertEqual(report["club_review_needed"], ["WRC"])
        self.assertEqual(report["official_additions_unlinked"], 0)
        self.assertEqual(report["explicit_removals"], 0)
        men = self.read(MEN)
        self.assertEqual([p["number"] for p in men["WRC"]["players"] if p.get("playerId")=="KVL-P-001653"], [96])
        self.assertEqual(len(men["WRC"]["players"]), len(original["WRC"]["players"]))
        for code in set(men) - {"WRC"}:
            self.assertEqual(men[code], original[code])
        self.assertEqual(self.read(OUTPUT)["return"]["noticeId"], 158242)
        self.assertEqual(self.read(UPDATES / "reviewed_events.json"),
                         json.loads((ROOT / UPDATES / "reviewed_events.json").read_bytes()))
        self.collect(*reversed(details))
        self.assertEqual(self.refresh()["changed_files"], [])
        self.assertEqual(self.read(LEDGER / "latest_changes.json")["changes"], [])

    def test_corrected_notice_cannot_overwrite_unverified_number(self):
        self.collect(change(900120, "마틴", 22, 97))
        self.refresh()
        saved = {path: (self.root / path).read_bytes() for path in (MEN, WOMEN, OUTPUT)}
        self.collect(change(900120, "마틴", 22, 96))
        self.assertEqual([c["change"] for c in self.read(LEDGER / "latest_changes.json")["changes"]], ["updated"])
        self.command("kovo_verify_roster_contracts.py", "--input", LEDGER / "index.json",
                     "--output", LEDGER / "roster_projection.json",
                     "--review-output", LEDGER / "roster_review_queue.json")
        with self.assertRaisesRegex(publisher.PublishError, "UNVERIFIED_QUOTA_NUMBER_CHAIN"):
            publisher.publish(self.root, write=True)
        for path, data in saved.items():
            self.assertTrue((self.root / path).read_bytes() == data, str(path))

    def test_explicit_seasons(self):
        for title in ("2026-27시즌", "2026-2027 시즌", "2026 / 27"):
            self.assertEqual(explicit_season(title), "2026-27")
        self.assertEqual(explicit_season("2025-26시즌"), "2025-26")
        for title in ("2026-12-13", "2026-2026", "2025-26 및 2026-27", "2026-270", "미정"):
            self.assertEqual(explicit_season(title), "")

    def test_invalid_prior_number_stays_on_hold(self):
        self.collect(change(900110, "마틴", 98, 97))
        self.refresh()
        self.assertTrue((self.root / MEN).read_bytes() == (ROOT / MEN).read_bytes())
        queue = self.read(LEDGER / "roster_review_queue.json")
        self.assertIn("900110-01", [e["event_id"] for e in queue["blocked_events"]])
        self.assertNotIn("WRC", self.read(OUTPUT)["teams"])


if __name__ == "__main__":
    unittest.main()
