"""Read the public KOVO club lists. Only emit an aggregate comparison receipt."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from kovo_club_view import OUTPUT, digest, roster_digest
from kovo_official_notices import request_json
from kovo_team_roster_publish import (
    MEN_CODES, WOMEN_CODES, TEAM_NAME_BY_CODE, ROOT, active_season, load_json,
    normalize_name, write_json,
)
from kovo_verify_roster_contracts import position_code, quota_registration

KST = ZoneInfo("Asia/Seoul")
SEASON = "2026-27"


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def providers(state):
    """Use the match collector's existing mapping. Never infer a club by list order."""
    require(state["season"] == SEASON, "season")
    result = {}
    for link in state["links"].values():
        for side in ("home", "away"):
            code, key = link[side + "_code"], link[side + "_provider_code"]
            require(code in MEN_CODES | WOMEN_CODES, "unknown_club")
            require(link["gender"] == ("MALE" if code in MEN_CODES else "FEMALE"), "gender")
            require(isinstance(key, str) and re.fullmatch(r"[0-9]{4}", key), "club_key")
            require(result.setdefault(code, key) == key, "mapping_conflict")
    require(set(result) == MEN_CODES | WOMEN_CODES and len(set(result.values())) == len(result), "coverage")
    return result


def valid_club(directory, code, key):
    matches = [t for t in directory if t.get("code") == key]
    if len(matches) != 1:
        return False
    team = matches[0]
    names = [r.get("shortName") for r in team.get("translations", []) if r.get("languageCode") == "ko"]
    return (team.get("visible") is True and names == [TEAM_NAME_BY_CODE[code]]
            and team.get("gender") == ("MALE" if code in MEN_CODES else "FEMALE"))


def normalize(rows, key):
    require(isinstance(rows, list) and rows, "no_list")
    seen, numbers = set(), set()
    result = []
    for p in rows:
        require(p["teamCode"] == key and p["visible"] is True and p["isTemp"] is False
                and isinstance(p["status"], list) and "REGISTER" in p["status"], "row_status")
        pid, num = p["playerCode"], p["backNumber"]
        require(isinstance(pid, str) and re.fullmatch(r"[0-9]{7}", pid) and pid not in seen, "player_key")
        require(type(num) is int and 0 <= num <= 99 and num not in numbers, "number")
        pos = position_code(p["position"])
        require(isinstance(p["name"], str) and normalize_name(p["name"]) and pos, "missing_field")
        seen.add(pid)
        numbers.add(num)
        result.append((num, normalize_name(p["name"]), pos, pid))
    return sorted(result)


def compare(code, players, observed, notices, view):
    by_num = {p["number"]: p for p in players}
    require(len(by_num) == len(players) and all(type(n) is int for n in by_num), "season_numbers")
    diff, aliases = [], 0
    for num, name, pos, _ in observed:
        row = by_num.get(num)
        if not row or position_code(row["position"]) != pos:
            diff.append(num)
            continue
        if normalize_name(row["name"]) != name:
            # A matching number by itself is never evidence that two names belong together.
            event = quota_registration(notices, {
                "registration_source": row.get("registrationSource"), "name": row["name"],
                "team": TEAM_NAME_BY_CODE[code], "gender": "남" if code in MEN_CODES else "여",
            })
            if (event and normalize_name(event["registered_name"]) == name
                    and str(event.get("jersey_number")) == str(num) and position_code(event["position"]) == pos):
                aliases += 1
            else:
                diff.append(num)
    numbers = [r[0] for r in observed]
    missing = sorted(set(by_num) - set(numbers))
    prior = view.get("teams", {}).get(code)
    aligned = (prior["numbers"] == numbers and prior["rosterSha256"] == roster_digest(players, numbers)
               if prior else not missing)
    return {"status": "review" if diff or not aligned else "matched", "registered": len(players),
            "club": len(numbers), "matched": len(numbers) - len(diff), "aliases": aliases,
            "only_in_history": missing, "check_numbers": diff, "source_sha256": digest(observed)}


def collect(root=ROOT, fetch=request_json, today=None):
    _, season = active_season(root)
    today = today or datetime.now(KST).date()
    require(season["season"] == SEASON and season.get("frozen") is False
            and date.fromisoformat(season["startsOn"]) <= today <= date.fromisoformat(season["endsOn"]), "inactive")
    keys = providers(load_json(root, "data/kovo/vleague/" + SEASON + "/state_v1.json"))
    men, women = (load_json(root, season[field]) for field in ("men", "women"))
    require(set(men) == MEN_CODES and set(women) == WOMEN_CODES, "roster_coverage")
    rosters = {**men, **women}
    notices = load_json(root, Path(season["changeEvents"]).parent / "index.json")["notices"]
    view = load_json(root, OUTPUT)
    require(view.get("season") == SEASON, "view_season")
    directory = fetch("/teams")
    require(isinstance(directory, list) and directory, "directory")

    def read(code):
        key = keys[code]
        try:
            if not valid_club(directory, code, key):
                return code, None, {"status": "directory_mismatch"}
            rows = normalize(fetch("/teams/" + key + "/players"), key)
            return code, rows, compare(code, rosters[code]["players"], rows, notices, view)
        except (RuntimeError, OSError):
            return code, None, {"status": "unavailable"}
        except (TypeError, ValueError, KeyError, AttributeError):
            return code, None, {"status": "invalid"}

    owners = defaultdict(set)
    teams = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for code, rows, result in pool.map(read, sorted(keys)):
            teams[code] = dict(result, source="https://user-api.kovo.co.kr/teams/" + keys[code] + "/players")
            for row in rows or []:
                owners[row[-1]].add(code)
    for group in owners.values():
        if len(group) > 1:
            for code in group:
                teams[code]["status"] = "duplicate_across_clubs"
    check = [code for code, row in teams.items() if row["status"] != "matched"]
    return {"season": SEASON, "as_of_kst": today.isoformat(), "review": check,
            "status": "review" if check else "matched", "teams": teams}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    path = parser.parse_args().report.resolve()
    if path.is_relative_to(ROOT) or path.exists() or path.suffix != ".json":
        parser.error("use a new JSON receipt outside the repository")
    try:
        report = collect()
    except (RuntimeError, OSError, KeyError, ValueError, AttributeError, TypeError):
        report = {"status": "unavailable", "season": SEASON, "teams": {}}
    write_json(path, report)
    print(json.dumps({"status": report["status"], "clubs": len(report["teams"]),
                      "review": report.get("review", [])}))
    if report["status"] != "matched":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
