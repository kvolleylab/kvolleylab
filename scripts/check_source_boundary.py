"""Reject reintroduction of retired player inputs. Do not print file contents."""
from pathlib import Path
from hashlib import sha256
import subprocess

ROOT = Path(__file__).resolve().parents[1]
RETIRED = {'data/domestic_entries_seed_univ_inha_2026_v1.json': 'e4350bd1cc08e376b544bc7594d5a247d0c9090ec05223192b521fee21360dc7',
           'data/domestic_players.json': '6583389516d11fb0788e53df53e42a959771a2e98271e1999bc4d01ee17dcb15',
           'data/domestic_sources.json': 'bd4bb68e5b88557fdcf183702874fee117ba32fd6f030ac8858aeab64ca9677e',
           'data/national/national_team_research_1977_1981_identity_audit.json': 'db80b8681f4766fd406d9c05c3f798f3101afb815c1ae26463d0a21c81bc961b',
           'data/player_master_seed_domestic_univ_inha_2026_v1.json': 'ce8fbfe3fe1e30ecd5e7c2908a64353791251eb87701bcc870779cd13b0d4ba8',
           'data/school_master_seed_inha_v1.json': 'c79161ce8a6f5e66d734d4e2c638e22665cc80eba9849331eb81be8d67330665',
           'data/seed/inha_player_id_mapping_v1.json': 'f426574d7bd6dee74b8e9d7cbbed78b18a6c8eccc147ded4bda274b8faf8a427',
           'data/source_master_seed_inha_v1.json': 'ae9cb33e58481b07f7c280ede7a00a32dfa8e8ba6ab53128621111eccc01ca02',
           'data/team_master_seed_inha_v1.json': '67425661f10e812a7b6a55f02bf5dcc1f0279dcc6208ee5562b9f7e80a8158fd',
           'docs/draft-applicants-v1/all-official-applicants.csv': '702e4d4a1d53042cd0ce062135263dcdd26d0bbb708c6b0dd9e44ff186cedf93',
           'docs/draft-applicants-v1/men-official-applicants.csv': '0ccecd7409bddd7707c48ec2d05fd8209c59ab14f6f9aaf132e90a7c2bb9843f',
           'docs/draft-applicants-v1/women-official-applicants.csv': '78cbafc5219bfde1078cef46b0d11ba9052f886e72831636b512b9626b8a25aa'}
DIGESTS = set(RETIRED.values())


def blocked(path, data):
    name = path.lower()
    return (name in RETIRED or name.startswith('private-source/')
            or name.endswith('-official-applicants.csv') or sha256(data).hexdigest() in DIGESTS)


if __name__ == '__main__':
    names = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    count = 0
    for path in filter(None,names):
        f = ROOT / path
        if f.is_symlink() or not f.is_file():
            continue
        if blocked(path, f.read_bytes()):
            count += 1
    print(f"Private source boundary: {count} blocked files")
    raise SystemExit(1 if count else 0)
