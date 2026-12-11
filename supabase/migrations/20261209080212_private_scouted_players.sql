create table kvl_admin_private.scouted_players (
  user_id uuid not null references auth.users(id) on delete cascade,
  id uuid not null,
  profile jsonb not null check (jsonb_typeof(profile) = 'object'),
  vb_key text,
  roster_key text,
  first_club text not null default '',
  first_season text not null default '',
  revision integer not null default 1 check (revision > 0),
  created_at timestamptz not null default now(),
  primary key (user_id, id),
  unique (user_id, vb_key),
  unique (user_id, roster_key)
);
alter table kvl_admin_private.scouted_players enable row level security;
revoke all on kvl_admin_private.scouted_players from public, anon, authenticated;
