'use strict';

const {execFileSync}=require('node:child_process');
const vm=require('node:vm');

// Approved historical transitions are fixtures, not a frozen definition of
// today's catalog. Always read both their code and data from the same commit.
const IDENTITY_BASE='8c4327c9669f2c251be16c8d0fe596168159bf6b';
const IDENTITY_RELEASE='9e91dade1efa8086627c345e76c7151a2ee7f087';
const PRO_RELEASE='41210ae334c100eaa59018c24f010e5f80fd9ba7';
function snapshotReader(root,commit){
 if(!/^[a-f0-9]{40}$/.test(commit))throw new Error('Fixture requires an exact commit');
 const cache=new Map();
 const bytes=file=>{
  if(typeof file!=='string'||file.startsWith('/')||file.split('/').includes('..'))throw new Error('Unsafe fixture path');
  if(!cache.has(file))cache.set(file,execFileSync('git',['show',`${commit}:${file}`],
   {cwd:root,maxBuffer:16*1024*1024,stdio:['ignore','pipe','pipe']}));
  return cache.get(file);
 };
 const read=file=>bytes(file).toString('utf8');
 read.bytes=bytes;
 return read;
}

function moduleLoader(read,context,origin='https://kvolleylab.com/'){
 const modules=new Map();
 function get(specifier,referrer=origin){
  const url=new URL(specifier,referrer);
  if(url.origin!==new URL(origin).origin)throw new Error('External module import forbidden in offline tests');
  // The browser caches complete URLs, while filesystem reads use pathname.
  // A cache key query must never become part of an on-disk filename.
  const key=url.href;
  const file=decodeURIComponent(url.pathname).slice(1);
  if(file.split('/').includes('..')||file.includes('\\')||file.includes('\0'))throw new Error('Unsafe module path');
  if(!modules.has(key))modules.set(key,new vm.SourceTextModule(read(file),
   {context,identifier:key}));
  return modules.get(key);
 }
 const link=(specifier,referrer)=>get(specifier,referrer.identifier);
 return async file=>{
  const module=get(file);
  if(module.status==='unlinked')await module.link(link);
  if(module.status!=='evaluated')await module.evaluate();
  return module.namespace;
 };
}

module.exports={IDENTITY_BASE,IDENTITY_RELEASE,PRO_RELEASE,snapshotReader,moduleLoader};
