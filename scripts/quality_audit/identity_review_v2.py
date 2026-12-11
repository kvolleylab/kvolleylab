"""Read-only identity migration planning. Never assigns IDs or changes a registry.

An external registry is an operator-supplied observation, NOT a CI attestation.
Outputs contain IDs, hashes and public-source names only; external names/DOBs
and private references are never emitted. Every plan remains RELEASE BLOCKED.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

SOURCES = (
    "data/national/player_id_links_v1.json",
    "data/master/player_master_229_v2.json",
    "data/master/player_master_school_v1.json",
    "data/master/player_master_pro_vleague_2026_27_v1.json",
)
ID = re.compile(r"KVL-P-\d{6}\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")


class ReviewError(ValueError):
    pass


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def valid_dob(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def strict_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ReviewError("DUPLICATE_JSON_KEY")
            result[key] = value
        return result
    def constant(_):
        raise ReviewError("NONFINITE_JSON")
    raw = Path(path).read_bytes()
    if len(raw) > 8_000_000:
        raise ReviewError("INPUT_TOO_LARGE")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def records(root):
    result, hashes = [], {}
    for source in SOURCES:
        raw = strict_json(root / source)
        hashes[source] = sha256((root / source).read_bytes()).hexdigest()
        rows = raw["links"] if source == SOURCES[0] else raw if isinstance(raw, list) else raw["players"]
        for ordinal, row in enumerate(rows):
            ident = row.get("player_id") if source == SOURCES[0] else row.get("system", {}).get("player_id")
            identity = row if source == SOURCES[0] else row.get("identity", {})
            name, dob = identity.get("name_ko"), identity.get("birth_date")
            if not isinstance(ident, str) or not ID.fullmatch(ident) or not isinstance(name, str) or not name:
                raise ReviewError("INVALID_REGISTRY_ROW")
            if dob and not valid_dob(dob):
                raise ReviewError("INVALID_REGISTRY_BIRTH_DATE")
            result.append(dict(id=ident, name=name, dob=dob or None, source=source,
                               ordinal=ordinal, row_digest=digest(row), external=False))
    return result, hashes


def external_records(observation):
    if (not isinstance(observation, dict) or not isinstance(observation.get("source_file_id"), str)
            or not observation["source_file_id"] or not SHA.fullmatch(str(observation.get("file_sha256", "")))
            or not isinstance(observation.get("records"), list) or not observation["records"]):
        raise ReviewError("EXTERNAL_REGISTRY_METADATA_MISSING")
    result, seen = [], set()
    for ordinal, row in enumerate(observation["records"]):
        ident, name, dob = row.get("id"), row.get("name"), row.get("dob")
        if (not isinstance(ident, str) or not ID.fullmatch(ident) or ident in seen
                or not isinstance(name, str) or not name or not valid_dob(dob)):
            raise ReviewError("EXTERNAL_REGISTRY_ROW_AMBIGUOUS")
        seen.add(ident)
        result.append(dict(id=ident, name=name, dob=dob, source="external-registry",
                           ordinal=ordinal, row_digest=digest(row), external=True))
    return result


def reservation_ids(root):
    paths = subprocess.check_output(["git", "ls-files", "-z", "data", "players.json"], cwd=root).decode().split("\0")
    reserved, evidence = set(), {}
    for rel in filter(None, paths):
        path = root / rel
        if path.is_symlink() or not path.is_file():
            raise ReviewError("RESERVATION_INPUT_UNAVAILABLE")
        raw = path.read_bytes()
        ids = set(re.findall(rb"KVL-P-\d{6}(?!\d)", raw))
        if ids:
            reserved.update(item.decode() for item in ids)
            evidence[rel] = sha256(raw).hexdigest()
    return reserved, evidence


def build_plan(public_rows, external, reserved):
    by_id = defaultdict(list)
    for row in public_rows + external:
        by_id[row["id"]].append(row)
    reserved = set(reserved) | set(by_id)
    if any(not ID.fullmatch(ident) for ident in reserved):
        raise ReviewError("INVALID_RESERVED_ID")
    next_number = max((int(ident[6:]) for ident in reserved), default=0) + 1
    cases, proposed = [], []
    for ident, rows in sorted(by_id.items()):
        identities = {(r["name"], r["dob"]) for r in rows}
        if len(identities) < 2:
            continue
        public = [r for r in rows if not r["external"]]
        public_identities = {(r["name"], r["dob"]) for r in public}
        dobs = {r["dob"] for r in rows}
        same_dob = len(dobs) == 1 and None not in dobs
        pro = [r for r in public if r["source"] == SOURCES[-1]]
        evidence = [{k: row[k] for k in ("source", "ordinal", "row_digest", "external")} for row in rows]
        case = dict(old_id=ident, kind="NAME_REVIEW" if same_dob else "DIFFERENT_IDENTITY",
                    scope="REPOSITORY" if len(public_identities) > 1 else "EXTERNAL_REGISTRY",
                    public_names=sorted({r["name"] for r in public}), evidence=evidence,
                    status="REVIEW_REQUIRED", candidate_id=None)
        if not same_dob and len(pro) == 1:
            person = (pro[0]["name"], pro[0]["dob"])
            alternatives = sorted({r["id"] for r in public_rows + external
                                   if r["id"] != ident and (r["name"], r["dob"]) == person})
            case["existing_identity_candidate_ids"] = alternatives
            # Even one exact identity match needs reviewed ownership and reference checks.
            if not alternatives and person[1]:
                if next_number > 999999:
                    raise ReviewError("ID_SPACE_EXHAUSTED")
                candidate = f"KVL-P-{next_number:06d}"
                next_number += 1
                case["candidate_id"] = candidate
                case["recommendation"] = "RETAIN_EARLIER_OWNER_REVIEW_NEW_PRO_ID"
                proposed.append(candidate)
        cases.append(case)
    if set(proposed) & reserved or len(proposed) != len(set(proposed)):
        raise ReviewError("PROPOSED_ID_COLLISION")
    return dict(schema_version=1, status="REVIEW_REQUIRED", release_gate="BLOCKED", applied=False,
                reserved_id_count=len(reserved), cases=cases,
                counts={kind: sum(c["kind"] == kind for c in cases)
                        for kind in ("NAME_REVIEW", "DIFFERENT_IDENTITY")},
                external_only_conflicts=sum(c["scope"] == "EXTERNAL_REGISTRY" for c in cases),
                candidate_ids_are_not_reserved=True,
                required_before_apply=["reviewed official identities", "canonical ownership approval",
                    "fresh global reservations", "all reference migration and rollback tests",
                    "private reference aggregate recheck", "new head/base full audit", "production approval"])


def repository_plan(root, external_observation=None):
    rows, hashes = records(root)
    external = external_records(external_observation) if external_observation is not None else []
    reserved, reservations = reservation_ids(root)
    plan = build_plan(rows, external, reserved)
    plan.update(source_sha256=hashes, reservation_inputs_sha256=reservations,
                repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
                external_observation="SUPPLIED_NOT_CI_ATTESTED" if external else "NOT VERIFIED")
    if external_observation is not None:
        plan["external_source"] = {k: external_observation[k] for k in ("source_file_id", "file_sha256")}
    plan["plan_digest"] = digest(plan)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--external-registry", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    if output.is_relative_to(root) or output.exists():
        raise ReviewError("OUTPUT_MUST_BE_NEW_AND_OUTSIDE_REPOSITORY")
    external = strict_json(args.external_registry) if args.external_registry else None
    plan = repository_plan(root, external)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: plan[k] for k in ("status", "release_gate", "applied", "counts", "external_only_conflicts")}))


if __name__ == "__main__":
    main()
