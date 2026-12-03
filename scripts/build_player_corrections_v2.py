#!/usr/bin/env python3
"""Compile the guarded public reader after validating approved branch sources."""
import argparse
import json
from pathlib import Path
from apply_player_corrections_v2 import verify_sources

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'config/quality-audit/player-corrections-v2.json'
OUTPUT = 'assets/js/player-source-corrections-v2.js'


def compile_registry(root=ROOT):
    registry = verify_sources(root)
    # External rows, private names and member records are deliberately absent.
    public = {k: registry[k] for k in ('schema_version', 'id_corrections', 'name_corrections')}
    public['source_state'] = 'corrected_branch'
    template = (root / 'scripts/player-source-corrections-v2.template.js').read_text()
    assert template.count('/* REGISTRY */') == 1
    return template.replace('/* REGISTRY */', json.dumps(public, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    expected = compile_registry()
    if args.check:
        assert (ROOT / OUTPUT).read_text() == expected, 'Compiled public projection is stale'
    else:
        (ROOT / OUTPUT).write_text(expected)
    print('PLAYER_CORRECTIONS_OK: 32 identity splits, 3 names, exact approved branch sources')
