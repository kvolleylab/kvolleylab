"""Contract regressions; synthetic future schedules are not live evidence."""
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import unittest
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kvl_season_discovery as discovery


def wrap(value):
    return {"result": {"status": 200, "message": "OK"}, "payload": value}


def entry(year, code):
    return {"match": "001", "season": code, "name": f"공식 {year}~{year+1} V-리그",
            "sname": f"{year}-{year+1} V-리그", "config": {"visible": True},
            "openedAt": f"{year}-10-01", "closedAt": f"{year+1}-04-25"}


def fixture(gender="1", number=1, home="1001", away="1002", rnd=1):
    row = {"seasonCode": "024", "seasonName": "공식 2027~2028 V-리그", "leagueCode": "201",
           "gpart": "201", "leagueName": "정규리그", "gender": gender, "gnum": number,
           "round": rnd, "gdate": "2027-10-20", "gstime": "19:00", "getime": None,
           "hcode": home, "acode": away, "hsname": "팀"+home, "asname": "팀"+away,
           "place": "공식체육관", "hspoint": 0, "aspoint": 0, "result": None}
    for index in range(1, 6):
        row[f"hs{index}point"] = row[f"as{index}point"] = 0
    return row


def schedule(gender):
    rows = []
    for rnd in range(1, 7):
        for h in range(1, 8):
            for a in range(h + 1, 8):
                home, away = (h, a) if rnd % 2 else (a, h)
                rows.append(fixture(gender, len(rows)+1, gender+f"{home:03d}", gender+f"{away:03d}", rnd))
    return wrap({"content": rows, "page": {"size": 200, "number": 0, "totalElements": 126, "totalPages": 1}})


def source():
    return {discovery.CATALOGUE_URL: wrap([entry(2026, "023"), entry(2027, "024")]),
            discovery.schedule_url("024", "MALE"): schedule("1"),
            discovery.schedule_url("024", "FEMALE"): schedule("2")}


class DiscoveryTests(unittest.TestCase):
    def run_source(self, sources=None, **kwargs):
        sources = sources or source()
        return discovery.discover(fetcher=sources.__getitem__, now="2027-09-01T00:00:00Z", **kwargs)

    def test_no_future_is_quiet_and_does_not_probe_guessed_code(self):
        calls = []
        def read(url):
            calls.append(url)
            return wrap([entry(2026, "023")])
        result = discovery.discover(fetcher=read)
        self.assertEqual(result["status"], "NO_NEXT_SEASON")
        self.assertEqual(calls, [discovery.CATALOGUE_URL])
        self.assertEqual(result["candidates"], [])

    def test_published_code_is_used_without_increment_guess(self):
        inputs = source()
        inputs[discovery.CATALOGUE_URL]["payload"][1]["season"] = "135"
        for gender in discovery.GENDERS:
            data = inputs.pop(discovery.schedule_url("024", gender))
            for row in data["payload"]["content"]:
                row["seasonCode"] = "135"
            inputs[discovery.schedule_url("135", gender)] = data
        result = self.run_source(inputs)
        self.assertEqual(result["candidates"][0]["season_id"], "135")
        self.assertEqual(result["status"], "CANDIDATE_READY")

    def test_complete_both_genders_and_evidence(self):
        result = self.run_source()
        candidate = result["candidates"][0]
        self.assertEqual(result["status"], "CANDIDATE_READY")
        self.assertEqual(len(candidate["matches"]), 252)
        self.assertEqual([len(candidate["teams"][g]) for g in discovery.GENDERS], [7, 7])
        self.assertEqual(candidate["closed_at"], "2028-04-25")
        self.assertEqual(len(candidate["evidence"]), 2)
        self.assertEqual(len(candidate["revision"]), 64)
        self.assertNotIn("players", json.dumps(candidate))

    def test_future_not_visible_is_not_prepared(self):
        inputs = source()
        inputs[discovery.CATALOGUE_URL]["payload"][1]["config"]["visible"] = False
        self.assertEqual(self.run_source(inputs)["status"], "NO_NEXT_SEASON")

    def test_missing_division_waits_not_ready(self):
        inputs = source()
        inputs[discovery.schedule_url("024", "FEMALE")] = wrap({"content": [], "page": {
            "number": 0, "size": 200, "totalElements": 0, "totalPages": 0}})
        result = self.run_source(inputs)
        self.assertEqual(result["status"], "WAITING_FOR_SCHEDULE")

    def test_new_format_requires_rule_review(self):
        inputs = source()
        data = inputs[discovery.schedule_url("024", "MALE")]["payload"]
        data["content"].pop(); data["page"]["totalElements"] = 125
        self.assertEqual(self.run_source(inputs)["status"], "REVIEW_REQUIRED")

    def test_wrong_season_gender_phase_or_number_rejected(self):
        for key, value in [("seasonCode", "023"), ("gender", "2"), ("gpart", "202"), ("gnum", True)]:
            with self.subTest(key=key):
                inputs = source()
                inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"][0][key] = value
                with self.assertRaises(discovery.DiscoveryError):
                    self.run_source(inputs)

    def test_duplicate_game_and_round_pair_rejected(self):
        for mutate in (lambda rows: rows[1].update(gnum=1), lambda rows: rows[1].update(
                hcode=rows[0]["hcode"], acode=rows[0]["acode"], hsname=rows[0]["hsname"], asname=rows[0]["asname"])):
            inputs = source()
            mutate(inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"])
            with self.assertRaises(discovery.DiscoveryError):
                self.run_source(inputs)

    def test_invalid_final_score_rejected_and_valid_final_preserved(self):
        inputs = source()
        row = inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"][0]
        row.update(getime="21:00", hspoint=3, result="W", hs1point=25, as1point=23,
                   hs2point=25, as2point=20, hs3point=25, as3point=18)
        result = self.run_source(inputs)
        self.assertEqual(result["candidates"][0]["matches"][0]["sets"], [
            {"home": 25, "away": 23}, {"home": 25, "away": 20}, {"home": 25, "away": 18}])
        row["as3point"] = 24
        with self.assertRaisesRegex(discovery.DiscoveryError, "FINAL_SCORE_INVALID"):
            self.run_source(inputs)

    def test_running_points_never_exported_as_finished_set(self):
        inputs = source()
        row = inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"][0]
        row.update(hspoint=1, hs1point=25, as1point=23, hs2point=14, as2point=10)
        result = self.run_source(inputs)
        normalized = result["candidates"][0]["matches"][0]
        self.assertEqual(normalized["sets"], [{"home": 25, "away": 23, "status": "completed"}])
        self.assertEqual(normalized["status"], "live")

    def test_zero_set_win_is_preserved(self):
        inputs = source()
        row = inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"][0]
        row.update(aspoint=1, hs1point=20, as1point=25)
        result = self.run_source(inputs)
        self.assertEqual(result["candidates"][0]["matches"][0]["sets_won"], {"home": 0, "away": 1})

    def test_gapped_points_and_negative_points_rejected(self):
        for mutation in ({"hs1point": -1}, {"hs2point": 25, "as2point": 20}, {"hspoint": 3, "aspoint": 3}):
            inputs = source()
            inputs[discovery.schedule_url("024", "MALE")]["payload"]["content"][0].update(mutation)
            with self.assertRaises(discovery.DiscoveryError):
                self.run_source(inputs)

    def test_bad_catalogue_duplicates_dates_and_missing_current_rejected(self):
        for change in (lambda rows: rows.append(copy.deepcopy(rows[1])),
                       lambda rows: rows[1].update(closedAt="2029-04-01"),
                       lambda rows: rows.pop(0)):
            inputs = source(); change(inputs[discovery.CATALOGUE_URL]["payload"])
            with self.assertRaises(discovery.DiscoveryError):
                self.run_source(inputs)

    def test_observation_clock_not_part_of_candidate_revision(self):
        inputs = source()
        first = self.run_source(inputs)
        later = discovery.discover(fetcher=inputs.__getitem__, now="2027-09-02T00:00:00Z")
        self.assertEqual(first["candidates"][0]["revision"], later["candidates"][0]["revision"])
        self.assertNotEqual(first["observed_at"], later["observed_at"])

    def test_url_boundary(self):
        for url in ["http://user-api.kovo.co.kr/matches/001/seasons",
                    "https://evil.example/matches/001/seasons", discovery.CATALOGUE_URL+"?token=x",
                    discovery.CATALOGUE_URL+"#fragment", "https://user-api.kovo.co.kr:443/matches/001/seasons",
                    discovery.schedule_url("024", "MALE")+"&gender=2"]:
            with self.subTest(url=url), self.assertRaises(discovery.DiscoveryError):
                discovery.validate_url(url)


class Response(io.BytesIO):
    status = 200
    headers = {"Content-Type": "application/json"}
    def geturl(self):
        return discovery.CATALOGUE_URL


class TransportTests(unittest.TestCase):
    def make_client(self, responses):
        class Opener:
            calls = 0
            def open(self, request, timeout):
                self.calls += 1
                result = responses.pop(0)
                if isinstance(result, Exception):
                    raise result
                return Response(json.dumps(result).encode())
        opener, waits = Opener(), []
        return discovery.PublicClient(opener=opener, sleeper=waits.append), opener, waits

    def test_transient_retry_then_success(self):
        client, opener, waits = self.make_client([URLError(TimeoutError()), wrap([])])
        self.assertEqual(client(discovery.CATALOGUE_URL), wrap([]))
        self.assertEqual(opener.calls, 2); self.assertEqual(waits, [2])

    def test_auth_denied_not_retried(self):
        client, opener, _ = self.make_client([HTTPError(discovery.CATALOGUE_URL, 403, "private", {}, None)])
        with self.assertRaisesRegex(discovery.DiscoveryError, "SOURCE_HTTP_DENIED"):
            client(discovery.CATALOGUE_URL)
        self.assertEqual(opener.calls, 1)

    def test_retries_are_bounded(self):
        client, opener, waits = self.make_client([URLError(TimeoutError()) for _ in range(3)])
        with self.assertRaisesRegex(discovery.DiscoveryError, "SOURCE_RETRIES_EXHAUSTED"):
            client(discovery.CATALOGUE_URL)
        self.assertEqual(opener.calls, 3); self.assertEqual(waits, [2, 4])

    def test_long_retry_after_deferred(self):
        client, opener, _ = self.make_client([HTTPError(discovery.CATALOGUE_URL, 429, "private", {"Retry-After": "999"}, None)])
        with self.assertRaisesRegex(discovery.DiscoveryError, "SOURCE_RETRY_DEFERRED"):
            client(discovery.CATALOGUE_URL)
        self.assertEqual(opener.calls, 1)


if __name__ == "__main__":
    unittest.main()
