// Called after the workspace has verified the session and active admin account.
const limits = { name:120, en:120, club:160, league:100, country:80, nationality:80, season:24,
  position:24, number:12, dob:10, height:4, gender:1, vb:360, video:1000, memo:6000, linked_id:12 };
const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;
/** @returns {[number, Record<string,unknown>]} */
const error = (status,message) => [status,{ok:false,error:message}];

export function readProfile(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const p = {};
  for (const [key,max] of Object.entries(limits)) {
    const value = raw[key] ?? '';
    if (typeof value !== 'string' || value.trim().length > max) return null;
    p[key] = value.trim();
  }
  let vbKey = '';
  if (p.vb) {
    const match = p.vb.match(/^https:\/\/(?:(women|www)\.)?volleybox\.net\/(?:[a-z]{2}\/)?([\w-]+)-p([1-9]\d*)\/?(?:[?#][^\s]*)?$/i);
    if (!match) return null;
    const women = match[1]?.toLowerCase() === 'women';
    vbKey = (women?'women:':'men:') + match[3];
    p.vb = 'https://' + (women?'women.':'') + 'volleybox.net/' + match[2] + '-p' + match[3];
    if (!p.name) p.name = match[2].replace(/-/g,' ');
  }
  if (!p.name || !(vbKey || p.club || p.dob || p.nationality)) return null;
  if (p.linked_id && !/^KVL-P-\d{6}$/.test(p.linked_id)) return null;
  if (p.gender && !['M','W'].includes(p.gender)) return null;
  if (p.dob && !/^\d{4}-\d{2}-\d{2}$/.test(p.dob)) return null;
  if (p.video) {
    try { const u = new URL(p.video); if (u.protocol !== 'https:' || u.username || u.password) return null; }
    catch { return null; }
  }
  return {profile:p,vbKey};
}

/** @returns {Promise<[number, Record<string,unknown>]>} */
export async function scoutingAction(sql,user,body) {
  if (body.action === 'scout_keys') {
    const items=await sql`select id,vb_key,roster_key from kvl_admin_private.scouted_players where user_id=${user}::uuid`;
    return [200,{ok:true,items}];
  }
  if (body.action === 'scout_list') {
    const items = await sql`select id,profile,first_club,first_season,revision,roster_key,vb_key
      from kvl_admin_private.scouted_players where user_id=${user}::uuid order by created_at desc,id`;
    return [200,{ok:true,items}];
  }
  if (body.expected_owner !== user) return error(403,'account_changed');
  if (!uuid.test(body.id || '')) return error(400,'invalid_id');
  if (body.action === 'scout_delete') {
    if (!Number.isSafeInteger(body.revision)) return error(400,'invalid_revision');
    const rows = await sql`delete from kvl_admin_private.scouted_players where user_id=${user}::uuid
      and id=${body.id}::uuid and revision=${body.revision} returning id`;
    return rows.length ? [200,{ok:true}] : error(409,'changed');
  }
  if (!['scout_add','scout_edit'].includes(body.action)) return error(400,'unknown_action');
  const parsed = readProfile(body.profile);
  if (!parsed) return error(400,'invalid_profile');
  const {profile:p,vbKey} = parsed;
  if (body.action === 'scout_edit') {
    if (!Number.isSafeInteger(body.revision)) return error(400,'invalid_revision');
    try {
      const rows = await sql`update kvl_admin_private.scouted_players set profile=${JSON.stringify(p)}::jsonb,
        vb_key=${vbKey||null},revision=revision+1 where user_id=${user}::uuid
        and id=${body.id}::uuid and revision=${body.revision} returning id`;
      return rows.length ? [200,{ok:true,id:rows[0].id}] : error(409,'changed');
    } catch (err) { if (err.code==='23505') return error(409,'duplicate'); throw err; }
  }
  const rosterKey = body.roster_key || '';
  if (typeof rosterKey!=='string' || rosterKey.length>200 || (rosterKey && !/^[a-z0-9:/_-]+$/i.test(rosterKey))) return error(400,'invalid_roster');
  const rows = await sql`insert into kvl_admin_private.scouted_players
    (user_id,id,profile,vb_key,roster_key,first_club,first_season)
    values (${user}::uuid,${body.id}::uuid,${JSON.stringify(p)}::jsonb,${vbKey||null},${rosterKey||null},${p.club},${p.season})
    on conflict do nothing returning id`;
  if (rows.length) return [200,{ok:true,id:rows[0].id,created:true}];
  const existing = await sql`select id from kvl_admin_private.scouted_players where user_id=${user}::uuid
    and (id=${body.id}::uuid or vb_key=${vbKey||null} or roster_key=${rosterKey||null})`;
  return existing.length===1 ? [200,{ok:true,id:existing[0].id,created:false}] : error(409,'changed');
}
