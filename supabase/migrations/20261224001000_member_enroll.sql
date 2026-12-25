-- Invoked only by member-enroll after Auth has verified the bearer token.
create or replace function kvl_members_private.enroll_email(
  actor uuid, opened_at timestamptz
) returns boolean
language plpgsql security invoker set search_path = ''
as $$
begin
  if opened_at is null or opened_at > now() then return false; end if;
  perform 1 from auth.users u
    where u.id = actor and u.created_at >= opened_at
      and u.email is not null and u.email <> ''
      and u.confirmation_sent_at is not null
      and u.email_confirmed_at >= u.confirmation_sent_at
      and u.raw_app_meta_data->>'provider' = 'email'
      and u.is_anonymous is false and u.deleted_at is null
      and (u.banned_until is null or u.banned_until <= now())
    for update;
  if not found or exists (
    select from kvl_admin_private.admin_accounts where user_id = actor
  ) then return false; end if;

  insert into kvl_members_private.member_accounts (user_id, active, status)
    values (actor, true, 'active') on conflict (user_id) do nothing;
  return exists (
    select from kvl_members_private.member_accounts
    where user_id = actor and active and status = 'active'
  );
end;
$$;
revoke all on function kvl_members_private.enroll_email(uuid,timestamptz)
  from public, anon, authenticated;
