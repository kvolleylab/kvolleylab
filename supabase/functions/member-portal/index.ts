import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.84.0";
import postgres from "npm:postgres@3.4.5";

const allowedOrigins=new Set(["https://kvolleylab.com"]);
const databaseUrl=Deno.env.get("SUPABASE_DB_URL")!;
const supabaseUrl=Deno.env.get("SUPABASE_URL")!;
const publishableKeys=JSON.parse(Deno.env.get("SUPABASE_PUBLISHABLE_KEYS")||"{}") as Record<string,string>;
const publishableKey=publishableKeys.default||Deno.env.get("SUPABASE_ANON_KEY")!;
const sql=postgres(databaseUrl,{max:1,prepare:false,idle_timeout:20});

function cors(origin:string|null){
  const allowed=origin&&allowedOrigins.has(origin)?origin:"https://kvolleylab.com";
  return {"Access-Control-Allow-Origin":allowed,"Access-Control-Allow-Headers":"authorization, x-client-info, apikey, content-type","Access-Control-Allow-Methods":"POST, OPTIONS","Vary":"Origin"};
}
function response(origin:string|null,status:number,body:Record<string,unknown>){
  return new Response(JSON.stringify(body),{status,headers:{...cors(origin),"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"}});
}

async function verifyChallenge(proof:unknown, origin:string) {
  const secret=Deno.env.get("KVL_TURNSTILE_SECRET");
  if(!secret || typeof proof!=="string" || proof.length>2048)return false;
  const res=await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify",{
    method:"POST",body:new URLSearchParams({secret,response:proof}),signal:AbortSignal.timeout(6000)
  });
  const v=await res.json();
  return res.ok && v.success===true && v.action==="inquiry" && v.hostname===new URL(origin).hostname;
}

Deno.serve(async req=>{
  const origin=req.headers.get("Origin");
  const send=(status:number,error:string)=>response(origin,status,{error});
  if(!origin||!allowedOrigins.has(origin))return send(403,"origin");
  if(req.method==="OPTIONS")return new Response(null,{status:204,headers:cors(origin)});
  if(req.method!=="POST")return send(405,"method");
  if(Deno.env.get("KVL_PORTAL_ENABLED")!=="true")return send(503,"closed");
  try{
    const token=req.headers.get("Authorization")?.match(/^Bearer (\S+)$/)?.[1];
    if(!token)return send(401,"login");
    const client=createClient(supabaseUrl,publishableKey,{auth:{persistSession:false,autoRefreshToken:false}});
    const {data:{user},error}=await client.auth.getUser(token);
    if(error||!user||user.is_anonymous)return send(401,"login");
    const raw=await req.text();
    if(raw.length>16000)return send(413,"invalid");
    const p=JSON.parse(raw);
    if(!p||typeof p.action!=="string"||Object.values(p).some(v=>typeof v!=="string"))return send(400,"invalid");
    const enroll=p.action==="join" && Deno.env.get("KVL_JOIN_ENABLED")==="true"
      && ["google","kakao"].includes(user.app_metadata.provider) && !!user.email_confirmed_at;
    if(p.action==="submit" && !await verifyChallenge(p.proof,origin))return send(400,"challenge");
    delete p.proof;
    const [row]=await sql`select kvl_portal.handle(${user.id}::uuid,${sql.json(p)}::jsonb,${enroll}) as result`;
    if(typeof row.result==="string")return send(row.result==="denied"?403:400,row.result);
    return response(origin,200,row.result);
  }catch{return send(500,"unavailable")}
});
