#!/usr/bin/env python3
"""Build deterministic, auditable 2026-27 KOVO roster and salary projection.

Input comes only from KOVO public official notices previously collected into
index.json. This is NOT a KOVO real-time registration certificate: missing
announcements, unavailable roster entries, and external deals may remain.
No Google Drive writes and no publication to the production website.
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

BASE = Path("data/kovo/official-notices/2026-27")
ACTIVE_EVENTS = {"registration", "reinstatement", "foreign_or_asian_quota", "transfer"}
INACTIVE_EVENTS = {"free_agent", "voluntary_termination", "contract_termination", "registration_termination", "release", "retirement"}


def normal(value):
    return re.sub(r"\s+", "", str(value or "")).casefold()



POSITION_CODES = {"세터": "S", "아웃사이드히터": "OH", "아포짓": "OP", "미들블로커": "MB", "리베로": "L"}


def position_code(value):
    raw = normal(value).upper()
    for label, code in POSITION_CODES.items():
        if raw in (label, code, f"{label}({code})"):
            return code
    return None


def position_player_name(value):
    """A position-event identity only; never a global registration name rewrite."""
    name = str(value or "").strip()
    annotated = re.fullmatch(r"([가-힣]{2,6})\s*\(수련선수\)", name)
    if annotated:
        return normal(annotated[1])
    if not name or re.search(r"[(),/&·]", name):
        return None
    return normal(name)


def position_change_evidence(notices, notice, event, as_of):
    """Return public-notice evidence without promoting fallback dates to verified effect dates."""
    source = f"https://kovo.co.kr/news/official-notices/{notice.get('id')}"
    team, gender = notice.get("team"), notice.get("gender")
    name = position_player_name(event.get("player_name"))
    if (not team or gender not in ("남", "여") or not name
            or notice.get("kind") != "position_change" or event.get("kind") != "position_change"
            or event.get("confidence") != "high" or event.get("season") != "2026-27"
            or event.get("gender") != gender
            or any(normal(event.get(field)) != normal(team) for field in ("team", "from_team", "to_team") if event.get(field))
            or notice.get("source_url") != source or event.get("source_url") != source
            or str(event.get("notice_id")) != str(notice.get("id"))
            or not re.fullmatch(re.escape(str(notice.get("id"))) + r"-\d{2}", str(event.get("event_id") or ""))
            or normal(notice.get("title")).removesuffix("공시") != normal(f"2026-2027시즌 {team} 선수 포지션 변경 등록")
            or event.get("registered_name") and position_player_name(event["registered_name"]) != name):
        return None
    if (len([doc for doc in notices if doc.get("id") == notice.get("id") or doc.get("source_url") == source]) != 1
            or len([item for doc in notices for item in doc.get("events", []) if item.get("event_id") == event.get("event_id")]) != 1
            or len([item for item in notice.get("events", []) if position_player_name(item.get("player_name")) == name]) != 1):
        return None
    previous, new = position_code(event.get("previous_position")), position_code(event.get("new_position"))
    basis = event.get("effective_date_basis")
    if (not previous or not new or previous == new or basis not in ("notice_date_fallback", "explicit_effective_date")
            or event.get("position") and position_code(event["position"]) != new):
        return None
    try:
        published = datetime.fromisoformat(notice["published_at"]).date()
        announced = datetime.fromisoformat(event["notice_date"]).date()
        effective = datetime.fromisoformat(event["effective_date"]).date()
        if not (published == announced <= effective <= datetime.fromisoformat(as_of).date()):
            return None
        if basis == "notice_date_fallback" and effective != announced:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return {"event_id": event["event_id"], "notice_id": notice["id"], "source_url": source,
            "gender": gender, "team": team, "name_key": name,
            "previous_position": previous, "new_position": new,
            "notice_date": announced.isoformat(), "projection_date": effective.isoformat(),
            "effective_date_basis": basis,
            "verified_effective_date": effective.isoformat() if basis == "explicit_effective_date" else None}


def position_change_target(active, notices, notice, event, as_of):
    evidence = position_change_evidence(notices, notice, event, as_of)
    if evidence is None:
        return None, None, "position_evidence_not_verified"
    initial_candidates = [row for doc in notices if re.search(r"선수등록\s*\(1차\)", doc.get("title", ""))
                          and doc.get("gender") == evidence["gender"] and normal(doc.get("team")) == normal(evidence["team"])
                          for row in doc.get("players", []) if position_player_name(row.get("player_name")) == evidence["name_key"]]
    if len(initial_candidates) > 1:
        return None, None, "position_initial_identity_not_unique"
    candidates = [(key, row) for key, row in active.items()
                  if row.get("gender") == evidence["gender"] and normal(row.get("team")) == normal(evidence["team"])
                  and position_player_name(row.get("name")) == evidence["name_key"]]
    if len(candidates) != 1:
        return None, None, "position_target_not_unique"
    key, current = candidates[0]
    if event.get("jersey_number") and str(event["jersey_number"]) != str(current.get("number")):
        return None, None, "position_number_conflict"
    if position_code(current.get("position")) != evidence["previous_position"]:
        return None, None, "previous_position_mismatch"
    prior_docs = [doc for doc in notices if doc.get("source_url") == current.get("last_change_source")]
    if len(prior_docs) != 1:
        return None, None, "position_previous_source_not_unique"
    prior = prior_docs[0]
    prior_people = [row for row in prior.get("players", []) + prior.get("events", [])
                    if position_player_name(row.get("player_name")) == evidence["name_key"]]
    # Initial roster duplicates may already have been collapsed into the active dict.
    if (len(prior_people) != 1 or prior.get("gender") != evidence["gender"]
            or normal(prior.get("team")) != normal(evidence["team"])
            or prior.get("source_url") != f"https://kovo.co.kr/news/official-notices/{prior.get('id')}"):
        return None, None, "position_previous_identity_not_unique"
    try:
        if not (int(prior["id"]) < int(notice["id"])
                and datetime.fromisoformat(prior["published_at"]).date() <= datetime.fromisoformat(evidence["notice_date"]).date()
                and datetime.fromisoformat(current["latest_change_date"]).date() <= datetime.fromisoformat(evidence["projection_date"]).date()):
            return None, None, "position_chronology_unverified"
    except (KeyError, TypeError, ValueError):
        return None, None, "position_chronology_unverified"
    for aliases in (("dob", "birth_date", "birthDate", "birthdate", "date_of_birth"),
                    ("player_id", "playerId"), ("kovo_player_id", "kovoPlayerId")):
        if len({normal(item[field]) for item in (current, prior_people[0], event)
                for field in aliases if item.get(field)}) > 1:
            return None, None, "position_identity_conflict"
    return key, evidence, None


def training_registration_prior(active, notices, notice, ev, as_of):
    """Resolve only a documented trainee -> additional-registration transition.

    This is not general name/number matching. Both immutable official notices,
    their categories, chronology and a unique active registration must agree.
    Any missing/contradictory evidence leaves the existing duplicate gate intact.
    """
    team, gender, name = ev.get("to_team"), ev.get("gender"), ev.get("player_name")
    if not team or not name or "(" in name or ")" in name:
        return None

    def official_registration(doc, event, category):
        source = f"https://kovo.co.kr/news/official-notices/{doc.get('id')}"
        title = normal(doc.get("title")).removesuffix("공시")
        return (doc.get("source_url") == source == event.get("source_url")
                and title == normal(f"2026-2027시즌 {team} {category}")
                and doc.get("kind") == event.get("kind") == "registration"
                and doc.get("gender") == event.get("gender") == gender
                and normal(doc.get("team")) == normal(event.get("to_team")) == normal(team)
                and event.get("season") == "2026-27" and event.get("confidence") == "high"
                and str(event.get("notice_id")) == str(doc.get("id")))

    if not official_registration(notice, ev, "추가선수 등록"):
        return None
    if len([item for item in notice.get("events", [])
            if normal(item.get("player_name")) == normal(name)]) != 1:
        return None
    candidates = [(key, row) for key, row in active.items()
                  if row.get("gender") == gender and normal(row.get("team")) == normal(team)
                  and normal(re.sub(r"\s*\(수련선수\)$", "", row.get("name", "").strip())) == normal(name)]
    if len(candidates) != 1:
        return None
    key, prior = candidates[0]
    if not re.fullmatch(r".+?\s*\(수련선수\)", prior.get("name", "").strip()):
        return None
    number = str(ev.get("jersey_number") or "")
    if (not number.isdigit() or str(prior.get("number")) != number
            or not normal(ev.get("position")) or normal(prior.get("position")) != normal(ev["position"])
            or prior.get("last_status") != "registration"
            or prior.get("registration_source") != prior.get("last_change_source")):
        return None
    same_number = [row for row in active.values() if row.get("gender") == gender
                   and normal(row.get("team")) == normal(team) and str(row.get("number")) == number]
    if len(same_number) != 1:
        return None
    sources = [doc for doc in notices if doc.get("source_url") == prior.get("registration_source")]
    if len(sources) != 1:
        return None
    previous_notice = sources[0]
    events = [item for item in previous_notice.get("events", [])
              if normal(item.get("player_name")) == normal(prior.get("name"))]
    if len(events) != 1 or not official_registration(previous_notice, events[0], "신인선수 등록"):
        return None
    previous = events[0]
    if (str(previous.get("jersey_number")) != number
            or normal(previous.get("position")) != normal(ev["position"])):
        return None
    try:
        dates = [datetime.fromisoformat(str(item.get("effective_date") or item.get("notice_date"))).date()
                 for item in (previous, ev)]
        published = [datetime.fromisoformat(doc["published_at"]).date() for doc in (previous_notice, notice)]
        if not (published[0] <= dates[0] < dates[1] <= datetime.fromisoformat(as_of).date()
                and published[0] < published[1] <= dates[1]
                and int(previous_notice["id"]) < int(notice["id"])):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    for aliases in (("dob", "birth_date", "birthDate", "birthdate", "date_of_birth"),
                    ("player_id", "playerId"), ("kovo_player_id", "kovoPlayerId")):
        values = {normal(item[field]) for item in (prior, previous, ev)
                  for field in aliases if item.get(field)}
        if len(values) > 1:
            return None
    return key


def base_rosters(notices):
    people, warnings = {}, []
    first = [n for n in notices if re.search(r"선수등록\s*\(1차\)", n.get("title", ""))]
    for notice in sorted(first, key=lambda n: n["id"]):
        gender, team = notice.get("gender", ""), notice.get("team", "")
        if not gender or not team:
            warnings.append({"notice_id": notice["id"], "reason": "initial_roster_missing_team"})
            continue
        for player in notice.get("players", []):
            name = player.get("player_name", "")
            if not name:
                continue
            key = (gender, normal(team), normal(name))
            if key in people:
                warnings.append({"notice_id": notice["id"], "reason": "duplicate_initial_roster", "name": name, "team": team})
                continue
            people[key] = {
                "gender": gender, "team": team, "name": name,
                "number": str(player.get("number", "")), "position": player.get("position") or "",
                "registration_source": notice["source_url"], "last_change_source": notice["source_url"],
                "latest_change_date": notice.get("published_at", "")[:10],
                "salary_krw": player.get("salary_krw"), "option_krw": player.get("option_krw"),
                "total_krw": player.get("total_krw"), "contract_source": notice["source_url"],
                "salary_date": notice.get("published_at", "")[:10],
                "last_status": "first_registration",
            }
    return people, warnings


def make_entry(ev, team, existing=None):
    entry = dict(existing or {
        "gender": ev["gender"], "team": team, "name": ev["player_name"],
        "number": "", "position": "", "registration_source": ev["source_url"],
        "last_change_source": "", "latest_change_date": "",
        "salary_krw": None, "option_krw": None, "total_krw": None,
        "contract_source": "", "salary_date": "", "last_status": "",
    })
    entry.update({
        "gender": ev["gender"], "team": team, "name": ev["player_name"],
        "last_change_source": ev["source_url"], "latest_change_date": ev["effective_date"] or ev["notice_date"],
        "last_status": ev["kind"],
    })
    if ev.get("jersey_number"):
        entry["number"] = str(ev["jersey_number"])
    if ev.get("position"):
        entry["position"] = ev["position"]
    if ev.get("salary_krw") is not None or ev.get("option_krw") is not None:
        entry["salary_krw"] = ev.get("salary_krw")
        entry["option_krw"] = ev.get("option_krw")
        entry["total_krw"] = (
            ev["salary_krw"] + ev["option_krw"]
            if ev.get("salary_krw") is not None and ev.get("option_krw") is not None else None
        )
        entry["contract_source"] = ev["source_url"]
        entry["salary_date"] = ev["effective_date"] or ev["notice_date"]
    return entry



# Official discharge notices with a separately checked current team registration.
# Each entry binds a body revision to its sporting fields and both dates.
REVIEWED_RETURNS = {
    159303: ('KB손해보험', '황경민', '12', '아웃사이드히터', '2026-11-12', '2026-11-12', 'e697730f0a3a52ba3d15ef3d6f664044352707de7fae51d0f369fac869459dbc'),
    159395: ('우리카드', '김완종', '25', '미들블로커', '2026-10-27', '2026-11-13', 'f4f230c396a4ec5c2703b3b9025b70972d51b4eabb0ee845976e374276dc4183'),
    159741: ('현대캐피탈', '오은렬', '14', '리베로', '2026-11-18', '2026-11-18', '33773aaf4cb2b4f6246813049260408185aff00903677c51e90679db2d1e9eb7'),
    159851: ('삼성화재', '이호건', '2', '세터', '2026-11-18', '2026-11-20', '48f0ba6ef0a74fe9e69a333f1ba27b12228ecaf62ff6d916f606923103635ff1'),
}


def reviewed_return(notice, event, as_of):
    ident = notice["id"]
    facts = REVIEWED_RETURNS.get(ident)
    if not facts:
        return False
    team, name, number, position, discharged, published, digest = facts
    url = f"https://kovo.co.kr/news/official-notices/{ident}"
    return (
        notice.get("html_sha256") == digest and notice.get("team") == team
        and notice.get("gender") == "남" and notice.get("source_url") == url
        and len(notice.get("events", [])) == 1 and event.get("source_url") == url
        and event.get("event_id") == f"{ident}-01" and event.get("notice_id") == ident
        and event.get("kind") == "other_player_notice" and event.get("gender") == "남"
        and event.get("season") == "2026-27" and event.get("player_name") == name
        and event.get("jersey_number") == number and event.get("position") == position
        and not event.get("from_team") and not event.get("to_team")
        and event.get("notice_date") == published and event.get("effective_date") == published
        and discharged <= published <= as_of
    )


def quota_registration(notices, player):
    """Only an unambiguous registration can link a full name and a roster name."""
    source = player.get("registration_source")
    originals = [n for n in notices if n.get("source_url") == source]
    if len(originals) != 1:
        return None
    notice = originals[0]
    if (notice.get("team") != player["team"] or notice.get("gender") != player["gender"]
            or source != f"https://kovo.co.kr/news/official-notices/{notice['id']}"):
        return None
    rows = [e for e in notice.get("events", [])
            if e.get("kind") == "foreign_or_asian_quota" and e.get("confidence") == "high"
            and e.get("season") == "2026-27" and e.get("notice_id") == notice["id"]
            and e.get("source_url") == source and e.get("gender") == player["gender"]
            and e.get("to_team") == player["team"]
            and normal(e.get("player_name")) == normal(player["name"])]
    if len(rows) != 1 or not normal(rows[0].get("registered_name")):
        return None
    return rows[0]


def quota_number_target(active, notices, notice, event, target, as_of):
    candidates = []
    for key, player in active.items():
        if player["gender"] != event["gender"] or player["team"] != notice.get("team"):
            continue
        source = quota_registration(notices, player)
        if source and normal(event["player_name"]) in (normal(player["name"]), normal(source["registered_name"])):
            candidates.append(key)
    if not candidates:
        return target, None
    if len(candidates) != 1 or (target is not None and target != candidates[0]):
        return None, "ambiguous_registered_name"
    key = candidates[0]
    player = active[key]
    url = f"https://kovo.co.kr/news/official-notices/{notice['id']}"
    effective = event.get("effective_date") or event.get("notice_date") or ""
    if (not event.get("previous_number") or str(event["previous_number"]) != str(player["number"])
            or not str(event.get("new_number") or "").isdigit()
            or notice.get("gender") != player["gender"] or event.get("notice_id") != notice["id"]
            or event.get("source_url") != url or notice.get("source_url") != url
            or event.get("from_team") or event.get("to_team")
            or not player["latest_change_date"] <= effective <= as_of
            or not event.get("notice_date") or event["notice_date"] > as_of):
        return None, "unverified_quota_number_change"
    return key, None


def project(notices, as_of=None):
    as_of = as_of or datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    active, warnings = base_rosters(notices)
    blocked = []
    applied = []
    training_updates = []
    position_updates = []
    historical = 0
    for notice in sorted(notices, key=lambda n: n["id"]):
        for ev in notice.get("events", []):
            if ev.get("season") != "2026-27":
                historical += 1
                continue
            ev = dict(ev)
            if reviewed_return(notice, ev, as_of):
                # Apply the registration on publication. The discharge can be earlier.
                ev.update(kind="registration", confidence="high", to_team=notice["team"],
                          salary_krw=None, option_krw=None)
            original_event_source = ev.get("source_url")
            ev["source_url"] = ev.get("source_url") or notice["source_url"]
            gender, name, kind = ev.get("gender"), ev.get("player_name"), ev.get("kind")
            if ev.get("confidence") != "high" or not gender or not name or name in ("없음", "해당없음"):
                blocked.append({"event_id": ev.get("event_id"), "notice_id": notice["id"], "reason": "not_verified", "name": name, "kind": kind, "source_url": ev["source_url"]})
                continue
            if kind not in ACTIVE_EVENTS | INACTIVE_EVENTS | {"loan", "number_change", "position_change"}:
                blocked.append({"event_id": ev.get("event_id"), "notice_id": notice["id"], "reason": "unsupported_event", "name": name, "kind": kind, "source_url": ev["source_url"]})
                continue
            event_team = notice.get("team") or ev.get("to_team") or ev.get("from_team") or ""
            teams = [ev.get("to_team"),ev.get("from_team"),event_team]
            lookup_keys = [(gender, normal(t), normal(name)) for t in teams if t]
            target = next((k for k in lookup_keys if k in active), None)
            # Do not match same-name players across teams by name alone.
            if kind in ACTIVE_EVENTS:
                dest = ev.get("to_team") or event_team
                if not dest:
                    blocked.append({"event_id":ev.get("event_id"), "notice_id":notice["id"],"reason":"missing_destination","name":name,"kind":kind,"source_url":ev["source_url"]})
                    continue
                destkey=(gender,normal(dest),normal(name))
                old = active.get(destkey)
                training_update = None
                if old is None and kind == "registration":
                    prior_key = training_registration_prior(active, notices, notice, ev, as_of)
                    if prior_key is not None:
                        old = active.pop(prior_key)
                        training_update = {
                            "event_id": ev["event_id"], "previous_name": old["name"],
                            "name": name, "gender": gender, "team": dest,
                            "number": old["number"], "previous_source": old["registration_source"],
                            "source_url": ev["source_url"],
                        }
                        training_updates.append(training_update)
                if kind == "transfer":
                    prev=ev.get("from_team")
                    if not prev or normal(prev)==normal(dest):
                        blocked.append({"event_id":ev.get("event_id"),"notice_id":notice["id"],"reason":"ambiguous_transfer_source","name":name,"kind":kind,"source_url":ev["source_url"]})
                        continue
                    fromkey=(gender,normal(prev),normal(name))
                    if fromkey in active:
                        old=active.pop(fromkey)
                    elif old is None:
                        # KOVO verified destination; prior team may predate first-registration.
                        warnings.append({"notice_id":notice["id"],"reason":"transfer_source_not_in_base","name":name,"from_team":prev})
                active[destkey]=make_entry(ev,dest,old)
                if training_update:
                    active[destkey]["training_registration_transition"] = training_update
                applied.append(ev["event_id"])
            elif kind in INACTIVE_EVENTS or kind=="loan":
                if kind=="loan" and ev.get("loan_end") and ev["loan_end"] < as_of:
                    warnings.append({"notice_id":notice["id"],"reason":"loan_expired_unverified_return","name":name})
                    # Expiry is not evidence of a return. Keep the departure in
                    # the projection until a later explicit registration event.
                if target:
                    del active[target]
                    applied.append(ev["event_id"])
                else:
                    warnings.append({"notice_id":notice["id"],"reason":"inactive_event_not_in_base","name":name,"team":event_team})
            elif kind in ("number_change","position_change"):
                if kind == "number_change":
                    target, reason = quota_number_target(
                        active, notices, notice, dict(ev, source_url=original_event_source), target, as_of)
                    if reason:
                        blocked.append({"event_id": ev.get("event_id"), "notice_id": notice["id"],
                                        "reason": reason, "name": name, "kind": kind, "source_url": ev["source_url"]})
                        continue
                if kind == "position_change":
                    # Missing source evidence must not be manufactured by the generic legacy fallback.
                    verified_event = dict(ev, source_url=original_event_source)
                    target, evidence, reason = position_change_target(active, notices, notice, verified_event, as_of)
                    if reason:
                        blocked.append({"event_id": ev.get("event_id"), "notice_id": notice["id"],
                                        "reason": reason, "name": name, "kind": kind, "source_url": ev["source_url"]})
                        continue
                    position_updates.append(evidence)
                    active[target]["position_change_evidence"] = evidence
                if not target:
                    blocked.append({"event_id":ev.get("event_id"),"notice_id":notice["id"],"reason":"change_target_not_found","name":name,"kind":kind,"source_url":ev["source_url"]})
                    continue
                if kind == "number_change" and not ev.get("new_number"):
                    blocked.append({"event_id":ev.get("event_id"),"notice_id":notice["id"],"reason":"new_number_missing","name":name,"source_url":ev["source_url"]})
                    continue
                if kind == "position_change" and not ev.get("new_position"):
                    blocked.append({"event_id":ev.get("event_id"),"notice_id":notice["id"],"reason":"new_position_missing","name":name,"source_url":ev["source_url"]})
                    continue
                if kind=="number_change":active[target]["number"]=ev["new_number"]
                else:active[target]["position"]=ev["new_position"]
                active[target]["latest_change_date"]=ev.get("effective_date") or ev["notice_date"]
                active[target]["last_change_source"]=ev["source_url"]
                active[target]["last_status"]=kind
                applied.append(ev["event_id"])
    rows = sorted(active.values(),key=lambda z:(z["gender"],z["team"],int(z["number"]) if str(z["number"]).isdigit() else 999,z["name"]))
    by_team=Counter((r["gender"],r["team"]) for r in rows)
    invalid_money=[{"team":r["team"],"name":r["name"],"reason":"salary_component_mismatch","source_url":r["contract_source"]}
                   for r in rows if r["salary_krw"] is not None and r["option_krw"] is not None
                   and r["total_krw"] != r["salary_krw"] + r["option_krw"]]
    name_multi=defaultdict(list)
    for r in rows:name_multi[(r["gender"],normal(r["name"]))].append({"team":r["team"],"number":r["number"]})
    duplicates=[{"gender":k[0],"name":k[1],"team_records":v,"rule":"not_same_player_without_dob"}
                for k,v in name_multi.items() if len(v)>1]
    return {
        "schema_version":1, "season":"2026-27", "status":"public_notices_projection_not_official_live_register",
        "basis":"2026-27 first registration + subsequent 2026-27 player-level official events; prior season is reference only",
        "active_players":rows,
        "audit":{
            "total":len(rows), "teams":[{"gender":k[0],"team":k[1],"total":v} for k,v in sorted(by_team.items())],
            "applied_events":len(applied), "applied_event_ids":applied,
            "training_registration_updates":training_updates,
            "position_change_updates":position_updates,
            "prior_season_events_ignored":historical,
            "blocked_events":blocked, "warnings":warnings,
            "salary_mismatches":invalid_money,"same_name_multi_team":duplicates
        }
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default=str(BASE/"index.json"))
    p.add_argument("--output",default=str(BASE/"roster_projection.json"))
    p.add_argument("--review-output",default=str(BASE/"roster_review_queue.json"))
    args=p.parse_args()
    notices=json.loads(Path(args.input).read_text(encoding="utf-8"))["notices"]
    snapshot=project(notices)
    out=Path(args.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(snapshot,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    queue={
        "schema_version":1,"season":"2026-27",
        "rule":"Read-only candidate queue. Review official notice and KVL Player_ID before editing Drive MASTER.",
        "blocked_events":snapshot["audit"]["blocked_events"],
        "warnings":snapshot["audit"]["warnings"],
        "potential_homonyms":snapshot["audit"]["same_name_multi_team"],
        "salary_mismatches":snapshot["audit"]["salary_mismatches"],
    }
    Path(args.review_output).write_text(json.dumps(queue,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print("PROJECTION_OK active="+str(snapshot["audit"]["total"])+" applied="+str(snapshot["audit"]["applied_events"])+
          " warnings="+str(len(snapshot["audit"]["warnings"]))+" blocked="+str(len(snapshot["audit"]["blocked_events"])))
    if snapshot["audit"]["salary_mismatches"]:
        raise SystemExit("Salary arithmetic audit failed")


if __name__=="__main__":
    main()
