-- Disposable cluster only
do $$
declare
  member_id uuid='00000000-0000-0000-0000-000000000001';
  admin_id uuid='00000000-0000-0000-0000-000000000002';
  principal text;
begin
  foreach principal in array array['anon','authenticated','service_role'] loop
    assert not has_table_privilege(principal,'kvl_directory_private.resources','select');
    assert not has_function_privilege(principal,'kvl_directory_private.read_resource(uuid,text)','execute');
    assert not has_function_privilege(principal,'kvl_directory_private.refresh_resources(jsonb,text,boolean)','execute');
  end loop;
  update kvl_members_private.member_accounts set status='active',active=true where user_id=member_id;
  update kvl_admin_private.admin_accounts set active=true where user_id=admin_id;
  assert (select count(*) from kvl_directory_private.resources)=63;
  assert (select count(*) from kvl_directory_private.resources where admin_only)=31;
  assert not exists(select from kvl_directory_private.resources r
    cross join lateral kvl_directory_private.read_resource(member_id,r.key) result
    );
  assert exists(select from kvl_directory_private.read_resource(admin_id,'draft-list-details'));
  assert exists(select from kvl_directory_private.read_resource(admin_id,'vnl-men-data'));
  assert not exists(select from kvl_directory_private.read_resource(member_id,'world'));
  assert not exists(select from kvl_directory_private.read_resource(member_id,'timeline-all'));
  assert (select strpos(value::text,'KVL-I-') from kvl_directory_private.read_resource(admin_id,'timeline'))>0;
  assert (select jsonb_array_length(value) from kvl_directory_private.read_resource(admin_id,'international'))=221;
  update kvl_members_private.member_accounts set status='suspended' where user_id=member_id;
  update kvl_admin_private.admin_accounts set active=false where user_id=admin_id;
  assert not exists(select from kvl_directory_private.read_resource(member_id,'university'));
  assert not exists(select from kvl_directory_private.read_resource(admin_id,'international'));
end $$;
