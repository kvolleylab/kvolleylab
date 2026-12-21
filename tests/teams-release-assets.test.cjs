'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {verifyRelease}=require('./teams-directory-live-qa-v1.cjs');
const html=require('node:fs').readFileSync(require('node:path').join(__dirname,'../teams.html'),'utf8');
test('current directory assets',()=>assert.match(verifyRelease(html),/teams-directory-v1\.css\?v=/));
test('reject stale, missing, commented and duplicated release scripts',()=>{
 const script=html.match(/<script[^>]*kvl-vleague-roster-v2\.js[^>]*><\/script>/)[0];
 for(const replacement of ['',script.replace('?v=','?v=old-'),'<!--'+script+'-->',script+script]){
  assert.throws(()=>verifyRelease(html.replace(script,replacement)));
 }
});
