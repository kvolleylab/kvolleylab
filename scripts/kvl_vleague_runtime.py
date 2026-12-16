#!/usr/bin/env python3
"""Read one reviewed V-League runtime binding; never activate or write anything.

The repository's trusted-main review and owner-only activation workflow are the
authorization boundary. Hashes bind that authorization to exact configuration;
they are integrity checks, not a substitute for GitHub permissions. No pointer
means the existing 2026-27 runtime, byte-for-byte output compatible. A malformed
pointer fails closed; it never silently falls back to an old season.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re


POINTER_PATH = "config/automation/vleague-active.json"
REVIEWED_FORMAT = "kovo-vleague-7x6-v1"
LEGACY_MASTER = ("180no_j27R_uw2adWH2BiWbbZ6QUWKVblqymIqNvkBU8", 330275994, "경기일정_MASTER")


class RuntimeConfigError(ValueError):
    """Public-safe configuration failure; no raw file or credential content."""


def require(condition, code):
    if not condition:
        raise RuntimeConfigError(code)


def timestamp(value):
    try:
        require(type(value) is str, "RUNTIME_TIMESTAMP_INVALID")
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(result.tzinfo is not None and result.utcoffset() is not None,
                "RUNTIME_TIMESTAMP_INVALID")
        return result
    except (ValueError, TypeError):
        raise RuntimeConfigError("RUNTIME_TIMESTAMP_INVALID") from None


def local_path(root, relative):
    require(type(relative) is str and relative and "\\" not in relative, "RUNTIME_PATH_INVALID")
    parts = PurePosixPath(relative)
    require(not parts.is_absolute() and ".." not in parts.parts and "." not in parts.parts,
            "RUNTIME_PATH_INVALID")
    root = Path(root).resolve()
    result = (root / relative).resolve()
    require(result.is_relative_to(root), "RUNTIME_PATH_INVALID")
    return result


def read_json(path):
    try:
        raw = Path(path).read_bytes()
        require(len(raw) <= 2_000_000, "RUNTIME_FILE_TOO_LARGE")
        def unique(pairs):
            result = {}
            for key, value in pairs:
                require(key not in result, "RUNTIME_DUPLICATE_KEY")
                result[key] = value
            return result
        result = json.loads(raw, object_pairs_hook=unique,
                            parse_constant=lambda _: (_ for _ in ()).throw(RuntimeConfigError("RUNTIME_JSON_INVALID")))
        require(type(result) is dict, "RUNTIME_JSON_INVALID")
        return result, hashlib.sha256(raw).hexdigest()
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RuntimeConfigError("RUNTIME_FILE_UNREADABLE") from None


def bound_json(root, relative, sha):
    require(type(sha) is str and re.fullmatch(r"[a-f0-9]{64}", sha), "RUNTIME_HASH_INVALID")
    value, actual = read_json(local_path(root, relative))
    require(actual == sha, "RUNTIME_HASH_MISMATCH")
    return value


@dataclass(frozen=True)
class RuntimeContext:
    season: str = "2026-27"
    season_id: str = "023"
    master_spreadsheet_id: str = LEGACY_MASTER[0]
    master_sheet_id: int = LEGACY_MASTER[1]
    master_sheet_name: str = LEGACY_MASTER[2]
    policy_path: str = "config/automation/vleague-2026-27_v1.json"
    policy_sha256: str | None = None
    previous_policy_path: str | None = None
    previous_policy_sha256: str | None = None
    previous_archive_path: str | None = None
    previous_archive_sha256: str | None = None
    runtime_sha256: str | None = None

    @property
    def legacy(self):
        return self.runtime_sha256 is None

    @property
    def start_year(self):
        return int(self.season[:4])

    @property
    def end_year(self):
        return self.start_year + 1

    @property
    def match_prefix(self):
        return f"VL{self.start_year % 100:02d}{self.end_year % 100:02d}"

    @property
    def state_path(self):
        return f"data/kovo/vleague/{self.season}/state_v1.json"

    @property
    def data_paths(self):
        return {g: f"data/competitions/v-league-{label}-{self.season}/data.json"
                for g, label in (("MALE", "men"), ("FEMALE", "women"))}

    @property
    def competition_ids(self):
        return {g: f"KVL-COMP-VLEAGUE-{label}-{self.season}"
                for g, label in (("MALE", "M"), ("FEMALE", "W"))}

    @property
    def master_range(self):
        return f"'{self.master_sheet_name}'!A1:S600"

    @property
    def automation_id(self):
        return f"vleague-{self.season}-regular"


def validate_policy_scope(policy, context):
    """One scope contract shared by approval, runtime loading and the publisher.

    A policy can be internally well formed yet name different competition IDs
    from its generated pages. Detect that mismatch before a new MASTER exists.
    Competition order and descriptive metadata are immaterial; identities,
    genders, paths and reviewed regular-season coverage are exact.
    """
    require(type(policy) is dict and policy.get("season") == context.season
            and policy.get("automation_id") == context.automation_id
            and policy.get("auto_next_season") is False and policy.get("auto_postseason") is True
            and policy.get("identity_state_path") == context.state_path
            and policy.get("timezone") == "Asia/Seoul", "RUNTIME_POLICY_SCOPE_INVALID")
    competitions = policy.get("competitions")
    require(type(competitions) is list and len(competitions) == 2
            and all(type(item) is dict for item in competitions), "RUNTIME_POLICY_SCOPE_INVALID")
    expected = {gender: (context.competition_ids[gender], Path(path).parent.name, path, 126)
                for gender, path in context.data_paths.items()}
    require(all(type(item.get("expected_regular_matches")) is int
                and type(item.get("gender")) is str for item in competitions)
            and {item.get("gender"): (item.get("competition_id"), item.get("slug"),
                                      item.get("data_path"), item.get("expected_regular_matches"))
                 for item in competitions} == expected, "RUNTIME_POLICY_SCOPE_INVALID")


def validate_archive_policy_path(season, policy_path, archive_path):
    """Accept the original policy or its same-directory immutable archive copy."""
    prefix = f"data/automation/archive/vleague-{season}-regular/"
    require(type(policy_path) is str and type(archive_path) is str
            and archive_path.startswith(prefix), "RUNTIME_PREVIOUS_ARCHIVE_INVALID")
    copied = bool(re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]+/policy_v1\.json", policy_path))
    require(policy_path == f"config/automation/vleague-{season}_v1.json" or
            (copied and PurePosixPath(policy_path).parent == PurePosixPath(archive_path).parent),
            "RUNTIME_PREVIOUS_ARCHIVE_INVALID")
    return copied


def validate_policy_window(policy, previous_policy, season):
    previous_end = timestamp(previous_policy.get("update_window", {}).get("ends_at"))
    start = timestamp(policy.get("update_window", {}).get("starts_at"))
    end = timestamp(policy.get("update_window", {}).get("ends_at"))
    year = int(season[:4])
    require(previous_end <= start < end and start.year == year and end.year == year + 1,
            "RUNTIME_POLICY_WINDOW_INVALID")


def load_runtime(root, *, now=None):
    """Load immutable exact-hash binding. Tests may supply a clock; CLI may not."""
    root = Path(root).resolve()
    pointer_file = local_path(root, POINTER_PATH)
    if not pointer_file.exists():
        return RuntimeContext()
    pointer, _ = read_json(pointer_file)
    require(set(pointer) == {"schema_version", "status", "runtime_path", "runtime_sha256",
                             "approval_path", "approval_sha256"}
            and pointer.get("schema_version") == 1 and pointer.get("status") == "ACTIVE",
            "RUNTIME_POINTER_INVALID")
    config = bound_json(root, pointer["runtime_path"], pointer["runtime_sha256"])
    require(set(config) == {"schema_version", "season", "season_id", "format", "master", "policy_path", "policy_sha256"}
            and config.get("schema_version") == 1 and config.get("format") == REVIEWED_FORMAT,
            "RUNTIME_FORMAT_UNREVIEWED")
    season = config.get("season")
    require(type(season) is str and re.fullmatch(r"20\d{2}-\d{2}", season), "RUNTIME_SEASON_INVALID")
    year = int(season[:4])
    require(2027 <= year <= 2098 and season[-2:] == f"{(year + 1) % 100:02d}", "RUNTIME_SEASON_INVALID")
    season_id = config.get("season_id")
    require(type(season_id) is str and re.fullmatch(r"\d{3}", season_id) and season_id != "023",
            "RUNTIME_SOURCE_SEASON_INVALID")
    require(pointer["runtime_path"] == f"config/automation/vleague-{season}-runtime_v1.json"
            and pointer["approval_path"] == f"data/automation/approvals/vleague-{season}.json"
            and config.get("policy_path") == f"config/automation/vleague-{season}_v1.json",
            "RUNTIME_NAMESPACE_INVALID")
    master = config.get("master")
    require(type(master) is dict and set(master) == {"spreadsheet_id", "sheet_id", "sheet_name"}, "RUNTIME_MASTER_INVALID")
    require(type(master["spreadsheet_id"]) is str and re.fullmatch(r"[A-Za-z0-9_-]{20,100}", master["spreadsheet_id"])
            and type(master["sheet_id"]) is int and master["sheet_id"] == int(f"{year}{(year+1)%100:02d}")
            and master["sheet_name"] == f"경기일정_MASTER_{year}_{(year+1)%100:02d}"
            and (master["spreadsheet_id"], master["sheet_id"], master["sheet_name"]) != LEGACY_MASTER,
            "RUNTIME_MASTER_INVALID")
    approval = bound_json(root, pointer["approval_path"], pointer["approval_sha256"])
    require(set(approval) == {"schema_version", "status", "season", "runtime_sha256", "package_sha256",
                              "approved_by", "approved_at", "approval_run_url", "master_readback_verified",
                              "master_seed_sha256", "previous_archive"}
            and approval.get("schema_version") == 1 and approval.get("status") == "APPROVED"
            and approval.get("season") == season and approval.get("runtime_sha256") == pointer["runtime_sha256"]
            and approval.get("approved_by") == "kvolleylab" and approval.get("master_readback_verified") is True
            and type(approval.get("approval_run_url")) is str
            and re.fullmatch(r"https://github\.com/kvolleylab/kvolleylab/actions/runs/[1-9]\d*", approval["approval_run_url"])
            and all(type(approval.get(k)) is str and re.fullmatch(r"[a-f0-9]{64}", approval[k])
                    for k in ("package_sha256", "master_seed_sha256")), "RUNTIME_APPROVAL_INVALID")
    current_time = datetime.now(timezone.utc) if now is None else now
    require(isinstance(current_time, datetime) and current_time.tzinfo is not None, "RUNTIME_TIMESTAMP_INVALID")
    require(timestamp(approval.get("approved_at")) <= current_time, "RUNTIME_APPROVAL_FROM_FUTURE")
    previous = approval.get("previous_archive")
    previous_season = f"{year-1}-{year%100:02d}"
    previous_config_path = f"config/automation/vleague-{previous_season}_v1.json"
    archive_prefix = f"data/automation/archive/vleague-{previous_season}-regular/"
    require(type(previous) is dict and set(previous) == {"path", "sha256", "season", "policy_path", "policy_sha256"}
            and previous.get("season") == previous_season
            and type(previous.get("policy_path")) is str
            and type(previous.get("path")) is str
            and previous["path"].startswith(archive_prefix),
            "RUNTIME_PREVIOUS_ARCHIVE_INVALID")
    archived_policy_copy = validate_archive_policy_path(previous_season, previous["policy_path"], previous["path"])
    previous_policy = bound_json(root, previous["policy_path"], previous["policy_sha256"])
    if archived_policy_copy:
        # Closing a season must not rewrite its active hash-bound policy. An
        # archive copy may add only the manifest pointer; every other approved
        # rule, period and identity remains identical to that original policy.
        original_policy, _ = read_json(local_path(root, previous_config_path))
        require({k: v for k, v in previous_policy.items() if k != "archive_manifest_path"} ==
                {k: v for k, v in original_policy.items() if k != "archive_manifest_path"},
                "RUNTIME_PREVIOUS_POLICY_CHANGED")
    archive = bound_json(root, previous["path"], previous["sha256"])
    require(previous_policy.get("season") == previous_season
            and previous_policy.get("archive_manifest_path") == previous["path"]
            and archive.get("season") == previous_season
            and archive.get("automation_id") == f"vleague-{previous_season}-regular"
            and archive.get("phase_scope") == "season_through_championship", "RUNTIME_PREVIOUS_ARCHIVE_INVALID")
    previous_end = timestamp(previous_policy.get("update_window", {}).get("ends_at"))
    require(previous_end <= timestamp(archive.get("created_at")) <= timestamp(approval["approved_at"]) <= current_time,
            "RUNTIME_PREVIOUS_SEASON_STILL_ACTIVE")
    policy = bound_json(root, config["policy_path"], config["policy_sha256"])
    context = RuntimeContext(season, season_id, master["spreadsheet_id"], master["sheet_id"], master["sheet_name"],
                             config["policy_path"], config["policy_sha256"], previous["policy_path"], previous["policy_sha256"],
                             previous["path"], previous["sha256"], pointer["runtime_sha256"])
    validate_policy_scope(policy, context)
    validate_policy_window(policy, previous_policy, season)
    return context


CONTEXT = load_runtime(Path(__file__).resolve().parents[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    context = load_runtime(args.root)
    policy, _ = read_json(local_path(args.root, context.policy_path))
    print(json.dumps({"season": context.season, "season_id": context.season_id,
                      "match_prefix": context.match_prefix, "data_paths": context.data_paths,
                      "state_path": context.state_path, "policy_path": context.policy_path,
                      "competition_ids": context.competition_ids, "legacy": context.legacy,
                      "starts_at": policy["update_window"]["starts_at"], "ends_at": policy["update_window"]["ends_at"]}))


if __name__ == "__main__":
    main()
