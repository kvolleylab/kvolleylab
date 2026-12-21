"""Read a private KUSF workbook offline. Emit aggregate counts only."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MASTER = '8319e81eb6b79ce59537dd4ba8064bcea41637faccf34f843d70439848c5e181'


def read(path):
    return json.loads((ROOT / path).read_bytes())


def require(ok):
    if not ok:
        raise ValueError('Review required')


def review(path):
    import openpyxl
    with path.open('rb') as handle:
        raw = handle.read(2_000_001)
    require(sha256(raw).hexdigest() == MASTER)
    book = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        rows = list(book['팸플릿명단입력'].values)[4:]
    finally:
        book.close()
    approved = {(p['player_id'], p['before'], p['after']) for p in
                read('docs/validation/player-identity-20261024/approved.json')['corrections']}
    approved.update({('KVL-P-000010', '박건빈', '박경빈'), ('KVL-P-000165', '신주우', '신준우')})
    report = {}
    for gender, label, total, changes in [('men', '남대부', 229, 4), ('women', '여대부', 75, 1)]:
        roster = read(f'data/competitions/university-league-{gender}-2026/rosters.json')
        players = [p for team in roster.values() for p in team['players']]
        remaining = {p['playerId']: p for p in players}
        require(len(remaining) == len(players) == total)
        corrected = 0
        for row in rows:
            if row[7] != label:
                continue
            player = remaining.pop(row[2])
            require(row[21] == '확정' and player['name'] == player['en'])
            require((row[6], row[8], str(row[11])[:10], row[13], row[15]) ==
                    (player['club']['name'], player['number'], player['dob'],
                     player['position'], player['heightCm']))
            if row[10] != player['name']:
                require((row[2], row[10], player['name']) in approved)
                corrected += 1
        require(not remaining and corrected == changes)
        report[gender] = dict(rows=total, reviewed_names=corrected)
    return report


if __name__ == '__main__':
    try:
        print(json.dumps(review(Path(sys.argv[1]))))
    except Exception as exc:
        raise SystemExit('Review incomplete: ' + type(exc).__name__) from None
