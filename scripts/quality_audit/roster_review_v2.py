"""Plan a compound free-agent notice correction without changing any source.

The operating collector/publisher deliberately do not import this module.
An observed notice and current roster establish a review candidate, never a
production authorization or a known historical effective date.
"""
from copy import deepcopy
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

from .identity_review_v2 import ReviewError, digest

SOURCE = "https://user-api.kovo.co.kr/contents/news/official-notices"
# Scope confirmed against the official 2026-27 schedule team-code mapping.
TEAM_CONTEXT = {"대한항공": ("KAL", "1001", "남")}


def require(condition, code):
    if not condition:
        raise ReviewError(code)


def single_name(value):
    match = re.fullmatch(r"([가-힣]{2,6})(?:\s*\(수련선수\))?", str(value or "").strip())
    return match[1] if match else None


def verify_observation(observation, notice_id, as_of):
    """Check completeness of a supplied capture; it is not an authenticated CI artifact."""
    require(observation.get("schema_version") == 1 and observation.get("source") == SOURCE
            and observation.get("read_only") is True
            and observation.get("listing_unique") is True
            and observation.get("listing_head_stable") is True, "NOTICE_CAPTURE_NOT_COMPLETE")
    listing, details = observation.get("listing"), observation.get("notices")
    require(isinstance(listing, list) and isinstance(details, list), "NOTICE_CAPTURE_SHAPE")
    require(type(observation.get("listing_total")) is int
            and len(listing) == observation["listing_total"] > 0
            and len({row["id"] for row in listing}) == len(listing), "NOTICE_LIST_INCOMPLETE")
    require(type(observation.get("listing_pages")) is int
            and observation["listing_pages"] == (len(listing) + 99) // 100,
            "NOTICE_PAGINATION_INCOMPLETE")
    require(len(details) == observation.get("notice_details_checked")
            and len({row["id"] for row in details}) == len(details), "NOTICE_DETAILS_DUPLICATED")
    by_id = {row["id"]: row for row in listing}
    for row in details:
        require(row["id"] in by_id and row.get("published_at") == by_id[row["id"]].get("published_at")
                and row.get("title") == by_id[row["id"]].get("title")
                and row.get("source_url") == f"https://kovo.co.kr/news/official-notices/{row['id']}"
                and row.get("is_deleted") is False
                and re.fullmatch(r"[a-f0-9]{64}", str(row.get("html_sha256", ""))),
                "NOTICE_DETAIL_IDENTITY_CHANGED")
    parents = [row for row in details if row["id"] == notice_id]
    require(len(parents) == 1, "TARGET_NOTICE_MISSING")
    target = parents[0]
    day = date.fromisoformat(target["published_at"][:10])
    require(day <= date.fromisoformat(as_of), "FUTURE_NOTICE")
    required = {row["id"] for row in listing if date.fromisoformat(row["published_at"][:10]) >= day}
    require(required <= {row["id"] for row in details}, "LATER_NOTICE_DETAILS_MISSING")
    started = datetime.fromisoformat(observation["retrieved_at"])
    ended = datetime.fromisoformat(observation["completed_at"])
    require(started.tzinfo is not None and ended.tzinfo is not None and started <= ended,
            "NOTICE_CAPTURE_TIME_INVALID")
    require(ended.astimezone(ZoneInfo("Asia/Seoul")).date().isoformat() == as_of,
            "NOTICE_CAPTURE_AS_OF_MISMATCH")
    # The source does not label effective dates; snapshot time must never become one.
    return target


def free_agent_candidate(notices, observation, official_roster, rosters, notice_id, as_of):
    target = verify_observation(observation, notice_id, as_of)
    require(target.get("team") in TEAM_CONTEXT, "UNREVIEWED_TEAM_CONTEXT")
    team_code, provider_code, gender = TEAM_CONTEXT[target["team"]]
    require(target.get("gender") == gender, "NOTICE_GENDER_MISMATCH")
    originals = [row for row in notices if row.get("id") == notice_id]
    require(len(originals) == 1, "COMMITTED_NOTICE_NOT_UNIQUE")
    original = originals[0]
    for key in ("id", "kind", "gender", "team", "source_url", "published_at", "title", "html_sha256"):
        require(original.get(key) == target.get(key), "COMMITTED_NOTICE_REVISION_DIFFERS")
    require(target["kind"] == "free_agent" and target["gender"] in ("남", "여")
            and re.sub(r"\s+", "", target["title"]) ==
            re.sub(r"\s+", "", f"2026-2027시즌 {target['team']} 자유신분선수 공시"),
            "UNSUPPORTED_NOTICE_TYPE")
    events = original.get("events", [])
    require(len(events) == 1, "COMPOUND_NOTICE_AMBIGUOUS")
    event = events[0]
    require(event.get("kind") == "free_agent" and event.get("season") == "2026-27"
            and event.get("gender") == target["gender"]
            and event.get("source_url") == target["source_url"]
            and event.get("notice_id") == notice_id
            and event.get("event_id") == f"{notice_id}-01"
            and event.get("confidence") == "review"
            and not event.get("registered_name")
            and not any(event.get(k) for k in ("from_team", "to_team", "destination")),
            "COMPOUND_EVENT_IDENTITY_INVALID")
    parts = str(event.get("player_name", "")).split(",")
    names = [single_name(part) for part in parts]
    require(2 <= len(parts) <= 8 and all(names) and len(set(names)) == len(names),
            "COMPOUND_NAMES_AMBIGUOUS")
    require(isinstance(observation.get("searched_names"), list)
            and set(names) <= set(observation["searched_names"]), "LATER_NOTICE_SEARCH_SCOPE_MISSING")
    name_lines = [line.split(":", 1)[1].strip() for line in target.get("public_lines", [])
                  if re.fullmatch(r"선수명\s*:\s*.+", line)]
    require(name_lines == [event["player_name"]], "SOURCE_NAMES_DIFFER")
    require(any("자유신분선수로 공시" in line for line in target.get("public_lines", [])),
            "SOURCE_ACTION_MISSING")
    notice_day = target["published_at"][:10]
    require(event.get("notice_date") == event.get("effective_date") == notice_day
            and event.get("effective_date_basis") == "notice_date_fallback",
            "EFFECTIVE_DATE_NOT_SUPPORTED")
    require(len([e for doc in notices for e in doc.get("events", [])
                 if e.get("event_id") == event["event_id"]]) == 1, "DUPLICATE_EVENT_ID")

    # Current roster is independent corroboration. Absence is not itself a departure event.
    current = official_roster.get("players")
    require(isinstance(current, list) and 1 <= len(current) <= 100
            and all(isinstance(p.get("playerCode"), str) and p["playerCode"] for p in current)
            and len({p["playerCode"] for p in current}) == len(current), "CURRENT_ROSTER_INCOMPLETE")
    codes = {p.get("teamCode") for p in current}
    require(codes == {provider_code}
            and official_roster.get("source_url") == f"https://user-api.kovo.co.kr/teams/{provider_code}/players"
            and official_roster.get("team_name") == target["team"], "CURRENT_ROSTER_TEAM_MISMATCH")
    require(not any(single_name(p.get("name")) in names for p in current), "CURRENT_REGISTRATION_CONFLICT")
    current_time = datetime.fromisoformat(official_roster["observed_at"])
    ended = datetime.fromisoformat(observation["completed_at"])
    require(current_time.tzinfo is not None and abs((current_time - ended).total_seconds()) <= 3600,
            "CURRENT_ROSTER_OBSERVATION_STALE")
    for later in observation["notices"]:
        if later["id"] == notice_id or later["published_at"][:10] < notice_day:
            continue
        mentions = later.get("target_mentions")
        require(isinstance(mentions, list), "LATER_NOTICE_SEARCH_INCOMPLETE")
        require(not set(mentions) & set(names), "LATER_PLAYER_NOTICE_REQUIRES_REVIEW")
        for row in later.get("events", []):
            require(not any(single_name(row.get(key)) in names for key in ("player_name", "registered_name")),
                    "LATER_PLAYER_EVENT_REQUIRES_REVIEW")
        require(not set(later.get("player_names", [])) & set(names), "LATER_PLAYER_REGISTRATION_REQUIRES_REVIEW")

    # Resolve each member against one season/team row and preserve that whole row as history.
    candidates = []
    for name in names:
        matches = [(code, team, player) for code, team in rosters.items()
                   for player in team.get("players", []) if single_name(player.get("name")) == name]
        require(len(matches) == 1, "CURRENT_KVL_IDENTITY_AMBIGUOUS")
        code, team, player = matches[0]
        require(code == team_code, "CURRENT_KVL_TEAM_MISMATCH")
        require(re.fullmatch(r"KVL-P-\d{6}", str(player.get("playerId", ""))), "PLAYER_ID_MISSING")
        base = [p for doc in notices if doc.get("source_url") == player.get("registrationSource")
                and doc.get("gender") == target["gender"] and doc.get("team") == target["team"]
                and doc.get("published_at", "")[:10] < notice_day
                for p in doc.get("players", []) if single_name(p.get("player_name")) == name]
        require(len(base) == 1 and str(base[0].get("number")) == str(player.get("number")),
                "INITIAL_IDENTITY_NOT_UNIQUE")
        candidates.append(dict(player_id=player["playerId"], team_code=code,
            public_name=name, action="REMOVE_FROM_CURRENT_KEEP_HISTORY",
            retained_source_row_sha256=digest(player), registration_source=player["registrationSource"],
            parent_event_id=event["event_id"], source_url=target["source_url"],
            notice_date=notice_day, verified_effective_date=None,
            current_registration="NOT_PRESENT_IN_OBSERVED_OFFICIAL_TEAM_ROSTER"))
    require(len({c["player_id"] for c in candidates}) == len(candidates), "CANDIDATE_ID_COLLISION")
    return dict(schema_version=1, status="REVIEW_REQUIRED", release_gate="BLOCKED", applied=False,
        observation_digest=digest(observation), current_roster_digest=digest(official_roster),
        input_ledger_digest=digest(notices), input_roster_digest=digest(rosters), candidates=candidates,
        later_public_notice="NONE_FOUND_IN_COMPLETE_CAPTURE",
        effect_date="UNKNOWN_NOTICE_DATE_ONLY", original_event_retained=True,
        limitations=["not a real-time registration certificate", "no attachment identity verification",
                     "separate reviewed migration and production approval required"])


def preview_roster(rosters, plan):
    """Return a new in-memory candidate; reject changed, repeated or forged target rows."""
    require(plan.get("status") == "REVIEW_REQUIRED" and plan.get("applied") is False
            and plan.get("release_gate") == "BLOCKED", "PLAN_NOT_REVIEW_ONLY")
    require(digest(rosters) == plan.get("input_roster_digest"), "ROSTER_BASE_CHANGED")
    result, removed = deepcopy(rosters), []
    require(bool(plan.get("candidates")), "EMPTY_CANDIDATE")
    for candidate in plan["candidates"]:
        require(candidate.get("action") == "REMOVE_FROM_CURRENT_KEEP_HISTORY", "UNKNOWN_ACTION")
        team = result.get(candidate.get("team_code"), {})
        matches = [p for p in team.get("players", []) if p.get("playerId") == candidate.get("player_id")]
        require(len(matches) == 1 and digest(matches[0]) == candidate.get("retained_source_row_sha256"),
                "CANDIDATE_ROW_CHANGED_OR_DUPLICATE")
        removed.append(deepcopy(matches[0]))
        team["players"].remove(matches[0])
    return result, removed
