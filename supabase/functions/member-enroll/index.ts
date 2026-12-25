import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.84.0";
import postgres from "npm:postgres@3.4.5";
import { endpoint } from "./handler.mjs";

const sql=postgres(Deno.env.get("SUPABASE_DB_URL")!,{max:1,prepare:false,idle_timeout:20});
const key=JSON.parse(Deno.env.get("SUPABASE_PUBLISHABLE_KEYS")||"{}").default||Deno.env.get("SUPABASE_ANON_KEY")!;
const auth=createClient(Deno.env.get("SUPABASE_URL")!,key,
  {auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false}}).auth;

Deno.serve(endpoint(async (token:string)=>{
  const {data,error}=await auth.getUser(token);
  return error?null:data.user;
},async (actor:string,openedAt:string)=>{
  const [row]=await sql`select kvl_members_private.enroll_email(
    ${actor}::uuid, ${openedAt}::timestamptz) as active`;
  return row?.active===true;
},Deno.env.get("KVL_MEMBER_ENROLL_FROM")));
