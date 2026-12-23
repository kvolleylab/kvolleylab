const origin='https://kvolleylab.com';
const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'authorization, x-client-info, apikey, content-type',
  'Access-Control-Allow-Methods':'POST, OPTIONS','Cache-Control':'private, no-store','Vary':'Origin, Authorization'};
const deny=status=>Response.json({ok:false},{status,headers});
export function endpoint(verify,lookup){
  return async request=>{
    const source=request.headers.get('origin');
    if(source!==null&&source!==origin)return deny(403);
    if(request.method==='OPTIONS')return new Response(null,{status:204,headers});
    if(request.method!=='POST')return deny(405);
    const token=request.headers.get('authorization')?.match(/^Bearer (\S+)$/i)?.[1];
    if(!token)return deny(401);
    try{
      const account=await verify(token);
      if(!account?.id||account.is_anonymous!==false)return deny(401);
      const body=await request.json().catch(()=>null);
      if(!body||Object.keys(body).length!==1||typeof body.key!=='string'||
        !/^[a-z][a-z0-9-]{0,64}$/.test(body.key))return deny(400);
      const row=await lookup(account.id,body.key);
      if(!row)return deny(403);
      if(row.value==null)return deny(503);
      return Response.json({value:row.value},{headers});
    }catch{return deny(503)}
  };
}
