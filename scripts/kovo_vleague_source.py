#!/usr/bin/env python3
"""Read KOVO's public 2026-27 schedule through the championship series.

These routes and query parameters were observed in the public KOVO web app
(`/assets/index-D20G7jIw.js`) and verified without authentication on 2026-10-31.
The full schedule response contains per-set points; the homepage's small
`/mains/games/schedules` response is deliberately NOT used for season coverage.
The same official app identifies postseason phases 204/202/203. Their current
season responses were verified as valid empty pages on 2026-11-02 KST; the
roundName/series-game contract was checked against official 2025-26 results.

This module only returns a validated source snapshot. It does not write MASTER,
competition data, player records, Git commits, or deployment state.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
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


from kvl_vleague_runtime import CONTEXT


API_ORIGIN = "https://user-api.kovo.co.kr"
PAGE_SIZE = 200
MAX_BYTES = 2_000_000
MAX_PAGES = 10
MAX_LIVE_LOOKUPS = 4
MAX_RETRY_WAIT = 30
KST = timezone(timedelta(hours=9))
SEASONS = {
    CONTEXT.season: {
        "season_id": CONTEXT.season_id, "match_type": "001", "phase_id": "201",
        "expected_matches_per_gender": 126, "rounds": 6, "teams": 7,
        "start_year": CONTEXT.start_year, "end_year": CONTEXT.end_year,
    }
}
GENDERS = {"MALE": "1", "FEMALE": "2"}
POSTSEASON_PHASES = {
    "204": {"stage": "준플레이오프", "code": "QPO", "max_games": 1},
    "202": {"stage": "플레이오프", "code": "PO", "max_games": 3},
    "203": {"stage": "챔피언결정전", "code": "CH", "max_games": 5},
}


class SourceError(ValueError):
    """The official source is incomplete, changed, or inconsistent; do not apply."""


def require(condition, message):
    if not condition:
        raise SourceError(message)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def integer(value, label, *, minimum=0, maximum=100000):
    require(type(value) is int and minimum <= value <= maximum,
            f"Invalid integer field: {label}")
    return value


def text_value(value, label, *, maximum=100):
    require(isinstance(value, str) and 0 < len(value) <= maximum
            and not any(ord(c) < 32 for c in value), f"Invalid text field: {label}")
    return value


def valid_date(value, label):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value),
            f"Invalid date field: {label}")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise SourceError(f"Invalid date field: {label}") from exc


def clock_value(value, label, *, empty=False):
    if empty and value in (None, ""):
        return None
    require(isinstance(value, str)
            and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?", value),
            f"Invalid time field: {label}")
    return value[:5]


def validate_request_url(url):
    """Only the public routes/queries actually used for this season are allowed."""
    parts = urlsplit(url)
    require(parts.scheme == "https" and parts.hostname == "user-api.kovo.co.kr"
            and parts.port is None and not parts.username and not parts.password
            and not parts.fragment, "Unexpected source URL")
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    require(len(pairs) == len(dict(pairs)), "Duplicate source query keys")
    params = dict(pairs)
    if parts.path == "/stat/real-time":
        require(set(params) == {"season", "round", "gnum", "gcode", "hcode", "acode", "page", "size"}
                and params["season"] == CONTEXT.season_id and params["gcode"] == "001"
                and re.fullmatch(r"[1-6]", params["round"])
                and re.fullmatch(r"[1-9]\d{0,2}|1000", params["gnum"])
                and all(re.fullmatch(r"[12]\d{3}", params[k]) for k in ("hcode", "acode"))
                and params["hcode"] != params["acode"]
                and params["hcode"][0] == params["acode"][0]
                and params["page"] == "0" and params["size"] == "1",
                "Unapproved live-points query")
        return url
    require(params.get("seasonCode") == CONTEXT.season_id
            and params.get("leagueCode") in {"201", *POSTSEASON_PHASES}
            and params.get("gender") in ("1", "2"), "Unapproved season/phase/gender")
    if parts.path == "/stat/game-schedule":
        require(set(params) == {"gcode", "seasonCode", "leagueCode", "gender", "page", "size"}
                and params["gcode"] == "001" and params["size"] == str(PAGE_SIZE)
                and re.fullmatch(r"[0-9]", params["page"]), "Unapproved schedule query")
    elif parts.path == "/stat/league/team-rank":
        require(set(params) == {"seasonCode", "leagueCode", "gender", "round", "page", "size"}
                and params["leagueCode"] == "201"
                and params["round"] == "0" and params["page"] == "0"
                and params["size"] == "30", "Unapproved standings query")
    else:
        raise SourceError("Unapproved source path")
    return url


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceError("Source redirected; access/contract review required")


def envelope_payload(data):
    require(isinstance(data, dict) and isinstance(data.get("result"), dict),
            "Official JSON envelope is missing")
    status = data["result"].get("status")
    require(type(status) is int and status == 200,
            f"Official envelope status is not successful: {status if type(status) is int else 'invalid'}")
    require("payload" in data, "Official payload is missing")
    return data["payload"]


class PublicClient:
    """Bounded anonymous GETs, no cookies/auth, gentle retries on transient errors."""

    def __init__(self, *, timeout=20, retries=2, delay=1.0, opener=None, sleeper=time.sleep):
        require(1 <= timeout <= 30 and 0 <= retries <= 2 and delay >= 1,
                "Invalid public-client limits")
        self.timeout, self.retries, self.delay = timeout, retries, delay
        self.opener = opener or build_opener(NoRedirect())
        self.sleep = sleeper
        self.called = False

    def __call__(self, url):
        validate_request_url(url)
        if self.called:
            self.sleep(self.delay)
        self.called = True
        request = Request(url, method="GET", headers={
            "Accept": "application/json", "Accept-Language": "ko",
            "Origin": "https://kovo.co.kr",
            "Referer": "https://kovo.co.kr/games/v-leagues/schedules",
            "X-Service-Name": "user", "User-Agent": "KVolleyLab-VLeague-Source/1.0",
        })
        for attempt in range(self.retries + 1):
            retry_wait = 2 ** (attempt + 1)
            try:
                with self.opener.open(request, timeout=self.timeout) as response:
                    require(response.status == 200 and response.geturl() == url,
                            "Unexpected HTTP status or redirect")
                    require("json" in response.headers.get("Content-Type", "").lower(),
                            "Source did not return JSON")
                    body = response.read(MAX_BYTES + 1)
                    require(len(body) <= MAX_BYTES, "Official response exceeds size limit")
                try:
                    result = json.loads(body)
                except (UnicodeError, ValueError) as exc:
                    raise SourceError("Official response is not valid JSON") from exc
                envelope_payload(result)
                return result
            except HTTPError as exc:
                if exc.code in (401, 403):
                    raise SourceError(f"Source denied ({exc.code}); no retry") from exc
                if not (exc.code == 429 or 500 <= exc.code < 600) or attempt == self.retries:
                    raise SourceError(f"Source HTTP error ({exc.code})") from exc
                retry_after = (exc.headers or {}).get("Retry-After")
                if retry_after is not None:
                    try:
                        if re.fullmatch(r"\d+", retry_after):
                            requested_wait = int(retry_after)
                        else:
                            until = parsedate_to_datetime(retry_after)
                            require(until.tzinfo is not None, "Source retry time lacks timezone")
                            requested_wait = max(0, math.ceil(until.timestamp() - time.time()))
                    except (TypeError, ValueError, OverflowError) as invalid:
                        raise SourceError("Source retry time is invalid; no retry") from invalid
                    # Never retry earlier than instructed or wait without a bound.
                    require(requested_wait <= MAX_RETRY_WAIT,
                            "Source retry time exceeds allowed wait; deferred")
                    retry_wait = max(retry_wait, requested_wait)
            except (URLError, TimeoutError, OSError) as exc:
                reason = exc.reason if isinstance(exc, URLError) else exc
                transient = (isinstance(reason, (TimeoutError, ConnectionError))
                             or isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN
                             or isinstance(reason, OSError) and reason.errno in {
                                 errno.ETIMEDOUT, errno.ECONNRESET, errno.ECONNREFUSED,
                                 errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EPIPE})
                require(transient, "Source connection failure is not retryable")
                if attempt == self.retries:
                    raise SourceError("Source connection failed after bounded retries") from exc
            self.sleep(retry_wait)
        raise SourceError("Source request did not complete")


def schedule_url(season, gender, page=0, *, phase_id="201"):
    config = SEASONS[season]
    require(phase_id in {"201", *POSTSEASON_PHASES}, "Unapproved schedule phase")
    return API_ORIGIN + "/stat/game-schedule?" + urlencode({
        "gcode": config["match_type"], "seasonCode": config["season_id"],
        "leagueCode": phase_id, "gender": GENDERS[gender],
        "page": page, "size": PAGE_SIZE,
    })


def standings_url(season, gender):
    config = SEASONS[season]
    return API_ORIGIN + "/stat/league/team-rank?" + urlencode({
        "seasonCode": config["season_id"], "leagueCode": config["phase_id"],
        "gender": GENDERS[gender], "round": 0, "page": 0, "size": 30,
    })


def validate_final_sets(sets, won):
    require(len(sets) in (3, 4, 5), "Final result lacks complete per-set points")
    totals = {"home": 0, "away": 0}
    for index, points in enumerate(sets):
        require(max(totals.values()) < 3, "Points exist after a match-winning set")
        h, a = points["home"], points["away"]
        target = 15 if index == 4 else 25
        top, low = max(h, a), min(h, a)
        require((top == target and low <= target - 2)
                or (top > target and top - low == 2), "Impossible final set score")
        totals["home" if h > a else "away"] += 1
    require(totals == won and max(totals.values()) == 3,
            "Per-set winners disagree with official match result")


def verified_live_sets(sets, won):
    """Return only completed sets corroborated by the official set-win counters.

    Certify the contiguous legal prefix independently of missing later sets.
    Each prefix winner must fit within the official counters. Stop at the first
    incomplete/inconsistent set; never infer missing points or a later index.
    """
    count = won["home"] + won["away"]
    if not sets or len(sets) > count + 1:
        return []
    totals = {"home": 0, "away": 0}
    completed = []
    for index, points in enumerate(sets[:count]):
        h, a = points["home"], points["away"]
        target = 15 if index == 4 else 25
        top, low = max(h, a), min(h, a)
        if max(totals.values()) >= 3 or not ((top == target and low <= target - 2)
                or (top > target and top - low == 2)):
            break
        side = "home" if h > a else "away"
        if totals[side] >= won[side]:
            break
        totals[side] += 1
        completed.append({"home": h, "away": a, "status": "completed"})
    return completed


def live_points_url(match):
    """Public text-broadcast route observed in KOVO's app on 2026-11-14.

    Read one feed row only; the independent `game` object contains all five
    set scores. No lineup/player/feed data is used or persisted. Regular season
    only until the postseason contract has been observed independently.
    """
    require(match["phase_id"] == "201", "Live supplement is regular-season only")
    return validate_request_url(API_ORIGIN + "/stat/real-time?" + urlencode({
        "season": match["season_id"], "round": match["round"], "gnum": match["number"],
        "gcode": match["match_type"], "hcode": match["home"]["provider_code"],
        "acode": match["away"]["provider_code"], "page": 0, "size": 1,
    }))


def live_game_points(data, match, *, observation=None):
    payload = envelope_payload(data)
    game = payload.get("game") if isinstance(payload, dict) else None
    require(isinstance(game, dict), "REALTIME_GAME_MISSING")
    expected = {"seasonCode": match["season_id"], "round": match["round"],
                "gameNum": match["number"], "homeCode": match["home"]["provider_code"],
                "awayCode": match["away"]["provider_code"], "gameDate": match["date"]}
    mismatched = [k for k, v in expected.items()
                  if type(game.get(k)) is not type(v) or game[k] != v]
    # The broadcast has no phase/gender/gcode fields. Its allowlisted request
    # and the normalized schedule supply those invariants; do not infer them
    # from a team name or accept a different season/phase's broadcast.
    context_ok = (match.get("phase_id") == "201" and match.get("match_type") == "001"
                  and match.get("season_id") == CONTEXT.season_id and type(match.get("gender")) is str
                  and match["gender"] in GENDERS
                  and match.get("source_key") == f"{CONTEXT.season_id}:001:{match.get('gender')}:{match.get('number')}"
                  and all(isinstance(expected[k], str)
                          and re.fullmatch(GENDERS.get(match.get("gender"), "!") + r"\d{3}", expected[k])
                          for k in ("homeCode", "awayCode")))
    identity = {"compared_fields": list(expected), "mismatched_fields": mismatched,
                "schedule_context_valid": context_ok, "start_time_comparison": "INVALID"}
    if observation is not None:
        observation["identity"] = identity
    try:
        scheduled_time = clock_value(match.get("time"), "schedule start time")
        broadcast_time = clock_value(game.get("gameStartTime"), "broadcast start time")
    except SourceError as exc:
        raise SourceError("REALTIME_IDENTITY_MISMATCH") from exc
    identity.update(schedule_start_time=scheduled_time, realtime_start_time=broadcast_time,
                    start_time_comparison="MATCH" if scheduled_time == broadcast_time else "DIFFERENT")
    require(context_ok and not mismatched, "REALTIME_IDENTITY_MISMATCH")
    # Start time is mutable fixture metadata: an actual start may replace the
    # planned time in one official endpoint before the other. A valid difference
    # is allowed only after every immutable game identity above agrees. Wins,
    # terminal points and schedule-prefix conflict checks remain independent.
    won = {side: integer(game.get(f"{side}SetPoint"), "live set wins", maximum=3)
           for side in ("home", "away")}
    require(min(won.values()) < 3, "REALTIME_INVALID_COUNTERS")
    current_set = integer(game.get("setIng"), "live set number", minimum=1, maximum=5)
    count = sum(won.values())
    expected_set = count if max(won.values()) == 3 else count + 1
    if observation is not None:
        # Preserve bounded match diagnostics even when the counter check rejects
        # the supplement. Never copy the raw game, player, lineup or feed object.
        observation.update(wins=dict(won), current_set=current_set,
                           expected_current_set=expected_set)
    points, trailing = [], False
    for n in range(1, 6):
        row = {side: integer(game.get(f"{side}S{n}Point"), "live set points", maximum=199)
               for side in ("home", "away")}
        if row == {"home": 0, "away": 0}:
            trailing = True
        else:
            require(not trailing, "REALTIME_POINTS_GAP")
            points.append(row)
    if observation is not None:
        observation["points"] = [dict(row) for row in points]
    # During a set break the wins can advance before setIng moves to the next
    # set. Accept that one-step lag only when the entire completed prefix has
    # legal terminal scores, its winners equal the broadcast counters and no
    # next-set rally exists. A tied/deuce/incomplete set or any further lag is
    # still rejected. Schedule counters are corroborated separately below.
    between_sets = (max(won.values()) < 3 and count >= 1 and current_set == count
                    and len(points) == count
                    and len(verified_live_sets(points, won)) == count)
    require(current_set == expected_set or between_sets,
            "REALTIME_SET_COUNTER_MISMATCH")
    if observation is not None:
        observation["counter_state"] = "BETWEEN_SETS" if between_sets else "CURRENT"
    return won, points, current_set


def supplement_live_points(matches, reader, stamp, observations):
    """Add corroborated completed points without inventing wins or finality.

    Schedule identity/wins remain authoritative. A supplemental source failure
    cannot block the healthy schedule publisher. Conflicting completed points
    are not merged; an ongoing rally is never certified as a completed set.
    An ended schedule with a truncated legal prefix is a separate fail-closed
    case: only a complete agreeing broadcast can finish its validation. The
    schedule's end marker and winner, never the broadcast alone, authorize final.
    Evidence contains only bounded, validated public match fields and enums.
    """
    today = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(KST).date().isoformat()
    lookups = 0
    for match in matches:
        if match["date"] != today or match["phase_id"] != "201":
            continue
        won, points = match["sets_won"], match["sets"] or []
        current = verified_live_sets(points, won)
        count = sum(won.values())
        evidence = {"source_key": match["source_key"], "observed_at": stamp,
                    "schedule": {"url": match["source_url"], "status": match["status"],
                                 "end_time": match.get("end_time"),
                                 "wins": dict(won), "points": [dict(p) for p in points],
                                 "verified_sets": len(current)},
                    "decision": "SCHEDULE_COMPLETE", "selected_sets": len(current)}
        observations.append(evidence)
        pending_final = match["status"] == "final_points_pending"
        if match["status"] not in {"live", "final_points_pending"} or len(current) >= count:
            continue
        evidence["decision"] = "LOOKUP_LIMIT"
        if lookups >= MAX_LIVE_LOOKUPS:
            continue
        lookups += 1
        url = live_points_url(match)
        evidence["realtime"] = {"url": url, "observed_at": stamp}
        try:
            data = reader(url)
        except SourceError:
            evidence["decision"] = "REALTIME_UNAVAILABLE"
            continue
        try:
            live_won, live_points, current_set = live_game_points(
                data, match, observation=evidence["realtime"])
        except SourceError as exc:
            # Never expose response text, arbitrary exception messages or player data.
            evidence["decision"] = str(exc) if str(exc) in {
                "REALTIME_GAME_MISSING", "REALTIME_IDENTITY_MISMATCH", "REALTIME_INVALID_COUNTERS",
                "REALTIME_SET_COUNTER_MISMATCH", "REALTIME_POINTS_GAP"} else "REALTIME_INVALID_FIELDS"
            continue
        evidence["realtime"].update(wins=live_won, points=live_points, current_set=current_set)
        if pending_final and live_won != won:
            evidence["decision"] = "FINAL_WIN_COUNTERS_CONFLICT"
            continue
        if any(live_won[s] < won[s] for s in won):
            evidence["decision"] = "REALTIME_BEHIND_SCHEDULE"
            continue
        # Both sources' win counters must corroborate every accepted prefix.
        live_completed = verified_live_sets(live_points, live_won)
        candidate = verified_live_sets(live_completed[:count], won)
        if any(any(row[s] != candidate[i][s] for s in won)
               for i, row in enumerate(current) if i < len(candidate)):
            evidence["decision"] = "COMPLETED_POINTS_CONFLICT"
            continue
        if len(candidate) <= len(current):
            evidence["decision"] = "REALTIME_POINTS_INCOMPLETE"
            continue
        if pending_final:
            # An ended match must have every legal terminal set, with no extra
            # rally after its third win. Do not turn an incomplete supplement
            # into a provisional export of an already-ended source record.
            try:
                validate_final_sets(live_points, won)
            except SourceError:
                evidence["decision"] = "REALTIME_FINAL_POINTS_INCOMPLETE_OR_INVALID"
                continue
            require(match.get("end_time") is not None and len(candidate) == count,
                    "Final points supplement lost schedule confirmation")
            match["sets"] = [dict(row) for row in live_points]
            match["status"] = "final"
            match["final_points_source_url"] = url
            evidence.update(decision="FINAL_SUPPLEMENTED", selected_sets=len(candidate))
            continue
        match["sets"] = [{s: row[s] for s in won} for row in candidate]
        match["live_points_source_url"] = url
        evidence.update(decision="SUPPLEMENTED", selected_sets=len(candidate))
    require(not any(m["status"] == "final_points_pending" for m in matches),
            "Final result lacks complete corroborated per-set points")


def normalize_match(raw, *, season, gender, source_url, observed_at, phase_id="201",
                    allow_final_supplement=False):
    config = SEASONS[season]
    require(phase_id in {"201", *POSTSEASON_PHASES}, "Unapproved schedule phase")
    post = POSTSEASON_PHASES.get(phase_id)
    require(isinstance(raw, dict), "Schedule row is not an object")
    require(raw.get("seasonCode") == config["season_id"]
            and raw.get("leagueCode") == phase_id
            and raw.get("gender") == GENDERS[gender], "Schedule row has wrong season/phase/gender")
    require(raw.get("gpart") == phase_id, "Unexpected game phase")
    season_name = text_value(raw.get("seasonName"), "seasonName", maximum=160)
    require(str(config["start_year"]) in season_name and str(config["end_year"]) in season_name,
            "Official season name conflicts with configured season")
    number = integer(raw.get("gnum"), "gnum", minimum=1, maximum=1000)
    round_number = integer(raw.get("round"), "round", minimum=1, maximum=config["rounds"])
    series_game = None
    if post:
        # The official raw `round` stays 1 throughout a postseason series.
        # Its published roundName, not list order/date/gnum, identifies the leg.
        leg = re.fullmatch(re.escape(post["stage"]) + r"\s+([1-5])차전", str(raw.get("roundName", "")))
        require(leg is not None and int(leg.group(1)) <= post["max_games"],
                "Official postseason series-game label is missing or invalid")
        require(raw.get("leagueName") == post["stage"], "Official postseason label conflicts with phase")
        require(round_number == 1, "Unexpected official postseason round field")
        series_game = int(leg.group(1))
    day = valid_date(raw.get("gdate"), "gdate")
    require(date(config["start_year"], 7, 1) <= day <= date(config["end_year"], 6, 30),
            "Game date is outside this season")
    start = clock_value(raw.get("gstime"), "gstime", empty=bool(post))
    end = clock_value(raw.get("getime"), "getime", empty=True)
    sides = {}
    for side, code_key, name_key in (("home", "hcode", "hsname"), ("away", "acode", "asname")):
        code = raw.get(code_key)
        if post and code in (None, "", "0"):
            label = raw.get(name_key)
            require(label in (None, "") or isinstance(label, str) and len(label) <= 100,
                    "Invalid unresolved postseason team label")
            sides[side] = {"provider_code": None, "name": label or "팀 미정"}
        else:
            require(isinstance(code, str) and re.fullmatch(r"[12]\d{3}", code)
                    and code[0] == GENDERS[gender], "Invalid official team code")
            sides[side] = {"provider_code": code, "name": text_value(raw.get(name_key), name_key)}
    require(not sides["home"]["provider_code"] or not sides["away"]["provider_code"]
            or sides["home"]["provider_code"] != sides["away"]["provider_code"], "Same team on both sides")
    won = {"home": integer(raw.get("hspoint"), "hspoint", maximum=3),
           "away": integer(raw.get("aspoint"), "aspoint", maximum=3)}
    points = []
    trailing = False
    for set_number in range(1, 6):
        h = integer(raw.get(f"hs{set_number}point"), f"hs{set_number}point", maximum=199)
        a = integer(raw.get(f"as{set_number}point"), f"as{set_number}point", maximum=199)
        if h == a == 0:
            trailing = True
        else:
            require(not trailing, "Gap between observed sets")
            points.append({"home": h, "away": a})
    if end is not None:
        # Keep direct normalization strict. Only the full collector may defer
        # today's regular-season ended row with a legal but truncated prefix;
        # it must finish corroboration before returning a source snapshot.
        today = datetime.fromisoformat(observed_at.replace("Z", "+00:00")).astimezone(KST).date()
        truncated = (allow_final_supplement is True and phase_id == "201" and day == today
                     and max(won.values()) == 3 and min(won.values()) < 3
                     and 0 < len(points) < sum(won.values())
                     and len(verified_live_sets(points, won)) == len(points))
        if truncated:
            status = "final_points_pending"
        else:
            validate_final_sets(points, won)
            status = "final"
    elif points or max(won.values()) > 0:
        require(min(won.values()) < 3, "Both teams have match-winning counters")
        status = "live"
    else:
        status = "scheduled"
    result_marker = raw.get("result")
    if status in {"final", "final_points_pending"}:
        expected = "W" if won["home"] > won["away"] else "L"
        require(result_marker == expected, "Official winner marker disagrees with set wins")
    elif status == "live":
        # KOVO may expose W/L before the official end time is published.
        # An in-play marker is provisional and must never certify a winner.
        require(result_marker in (None, "", "W", "L"),
                "Unrecognized provisional result marker")
    else:
        require(result_marker in (None, ""), "Scheduled game has winner marker")
    venue = raw.get("place")
    if not (post and venue in (None, "")):
        venue = text_value(venue, "place")
    ready = bool(start and venue and all(sides[s]["provider_code"] for s in sides))
    require(ready or post and status == "scheduled", "Unresolved postseason fixture contains a score")
    normalized = {
        "source_key": f"{config['season_id']}:{config['match_type']}:{gender}:{number}",
        "season_id": config["season_id"], "match_type": config["match_type"],
        "gender": gender, "number": number, "phase_id": phase_id,
        "phase_name": text_value(raw.get("leagueName"), "leagueName"),
        "round": round_number, "date": day.isoformat(), "time": start,
        "end_time": end,
        "venue": venue or None,
        "home": sides["home"], "away": sides["away"], "status": status,
        "sets_won": won, "sets": points if points else None,
        "source_url": source_url,
        "detail_url": API_ORIGIN + f"/stat/game-schedule/{number}?" + urlencode({
            "gcode": config["match_type"], "seasonCode": config["season_id"],
            "leagueCode": phase_id,
        }),
        "observed_at": observed_at,
    }
    if status == "live" and max(won.values()) == 3:
        normalized["final_pending"] = True
    if post:
        normalized.update(series_game=series_game, stage=post["stage"], fixture_ready=ready)
    return normalized


def read_postseason_schedule(fetcher, *, season, gender, phase_id, observed_at):
    """A valid empty phase is waiting for official fixtures, never a season end.

    Each supported series fits one bounded page. A missing/error envelope is a
    failure; only a consistent explicit zero page is accepted as unpublished.
    """
    phase = POSTSEASON_PHASES[phase_id]
    url = schedule_url(season, gender, phase_id=phase_id)
    payload = envelope_payload(fetcher(url))
    require(isinstance(payload, dict) and isinstance(payload.get("content"), list)
            and isinstance(payload.get("page"), dict), "Postseason page contract is missing")
    meta, content = payload["page"], payload["content"]
    total = integer(meta.get("totalElements"), "postseason total", maximum=phase["max_games"])
    require(meta.get("number") == 0 and type(meta.get("number")) is int
            and meta.get("size") == PAGE_SIZE and type(meta.get("size")) is int
            and meta.get("totalPages") == (1 if total else 0)
            and type(meta.get("totalPages")) is int and len(content) == total,
            "Incomplete or inconsistent postseason pagination")
    rows = [normalize_match(row, season=season, gender=gender, phase_id=phase_id,
                            source_url=url, observed_at=observed_at) for row in content]
    require(len({r["source_key"] for r in rows}) == total, "Duplicate postseason source identities")
    require({r["series_game"] for r in rows} == set(range(1, total + 1)),
            "Missing or duplicate postseason series game")
    return rows, {"gender": gender, "phase_id": phase_id, "stage": phase["stage"],
                  "received": total, "complete": True, "fixture_state": "published" if total else "not_published",
                  "source_url": url}


def read_gender_schedule(fetcher, *, season, gender, observed_at, allow_final_supplement=False):
    config = SEASONS[season]
    rows, urls, total, pages = [], [], None, None
    for page_number in range(MAX_PAGES):
        url = schedule_url(season, gender, page_number)
        payload = envelope_payload(fetcher(url))
        require(isinstance(payload, dict) and isinstance(payload.get("content"), list)
                and isinstance(payload.get("page"), dict), "Full schedule page contract is missing")
        meta, content = payload["page"], payload["content"]
        size = integer(meta.get("size"), "page.size", minimum=1, maximum=PAGE_SIZE)
        number = integer(meta.get("number"), "page.number", maximum=MAX_PAGES - 1)
        count = integer(meta.get("totalElements"), "page.totalElements", minimum=1, maximum=1000)
        page_count = integer(meta.get("totalPages"), "page.totalPages", minimum=1, maximum=MAX_PAGES)
        require(number == page_number and page_count == math.ceil(count / size),
                "Inconsistent schedule pagination")
        require(count == config["expected_matches_per_gender"], "Unexpected full-season game count")
        require((total is None or total == count) and (pages is None or pages == page_count),
                "Schedule changed while paging; retry a fresh snapshot")
        require(len(content) == min(size, count - page_number * size), "Incomplete schedule page")
        total, pages = count, page_count
        rows.extend(normalize_match(row, season=season, gender=gender,
                                    source_url=url, observed_at=observed_at,
                                    allow_final_supplement=allow_final_supplement) for row in content)
        urls.append(url)
        if page_number + 1 == pages:
            break
    require(len(rows) == total, "Full-season coverage is incomplete")
    require(len({row["source_key"] for row in rows}) == total, "Duplicate official match identities")
    teams = Counter(code for row in rows for code in (row["home"]["provider_code"], row["away"]["provider_code"]))
    rounds = Counter(row["round"] for row in rows)
    require(len(teams) == config["teams"] and set(teams.values()) == {36},
            "Incomplete or unexpected team schedule coverage")
    require(rounds == Counter({n: 21 for n in range(1, config["rounds"] + 1)}),
            "Incomplete or unexpected round coverage")
    return rows, {"gender": gender, "expected": total, "received": len(rows),
                  "pages": pages, "teams": len(teams), "source_urls": urls}


def normalize_standings(data, *, season, gender, source_url, observed_at):
    config = SEASONS[season]
    payload = envelope_payload(data)
    require(isinstance(payload, list) and len(payload) <= config["teams"],
            "Official standings payload is not a team list")
    rows = []
    for raw in payload:
        require(isinstance(raw, dict) and raw.get("season") == config["season_id"]
                and raw.get("gpart") == config["phase_id"] and raw.get("spart") == GENDERS[gender]
                and type(raw.get("round")) is int and raw["round"] == 0,
                "Standings row has wrong season/phase/gender/round")
        code = raw.get("tcode")
        require(isinstance(code, str) and re.fullmatch(r"[12]\d{3}", code)
                and code[0] == GENDERS[gender], "Invalid standings team code")
        wins, losses = integer(raw.get("win"), "win", maximum=36), integer(raw.get("lost"), "lost", maximum=36)
        league_points = raw.get("winp")
        require(type(league_points) in (int, float) and math.isfinite(league_points)
                and league_points == int(league_points) and 0 <= league_points <= 108,
                "Invalid league points")
        rows.append({
            "provider_code": code, "name": text_value(raw.get("tsname"), "tsname"),
            "rank": integer(raw.get("rank"), "rank", minimum=1, maximum=7),
            "played": wins + losses, "wins": wins, "losses": losses,
            "points": int(league_points),
            "sets_won": integer(raw.get("swin"), "swin", maximum=108),
            "sets_lost": integer(raw.get("slost"), "slost", maximum=108),
            "points_won": integer(raw.get("point"), "point", maximum=50000),
            "points_lost": integer(raw.get("lpoint"), "lpoint", maximum=50000),
            "updated_date": valid_date(raw.get("udate"), "udate").isoformat(),
        })
    require(len({row["provider_code"] for row in rows}) == len(rows), "Duplicate standings teams")
    return {"gender": gender, "source_url": source_url, "observed_at": observed_at, "rows": rows}


def collect_season(season=CONTEXT.season, *, fetcher=None, include_standings=True, now=None,
                   live_observations=None, genders=None):
    """Read complete requested divisions and every supported postseason phase.

    `fetcher(url)` is injectable for offline tests and must return the unmodified
    official JSON envelope. Official standings contain only teams with played
    games early in the season; the downstream reconciler must compare every
    total with the finished matches before trusting their rank.
    """
    require(season in SEASONS, "Season has no reviewed official mapping")
    selected_genders = tuple(GENDERS) if genders is None else genders
    require(type(selected_genders) is tuple and bool(selected_genders)
            and all(type(g) is str and g in GENDERS for g in selected_genders)
            and len(set(selected_genders)) == len(selected_genders),
            "Requested genders must be a nonempty unique approved tuple")
    require(genders is None or include_standings is True,
            "Explicit division collection requires official standings")
    reader = fetcher or PublicClient()
    stamp = now or utc_now()
    matches, pending_matches, coverage, postseason_coverage, standings = [], [], [], [], []
    for gender in selected_genders:
        observed, covered = read_gender_schedule(reader, season=season, gender=gender,
                                                observed_at=stamp, allow_final_supplement=True)
        matches.extend(observed)
        coverage.append(covered)
        for phase_id in POSTSEASON_PHASES:
            observed_post, covered_post = read_postseason_schedule(reader, season=season, gender=gender,
                                            phase_id=phase_id, observed_at=stamp)
            matches.extend(row for row in observed_post if row["fixture_ready"])
            pending_matches.extend(row for row in observed_post if not row["fixture_ready"])
            postseason_coverage.append(covered_post)
        if include_standings:
            url = standings_url(season, gender)
            standings.append(normalize_standings(reader(url), season=season, gender=gender,
                                                 source_url=url, observed_at=stamp))
    all_matches = matches + pending_matches
    require(len({m["number"] for m in all_matches}) == len(all_matches), "Official global game numbers overlap")
    observations = live_observations if live_observations is not None else []
    supplement_live_points(matches, reader, stamp, observations)
    matches.sort(key=lambda m: (m["date"], m["time"], m["number"]))
    stable = [{k: v for k, v in m.items() if k != "observed_at"} for m in all_matches]
    return {"schema_version": 1, "season": season, "fetched_at": stamp,
            "source": "KOVO_PUBLIC_STAT_API", "coverage": {
                "kind": "season", "phase": "through_championship", "complete": True,
                "genders": list(selected_genders), "details": coverage, "postseason": postseason_coverage,
            }, "matches": matches, "pending_matches": pending_matches, "official_standings": standings,
            "content_sha256": hashlib.sha256(json.dumps(stable, ensure_ascii=False,
                sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default=CONTEXT.season)
    parser.add_argument("--output", required=True, help="Review snapshot path, never an operating data file")
    args = parser.parse_args(argv)
    try:
        result = collect_season(args.season)
        destination = Path(args.output)
        require("data/competitions/" not in destination.as_posix(), "Review output cannot be production competition data")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_suffix(destination.suffix + ".tmp")
        temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(destination)
        print("KOVO_VLEAGUE_SOURCE_OK", json.dumps({"matches": len(result["matches"]),
              "final": sum(m["status"] == "final" for m in result["matches"]),
              "coverage_complete": result["coverage"]["complete"]}))
        return 0
    except (SourceError, OSError) as exc:
        print("KOVO_VLEAGUE_SOURCE_BLOCKED", type(exc).__name__, str(exc)[:180])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
