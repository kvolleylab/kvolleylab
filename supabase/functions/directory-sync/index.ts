import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createRemoteJWKSet, jwtVerify } from "npm:jose@6.1.0";
import postgres from "npm:postgres@3.4.5";
import { endpoint, issuer } from "./handler.mjs";

const keys=createRemoteJWKSet(new URL(issuer+"/.well-known/jwks"));
const sql=postgres(Deno.env.get("SUPABASE_DB_URL")!,{max:1,prepare:false,idle_timeout:10});
Deno.serve(endpoint(async (token:string)=>{
  const {payload}=await jwtVerify(token,keys,{issuer,algorithms:["RS256"],maxTokenAge:"5m",
    requiredClaims:["exp","iat","aud","sub"],clockTolerance:5});
  return payload;
},async(rows:Record<string,string>[],sha:string,run:string,check:boolean)=>{
  const [r]=await sql`select kvl_directory_private.sync_directory(
    ${sql.json(rows)}::jsonb,${sha}::text,${run}::bigint,${check}::boolean) as changed`;
  return r.changed;
}));
