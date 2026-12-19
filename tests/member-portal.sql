-- Test runner substitutes isolated account tables before executing the migration.
do $test$
declare
 a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); c uuid:=gen_random_uuid();
 ask jsonb:='{"action":"submit","category":"score","subject":"QA","body":"score update"}';
 answer jsonb;
begin
 insert into kvl_admin_private.admin_accounts values(a,true);
 insert into kvl_portal.players(id,name,team,position,height,nationality,domestic_reviewed) values ('1','A','T','OH',190,'KOR',true),('2','B','T','OH',190,'USA',false),('3','C','T','OH',190,null,false),('4','D','T','OH',190,'KOR',false);
 assert kvl_portal.handle(null,'{"action":"players"}')='"login"';
 assert kvl_portal.handle(b,'{"action":"join"}')='"denied"';
 assert kvl_portal.handle(b,'{"action":"join"}',true)='{"admin":false}';
 assert kvl_portal.handle(c,'{"action":"join"}',true)='{"admin":false}';
 assert jsonb_array_length(kvl_portal.handle(b,'{"action":"players","admin":true}')->'items')=1;
 assert jsonb_array_length(kvl_portal.handle(a,'{"action":"players"}')->'items')=4;
 insert into kvl_portal.players values ('5','E','V','OH',192,'USA',false,true);
 assert jsonb_array_length(kvl_portal.handle(b,'{"action":"players"}')->'items')=2;
 assert kvl_portal.handle(b,'{"action":"players","q":"E"}')->'items'->0->>'id'='5';
 assert kvl_portal.handle(b,'{"action":"players","q":"B"}')->'items'='[]';
 assert kvl_portal.handle(b,ask)->>'id'='1';
 assert kvl_portal.handle(b,ask||'{"body":"SCOREupdate!"}')='"duplicate"';
 assert kvl_portal.handle(b,ask||'{"body":"test2"}')='"wait"';
 assert kvl_portal.handle(c,'{"action":"list"}')->'items'='[]';
 assert kvl_portal.handle(b,'{"action":"inbox"}')='"denied"';
 assert kvl_portal.handle(c,'{"action":"manage","id":1}')='"denied"';
 assert kvl_portal.handle(a,'{"action":"manage","id":1,"state":"done","reply":"ok","memo":"private","block":"7"}')->>'ok'='true';
 answer:=kvl_portal.handle(b,'{"action":"list"}')->'items'->0;
 assert answer->>'reply'='ok' and answer->>'memo' is null and answer->>'author' is null;
 assert kvl_portal.handle(b,ask)='"blocked"';
 perform kvl_portal.handle(a,'{"action":"manage","id":1,"state":"done","block":"lift"}');
 assert kvl_portal.handle(b,ask)='"duplicate"';
 insert into kvl_portal.tickets(owner_id,category,subject,body) values (b,'bug','a','second'),(b,'bug','b','third');
 assert kvl_portal.handle(b,ask||'{"body":"fourth"}')='"daily"';
 update kvl_members_private.member_accounts set status='suspended' where user_id=b;
 assert kvl_portal.handle(b,'{"action":"join"}',true)='"denied"';
 assert kvl_portal.handle(b,'{"action":"players"}')='"denied"';
end $test$;
select 'passed' as portal_checks;
