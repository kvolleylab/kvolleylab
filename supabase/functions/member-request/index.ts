import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.84.0";
import postgres from "npm:postgres@3.4.5";
import { endpoint } from "./handler.mjs";

const sql=postgres(Deno.env.get("SUPABASE_DB_URL")!,{max:1,prepare:false,idle_timeout:20});
const key=JSON.parse(Deno.env.get("SUPABASE_PUBLISHABLE_KEYS")||"{}").default||Deno.env.get("SUPABASE_ANON_KEY")!;
const auth=createClient(Deno.env.get("SUPABASE_URL")!,key,
  {auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false}}).auth;

Deno.serve(endpoint({
  async getUser(token:string){
    const {data,error}=await auth.getUser(token);
    return error?null:data.user;
  },
  async issue(id:string,hash:string){
    const [row]=await sql`select kvl_requests_private.issue(${id}::uuid,${hash}) as status`;
    return row.status;
  },
  async claim(hash:string){
    const [row]=await sql`select kvl_requests_private.claim(${hash}) as ok`;
    return row.ok===true;
  },
  async deliver(body:string){
    const url=Deno.env.get('KVL_REQUEST_MAILER_URL');
    if(!url||!/^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(url))return false;
    const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
      body,signal:AbortSignal.timeout(25000)});
    return response.ok && (await response.text()).trim()==='sent';
  }
}));
