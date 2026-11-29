#!/usr/bin/env python3
"""Read-only, bounded discovery of *published* KOVO seasons.

The catalogue route is already used by kvl_player_current_value_sources.py and
was re-observed on 2026-11-29. Codes are taken from that catalogue, never added
arithmetically. A candidate is evidence for review, not permission to activate.
No MASTER, current season, player record, or remote repository is written.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import errno
import hashlib
import json
import math
from pathlib import Path
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from kovo_vleague_source import SourceError, validate_final_sets, verified_live_sets

ORIGIN = "https://user-api.kovo.co.kr"
CATALOGUE_URL = ORIGIN + "/matches/001/seasons"
GENDERS = {"MALE": "1", "FEMALE": "2"}
MAX_BYTES = 2_000_000
MAX_PAGES = 10


class DiscoveryError(ValueError):
    """Public-safe reason codes only; no response or exception body."""


def require(ok, code):
    if not ok:
        raise DiscoveryError(code)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def number(value, low, high, code):
    require(type(value) is int and low <= value <= high, code)
    return value


def text(value, code, maximum=160):
    require(isinstance(value, str) and 0 < len(value) <= maximum
            and not any(ord(c) < 32 for c in value), code)
    return value


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "DATE_INVALID")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DiscoveryError("DATE_INVALID") from None


def season_year(value):
    require(isinstance(value, str) and re.fullmatch(r"20\d{2}-\d{2}", value), "SEASON_INVALID")
    start = int(value[:4])
    require(value[-2:] == str(start + 1)[-2:], "SEASON_INVALID")
    return start


def clock(value, optional=False):
    if optional and value in (None, ""):
        return None
    require(isinstance(value, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?", value),
            "FIXTURE_TIME_INVALID")
    return value[:5]


def stamp(now=None):
    try:
        instant = datetime.fromisoformat(now.replace("Z", "+00:00")) if isinstance(now, str) else now
        instant = instant or datetime.now(timezone.utc)
        require(isinstance(instant, datetime) and instant.tzinfo is not None, "OBSERVATION_TIME_INVALID")
        return instant.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        raise DiscoveryError("OBSERVATION_TIME_INVALID") from None


def validate_url(url):
    try:
        parts = urlsplit(url)
        require(parts.scheme == "https" and parts.hostname == "user-api.kovo.co.kr"
                and parts.port is None and not parts.username and not parts.password and not parts.fragment,
                "SOURCE_URL_NOT_ALLOWED")
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        params = dict(pairs)
        require(len(params) == len(pairs), "SOURCE_URL_NOT_ALLOWED")
        if parts.path == "/matches/001/seasons":
            require(not params, "SOURCE_URL_NOT_ALLOWED")
        else:
            require(parts.path == "/stat/game-schedule"
                    and set(params) == {"gcode", "seasonCode", "leagueCode", "gender", "page", "size"}
                    and params["gcode"] == "001" and params["leagueCode"] == "201"
                    and re.fullmatch(r"\d{3}", params["seasonCode"]) and params["seasonCode"] != "000"
                    and params["gender"] in {"1", "2"} and re.fullmatch(r"[0-9]", params["page"])
                    and params["size"] == "200", "SOURCE_URL_NOT_ALLOWED")
    except (TypeError, ValueError):
        raise DiscoveryError("SOURCE_URL_NOT_ALLOWED") from None
    return url


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise DiscoveryError("SOURCE_REDIRECT_BLOCKED")


class PublicClient:
    def __init__(self, *, opener=None, sleeper=time.sleep):
        self.opener = opener or build_opener(NoRedirect())
        self.sleep = sleeper
        self.called = False

    def __call__(self, url):
        validate_url(url)
        if self.called:
            self.sleep(1)
        self.called = True
        request = Request(url, method="GET", headers={"Accept": "application/json",
                          "Accept-Language": "ko", "User-Agent": "KVolleyLab-SeasonDiscovery/1.0",
                          "Origin": "https://kovo.co.kr", "X-Service-Name": "user"})
        for attempt in range(3):
            wait = 2 ** (attempt + 1)
            try:
                with self.opener.open(request, timeout=20) as response:
                    require(response.status == 200 and response.geturl() == url, "SOURCE_RESPONSE_INVALID")
                    require("json" in response.headers.get("Content-Type", "").lower(), "SOURCE_FORMAT_INVALID")
                    body = response.read(MAX_BYTES + 1)
                    require(len(body) <= MAX_BYTES, "SOURCE_TOO_LARGE")
                try:
                    result = json.loads(body)
                except (UnicodeError, ValueError):
                    raise DiscoveryError("SOURCE_JSON_INVALID") from None
                payload(result)
                return result
            except HTTPError as exc:
                require(exc.code == 429 or 500 <= exc.code < 600, "SOURCE_HTTP_DENIED")
                require(attempt < 2, "SOURCE_RETRIES_EXHAUSTED")
                retry_after = (exc.headers or {}).get("Retry-After")
                if retry_after is not None:
                    try:
                        requested = (int(retry_after) if re.fullmatch(r"\d+", retry_after)
                                     else math.ceil(parsedate_to_datetime(retry_after).timestamp() - time.time()))
                        require(0 <= requested <= 30, "SOURCE_RETRY_DEFERRED")
                        wait = max(wait, requested)
                    except (ValueError, TypeError, OverflowError):
                        raise DiscoveryError("SOURCE_RETRY_DEFERRED") from None
            except (URLError, TimeoutError, OSError) as exc:
                reason = exc.reason if isinstance(exc, URLError) else exc
                transient = (isinstance(reason, (TimeoutError, ConnectionError))
                             or isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN
                             or isinstance(reason, OSError) and reason.errno in {
                                 errno.ETIMEDOUT, errno.ECONNRESET, errno.ECONNREFUSED,
                                 errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EPIPE})
                require(transient, "SOURCE_CONNECTION_REJECTED")
                require(attempt < 2, "SOURCE_RETRIES_EXHAUSTED")
            self.sleep(wait)
        raise DiscoveryError("SOURCE_RETRIES_EXHAUSTED")


def payload(value):
    require(isinstance(value, dict) and isinstance(value.get("result"), dict)
            and type(value["result"].get("status")) is int and value["result"]["status"] == 200
            and "payload" in value, "SOURCE_ENVELOPE_INVALID")
    return value["payload"]


def catalogue_entries(value, current_season):
    current_year = season_year(current_season)
    rows = payload(value)
    require(isinstance(rows, list) and 0 < len(rows) <= 100, "CATALOGUE_INVALID")
    codes, years, candidates, found_current = set(), set(), [], False
    for row in rows:
        require(isinstance(row, dict) and row.get("match") == "001", "CATALOGUE_IDENTITY_INVALID")
        code = row.get("season")
        require(isinstance(code, str) and re.fullmatch(r"\d{3}", code) and code != "000" and code not in codes,
                "CATALOGUE_CODE_INVALID")
        codes.add(code)
        name = text(row.get("name"), "CATALOGUE_NAME_INVALID")
        label = row.get("sname") or name
        text(label, "CATALOGUE_NAME_INVALID")
        match = re.search(r"\b(20\d{2})\s*[-~–]\s*(20\d{2})\b", label)
        # The inaugural 2005 single-year season is historical, not a candidate.
        if match is None:
            require(re.search(r"\b2005\b", label) and code == "001", "CATALOGUE_YEAR_INVALID")
            continue
        start, end = map(int, match.groups())
        require(end == start + 1 and start not in years, "CATALOGUE_YEAR_INVALID")
        years.add(start)
        require(str(start) in name and str(end) in name, "CATALOGUE_NAME_CONFLICT")
        if start == current_year:
            found_current = True
        if start <= current_year:
            continue
        require(isinstance(row.get("config"), dict), "CATALOGUE_VISIBILITY_INVALID")
        if row["config"].get("visible") is not True:
            continue
        opened, closed = day(row.get("openedAt")), day(row.get("closedAt"))
        require(date(start, 7, 1) <= opened < closed <= date(end, 6, 30), "CATALOGUE_WINDOW_INVALID")
        candidates.append({"season": f"{start}-{str(end)[-2:]}", "season_id": code,
                           "official_name": name, "opened_at": opened.isoformat(), "closed_at": closed.isoformat()})
    require(found_current, "CURRENT_SEASON_NOT_IN_CATALOGUE")
    require(len(candidates) <= 3, "CATALOGUE_FUTURE_SCOPE_EXCEEDED")
    return sorted(candidates, key=lambda item: item["season"])


def schedule_url(code, gender, page=0):
    return validate_url(ORIGIN + "/stat/game-schedule?" + urlencode({"gcode": "001", "seasonCode": code,
        "leagueCode": "201", "gender": GENDERS[gender], "page": page, "size": 200}))


def normalize_match(row, candidate, gender, url, observed_at):
    require(isinstance(row, dict) and row.get("seasonCode") == candidate["season_id"]
            and row.get("leagueCode") == "201" and row.get("gpart") == "201"
            and row.get("gender") == GENDERS[gender], "FIXTURE_IDENTITY_INVALID")
    start = season_year(candidate["season"])
    name = text(row.get("seasonName"), "FIXTURE_SEASON_NAME_INVALID")
    require(str(start) in name and str(start + 1) in name, "FIXTURE_SEASON_NAME_INVALID")
    num = number(row.get("gnum"), 1, 1000, "FIXTURE_NUMBER_INVALID")
    rnd = number(row.get("round"), 1, 20, "FIXTURE_ROUND_INVALID")
    fixture_day = day(row.get("gdate"))
    require(day(candidate["opened_at"]) <= fixture_day <= day(candidate["closed_at"]), "FIXTURE_OUTSIDE_WINDOW")
    teams = {}
    for side, code_field, name_field in (("home", "hcode", "hsname"), ("away", "acode", "asname")):
        code = row.get(code_field)
        require(isinstance(code, str) and re.fullmatch(GENDERS[gender] + r"\d{3}", code), "FIXTURE_TEAM_INVALID")
        teams[side] = {"provider_code": code, "name": text(row.get(name_field), "FIXTURE_TEAM_NAME_INVALID", 100)}
    require(teams["home"]["provider_code"] != teams["away"]["provider_code"], "FIXTURE_SAME_TEAM")
    won = {"home": number(row.get("hspoint"), 0, 3, "SET_WINS_INVALID"),
           "away": number(row.get("aspoint"), 0, 3, "SET_WINS_INVALID")}
    require(min(won.values()) < 3 and sum(won.values()) <= 5, "SET_WINS_INVALID")
    points, trailing = [], False
    for index in range(1, 6):
        pair = {"home": number(row.get(f"hs{index}point"), 0, 199, "SET_POINTS_INVALID"),
                "away": number(row.get(f"as{index}point"), 0, 199, "SET_POINTS_INVALID")}
        if pair == {"home": 0, "away": 0}:
            trailing = True
        else:
            require(not trailing, "SET_POINTS_GAP")
            points.append(pair)
    end = clock(row.get("getime"), optional=True)
    if end:
        try:
            validate_final_sets(points, won)
        except SourceError:
            raise DiscoveryError("FINAL_SCORE_INVALID") from None
        require(row.get("result") == ("W" if won["home"] > won["away"] else "L"), "FINAL_WINNER_INVALID")
        status, selected = "final", points
    elif points or max(won.values()):
        require(row.get("result") in (None, "", "W", "L"), "LIVE_WINNER_INVALID")
        # Never promote a running set to a completed set, or invent missing points.
        status, selected = "live", verified_live_sets(points, won)
    else:
        require(row.get("result") in (None, ""), "SCHEDULED_WINNER_INVALID")
        status, selected = "scheduled", []
    return {"source_key": f"{candidate['season_id']}:001:{gender}:{num}",
            "season_id": candidate["season_id"], "match_type": "001", "phase_id": "201", "gender": gender,
            "number": num, "round": rnd, "date": fixture_day.isoformat(), "time": clock(row.get("gstime")),
            "end_time": end, "venue": text(row.get("place"), "FIXTURE_VENUE_INVALID"), **teams,
            "status": status, "sets_won": won, "sets": selected or None,
            "source_url": url, "observed_at": observed_at}


def collect_schedule(reader, candidate, gender, observed_at):
    rows, evidence, expected_total, expected_pages = [], [], None, None
    for page in range(MAX_PAGES):
        url = schedule_url(candidate["season_id"], gender, page)
        raw = reader(url)
        data = payload(raw)
        require(isinstance(data, dict) and isinstance(data.get("content"), list)
                and isinstance(data.get("page"), dict), "SCHEDULE_CONTRACT_INVALID")
        meta, content = data["page"], data["content"]
        total = number(meta.get("totalElements"), 0, 1000, "SCHEDULE_TOTAL_INVALID")
        pages = number(meta.get("totalPages"), 0, MAX_PAGES, "SCHEDULE_PAGES_INVALID")
        size = number(meta.get("size"), 1, 200, "SCHEDULE_SIZE_INVALID")
        require(type(meta.get("number")) is int and meta["number"] == page
                and pages == math.ceil(total / size) and len(content) == min(size, total - page * size),
                "SCHEDULE_PAGINATION_INVALID")
        require((expected_total is None or expected_total == total)
                and (expected_pages is None or expected_pages == pages), "SCHEDULE_CHANGED_WHILE_PAGING")
        evidence.append({"url": url, "sha256": digest(raw), "observed_at": observed_at})
        rows.extend(normalize_match(row, candidate, gender, url, observed_at) for row in content)
        expected_total, expected_pages = total, pages
        if page + 1 >= pages:
            break
    require(len(rows) == expected_total and len({r["source_key"] for r in rows}) == len(rows), "SCHEDULE_DUPLICATE_OR_INCOMPLETE")
    pairs = [(r["round"], *sorted((r["home"]["provider_code"], r["away"]["provider_code"]))) for r in rows]
    require(len(pairs) == len(set(pairs)), "SCHEDULE_PAIR_DUPLICATED")
    teams = {}
    for row in rows:
        for side in ("home", "away"):
            team = row[side]
            previous = teams.get(team["provider_code"])
            require(previous in (None, team["name"]), "TEAM_NAME_CONFLICT")
            teams[team["provider_code"]] = team["name"]
    participants = [{"provider_code": code, "name": teams[code]} for code in sorted(teams)]
    counts = Counter(r["round"] for r in rows)
    reviewed_shape = len(teams) == 7 and len(rows) == 126 and counts == Counter({n: 21 for n in range(1, 7)})
    return rows, participants, evidence, reviewed_shape


def candidate_revision(candidate):
    stable = {k: v for k, v in candidate.items() if k not in {"evidence", "matches", "revision"}}
    stable["matches"] = [{k: v for k, v in row.items() if k not in {"observed_at", "source_url"}}
                         for row in candidate["matches"]]
    return digest(stable)


def validate_candidate(candidate):
    """Recheck a serialized candidate before preparation; flags are not evidence."""
    require(isinstance(candidate, dict) and candidate.get("status") == "CANDIDATE_READY", "CANDIDATE_NOT_READY")
    start = season_year(candidate.get("season"))
    code = candidate.get("season_id")
    require(isinstance(code, str) and re.fullmatch(r"\d{3}", code) and code != "000", "CANDIDATE_CODE_INVALID")
    name = text(candidate.get("official_name"), "CATALOGUE_NAME_INVALID")
    require(str(start) in name and str(start + 1) in name, "CATALOGUE_NAME_CONFLICT")
    opened, closed = day(candidate.get("opened_at")), day(candidate.get("closed_at"))
    require(date(start, 7, 1) <= opened < closed <= date(start + 1, 6, 30), "CATALOGUE_WINDOW_INVALID")
    require(candidate.get("rules") == {"match_type": "001", "phase_id": "201", "best_of": 5,
            "set_target": 25, "deciding_set_target": 15, "reviewed_format": "7_TEAMS_6_ROUNDS_126_MATCHES"},
            "CANDIDATE_RULES_INVALID")
    evidence = candidate.get("evidence")
    require(isinstance(evidence, list) and 2 <= len(evidence) <= 20, "CANDIDATE_EVIDENCE_INVALID")
    source_urls = set()
    for source in evidence:
        require(isinstance(source, dict), "CANDIDATE_EVIDENCE_INVALID")
        url = validate_url(source.get("url"))
        params = dict(parse_qsl(urlsplit(url).query))
        require(params.get("seasonCode") == code and url not in source_urls
                and isinstance(source.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", source["sha256"]),
                "CANDIDATE_EVIDENCE_INVALID")
        require(isinstance(source.get("observed_at"), str), "OBSERVATION_TIME_INVALID")
        stamp(source["observed_at"]); source_urls.add(url)
    require(isinstance(candidate.get("teams"), dict) and set(candidate["teams"]) == set(GENDERS), "CANDIDATE_TEAMS_INVALID")
    teams = {}
    for gender in GENDERS:
        participants = candidate["teams"][gender]
        require(isinstance(participants, list) and len(participants) == 7, "CANDIDATE_TEAMS_INVALID")
        teams[gender] = {}
        for team in participants:
            require(isinstance(team, dict), "CANDIDATE_TEAMS_INVALID")
            team_code = team.get("provider_code")
            require(isinstance(team_code, str) and re.fullmatch(GENDERS[gender] + r"\d{3}", team_code)
                    and team_code not in teams[gender], "CANDIDATE_TEAMS_INVALID")
            teams[gender][team_code] = text(team.get("name"), "FIXTURE_TEAM_NAME_INVALID", 100)
    games = candidate.get("matches")
    require(isinstance(games, list) and len(games) == 252, "CANDIDATE_MATCH_COUNT_INVALID")
    identities, pairs, rounds = set(), set(), Counter()
    for game in games:
        require(isinstance(game, dict) and game.get("gender") in GENDERS, "FIXTURE_IDENTITY_INVALID")
        gender = game["gender"]
        num = number(game.get("number"), 1, 1000, "FIXTURE_NUMBER_INVALID")
        rnd = number(game.get("round"), 1, 6, "FIXTURE_ROUND_INVALID")
        identity = f"{code}:001:{gender}:{num}"
        require(game.get("source_key") == identity and identity not in identities
                and game.get("season_id") == code and game.get("match_type") == "001"
                and game.get("phase_id") == "201", "FIXTURE_IDENTITY_INVALID")
        identities.add(identity)
        home, away = game.get("home"), game.get("away")
        require(isinstance(home, dict) and isinstance(away, dict), "FIXTURE_TEAM_INVALID")
        hc, ac = home.get("provider_code"), away.get("provider_code")
        require(hc in teams[gender] and ac in teams[gender] and hc != ac
                and home.get("name") == teams[gender][hc] and away.get("name") == teams[gender][ac], "FIXTURE_TEAM_INVALID")
        pair = (gender, rnd, *sorted((hc, ac)))
        require(pair not in pairs, "SCHEDULE_PAIR_DUPLICATED")
        pairs.add(pair); rounds[(gender, rnd)] += 1
        require(opened <= day(game.get("date")) <= closed, "FIXTURE_OUTSIDE_WINDOW")
        clock(game.get("time")); end = clock(game.get("end_time"), optional=True)
        text(game.get("venue"), "FIXTURE_VENUE_INVALID")
        url = game.get("source_url")
        require(url in source_urls and dict(parse_qsl(urlsplit(url).query)).get("gender") == GENDERS[gender],
                "CANDIDATE_EVIDENCE_INVALID")
        require(isinstance(game.get("observed_at"), str), "OBSERVATION_TIME_INVALID")
        stamp(game["observed_at"])
        won = game.get("sets_won")
        require(isinstance(won, dict) and set(won) == {"home", "away"}, "SET_WINS_INVALID")
        for value in won.values(): number(value, 0, 3, "SET_WINS_INVALID")
        require(min(won.values()) < 3 and sum(won.values()) <= 5, "SET_WINS_INVALID")
        points = game.get("sets") or []
        require(isinstance(points, list) and len(points) <= 5, "SET_POINTS_INVALID")
        for pair_points in points:
            require(isinstance(pair_points, dict) and set(pair_points) <= {"home", "away", "status"}, "SET_POINTS_INVALID")
            for side in ("home", "away"): number(pair_points.get(side), 0, 199, "SET_POINTS_INVALID")
        state = game.get("status")
        if state == "final":
            require(bool(end), "FINAL_END_TIME_MISSING")
            try: validate_final_sets(points, won)
            except SourceError: raise DiscoveryError("FINAL_SCORE_INVALID") from None
        elif state == "scheduled":
            require(not end and not points and won == {"home": 0, "away": 0}, "SCHEDULED_SCORE_INVALID")
        elif state == "live":
            require(not end and len(verified_live_sets(points, won)) == len(points), "LIVE_FINISHED_SET_INVALID")
        else:
            raise DiscoveryError("FIXTURE_STATUS_INVALID")
    require(rounds == Counter({(g, r): 21 for g in GENDERS for r in range(1, 7)}), "CANDIDATE_ROUNDS_INVALID")
    require(candidate.get("revision") == candidate_revision(candidate), "CANDIDATE_REVISION_MISMATCH")
    return candidate


def discover(current_season="2026-27", *, fetcher=None, now=None):
    observed_at = stamp(now)
    reader = fetcher or PublicClient()
    catalogue = reader(CATALOGUE_URL)
    candidates = catalogue_entries(catalogue, current_season)
    report = {"schema_version": 1, "current_season": current_season, "observed_at": observed_at,
              "status": "NO_NEXT_SEASON", "catalogue": {"url": CATALOGUE_URL, "sha256": digest(catalogue),
              "observed_at": observed_at}, "candidates": []}
    for candidate in candidates:
        matches, teams, evidence, shapes = [], {}, [], []
        for gender in GENDERS:
            games, participants, sources, supported = collect_schedule(reader, candidate, gender, observed_at)
            matches.extend(games); teams[gender] = participants; evidence.extend(sources); shapes.append(supported)
        candidate.update(teams=teams, matches=matches, evidence=evidence,
                         rules={"match_type": "001", "phase_id": "201", "best_of": 5,
                                "set_target": 25, "deciding_set_target": 15,
                                "reviewed_format": "7_TEAMS_6_ROUNDS_126_MATCHES" if all(shapes) else None})
        candidate["status"] = ("WAITING_FOR_SCHEDULE" if not all(teams.values()) else
                               "CANDIDATE_READY" if all(shapes) else "REVIEW_REQUIRED")
        candidate["revision"] = candidate_revision(candidate)
        report["candidates"].append(candidate)
    if report["candidates"]:
        states = {c["status"] for c in report["candidates"]}
        report["status"] = ("REVIEW_REQUIRED" if "REVIEW_REQUIRED" in states else
                            "WAITING_FOR_SCHEDULE" if "WAITING_FOR_SCHEDULE" in states else "CANDIDATE_READY")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-season", default="2026-27")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = discover(args.current_season)
    except DiscoveryError as exc:
        report = {"schema_version": 1, "status": "FAILED", "reason": str(exc)}
    value = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(value, encoding="utf-8")
    else:
        print(value, end="")
    return int(report["status"] == "FAILED")


if __name__ == "__main__":
    raise SystemExit(main())
