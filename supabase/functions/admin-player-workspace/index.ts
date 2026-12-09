import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.84.0";
import { scoutingAction } from "./scouting.mjs";
import postgres from "npm:postgres@3.4.5";

const allowedOrigins = new Set(["https://kvolleylab.com"]);
const databaseUrl = Deno.env.get("SUPABASE_DB_URL")!;
const supabaseUrl = Deno.env.get("SUPABASE_URL")!;
const publishableKeys = JSON.parse(Deno.env.get("SUPABASE_PUBLISHABLE_KEYS") || "{}") as Record<string,string>;
const publishableKey = publishableKeys.default || Deno.env.get("SUPABASE_ANON_KEY")!;
const sql = postgres(databaseUrl, { max: 1, prepare: false, idle_timeout: 20 });

function cors(origin: string | null) {
  const allowed = origin && allowedOrigins.has(origin) ? origin : "https://kvolleylab.com";
  return {"Access-Control-Allow-Origin":allowed,"Access-Control-Allow-Headers":"authorization, x-client-info, apikey, content-type","Access-Control-Allow-Methods":"POST, OPTIONS","Vary":"Origin"};
}
function response(origin:string|null,status:number,body:Record<string,unknown>){return new Response(JSON.stringify(body),{status,headers:{...cors(origin),"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"}})}
function validPlayerId(v:unknown){return typeof v==="string"&&/^KVL-P-\d{6}$/.test(v)}
function validUuid(v:unknown){return typeof v==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(v)}
function validRevision(v:unknown){return Number.isInteger(v)&&Number(v)>0}
function clean(v:unknown,max:number){return String(v??"").trim().slice(0,max)}
function validKey(v:unknown,max=160){return typeof v==="string"&&v.length>0&&v.length<=max&&/^[A-Za-z0-9][A-Za-z0-9_.:-]*$/.test(v)}
function validDate(v:unknown){return v===""||v===null||v===undefined||(typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v))}

Deno.serve(async req=>{
  const origin=req.headers.get("Origin");
  if(req.method==="OPTIONS")return new Response(null,{status:204,headers:cors(origin)});
  if(req.method!=="POST")return response(origin,405,{ok:false,error:"method_not_allowed"});
  if(origin&&!allowedOrigins.has(origin))return response(origin,403,{ok:false,error:"origin_not_allowed"});
  try{
    const auth=req.headers.get("Authorization")||"";const token=auth.startsWith("Bearer ")?auth.slice(7):"";
    if(!token)return response(origin,401,{ok:false,error:"login_required"});
    const authClient=createClient(supabaseUrl,publishableKey,{auth:{persistSession:false,autoRefreshToken:false}});
    const {data,error}=await authClient.auth.getUser(token);if(error||!data.user)return response(origin,401,{ok:false,error:"invalid_session"});
    const userId=data.user.id;
    const admins=await sql`select active from kvl_admin_private.admin_accounts where user_id=${userId}::uuid and active=true limit 1`;
    if(!admins.length)return response(origin,403,{ok:false,error:"admin_only"});
    const body=await req.json().catch(()=>({}));const action=body?.action;

    if(typeof action==="string" && action.startsWith("scout_")){
      const [status,payload]=await scoutingAction(sql,userId,body);
      return response(origin,status,payload);
    }

    if(action==="status"){
      const [b]=await sql`select count(*)::int as count from kvl_admin_private.bookmarks where user_id=${userId}::uuid`;
      const [n]=await sql`select count(*)::int as count from kvl_admin_private.notes where user_id=${userId}::uuid`;
      const [a]=await sql`select count(*)::int as count, count(*) filter (where publication_status='member_candidate')::int as candidate_count from kvl_admin_private.player_analyses where user_id=${userId}::uuid`;
      const [m]=await sql`select count(*)::int as count, count(*) filter (where publication_status='member_candidate')::int as candidate_count from kvl_admin_private.match_analyses where user_id=${userId}::uuid`;
      return response(origin,200,{ok:true,bookmark_count:b.count,note_count:n.count,analysis_count:a.count,analysis_candidate_count:a.candidate_count,match_analysis_count:m.count,match_analysis_candidate_count:m.candidate_count});
    }
    if(action==="list_bookmarks"){
      const items=await sql`select player_id,created_at from kvl_admin_private.bookmarks where user_id=${userId}::uuid order by created_at desc limit 1000`;
      return response(origin,200,{ok:true,items});
    }
    if(action==="toggle_bookmark"){
      if(!validPlayerId(body.player_id))return response(origin,400,{ok:false,error:"invalid_player_id"});
      const existing=await sql`select 1 from kvl_admin_private.bookmarks where user_id=${userId}::uuid and player_id=${body.player_id} limit 1`;
      if(existing.length){await sql`delete from kvl_admin_private.bookmarks where user_id=${userId}::uuid and player_id=${body.player_id}`;return response(origin,200,{ok:true,saved:false});}
      await sql`insert into kvl_admin_private.bookmarks(user_id,player_id) values(${userId}::uuid,${body.player_id}) on conflict do nothing`;
      return response(origin,200,{ok:true,saved:true});
    }
    if(action==="list_notes"){
      const items=await sql`select id,player_id,season,title,body,revision,created_at,updated_at from kvl_admin_private.notes where user_id=${userId}::uuid order by updated_at desc limit 500`;
      return response(origin,200,{ok:true,items});
    }
    if(action==="save_note"){
      if(!validPlayerId(body.player_id))return response(origin,400,{ok:false,error:"invalid_player_id"});
      const season=clean(body.season,20),title=clean(body.title,120),noteBody=clean(body.body,10000);
      if(!season||!title||!noteBody)return response(origin,400,{ok:false,error:"note_fields_required"});
      if(body.id){
        if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_note_revision"});
        const rows=await sql`update kvl_admin_private.notes set season=${season},title=${title},body=${noteBody},revision=revision+1,updated_at=clock_timestamp() where id=${body.id}::uuid and user_id=${userId}::uuid and player_id=${body.player_id} and revision=${body.expected_revision} returning id,revision,updated_at`;
        if(!rows.length)return response(origin,409,{ok:false,error:"note_changed_reload"});return response(origin,200,{ok:true,item:rows[0]});
      }
      const rows=await sql`insert into kvl_admin_private.notes(user_id,player_id,season,title,body) values(${userId}::uuid,${body.player_id},${season},${title},${noteBody}) returning id,revision,updated_at`;
      return response(origin,200,{ok:true,item:rows[0]});
    }
    if(action==="delete_note"){
      if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_note_revision"});
      const rows=await sql`delete from kvl_admin_private.notes where id=${body.id}::uuid and user_id=${userId}::uuid and revision=${body.expected_revision} returning id`;
      if(!rows.length)return response(origin,409,{ok:false,error:"note_changed_reload"});return response(origin,200,{ok:true});
    }

    if(action==="list_analyses"){
      const items=await sql`select id,player_id,season,title,summary,strengths,improvements,tactical_notes,recent_changes,related_note_ids,publication_status,revision,created_at,updated_at from kvl_admin_private.player_analyses where user_id=${userId}::uuid order by updated_at desc limit 500`;
      return response(origin,200,{ok:true,items});
    }
    if(action==="save_analysis"){
      if(!validPlayerId(body.player_id))return response(origin,400,{ok:false,error:"invalid_player_id"});
      const season=clean(body.season,40),title=clean(body.title,160),summary=clean(body.summary,6000);
      const strengths=clean(body.strengths,12000),improvements=clean(body.improvements,12000),tacticalNotes=clean(body.tactical_notes,12000),recentChanges=clean(body.recent_changes,12000);
      const publicationStatus=body.publication_status==="member_candidate"?"member_candidate":"private";
      const noteIds=Array.isArray(body.related_note_ids)?[...new Set(body.related_note_ids.map(String))]:[];
      if(!season||!title||!summary)return response(origin,400,{ok:false,error:"analysis_fields_required"});
      if(noteIds.length>50||noteIds.some(id=>!validUuid(id)))return response(origin,400,{ok:false,error:"invalid_related_notes"});
      const noteCsv=noteIds.join(",");
      if(noteIds.length){
        const [check]=await sql`select count(*)::int as count from kvl_admin_private.notes where user_id=${userId}::uuid and player_id=${body.player_id} and id = any(string_to_array(${noteCsv}, ',')::uuid[])`;
        if(check.count!==noteIds.length)return response(origin,400,{ok:false,error:"related_notes_not_owned"});
      }
      if(body.id){
        if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_analysis_revision"});
        const rows=await sql`update kvl_admin_private.player_analyses set season=${season},title=${title},summary=${summary},strengths=${strengths},improvements=${improvements},tactical_notes=${tacticalNotes},recent_changes=${recentChanges},related_note_ids=case when ${noteCsv}='' then '{}'::uuid[] else string_to_array(${noteCsv}, ',')::uuid[] end,publication_status=${publicationStatus},revision=revision+1,updated_at=clock_timestamp() where id=${body.id}::uuid and user_id=${userId}::uuid and player_id=${body.player_id} and revision=${body.expected_revision} returning id,revision,updated_at`;
        if(!rows.length)return response(origin,409,{ok:false,error:"analysis_changed_reload"});
        return response(origin,200,{ok:true,item:rows[0]});
      }
      const rows=await sql`insert into kvl_admin_private.player_analyses(user_id,player_id,season,title,summary,strengths,improvements,tactical_notes,recent_changes,related_note_ids,publication_status) values(${userId}::uuid,${body.player_id},${season},${title},${summary},${strengths},${improvements},${tacticalNotes},${recentChanges},case when ${noteCsv}='' then '{}'::uuid[] else string_to_array(${noteCsv}, ',')::uuid[] end,${publicationStatus}) returning id,revision,updated_at`;
      return response(origin,200,{ok:true,item:rows[0]});
    }
    if(action==="delete_analysis"){
      if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_analysis_revision"});
      const rows=await sql`delete from kvl_admin_private.player_analyses where id=${body.id}::uuid and user_id=${userId}::uuid and revision=${body.expected_revision} returning id`;
      if(!rows.length)return response(origin,409,{ok:false,error:"analysis_changed_reload"});
      return response(origin,200,{ok:true});
    }


    if(action==="list_match_analyses"){
      const items=await sql`select id,competition_key,match_id,season,analysis_type,match_date,match_time,stage,home_code,home_name,away_code,away_name,venue,title,summary,serve_receive,attack_plan,block_defense,rotation_matchups,key_points,result_review,related_player_analysis_ids,related_note_ids,publication_status,revision,created_at,updated_at from kvl_admin_private.match_analyses where user_id=${userId}::uuid order by updated_at desc limit 500`;
      return response(origin,200,{ok:true,items});
    }
    if(action==="save_match_analysis"){
      const competitionKey=clean(body.competition_key,120),matchId=clean(body.match_id,160);
      const season=clean(body.season,40),analysisType=body.analysis_type==="post_match"?"post_match":"pre_match";
      const matchDate=clean(body.match_date,10),matchTime=clean(body.match_time,20),stage=clean(body.stage,80);
      const homeCode=clean(body.home_code,40),homeName=clean(body.home_name,120),awayCode=clean(body.away_code,40),awayName=clean(body.away_name,120),venue=clean(body.venue,180);
      const title=clean(body.title,180),summary=clean(body.summary,8000),serveReceive=clean(body.serve_receive,16000),attackPlan=clean(body.attack_plan,16000),blockDefense=clean(body.block_defense,16000),rotationMatchups=clean(body.rotation_matchups,16000),keyPoints=clean(body.key_points,16000),resultReview=clean(body.result_review,16000);
      const publicationStatus=body.publication_status==="member_candidate"?"member_candidate":"private";
      const playerAnalysisIds=Array.isArray(body.related_player_analysis_ids)?[...new Set(body.related_player_analysis_ids.map(String))]:[];
      const noteIds=Array.isArray(body.related_note_ids)?[...new Set(body.related_note_ids.map(String))]:[];
      if(!validKey(competitionKey,120)||!validKey(matchId,160)||!season||!title||!summary||!validDate(matchDate))return response(origin,400,{ok:false,error:"match_analysis_fields_required"});
      if(playerAnalysisIds.length>100||playerAnalysisIds.some(id=>!validUuid(id))||noteIds.length>100||noteIds.some(id=>!validUuid(id)))return response(origin,400,{ok:false,error:"invalid_match_analysis_links"});
      const analysisCsv=playerAnalysisIds.join(","),noteCsv=noteIds.join(",");
      if(playerAnalysisIds.length){
        const [check]=await sql`select count(*)::int as count from kvl_admin_private.player_analyses where user_id=${userId}::uuid and id = any(string_to_array(${analysisCsv}, ',')::uuid[])`;
        if(check.count!==playerAnalysisIds.length)return response(origin,400,{ok:false,error:"linked_player_analyses_not_owned"});
      }
      if(noteIds.length){
        const [check]=await sql`select count(*)::int as count from kvl_admin_private.notes where user_id=${userId}::uuid and id = any(string_to_array(${noteCsv}, ',')::uuid[])`;
        if(check.count!==noteIds.length)return response(origin,400,{ok:false,error:"linked_notes_not_owned"});
      }
      if(body.id){
        if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_match_analysis_revision"});
        const rows=await sql`update kvl_admin_private.match_analyses set season=${season},match_date=case when ${matchDate}='' then null else ${matchDate}::date end,match_time=${matchTime},stage=${stage},home_code=${homeCode},home_name=${homeName},away_code=${awayCode},away_name=${awayName},venue=${venue},title=${title},summary=${summary},serve_receive=${serveReceive},attack_plan=${attackPlan},block_defense=${blockDefense},rotation_matchups=${rotationMatchups},key_points=${keyPoints},result_review=${resultReview},related_player_analysis_ids=case when ${analysisCsv}='' then '{}'::uuid[] else string_to_array(${analysisCsv}, ',')::uuid[] end,related_note_ids=case when ${noteCsv}='' then '{}'::uuid[] else string_to_array(${noteCsv}, ',')::uuid[] end,publication_status=${publicationStatus},revision=revision+1,updated_at=clock_timestamp() where id=${body.id}::uuid and user_id=${userId}::uuid and competition_key=${competitionKey} and match_id=${matchId} and analysis_type=${analysisType} and revision=${body.expected_revision} returning id,revision,updated_at`;
        if(!rows.length)return response(origin,409,{ok:false,error:"match_analysis_changed_reload"});
        return response(origin,200,{ok:true,item:rows[0]});
      }
      const existing=await sql`select id from kvl_admin_private.match_analyses where user_id=${userId}::uuid and competition_key=${competitionKey} and match_id=${matchId} and analysis_type=${analysisType} limit 1`;
      if(existing.length)return response(origin,409,{ok:false,error:"match_analysis_exists"});
      const rows=await sql`insert into kvl_admin_private.match_analyses(user_id,competition_key,match_id,season,analysis_type,match_date,match_time,stage,home_code,home_name,away_code,away_name,venue,title,summary,serve_receive,attack_plan,block_defense,rotation_matchups,key_points,result_review,related_player_analysis_ids,related_note_ids,publication_status) values(${userId}::uuid,${competitionKey},${matchId},${season},${analysisType},case when ${matchDate}='' then null else ${matchDate}::date end,${matchTime},${stage},${homeCode},${homeName},${awayCode},${awayName},${venue},${title},${summary},${serveReceive},${attackPlan},${blockDefense},${rotationMatchups},${keyPoints},${resultReview},case when ${analysisCsv}='' then '{}'::uuid[] else string_to_array(${analysisCsv}, ',')::uuid[] end,case when ${noteCsv}='' then '{}'::uuid[] else string_to_array(${noteCsv}, ',')::uuid[] end,${publicationStatus}) returning id,revision,updated_at`;
      return response(origin,200,{ok:true,item:rows[0]});
    }
    if(action==="delete_match_analysis"){
      if(!validUuid(body.id)||!validRevision(body.expected_revision))return response(origin,400,{ok:false,error:"invalid_match_analysis_revision"});
      const rows=await sql`delete from kvl_admin_private.match_analyses where id=${body.id}::uuid and user_id=${userId}::uuid and revision=${body.expected_revision} returning id`;
      if(!rows.length)return response(origin,409,{ok:false,error:"match_analysis_changed_reload"});
      return response(origin,200,{ok:true});
    }

    return response(origin,400,{ok:false,error:"unknown_action"});
  }catch(err){console.error("admin-player-workspace",err instanceof Error?err.message:String(err));return response(origin,500,{ok:false,error:"server_error"})}
});