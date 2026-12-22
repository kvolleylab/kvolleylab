"""Construct a read-only PostgreSQL test with synthetic accounts, using the exact release query."""
from pathlib import Path
root = Path(__file__).resolve().parents[1]
query = (root/'supabase/migrations/20261223011000_private_player_directory.sql').read_text().split('$lookup$')[1]
for table, fixture in [('kvl_admin_private.admin_accounts', 'admins'),
                       ('kvl_members_private.member_accounts', 'members'),
                       ('kvl_directory_private.players', 'players')]:
    assert query.count(table) == 1
    query = query.replace(table, fixture)
assert 'kvl_' not in query
print((root/'tests/player_directory_roles.sql').read_text().replace('__LOOKUP__',query))
