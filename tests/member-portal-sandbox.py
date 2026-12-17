from pathlib import Path
from uuid import uuid4
schema='qa_'+uuid4().hex
migration=Path('supabase/migrations/20261218000100_member_portal.sql').read_text()
tests=Path('tests/member-portal.sql').read_text()
sql=migration.replace('references auth.users(id) on delete cascade','').replace('references auth.users on delete set null','')
sql=sql.replace('create schema kvl_portal;', '''create schema kvl_portal;
create table kvl_portal.admin_accounts(user_id uuid primary key, active boolean);
create table kvl_portal.member_accounts(user_id uuid primary key, active boolean, status text);''')
print('begin; set local plpgsql.check_asserts=on;')
print((sql+tests).replace('kvl_members_private','kvl_portal').replace('kvl_admin_private','kvl_portal').replace('kvl_portal',schema))
print('rollback;')
