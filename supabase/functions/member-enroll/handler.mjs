const site = 'https://kvolleylab.com';
const headers = {
  'Access-Control-Allow-Origin': site,
  'Access-Control-Allow-Headers': 'authorization, x-client-info, apikey, content-type',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Cache-Control': 'no-store',
};
const reply = (status,code) => Response.json({code},{status,headers});

export function endpoint(getUser, enroll, openedAt) {
  return async req => {
    if (req.headers.get('Origin') !== site) return reply(403,'origin');
    if (req.method === 'OPTIONS') return new Response(null,{status:204,headers});
    if (req.method !== 'POST') return reply(405,'method');
    if (!openedAt || !Number.isFinite(Date.parse(openedAt)) || Date.parse(openedAt)>Date.now())
      return reply(403,'closed');
    const token = /^Bearer (\S+)$/i.exec(req.headers.get('Authorization') || '')?.[1];
    if (!token) return reply(401,'login');
    try {
      const user = await getUser(token);
      if (!user?.id || user.is_anonymous || !user.email || !user.email_confirmed_at)
        return reply(403,'unverified');
      // No client-supplied user ID, role or account metadata.
      return await enroll(user.id,openedAt) ? reply(200,'active') : reply(403,'unavailable');
    } catch {
      return reply(503,'retry');
    }
  };
}
