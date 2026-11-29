// External wake-up + independent public-data watchdog. Never writes match data.
export const REPO = 'kvolleylab/kvolleylab';
export const WORKFLOW = 'vleague-auto-update-v1.yml';
export const START = Date.parse('2026-10-31T00:00:00+09:00');
export const END = Date.parse('2027-04-30T00:00:00+09:00');
const MINUTE = 60000;
const API = `https://api.github.com/repos/${REPO}`;
const SITE = 'https://kvolleylab.com';
const LEGACY_POLICY = Object.freeze({season:'2026-27',start:START,end:END});
const POLICY_PATH = '/config/automation/vleague-active-public.json';
function dailyWindow(now) {
  const kst = new Date(now + 9 * 60 * MINUTE), hour = kst.getUTCHours(), minute = kst.getUTCMinutes();
  return (hour >= 12 && hour < 24) || (hour === 9 && minute >= 17 && minute < 22);
}
export function inWindow(now, policy=LEGACY_POLICY) {
  return now >= policy.start && now < policy.end && dailyWindow(now);
}
export function approvedSeasonPolicy(value) {
  const allowed=['schema_version','active','season','previous_season','starts_at','ends_at','approval_reference'];
  if (!value || typeof value!=='object' || Array.isArray(value) ||
      Object.keys(value).some(k=>!allowed.includes(k)) || value.schema_version!==1 || value.active!==true)
    throw new SchedulerRequestError('SEASON_POLICY','POLICY_INVALID');
  const season=/^(20\d{2})-(\d{2})$/.exec(value.season||'');
  const previous=/^(20\d{2})-(\d{2})$/.exec(value.previous_season||'');
  const validYear=s=>s&&Number(s[2])===(Number(s[1])+1)%100;
  const stamp=s=>typeof s==='string'&&/^20\d{2}-\d{2}-\d{2}T00:00:00\+09:00$/.test(s)&&
    Number.isFinite(Date.parse(s))&&new Date(Date.parse(s)+9*60*MINUTE).toISOString().slice(0,10)===s.slice(0,10);
  if (!validYear(season) || !validYear(previous) || Number(season[1])<=Number(previous[1]) ||
      !stamp(value.starts_at) || !stamp(value.ends_at) ||
      Number(value.starts_at.slice(0,4))!==Number(season[1]) ||
      Number(value.ends_at.slice(0,4))!==Number(season[1])+1 ||
      !/^https:\/\/github\.com\/kvolleylab\/kvolleylab\/actions\/runs\/[1-9]\d*$/.test(value.approval_reference||''))
    throw new SchedulerRequestError('SEASON_POLICY','POLICY_INVALID');
  const start=Date.parse(value.starts_at),end=Date.parse(value.ends_at);
  if (start>=end || end-start>400*24*60*MINUTE) throw new SchedulerRequestError('SEASON_POLICY','POLICY_INVALID');
  return Object.freeze({season:value.season,start,end});
}
async function seasonPolicy(now,fetcher) {
  const manifest=await requestJSON(`${SITE}${POLICY_PATH}?kvlWatch=${Math.floor(now/MINUTE)}`,
    {cache:'no-store'},fetcher,{missingOkay:true});
  // A missing file is the explicit legacy configuration, never a guessed new season.
  return manifest===undefined?LEGACY_POLICY:approvedSeasonPolicy(manifest);
}
export function publisherRun(run) {
  return run.head_branch === 'main' && (run.event === 'schedule' ||
    (run.event === 'workflow_dispatch' && run.display_title === 'V-League live publisher'));
}
export function publicHealth(feeds, now) {
  const day = new Date(now + 9 * 60 * MINUTE).toISOString().slice(0, 10), problems = [];
  for (const [index, feed] of feeds.entries()) {
    if (!Array.isArray(feed?.matches) || feed.matches.length < 126) throw Error('PUBLIC_FEED_INVALID');
    for (const m of feed.matches) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(m.date||'') || m.date > day || m.notRequired === true || !/^\d{2}:\d{2}$/.test(m.time || '') || ['final','cancelled','postponed','not_required'].includes(m.status)) continue;
      const start = Date.parse(`${m.date}T${m.time}:00+09:00`);
      if (now < start) continue;
      const observed = Date.parse(m.status==='live' ? m.liveScore?.observedAt || '' : '');
      // A scheduled fixture has no live observation. Allow 30 minutes from start.
      const baseline = Math.max(start, Number.isFinite(observed) && observed <= now + MINUTE ? observed : start);
      if (now - baseline >= 30 * MINUTE) problems.push({gender:index===0?'men':'women',matchId:m.id,
        reason:m.status==='live'?'LIVE_OBSERVATION_STALE':'STARTED_MATCH_UNOBSERVED',
        observedAt:Number.isFinite(observed)&&observed<=now+MINUTE?new Date(observed).toISOString():null});
    }
  }
  return problems;
}
class SchedulerRequestError extends Error {
  constructor(stage, reason, httpStatus = null) {
    super(reason); this.stage = stage; this.reason = reason; this.httpStatus = httpStatus;
  }
}
export function failureDetails(error) {
  // Never expose raw messages, response bodies, URLs, headers or tokens.
  return error instanceof SchedulerRequestError
    ? {stage:error.stage,reason:error.reason,httpStatus:error.httpStatus}
    : {stage:'SCHEDULER',reason:'INTERNAL_ERROR',httpStatus:null};
}
// Workers rejects redirect:'error' before sending any request. Manual keeps
// credentials at the original endpoint; reject 3xx without following Location.
async function requestJSON(url, options, fetcher, {missingOkay=false}={}) {
  const stage = url.startsWith(API) ? (url.includes('/runs?') ? 'GITHUB_RUNS' :
    url.endsWith('/dispatches') ? 'GITHUB_DISPATCH' : 'GITHUB_NOTIFICATIONS') : url.startsWith(SITE+POLICY_PATH)?'SEASON_POLICY':'PUBLIC_FEED';
  let response;
  try {
    response = await fetcher(url, {...options, redirect:'manual', signal:AbortSignal.timeout(10000)});
  } catch { throw new SchedulerRequestError(stage,'REQUEST_FAILED'); }
  if (missingOkay && response.status===404) return undefined;
  if (!response.ok) throw new SchedulerRequestError(stage,
    response.status >= 300 && response.status < 400 ? 'REDIRECT_REJECTED' : 'HTTP_ERROR',response.status);
  if (response.status === 204) return null;
  try { return await response.json(); }
  catch { throw new SchedulerRequestError(stage,'INVALID_JSON'); }
}
export async function tick(env, storage, now=Date.now(), fetcher=fetch) {
  if (env.KVL_SCHEDULER_APPROVED !== 'true' || !dailyWindow(now)) return {status:'INACTIVE'};
  const policy=await seasonPolicy(now,fetcher);
  if (!inWindow(now,policy)) return {status:'INACTIVE',season:policy.season};
  if (!env.GITHUB_TOKEN) throw new SchedulerRequestError('CONFIG','GITHUB_CREDENTIAL_NOT_CONFIGURED');
  const headers = {Authorization:`Bearer ${env.GITHUB_TOKEN}`,Accept:'application/vnd.github+json',
    'X-GitHub-Api-Version':'2022-11-28','User-Agent':'KVL-VLeague-Scheduler','Content-Type':'application/json'};
  const gh = (path, options={}) => requestJSON(API+path,{...options,headers},fetcher);
  const runs = (await gh(`/actions/workflows/${WORKFLOW}/runs?branch=main&per_page=50`)).workflow_runs;
  if (!Array.isArray(runs)) throw Error('RUN_LIST_INVALID');
  const publishers = runs.filter(publisherRun).sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at));
  let problems = [], feedVerified = false;
  try {
    const feeds = await Promise.all(['men','women'].map(g=>requestJSON(`${SITE}/data/competitions/v-league-${g}-${policy.season}/data.json?kvlWatch=${Math.floor(now/MINUTE)}`,{cache:'no-store'},fetcher)));
    problems = publicHealth(feeds,now); feedVerified = true;
  } catch { problems = [{reason:'PUBLIC_FEED_UNAVAILABLE'}]; }
  const latest = publishers[0];
  if (latest && latest.status === 'completed' && latest.conclusion && !['success','skipped'].includes(latest.conclusion)) problems.push({reason:'PUBLISHER_FAILED',runId:latest.id});
  const lastDispatch = await storage.get('lastDispatch') || 0;
  const lastRun = latest ? Date.parse(latest.created_at) : 0;
  // All publishers share the existing GitHub concurrency key. Do not cancel one
  // in flight; a hung run is an alert, never permission to overlap MASTER writes.
  const kstDay=new Date(now+9*60*MINUTE).toISOString().slice(0,10);
  const windowStart=Date.parse(kstDay+'T12:00:00+09:00');
  if(now>=windowStart&&now-Math.max(lastRun,windowStart)>=30*MINUTE)problems.push({reason:'PUBLISHER_SCHEDULE_GAP'});
  const running = publishers.find(r=>r.status!=='completed');
  if (running && now-Date.parse(running.created_at)>=30*MINUTE) problems.push({reason:'PUBLISHER_STUCK',runId:running.id});
  let dispatched = false;
  if (!running && now-Math.max(lastDispatch,lastRun)>=15*MINUTE) {
    // Write intent first. An ambiguous HTTP timeout waits one interval instead
    // of duplicating an already accepted dispatch. Next tick checks actual runs.
    await storage.put('lastDispatch',now);
    try {
      await gh(`/actions/workflows/${WORKFLOW}/dispatches`,{method:'POST',body:JSON.stringify({ref:'main',inputs:{publish:true,match_only:true}})});
      dispatched=true;
    } catch { problems.push({reason:'DISPATCH_NOT_CONFIRMED'}); }
  }
  let previous = await storage.get('incident'),pending=await storage.get('pendingIncident');
  // A verified season transition must not inherit suppression from an old incident.
  if (previous && (previous.season||LEGACY_POLICY.season)!==policy.season) {
    await storage.put('incident',{...previous,open:false,closedReason:'SEASON_CHANGED'});previous=null;
  }
  if (pending && (pending.season||LEGACY_POLICY.season)!==policy.season) {
    await storage.delete('pendingIncident');pending=null;
  }
  // Public-data deadlines already include the 30-minute grace period. Other
  // failures get another natural tick before an operator notification.
  const deadlineProblems=new Set(['LIVE_OBSERVATION_STALE','STARTED_MATCH_UNOBSERVED',
    'PUBLISHER_SCHEDULE_GAP','PUBLISHER_STUCK']);
  const immediate=problems.some(p=>deadlineProblems.has(p.reason));
  let transient=await storage.get('transientFailure');
  if (problems.length && !immediate) {
    const key=policy.season+'|'+problems.map(p=>p.reason).sort().join('|');
    transient={key,count:transient?.key===key?Math.min(2,transient.count+(now>transient.checkedAt?1:0)):1,checkedAt:now};
    await storage.put('transientFailure',transient);
  } else {await storage.delete('transientFailure');transient=null;}
  const alert=immediate || (problems.length>0 && transient?.count>=2);
  if(env.KVL_NOTIFICATIONS_APPROVED==='true'&&pending?.open){
    const marker=`<!-- kvl-vleague-watch:${pending.id}:open -->`;
    const comments=await gh('/issues/257/comments?per_page=100&since='+encodeURIComponent(new Date(Date.parse(pending.id)-MINUTE).toISOString()));
    if(comments.some(c=>c.body?.includes(marker))){await storage.put('incident',pending);previous=pending;await storage.delete('pendingIncident');pending=null;}
    else if(!alert){await storage.delete('pendingIncident');pending=null;}
  } else if(pending && !pending.open){await storage.delete('pendingIncident');pending=null;}
  // Recovery is observable in /health and state, but normal operation is quiet.
  if (!problems.length && previous?.open && feedVerified) {
    await storage.put('incident',{...previous,open:false,recoveredAt:new Date(now).toISOString()});
    await storage.delete('pendingIncident');pending=null;
  }
  let notified=false;
  if (env.KVL_NOTIFICATIONS_APPROVED==='true' && alert && !previous?.open) {
    const incident=pending?.open?pending:{open:true,id:new Date(now).toISOString(),season:policy.season};
    await storage.put('pendingIncident',incident);
    const marker=`<!-- kvl-vleague-watch:${incident.id}:open -->`;
    // Readback handles a comment accepted before the last request timed out.
    const comments=await gh('/issues/257/comments?per_page=100&since='+encodeURIComponent(new Date(Date.parse(incident.id)-MINUTE).toISOString()));
    if (!comments.some(c=>c.body?.includes(marker))) {
      const stamp=new Date(now+9*60*MINUTE).toISOString().slice(0,16).replace('T',' ');
      const body=marker+'\n### V-리그 갱신 장애 감지\n\n'+stamp+' KST\n\n'+
        problems.map(p=>'- '+p.reason+(p.matchId?' · '+p.matchId:'')+(p.runId?` · https://github.com/${REPO}/actions/runs/${p.runId}`:'')).join('\n')+
        '\n\n공식 API·MASTER 쓰기는 기존 승인된 GitHub publisher만 수행합니다.';
      await gh('/issues/257/comments',{method:'POST',body:JSON.stringify({body})});
    }
    await storage.put('incident',incident);await storage.delete('pendingIncident');notified=true;
  }
  const result={status:problems.length?'DEGRADED':'CHECKED',season:policy.season,alertEligible:alert,checkedAt:new Date(now).toISOString(),dispatched,notified,problems};
  await storage.put('health',result);return result;
}
