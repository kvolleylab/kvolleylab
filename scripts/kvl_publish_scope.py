"""Check the exact Git index before a scheduled data commit. No network or writes."""
import argparse
from pathlib import Path
import subprocess


ROSTERS = {f'data/competitions/v-league-{side}-2026-27/rosters.json' for side in ('men', 'women')}
PILOT = ROSTERS | {'data/player-updates/applied_master_events.json'}
NOTICES = (ROSTERS | {'data/team-rosters/v-league/club-view-2026-27.json'}
           | {'data/kovo/official-notices/2026-27/' + name for name in (
               'index.json', 'registration_rows.csv', 'change_events.csv',
               'roster_projection.json', 'roster_review_queue.json', 'latest_changes.json')}
           | {'data/player-updates/' + name for name in (
               'official_candidates.json', 'reviewed_events.json',
               'news_candidates.json', 'master_change_plan.json')})


def scope(name, root):
    if name == 'notices':
        return NOTICES
    if name == 'player':
        return PILOT
    if name == 'matches':
        if __package__:
            from .kvl_vleague_runtime import load_runtime
        else:
            from kvl_vleague_runtime import load_runtime
        ctx = load_runtime(root)
        return {*ctx.data_paths.values(), ctx.state_path}
    raise ValueError('UNKNOWN_PUBLISHER')


def verify(name, root):
    allowed = {p.encode('utf-8') for p in scope(name, root)}
    # Compare to HEAD, not to the working tree. Treat moves as delete + add.
    raw = subprocess.check_output([
        'git', 'diff', '--cached', '--raw', '-z', '--no-renames',
        '--no-ext-diff', '--no-textconv', '--ignore-submodules=none', 'HEAD', '--'
    ], cwd=root)
    if not raw:
        return 0
    fields = raw.split(b'\0')
    if fields.pop() or len(fields) % 2:
        raise ValueError('INVALID_INDEX_RECORD')
    for meta, path in zip(fields[::2], fields[1::2]):
        old, new, _, _, status = meta.split()
        if (path not in allowed or new != b'100644'
                or (status, old) not in {(b'M', b':100644'), (b'A', b':000000')}):
            raise ValueError('UNEXPECTED_STAGED_OUTPUT')
    return len(fields) // 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('publisher', choices=('matches', 'player', 'notices'))
    args = parser.parse_args()
    try:
        count = verify(args.publisher, Path.cwd())
    except (ValueError, subprocess.CalledProcessError, OSError):
        raise SystemExit('Blocked data commit: check staged output scope') from None
    print(f'{args.publisher}: {count} staged outputs in scope')
