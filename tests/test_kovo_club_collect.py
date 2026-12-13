"""Offline cases for the read-only KOVO public team comparison."""
from datetime import date
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kovo_club_collect as c

DAY = date(2026, 12, 13)


class ClubLists(unittest.TestCase):
    def setUp(self):
        self.state = c.load_json(ROOT, "data/kovo/vleague/2026-27/state_v1.json")
        self.keys = c.providers(self.state)
        self.view = c.load_json(ROOT, c.OUTPUT)
        self.directory, self.inputs = [], {}
        self.calls = []
        self.inputs["/teams"] = self.directory
        _, season = c.active_season(ROOT)
        pid = 1
        for division in ["men", "women"]:
            for code, team in c.load_json(ROOT, season[division]).items():
                key = self.keys[code]
                self.directory.append({"code": key, "visible": True,
                                       "gender": "MALE" if division == "men" else "FEMALE",
                                       "translations": [{"languageCode": "ko", "shortName": c.TEAM_NAME_BY_CODE[code]}]})
                rows = []
                subset = self.view["teams"].get(code)
                for p in team["players"]:
                    if subset and p["number"] not in subset["numbers"]:
                        continue
                    rows.append({"teamCode": key, "playerCode": f"{pid:07d}", "position": p["position"],
                                 "backNumber": p["number"], "name": p["name"], "visible": True,
                                 "isTemp": False, "status": ["REGISTER"], "birthDate": "must-never-appear"})
                    pid += 1
                self.inputs[self.url(code)] = rows

    def url(self, code):
        return "/teams/" + self.keys[code] + "/players"

    def fetch(self, path):
        self.calls.append(path)
        data = self.inputs[path]
        if data is None:
            raise RuntimeError("simulated timeout")
        return data

    def compare(self):
        with patch.object(c, "write_json", side_effect=AssertionError("unexpected write")):
            return c.collect(fetch=self.fetch, today=DAY)

    def test_coverage_alias_and_minimal_receipt(self):
        for code, number, alias in [("WRC", 13, "비예나"), ("KBI", 6, "아히"), ("KBI", 13, "보이")]:
            next(p for p in self.inputs[self.url(code)] if p["backNumber"] == number)["name"] = alias
        reply = self.compare()
        self.assertEqual(reply["review"], [])
        self.assertEqual(sum(t["aliases"] for t in reply["teams"].values()), 3)
        self.assertEqual(set(self.calls), set(self.inputs))
        self.assertEqual(len(self.calls), 15)
        for forbidden in ["birthDate", "must-never-appear", "playerCode", "비예나", "playerId"]:
            self.assertNotIn(forbidden, json.dumps(reply, ensure_ascii=False))

    def test_conflicting_mapping_and_inactive_season(self):
        next(iter(self.state["links"].values()))["home_provider_code"] = "9999"
        with self.assertRaises(ValueError):
            c.providers(self.state)
        with self.assertRaises(ValueError):
            c.collect(fetch=self.fetch, today=date(2027, 5, 2))
        self.assertFalse(self.calls)

    def test_club_directory_is_checked_before_players(self):
        for t in self.directory:
            if t["code"] == self.keys["SOO"]:
                t["translations"][0]["shortName"] = "페퍼저축은행"
            if t["code"] == self.keys["HPS"]:
                t["gender"] = "MALE"
        reply = self.compare()
        self.assertEqual(reply["review"], ["HPS", "SOO"])
        for code in reply["review"]:
            self.assertNotIn(self.url(code), self.calls)

    def test_incomplete_teams_are_isolated(self):
        self.inputs[self.url("GSC")] = []
        self.inputs[self.url("KBI")] = None
        self.inputs[self.url("WRC")].pop()
        self.inputs[self.url("SFB")][0]["teamCode"] = self.keys["HDC"]
        reply = self.compare()
        self.assertEqual(reply["review"], ["GSC", "KBI", "SFB", "WRC"])
        self.assertEqual(reply["teams"]["KBI"], {"status": "unavailable", "source":
                         "https://user-api.kovo.co.kr/teams/1004/players"})
        self.assertEqual(reply["teams"]["WRC"]["status"], "review")

    def test_clashes_and_hidden_rows(self):
        self.inputs[self.url("OKF")][0]["playerCode"] = self.inputs[self.url("KEP")][0]["playerCode"]
        rows = self.inputs[self.url("KAL")]
        rows[0]["backNumber"] = rows[1]["backNumber"]
        self.inputs[self.url("HDC")][0]["visible"] = False
        reply = self.compare()
        self.assertEqual(reply["review"], ["HDC", "KAL", "KEP", "OKF"])
        for code in ["KEP", "OKF"]:
            self.assertEqual(reply["teams"][code]["status"], "duplicate_across_clubs")

    def test_no_match_by_number_alone(self):
        self.inputs[self.url("WRC")][0]["name"] = "다른 이름"
        self.inputs[self.url("IBK")][0]["position"] = "S" if self.inputs[self.url("IBK")][0]["position"] != "S" else "OH"
        reply = self.compare()
        self.assertEqual(reply["review"], ["IBK", "WRC"])
        for code in reply["review"]:
            self.assertEqual(len(reply["teams"][code]["check_numbers"]), 1)


if __name__ == "__main__":
    unittest.main()
