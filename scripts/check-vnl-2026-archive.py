"""Compare the published 2026 VNL match records with the retained Volleyball World archive."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "data/competitions"
KST = timezone(timedelta(hours=9))


def check_division(gender, tournament, source, local):
    team_codes = {team["no"]: team["code"] for team in source["allTeams"]
                  if team["tournamentCode"] == ("M" if gender == "men" else "W") + "VNL2026"}
    official = {}
    matched = 0
    issues = []
    for match in source["matches"]:
        if match["gender"].lower() != gender or match["tournamentNo"] != tournament:
            continue
        start = datetime.fromisoformat(match["matchDateUtc"].replace("Z", "+00:00")).astimezone(KST)
        a, b = team_codes[match["teamANo"]], team_codes[match["teamBNo"]]
        key = (start.date().isoformat(), frozenset((a, b)))
        if match["matchStatus"] != 2 or key in official or a == b:
            raise ValueError("Incomplete or ambiguous official match")
        official[key] = (match, a, start)

    if len(official) != 116 or len(local["matches"]) != 116:
        raise ValueError("Expected 116 completed matches for the 2026 division")
    seen_ids = set()
    for row in local["matches"]:
        mid, home, away = row["id"], row["home"]["code"], row["away"]["code"]
        if mid in seen_ids:
            raise ValueError("Duplicate KVL match ID")
        seen_ids.add(mid)
        record = official.pop((row["date"], frozenset((home, away))), None)
        if record is None:
            issues.append({"match": mid, "field": "missing official date/team match"})
            continue
        match, first_team, start = record
        first, second = ("A", "B") if home == first_team else ("B", "A")
        sets = sorted(match["sets"], key=lambda item: item["no"])
        sets = [(s["pointsTeam" + first], s["pointsTeam" + second]) for s in sets
                if (s["pointsTeamA"], s["pointsTeamB"]) != (0, 0)]
        score = (match["team" + first + "Score"], match["team" + second + "Score"])
        if (sum(a > b for a, b in sets), sum(a < b for a, b in sets)) != score or any(a == b for a, b in sets):
            raise ValueError("Official set totals disagree with result")
        comparisons = [
            ("time_kst", row["time"], start.strftime("%H:%M")),
            ("score", (row["score"]["home"], row["score"]["away"]), score),
            ("sets", [(s["home"], s["away"]) for s in row["score"]["sets"]], sets),
        ]
        for field, actual, expected in comparisons:
            if actual != expected:
                issues.append({"match": mid, "official_match": match["matchNo"], "field": field,
                               "site": actual, "official": expected})
        matched += 1
    if official:
        issues.append({"field": "missing site matches", "count": len(official)})
    return {"matched": matched, "differences": issues}



def check_mens_calendar(source, local):
    calendar = json.loads((ROOT.parent / "matches/vnl-2026-calendar.json").read_text())["matches"]
    scores = json.loads((ROOT.parent / "results/vnl-2026-men-set-scores.json").read_text())["matches"]
    canonical = {m["id"]: m for m in local["matches"]}
    details = {m["match_id"]: m for m in scores}
    cities = {"Linyi": "중국", "Ottawa": "캐나다", "Brasilia": "브라질", "Gliwice": "폴란드",
              "Ljubljana": "슬로베니아", "Orléans": "프랑스", "Osaka": "일본", "Belgrade": "세르비아",
              "Chicago": "미국", "Ningbo Beilun": "중국(닝보)"}
    teams = {t["no"]: t["code"] for t in source["allTeams"] if t["tournamentCode"] == "MVNL2026"}
    official = {}
    for game in source["matches"]:
        if game["tournamentNo"] == 1661:
            day = datetime.fromisoformat(game["matchDateUtc"].replace("Z", "+00:00")).astimezone(KST).date()
            pair = frozenset((teams[game["teamANo"]], teams[game["teamBNo"]]))
            official[(day.isoformat(), pair)] = game
    if any(len(group) != 116 for group in (calendar, scores, details, canonical, official)):
        raise ValueError("Incomplete men's calendar or detail scores")
    issues = []
    for number, row in enumerate(calendar, 1):
        match_id = f"KVL-M-{number:06d}"
        m = canonical[match_id]
        game = official[m["date"], frozenset((m["home"]["code"], m["away"]["code"]))]
        week = 4 if game["roundCode"] == "F" else int(game["roundCode"])
        score = m["score"]
        expected = [m["date"], m["time"], week, m["home"]["name"], m["away"]["name"],
                    f"{score['home']}-{score['away']}", cities[game["city"]]]
        if row != expected:
            issues.append({"match": match_id, "field": "calendar", "expected": expected, "site": row})
        detail = details[match_id]
        if [detail["home_sets"], detail["away_sets"], detail["sets"]] != [score["home"], score["away"], score["sets"]]:
            issues.append({"match": match_id, "field": "match detail sets"})
    return {"matched": len(calendar), "differences": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    manifest = json.loads((ROOT / "vnl-women-2026/source-manifest.json").read_text())
    if sha256(args.archive.read_bytes()).hexdigest() != manifest["archive_sha256"]:
        parser.error("Archive SHA-256 does not match the retained 2026 source manifest")
    with ZipFile(args.archive) as files:
        source = json.loads(files.read("vnl-official-2026.json"))
    results = {}
    for gender, tournament in (("men", 1661), ("women", 1662)):
        local = json.loads((ROOT / f"vnl-{gender}-2026/data.json").read_text())
        results[gender] = check_division(gender, tournament, source, local)
        if gender == "men":
            results["men_calendar_detail"] = check_mens_calendar(source, local)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return int(any(d["differences"] for d in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
