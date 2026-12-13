"""Display a reviewed, dated subset without altering season or identity records."""
import hashlib
import json
from pathlib import Path

REVIEW = Path(__file__).resolve().parents[1] / "config/automation/kovo-clubs-20261213.json"
OUTPUT = "data/team-rosters/v-league/club-view-2026-27.json"
FIELDS = ("number", "name", "position", "playerId", "registrationSource",
          "lastChangeSource", "registrationDate", "recordStatus", "currentProjectionStatus")


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def roster_digest(players, numbers):
    rows = sorted(players, key=lambda p: p["number"])
    return digest([numbers, [[p.get(field) for field in FIELDS] for p in rows]])


def source_digest(notices, team, known):
    relevant = []
    for notice in notices:
        if notice.get("gender") == "여":
            continue
        clubs = {notice.get("team")}
        for event in notice.get("events", []):
            clubs.update((event.get("from_team"), event.get("to_team")))
        if team in clubs or notice.get("team") not in known:
            relevant.append([notice["id"], digest(notice)])
    return digest(sorted(relevant))


def reviewed_codes():
    return set(json.loads(REVIEW.read_text(encoding="utf-8"))["teams"])


def build(men, notices, today, known):
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    view = {"season": "2026-27", "asOf": review["asOf"], "teams": {}}
    if today.isoformat() < review["asOf"]:
        return view
    for code, observed in review["teams"].items():
        players = men.get(code, {}).get("players", [])
        if not players or any(type(p.get("number")) is not int for p in players):
            continue
        numbers = observed["numbers"]
        if roster_digest(players, numbers) != observed["rosterSha256"]:
            continue
        if source_digest(notices, observed["team"], known) != observed["noticesSha256"]:
            continue
        if sorted(p["number"] for p in players) != sorted(numbers + observed["excluded"]):
            continue
        view["teams"][code] = {"numbers": numbers, "rosterSha256": observed["rosterSha256"]}

    evidence = review["return"]
    source = [n for n in notices if n["id"] == evidence["noticeId"]]
    url = "https://kovo.co.kr/news/official-notices/" + str(evidence["noticeId"])
    rows = [p for p in men.get("KAL", {}).get("players", []) if p.get("playerId") == evidence["playerId"]]
    if (len(source) == len(rows) == 1 and digest(source[0]) == evidence["noticeSha256"]
            and rows[0].get("registrationSource") == url and rows[0].get("name") == evidence["name"]
            and rows[0].get("registrationDate") == evidence["date"]):
        view["return"] = {"noticeId": evidence["noticeId"], "date": evidence["date"]}
    return view
