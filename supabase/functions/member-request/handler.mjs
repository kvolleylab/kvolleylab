const site='https://kvolleylab.com';
const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Headers':'authorization, x-client-info, apikey, content-type','Access-Control-Allow-Methods':'POST, OPTIONS','Cache-Control':'no-store'};
const reply=(status,code)=>Response.json({code},{status,headers});
const digest=async text=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),b=>b.toString(16).padStart(2,'0')).join('');

export function endpoint({getUser,issue,claim,deliver}){
  return async req=>{
    const path=new URL(req.url).pathname;
    const callback=path.endsWith('/member-request/claim');
    if(!callback && req.headers.get('origin')!==site)return reply(403,'origin');
    if(req.method==='OPTIONS')return new Response(null,{status:204,headers});
    if(req.method!=='POST')return reply(405,'method');
    if(!req.headers.get('content-type')?.startsWith('application/json'))return reply(415,'json');
    if(Number(req.headers.get('content-length'))>16000)return reply(413,'size');
    try{
      const reader=req.body?.getReader();
      if(!reader)return reply(400,'empty');
      const decoder=new TextDecoder();
      let raw='',size=0;
      while(true){
        const {done,value}=await reader.read();
        if(done)break;
        size+=value.length;
        if(size>16000){await reader.cancel();return reply(413,'size')}
        raw+=decoder.decode(value,{stream:true});
      }
      raw+=decoder.decode();
      let data;
      try{data=JSON.parse(raw)}catch{return reply(400,'invalid')}
      if(callback){
        // The relay must present the exact server-generated envelope including its one-use nonce.
        if(!/^[0-9a-f-]{36}$/.test(data?.nonce||'')||!await claim(await digest(raw)))return reply(403,'denied');
        return reply(200,'claimed');
      }
      if(!path.endsWith('/member-request'))return reply(404,'route');
      const token=/^Bearer (\S+)$/i.exec(req.headers.get('authorization')||'')?.[1];
      if(!token)return reply(401,'login');
      const user=await getUser(token);
      if(!user?.id||user.is_anonymous)return reply(401,'login');
      const message=typeof data?.message==='string'?data.message.trim():'';
      if(!['자료 정정','정보 추가','기능 제안','기타 문의'].includes(data?.category)
        ||message.length<5||message.length>2000||message.includes('\0'))return reply(400,'invalid');
      const envelope=JSON.stringify({nonce:crypto.randomUUID(),category:data.category,message,
        reply:data.contact===true && user.email_confirmed_at ? user.email : ''});
      const status=await issue(user.id,await digest(envelope));
      if(status!==200)return status===429?reply(429,'limit'):reply(403,'denied');
      if(!await deliver(envelope))return reply(502,'delivery');
      return reply(200,'sent');
    }catch{return reply(503,'unavailable')}
  };
}
