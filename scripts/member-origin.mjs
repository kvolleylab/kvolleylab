// Isolated private web root only. No GitHub Pages or public origin fallback.
import {createServer} from 'node:http';
import {readFile,realpath} from 'node:fs/promises';
import {resolve,sep,extname} from 'node:path';
import {createHash,randomBytes} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const publicFiles=new Set([
 'member-portal.html','member-login.html','data/member-access-v1.json',
 'assets/js/member-portal.mjs','assets/js/member-login-v1.mjs',
 'assets/js/kvl-supabase-browser-v1.mjs','assets/vendor/supabase-js-2.84.0.mjs',
 'assets/css/pretendard-global.css','assets/css/member-login-v1.css',
 'assets/images/brand/kvl-ball-domestic-navywhite.webp'
]);
const types={'.json':'application/json','.html':'text/html','.css':'text/css','.js':'text/javascript','.mjs':'text/javascript','.png':'image/png','.webp':'image/webp','.svg':'image/svg+xml','.jpg':'image/jpeg','.woff2':'font/woff2','.ico':'image/x-icon'};
const origin='https://kvolleylab.com';
async function isAdmin(token){
 const r=await fetch('https://byaukvbwdhextiqycrds.supabase.co/functions/v1/member-access',{
   method:'POST',redirect:'error',signal:AbortSignal.timeout(4000),
   headers:{Authorization:'Bearer '+token,Origin:origin,apikey:process.env.KVL_PUBLISHABLE_KEY,'Content-Type':'application/json'},
   body:'{"action":"status"}'
 });
 if(!r.ok)return false;
 const a=await r.json();return a.access===true&&a.role==='admin';
}
export function gateway(root,manifest={},authorize=isAdmin){
 const sessions=new Map();
 return createServer(async(req,res)=>{
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('X-Content-Type-Options','nosniff');
  const stop=(code,location)=>{if(location)res.setHeader('Location',location);res.writeHead(code);res.end()};
  try{
   const path=req.url.split('?')[0].slice(1)||'index.html';
   const key=req.headers.cookie?.match(/(?:^|; *)__Host-kvl=([0-9a-f]{64})(?:;|$)/)?.[1];
   if(path==='portal-session'){
    if(req.method!=='POST'||req.headers.origin!==origin)return stop(403);
    if(key)sessions.delete(key);
    res.setHeader('Set-Cookie','__Host-kvl=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0');
    const token=req.headers.authorization?.match(/^Bearer (\S+)$/)?.[1];
    if(!token)return stop(204);
    if(!await authorize(token))return stop(403);
    for(const [id,s] of sessions)if(s.expires<Date.now())sessions.delete(id);
    if(sessions.size>=100)return stop(503);
    const id=randomBytes(32).toString('hex');
    sessions.set(id,{token,expires:Date.now()+900000});
    res.setHeader('Set-Cookie','__Host-kvl='+id+'; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=900');
    return stop(204);
   }
   if(!['GET','HEAD'].includes(req.method)||!/^([a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_-][a-zA-Z0-9._-]*$/.test(path))return stop(404);
   const mime=types[extname(path)];if(!mime)return stop(404);
   const session=sessions.get(key);
   const approved=Object.hasOwn(manifest,path);
   if(!publicFiles.has(path)&&!approved){
    if(!session||session.expires<=Date.now()||!await authorize(session.token)){
     if(path==='index.html'||/^(players?|teams?|player-profile|player-search)\.html$/.test(path))return stop(302,'/member-portal.html');
     return stop(404);
    }
   }
   const file=await realpath(resolve(root,path));
   if(!file.startsWith(root+sep)||file!==resolve(root,path))return stop(404);
   const bytes=await readFile(file);
   if(approved&&createHash('sha256').update(bytes).digest('hex')!==manifest[path])return stop(404);
   res.setHeader('Content-Type',mime);res.end(bytes);
  }catch{return stop(404)}
 });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const root=await realpath(process.env.KVL_WEB_ROOT);
 const manifest=JSON.parse(await readFile(process.env.KVL_PUBLIC_MANIFEST,'utf8'));
 gateway(root,manifest).listen(8080,'127.0.0.1');
}
