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
RETIRED.update({
    'data/seed/chosun_player_id_mapping_v1.json': '35718e3ab7acb722f4031e79946e2cf5ed7f2c33c69ccd578016e72170289901',
    'data/seed/chungnam_player_id_mapping_v1.json': '1b4fd9baad5919b454ccf01b5d5aacc4f49521116fe1d7cc0adf5b39cb251296',
    'data/seed/gyeongsang_player_id_mapping_v1.json': '7138acc589069ac49ce1a8e6e1d96f9bde50edf3eb09e05233628b12338ef9cf',
    'data/seed/hanyang_player_id_mapping_v1.json': '1e73c2889a3fb8ac3fa562b250a65c2c43050d371b7780efe296c95fa0728b92',
    'data/seed/honam_player_id_mapping_v1.json': '8609377b4234f44ab01e8cf7fee17429978c0344da12ce0a86079f62fb18d2c7',
    'data/seed/hongik_player_id_mapping_v1.json': 'f8d4e66975c00172986768fad538f6ea29924d772b7189689e89b8a95b7cd092',
    'data/seed/joongbu_player_id_mapping_v1.json': '2db1fd89736fb75a4a6ec6b9709a00da4c70b0dae210651b3f4e246b04f4cd19',
    'data/seed/kyonggi_player_id_mapping_v1.json': '7db14e334d913c0bee9c2b3b235cfcd13f1215507fd968614a2b5eec39869ee9',
    'data/seed/kyunghee_player_id_mapping_v1.json': '4553f9eeb94d74a00dc0861b1bf362ece400c3e6ae2ee05a2cbb7490f2327042',
    'data/seed/kyungil_player_id_mapping_v1.json': '506dfe805ddaac64c4486bd2dc4e96a8a31b1aaf2cf1a26ab9a457f55527b049',
    'data/seed/mokpo_player_id_mapping_v1.json': '07a3bad3bea9695ac4ec08816654c7f51d7b852455d2b4e7fb3303114628a040',
    'data/seed/myongji_player_id_mapping_v1.json': '4171a88d650241a3388f41b171a8f87bf6c6529ddfe0d247fdfaebbf3309500c',
    'data/seed/player_master_registration_batch_univ_2026_v1.json': 'c4d1117333c7d80a8ae5c1898f9e54d3a9e2786d714625a9b0039b4323a64845',
    'data/seed/player_master_seed_domestic_univ_chosun_2026_v1.json': 'ed9df56d7dc3ba3f6b68678f453a4d14f813821382430bc26fea0a7be37d99b6',
    'data/seed/player_master_seed_domestic_univ_chungnam_2026_v1.json': '395d92d7ed5f092f29475f65f5e5f27cf1e069e1a37c2dac5d80a7d8cd033bee',
    'data/seed/player_master_seed_domestic_univ_gyeongsang_2026_v1.json': 'eb4e7dbad21711b9f9fe6c691e6c9001b0ee262e97f0fc5ae72a05aa1effe7b9',
    'data/seed/player_master_seed_domestic_univ_hanyang_2026_v1.json': '9a0d610b0b32a6eae13b38c6331b43d2f7f8da329a5403725cfe5280e6e69ac8',
    'data/seed/player_master_seed_domestic_univ_honam_2026_v1.json': '1084125211a3eb92e41611a6d0c9a41776414448a662943783c452e04fbb8dca',
    'data/seed/player_master_seed_domestic_univ_hongik_2026_v1.json': 'c93e4aed7a8a1f7472873280a9a233329882afd3fde5159018b9961572cb9df4',
    'data/seed/player_master_seed_domestic_univ_joongbu_2026_v1.json': 'b903dd4cdb2bd8b1c5609804a8051f8a1183aa049cf3e2ae4bf27c45bb489d32',
    'data/seed/player_master_seed_domestic_univ_kyonggi_2026_v1.json': '68376006e9f2343fa7169aef6ae5056c080ef8dc8c0949a6ae6b9997dcf7de05',
    'data/seed/player_master_seed_domestic_univ_kyunghee_2026_v1.json': '23277ac89c29fc5724c02ded9eefedbbb40d5c73cb4d62dab1749bf59c93c171',
    'data/seed/player_master_seed_domestic_univ_kyungil_2026_v1.json': '5f7f3cff0ef4ffe93b392e8eecb429822d9b1e09e62a5d2b47722f759b37f036',
    'data/seed/player_master_seed_domestic_univ_mokpo_2026_v1.json': '7729df5b27daedd9d0956b9dc70a50c484bd1ddf087f361ef68922ce48c3c724',
    'data/seed/player_master_seed_domestic_univ_myongji_2026_v1.json': '6e88e7f89766d8828b143d287e694518d8065b0d6732b02112ace55cae73c766',
    'data/seed/player_master_seed_domestic_univ_skku_2026_v1.json': '3bbe665e08d222f7b051c75393ee3c4375c7ff065529efc0f1e2bcc7c4e866ff',
    'data/seed/player_master_seed_domestic_univ_woosuk_2026_v1.json': 'e04f3957e5dfaa8ddb99bb26eb21dbe98b1d22cad1e4f39100da845977fcbc8c',
    'data/seed/skku_player_id_mapping_v1.json': 'ac97b40366e7f99e13e67573291da75907a981535ffcdd327e3f923434cc51f1',
    'data/seed/woosuk_player_id_mapping_v1.json': 'be761d16cf770472a64b4228af084ba9897f9db53d2707d37b5d616972d8e2a8',
})
DIGESTS = set(RETIRED.values())


def blocked(path, data):
    name = path.lower()
    return (name in RETIRED or name.startswith('private-source/')
            or name.startswith('data/seed/player_master_seed_domestic_univ_')
            or name.endswith(('_player_id_mapping_v1.json', '-official-applicants.csv')) or sha256(data).hexdigest() in DIGESTS)


if __name__ == '__main__':
    names = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    count = 0
    for path in filter(None,names):
        f = ROOT / path
        if f.is_symlink() or not f.is_file():
            count += int(blocked(path, b''))
            continue
        if blocked(path, f.read_bytes()):
            count += 1
    print(f"Private source boundary: {count} blocked files")
    raise SystemExit(1 if count else 0)
