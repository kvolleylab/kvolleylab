"""Verify the archived six-country VNL v25 roster and its page bindings."""
import json
from html.parser import HTMLParser
from pathlib import Path
import re


ROSTER = Path("data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json")
PAGES = {
    "usa.html": "USA",
    "iran.html": "Iran",
    "slovenia.html": "Slovenia",
    "germany.html": "Germany",
    "serbia.html": "Serbia",
    "turkiye.html": "Türkiye",
}


class TeamPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.bindings = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "data-national-team":
                config = json.loads(value)
                self.bindings.append((config.get("name"), config.get("dataSource")))


def verify(root):
    players = json.loads((root / ROSTER).read_bytes())
    if not isinstance(players, list) or len(players) != 99:
        raise ValueError("Expected 99 archived player records")
    ids = set()
    countries = set()
    for player in players:
        player_id = player["player_id"]
        if not re.fullmatch(r"KVL-P-[0-9]{6}", player_id) or player_id in ids:
            raise ValueError("Invalid or duplicate archived player ID")
        if "salary" in player or "salaryUsd" in player:
            raise ValueError("Unexpected financial field in roster")
        ids.add(player_id)
        countries.add(player["country"])
    if countries != set(PAGES.values()):
        raise ValueError("Archive country coverage mismatch")
    for filename, country in PAGES.items():
        page = TeamPage()
        page.feed((root / filename).read_text(encoding="utf-8"))
        page.close()
        if page.bindings != [(country, ROSTER.as_posix())]:
            raise ValueError(f"Unexpected roster binding in {filename}")
    print(f"Verified {len(ids)} unique archived IDs and {len(PAGES)} page bindings")


if __name__ == "__main__":
    verify(Path(__file__).resolve().parents[1])
