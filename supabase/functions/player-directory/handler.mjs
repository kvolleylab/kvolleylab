const validId = value => typeof value==='string' && /^KVL-[PI]-[0-9]{6}$/.test(value);
const origin='https://kvolleylab.com';
const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'authorization, x-client-info, apikey, content-type',
  'Access-Control-Allow-Methods':'POST, OPTIONS','Cache-Control':'private, no-store','Vary':'Origin, Authorization'};
const reply=(status,data)=>Response.json(data,{status,headers});
const deny=status=>reply(status,{ok:false});

export function endpoint(verify,lookup){
  return async request=>{
    const source=request.headers.get('origin');
    if(source!==null && source!==origin)return deny(403);
    if(request.method==='OPTIONS')return new Response(null,{status:204,headers});
    if(request.method!=='POST')return deny(405);
    const token=request.headers.get('authorization')?.match(/^Bearer (\S+)$/i)?.[1];
    if(!token)return deny(401);
    try {
      const account=await verify(token);
      if(!account?.id || account.is_anonymous!==false)return deny(401);
      const body=await request.json().catch(()=>null);
      if(!body || typeof body!=='object' || Array.isArray(body))return deny(400);
      const keys=Object.keys(body);
      const {id=null,q='',after=''}=body;
      if('id' in body ? keys.length!==1||!validId(id) :
        keys.some(k=>!['q','after'].includes(k))||typeof q!=='string'||q.length>60||
        /[\u0000-\u001f]/.test(q)||(after!==''&&!validId(after)))return deny(400);
      const data=await lookup(account.id,id,q.trim(),after);
      if(data===null)return deny(403);
      if(!Array.isArray(data.players)||data.players.length>(id?1:25))return deny(503);
      if(id&&!data.players.length)return deny(404);
      return reply(200,{players:data.players,next:data.more?data.players.at(-1).id:null});
    }catch{return deny(503)}
  };
}
