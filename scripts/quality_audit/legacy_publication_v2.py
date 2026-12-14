"""Reuse an existing exact-file publication review without changing source rows.

This is a privacy/publication classification adapter, not a new approval and not
proof that every underlying sporting fact is verified. Eligibility is limited to the frozen legacy snapshot and
the separately reviewed roster projections and national identity links, plus the approved university snapshot. New approvals require an explicit reviewed
contract revision, even if the public manifest has already been updated.
Explicit nonpublic or unverified fields still require the full security scan.
"""
from datetime import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
import re


MANIFEST_PATH = 'scripts/quality_audit/public-review-manifest.json'


# This is the reviewed legacy snapshot, not a list generated during an audit.
# Reuse is limited to these ten exact files (731 legacy objects) and their exact
# approval metadata and evidence bytes. New files, source/approval changes,
# evidence edits and updated data require a separate review and an explicit
# contract revision; updating the public manifest alone grants no classification.
_CONTRACT_FIELDS = ('sha256', 'access_level', 'record_status', 'source_ids',
                    'verified_at', 'evidence')
FROZEN_REVIEW_CONTRACT = {
    "data/drafts/2026-27/men.json": {
        "sha256": "302dab6456a78099f9678ee76ab4564fa867b9f05e9c3af3436e9865b571370f",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KOVO-2026-27-M-157978",
            "KOVO-2026-27-W-157977",
            "KOVO-2026-27-M-FINAL",
            "KOVO-2026-27-W-FINAL",
            "USER-RECORD-20261028-M-f70d5fd59e34"
        ],
        "verified_at": "2026-10-30",
        "evidence": "docs/validation/draft-women-20261030.md",
        "evidence_sha256": "15ef48a795c42710de8b5ab6e5382b6c54903f4d2123f586eb782899288c46c0",
        "legacy_object_count": 42
    },
    "data/drafts/2026-27/women.json": {
        "sha256": "448554cc37ea1021567d32b366427e9b87bc4b22e978cb81ceae2d335797c2ce",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KOVO-2026-27-M-157978",
            "KOVO-2026-27-W-157977",
            "KOVO-2026-27-M-FINAL",
            "KOVO-2026-27-W-FINAL",
            "USER-RECORD-20261028-M-f70d5fd59e34",
            "USER-CONFIRMATION-20261030-W-LOTTERY",
            "USER-VIDEO-RECORD-20261030-W-e7e750c1cad8"
        ],
        "verified_at": "2026-10-30",
        "evidence": "docs/validation/draft-women-draws-20261030.md",
        "evidence_sha256": "148b80880a2f986ee65c3ff88f78ffcd95e6f6fe398ee3996a0d9e69b4bfb29f",
        "legacy_object_count": 34
    },
    "data/player-updates/pilot.json": {
        "sha256": "1c5216a1e7d535c6b9550e0a8f3c642d4026e40a2e5cafa5c4a233d306a0465d",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-SRC-KOVO-NOTICE-157018",
            "KVL-VLEAGUE-2026-27-M-PLAYER-MASTER"
        ],
        "verified_at": "2026-11-02T21:26:17+09:00",
        "evidence": "docs/validation/player-master-access-20261102.md",
        "evidence_sha256": "10fd66a55eae6b5c53ac6a9856c3e0acd9890b025818fe8bbd9a75e8731bc343",
        "legacy_object_count": 1
    },
    "data/player-updates/pilot_verification.json": {
        "sha256": "699363f80d3e380d9c180eec35e05b5fe9fbeaa4fb3078611c988b398275a5a4",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-SRC-KOVO-NOTICE-157018",
            "KVL-VLEAGUE-2026-27-M-PLAYER-MASTER"
        ],
        "verified_at": "2026-11-02T18:40:47+09:00",
        "evidence": "docs/validation/player-master-pilot-20261102.md",
        "evidence_sha256": "6d6f68bdd1a102053c16cd87e1a20fdc04159fff71c5ece677c9ce8eb9347594",
        "legacy_object_count": 1
    },
    "data/player-updates/current_value_pilot.json": {
        "sha256": "8937e89ede374c7010b77e4efe0395f367fe18246058886ae863e62d27a3a5cc",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-OPERATING-MASTER-v18",
            "KVL-SRC-KOVO-NOTICE-157018",
            "KOVO-PLAYER-0001550",
            "KOVO-TEAM-1009-CURRENT",
            "KVL-VLEAGUE-2026-27-M-PLAYER-MASTER"
        ],
        "verified_at": "2026-11-03T01:04:46+09:00",
        "evidence": "docs/validation/player-current-value-20261103.md",
        "evidence_sha256": "4dd902085bbcebf797ab484f8551cafc583afeb29d1efcc53719d66301ebddcc",
        "legacy_object_count": 1
    },
    "data/player-updates/current_value_verification.json": {
        "sha256": "db00e41fa7c3212c3eb8b98f077f406cf643fe6a3f685d5b096bdc68ba74a8e9",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-OPERATING-MASTER-v18",
            "KVL-SRC-KOVO-NOTICE-157018",
            "KOVO-PLAYER-0001550",
            "KOVO-TEAM-1009-CURRENT",
            "KVL-VLEAGUE-2026-27-M-PLAYER-MASTER"
        ],
        "verified_at": "2026-11-03T01:04:46+09:00",
        "evidence": "docs/validation/player-current-value-20261103.md",
        "evidence_sha256": "4dd902085bbcebf797ab484f8551cafc583afeb29d1efcc53719d66301ebddcc",
        "legacy_object_count": 3
    },
    "data/kovo/official-notices/2026-27/draft_registration_bridge.json": {
        "sha256": "00174e9b007701e6aed2a09ec9ba2e63a9b6584551c5911d610a12513a78e84b",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KOVO-2026-27-M-FINAL",
            "KOVO-2026-27-W-FINAL",
            "KVL-SRC-KOVO-NOTICE-158324",
            "KVL-SRC-KOVO-NOTICE-158325",
            "KVL-SRC-KOVO-NOTICE-158326",
            "KVL-SRC-KOVO-NOTICE-158327",
            "KVL-SRC-KOVO-NOTICE-158491",
            "KVL-SRC-KOVO-NOTICE-158548",
            "KVL-SRC-KOVO-NOTICE-158550",
            "KVL-SRC-KOVO-NOTICE-158552",
            "KVL-SRC-KOVO-NOTICE-158701",
            "KVL-SRC-KOVO-NOTICE-158722",
            "KVL-SRC-KOVO-NOTICE-158805",
            "KVL-SRC-KOVO-NOTICE-158806",
            "KVL-SRC-KOVO-NOTICE-158821",
            "KVL-SRC-KOVO-NOTICE-159206",
            "KVL-SRC-KOVO-NOTICE-159300"
        ],
        "verified_at": "2026-11-15T00:01:29.475949Z",
        "evidence": "docs/validation/vleague-roster-profile-v2-20261118.md",
        "evidence_sha256": "e5db32a6fba0b853aec52c31118413b61c6de2dc7e2982ff07a02b18bba5e21d",
        "legacy_object_count": 60
    },
    # 2026-12-14 owner review: same 284 players, exact #464 results revision only.
    "data/competitions/vnl-men-2026/data.json": {
        "sha256": "94ae2407656360ed48e7d71f9ea144765b634282f375541b3b9d24877a998f18",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "USER-REQUEST-INTERNATIONAL-ROSTER-20261123",
            "KVL-COMP-000001",
            "DRIVE-1SLPvMniXM3W2ivwSliNbrW59lhsvwppC",
            "DRIVE-1W3JP9qKtdN3qIQf6ImJyZDxF1Dh4ydin",
            "DRIVE-1R_mM1Amnm0CjYezYvcobn8a3HIiDQVie",
            "KVL-AVC-M-CONTINENTAL-2026",
            "KVL-ASIAN-GAMES-M-2026",
            "https://volleybox.net/mohsen-delavari-p222609",
            "VOLLEYBOX-DIRECT-PROFILES-BATCH1-20261123",
            "https://volleybox.net/julio-cesar-cardenas-p25001",
            "https://volleybox.net/pablo-kukartsev-p5137",
            "VOLLEYBOX-PABLO-KUKARTSEV-DIRECT-20261124",
            "VBW-VNL-2026-M-26460",
            "VBW-VNL-2026-M-26473",
            "VBW-VNL-2026-OFFICIAL-ARCHIVE-28b78d02"
        ],
        "verified_at": "2026-12-09",
        "evidence": "docs/validation/vnl-source-replay-20261209.md",
        "evidence_sha256": "8306e690c8ccad0b1e0ee11d67531e344782c850005c786e88eb14c26a917f39",
        "legacy_object_count": 284
    },
    "data/team-rosters/v-league/profile-enrichment-2026-27-v1.json": {
        "sha256": "2a4e3bb309fc24e521376d88a202d909f0d3b8e7e4950bdfca0c411fc95e15b6",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-SRC-VLEAGUE-2026-27-ROSTER-20261028",
            "KOVO-2026-27-M-FINAL",
            "KOVO-2026-27-W-FINAL",
            "2024-2025_Mediaguidebook_0.all.pdf",
            "2025-2026_Mediaguidebook_0.all.pdf",
            "https://www.kbstarsvc.co.kr/player/player_profile.asp?pno=170",
            "https://www.kbstarsvc.co.kr/player/player_profile.asp?pno=171",
            "https://www.kbstarsvc.co.kr/player/player_profile.asp?pno=172",
            "https://www.kbstarsvc.co.kr/player/player_profile.asp?pno=173",
            "https://www.kepco.co.kr/sports/volley/team/playerList.do",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=172",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=149",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=178",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=162",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=170",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=188",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=198",
            "https://m.pinkspiders.co.kr/team/player_view.php?idx=169"
        ],
        "verified_at": "2026-11-26",
        "evidence": "docs/validation/vleague-player-profile-enrichment-v1-20261126.json",
        "evidence_sha256": "752020db043f097da0e0b5e27422a1f512ef6d97c9202af46714d7fdb69fbb28",
        "legacy_object_count": 188
    },
    "data/draft-applicants/2026-27/player-links.json": {
        "sha256": "55cf2901eb763dba3b4545c4016ef9972cf845d06df98f81627a8e90ca883c10",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KOVO-2026-27-M-157978",
            "KOVO-2026-27-W-157977"
        ],
        "verified_at": "2026-10-24",
        "evidence": "docs/quality-audit/V2_EVIDENCE_RECOVERY_20261201.md",
        "evidence_sha256": "39212053e3d7c716c4d18f6b5cf777cfdb0634c32827bc89ea8906c789b59db2",
        "legacy_object_count": 117
    }
}


# Exact reviewed projections; the historical files with salary or notes are ineligible.
ROSTER_PROJECTION_REVIEW = {
    "data/competitions/asian-games-women-2026/rosters.json": {
        "sha256": "d125b4cf01bef6702918bbbef2ff8008d961a2b4df199d2547ce0f7c35430a56",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "AICHI-NAGOYA-2026-VVO-RBK-v1-C33-W",
            "JVA-2026-ASIAN-GAMES-WOMEN",
            "KVL-AGW26-ROSTER-MASTER"
        ],
        "verified_at": "2026-12-09",
        "evidence": "docs/quality-audit/ROSTER_PUBLIC_FIELDS_20261209.md",
        "evidence_sha256": "da2b1c2bc43cbf117652f1fcfa7da797ff98989fd76d2c16ce94de850d08690a",
        "legacy_object_count": 168
    },
    "data/vnl/v25_argentina_belgium.json": {
        "sha256": "58648258a6baa3c5340930892f23a718dc39cdaaf165630afa7520a58753418c",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-2026-VNL-v25-ARCHIVE",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8599",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8600"
        ],
        "verified_at": "2026-12-09",
        "evidence": "docs/quality-audit/ROSTER_PUBLIC_FIELDS_20261209.md",
        "evidence_sha256": "da2b1c2bc43cbf117652f1fcfa7da797ff98989fd76d2c16ce94de850d08690a",
        "legacy_object_count": 34
    },
    "data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json": {
        "sha256": "2047dade0c80fca8d55c0c9b2d348c27aec64a6f14677174abe85e59f5f08247",
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-2026-VNL-v25-ARCHIVE",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8616",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8608",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8612",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8607",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8613",
            "VOLLEYBALLWORLD-VNL-2026-TEAM-8614"
        ],
        "verified_at": "2026-12-09",
        "evidence": "docs/quality-audit/ROSTER_PUBLIC_FIELDS_20261209.md",
        "evidence_sha256": "da2b1c2bc43cbf117652f1fcfa7da797ff98989fd76d2c16ce94de850d08690a",
        "legacy_object_count": 99
    }
}


# Owner-approved 2026-12-13. Only this version of the three-field link table.
NATIONAL_LINK_REVIEW = {
    "data/national/player_id_links_v1.json": {
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-NATIONAL-PLAYER-ID-MATCH-V117"
        ],
        "verified_at": "2026-12-13",
        "sha256": "716d6fcd2e5cc9b9916a922a657d0fa9560b60f7b456b724da7f19761a3ec8e3",
        "evidence": "docs/quality-audit/NATIONAL_LINKS_REVIEW_20261213.md",
        "evidence_sha256": "cf8634d1b443df17662d605e77705cb12661b1c81c9f1f735f7c3c8ab5e69d47",
        "legacy_object_count": 158
    }
}


# Only the reviewed 2026 university master, never team rosters or derived files.
UNIVERSITY_REVIEW = {
    "data/master/player_master_229_v2.json": {
        "access_level": "PUBLIC",
        "record_status": "VERIFIED",
        "source_ids": [
            "KVL-OWNER-CONFIRMED-IDENTITY-20261203",
            "KVL-BRANCH-SOURCE-CORRECTION-35-20261203",
            "KVL-UNIVERSITY-ROSTER-V7-2026",
            "KVL-COMMON-IDENTITY-229-20261215",
            "KVL-OWNER-PUBLIC-UNIVERSITY-229-20261215"
        ],
        "verified_at": "2026-12-15",
        "sha256": "9475d8c02e22b8a7988629a480d5d125f1506082801d5ac0fd40bef671284ac2",
        "evidence": "docs/quality-audit/UNIVERSITY_EVIDENCE_20261215.md",
        "review_note": "소유자가 승인한 현재 남자 대학 마스터 229명에 한정한다. 이름 정정 8건 및 체중 1건 공란 유지. 다른 파일·후속 버전·운영 배포 제외.",
        "evidence_sha256": "2791179bb189205583fe80400433d8f610db21a69c1e73b9636d0c2fd3713ede",
        "legacy_object_count": 229
    }
}


def _file(root, relative):
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ValueError('Invalid review path')
    parts = PurePosixPath(relative)
    if parts.is_absolute() or any(part in ('.', '..') for part in relative.split('/')):
        raise ValueError('Invalid review path')
    path = root / relative
    if any((root / Path(*parts.parts[:i])).is_symlink() for i in range(1, len(parts.parts) + 1)):
        raise ValueError('Symlink in review path')
    resolved = path.resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError('Review file unavailable')
    return resolved


def load_existing_reviews(root):
    """Malformed/missing review metadata grants no file-level classification."""
    root = Path(root).resolve()
    try:
        payload = json.loads(_file(root, MANIFEST_PATH).read_text(encoding='utf-8'))
        if type(payload.get('schema_version')) is not int or payload['schema_version'] != 1:
            return {}
        return payload['files'] if isinstance(payload.get('files'), dict) else {}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def has_existing_file_review(root, relative, reviews):
    """Accept only exact bytes tied to an existing PUBLIC/VERIFIED review.

    No guessed source, inherited directory permission, changed file hash, missing
    evidence document, or explicit pending review can grant classification.
    """
    root = Path(root).resolve()
    try:
        entry = reviews.get(relative)
        approved = (FROZEN_REVIEW_CONTRACT.get(relative)
                    or ROSTER_PROJECTION_REVIEW.get(relative)
                    or NATIONAL_LINK_REVIEW.get(relative)
                    or UNIVERSITY_REVIEW.get(relative))
        if not isinstance(entry, dict) or not isinstance(approved, dict):
            return False
        if relative in UNIVERSITY_REVIEW:
            expected = {k: v for k, v in approved.items() if k not in ('evidence_sha256', 'legacy_object_count')}
            if entry != expected:
                return False
        # Current metadata cannot approve itself. Bind every grant-bearing field
        # to the reviewed snapshot before checking the live source and evidence.
        selected = {key: entry.get(key) for key in _CONTRACT_FIELDS}
        expected_metadata = {key: approved.get(key) for key in _CONTRACT_FIELDS}
        if json.dumps(selected, sort_keys=True, allow_nan=False) != json.dumps(
                expected_metadata, sort_keys=True, allow_nan=False):
            return False
        if entry.get('access_level') != 'PUBLIC' or entry.get('record_status') != 'VERIFIED':
            return False
        sources = entry.get('source_ids')
        if not isinstance(sources, list) or not sources or any(not isinstance(x, str) or not x.strip() for x in sources):
            return False
        verified_at = entry.get('verified_at')
        if not isinstance(verified_at, str) or not verified_at.strip():
            return False
        datetime.fromisoformat(verified_at.replace('Z', '+00:00'))
        expected = entry.get('sha256')
        if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
            return False
        evidence = entry.get('evidence')
        if not isinstance(evidence, str) or not evidence.startswith(('docs/', 'validation/')):
            return False
        evidence_bytes = _file(root, evidence).read_bytes()
        if (not evidence_bytes.strip()
                or hashlib.sha256(evidence_bytes).hexdigest() != approved.get('evidence_sha256')):
            return False
        return hashlib.sha256(_file(root, relative).read_bytes()).hexdigest() == expected
    except (OSError, ValueError, TypeError, AttributeError):
        return False
