import {gateway} from '../scripts/member-origin.mjs';
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {mkdtemp,writeFile,rm,symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
const root=await mkdtemp(tmpdir()+'/kvl-test-');
let active=true;
const server=gateway(root,{'index.html':createHash('sha256').update('public').digest('hex')},async t=>active&&t==='admin');
server.listen(0,'127.0.0.1');await once(server,'listening');
const get=(path,headers={},method='GET')=>fetch('http://127.0.0.1:'+server.address().port+'/'+path,{headers,method,redirect:'manual'});
const session=token=>get('portal-session',{Origin:'https://kvolleylab.com',Authorization:'Bearer '+token},'POST');
try{
 for(const p of ['players.html','foreign.json','roster.js','memo.json','index.html'])await writeFile(root+'/'+p,p==='index.html'?'public':'private');
 assert.equal((await get('index.html')).status,200);
 await writeFile(root+'/index.html','changed');assert.equal((await get('index.html')).status,404);
 for(const p of ['foreign.json','roster.js','memo.json','foreign.json?admin=1'])assert.equal((await get(p)).status,404);
 assert.equal((await get('players.html')).status,302);
 assert.equal((await session('member')).status,403);
 const cookie=(await session('admin')).headers.get('set-cookie').split(';')[0];
 assert.equal(await (await get('foreign.json',{cookie})).text(),'private');
 await symlink(root+'/foreign.json',root+'/member-portal.html');
 assert.equal((await get('member-portal.html')).status,404);
 active=false;assert.equal((await get('foreign.json',{cookie})).status,404);
 console.log('private origin checks passed');
}finally{server.close();await rm(root,{recursive:true,force:true})}
