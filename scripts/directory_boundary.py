"""Inventory legacy readers. Block new literal references and byte-identical copies."""
import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'a3ae050c5ff452f3395e7c7b6883baeb37c42b57'
MASTER = re.compile(rb'player_master(?:_[a-z0-9_]+)?\.json|school_v2/meta\.json|player_id_links_v1\.json|(?<![a-z_])(?:players|growth_history)\.json', re.I)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def scan(revision):
    tree = {}
    for raw in git('ls-tree','-rz',revision).split(b'\0'):
        if not raw:
            continue
        info, name = raw.split(b'\t',1)
        tree[name.decode()] = info.split()[2]
    files = {k for k in tree if k.startswith(('data/master/player_master','data/master/school_v2/'))
             or k in ('players.json','growth_history.json','data/national/player_id_links_v1.json')}
    readers = set()
    for key in tree:
        if key.endswith('.html') or (key.startswith('assets/js/') and key.endswith(('.js','.mjs'))):
            for ref in MASTER.findall(git('show', revision+':'+key)):
                readers.add((key,ref.lower()))
    return tree, files, readers


def violations(before, after):
    old, known, allowed = before
    tree, files, readers = after
    digests = {old[k] for k in known} | {tree[k] for k in files}
    copies = {k for k in tree if k not in known and tree[k] in digests}
    return copies | (files-known), readers-allowed


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cutover',action='store_true')
    args = parser.parse_args()
    current = scan('HEAD')
    copies, added = violations(scan(BASE),current)
    print('Legacy files:',len(current[1]),'reader files:',len({k for k,_ in current[2]}))
    print('New files or copies:',len(copies),'new reader links:',len(added))
    if args.cutover:
        for name in sorted(current[1] | {k for k,_ in current[2]}):
            print(name)
    raise SystemExit(int(bool(copies or added or (args.cutover and (current[1] or current[2])))))
