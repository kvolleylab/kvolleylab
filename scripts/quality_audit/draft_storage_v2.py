"""V2 release check. Keep independent administrator review separate from Git.

There is no approved production observation yet. A future reviewed record must
pin the exact private evidence, actor/auth verification and public UI replay.
Never consume a user-supplied approval flag, environment override or PR fixture.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from .core import check

SCOPE = 'draft:live-admin-storage'
# Populate only after independent inspection of the exact operator capture,
# first change and six live readbacks. This is NOT set by --compare.
REVIEWED_OBSERVATION_SHA256 = None
REVIEW_RECORD = 'config/quality-audit/draft-storage-observation-v2.json'


def _reviewed(root, change):
    if REVIEWED_OBSERVATION_SHA256 is None:
        return False
    record = root / REVIEW_RECORD
    if record.is_symlink() or record.resolve() != record or record.stat().st_size > 4096:
        return False
    raw = record.read_bytes()
    if sha256(raw).hexdigest() != REVIEWED_OBSERVATION_SHA256:
        return False
    approved = json.loads(raw)
    if set(approved) != {'change', 'ui_sha256', 'public_sha256', 'review'}:
        return False
    hashes = [approved['ui_sha256'], approved['public_sha256']]
    return (approved['review'] == 'INDEPENDENT_AUTHENTICATED_SAVE_AND_LIVE_READBACK' and
            all(re.fullmatch('[0-9a-f]{64}', value) for value in hashes) and
            hashes[0] != hashes[1] and approved['change'] == change)


def draft_storage_check(root, *, live=False):
    if not live:
        return check(SCOPE, 'NOT RUN', note='운영 저장 검수는 실제 운영 증거가 필요함')
    root = Path(root).resolve()
    try:
        # Only a local checkout of the explicit operational ref is used here.
        # No inherited Google credentials or private-source configuration.
        proc = subprocess.run(['node', 'scripts/quality_audit/draft_storage_v2.mjs', '--stage'],
                              cwd=root, env={'PATH': os.environ.get('PATH', '')},
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, timeout=35)
        change = json.loads(proc.stdout)
        if change == {'status': 'WAITING'}:
            return check(SCOPE, 'NOT RUN', note='기준 이후 실제 수정 증거 대기')
        if (set(change) != {'status', 'division', 'before', 'after', 'commit', 'oldBlob', 'blob', 'model'}
                or change.pop('status') != 'NEEDS_UI' or change['division'] not in ('M', 'W')
                or any(type(change[k]) is not int for k in ('before', 'after'))
                or change['before'] < 0 or change['after'] != change['before'] + 1
                or any(not re.fullmatch('[0-9a-f]{40}', change[k]) for k in ('commit', 'oldBlob', 'blob'))
                or change['oldBlob'] == change['blob'] or not re.fullmatch('[0-9a-f]{64}', change['model'])):
            raise ValueError('Invalid history summary')
        reviewed = _reviewed(root, change)
        result = check(SCOPE, 'PASS' if reviewed else 'NOT VERIFIED', count=1,
                       note=('인증 저장 및 운영 재조회 검수본과 변경 이력 일치' if reviewed else
                             '변경 이력 감지. 인증된 관리자 화면 저장과 운영 재조회 증거 검수 필요'))
        result['evidence'] = {k: change[k] for k in ('division', 'before', 'after', 'commit')}
        if reviewed:
            result['evidence']['review_sha256'] = REVIEWED_OBSERVATION_SHA256
        return result
    except (OSError, TypeError, ValueError, KeyError, subprocess.SubprocessError):
        return check(SCOPE, 'NOT VERIFIED', note='운영 이력 또는 검수 근거를 확인할 수 없음')
