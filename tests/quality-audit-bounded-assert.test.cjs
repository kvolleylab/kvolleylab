'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {deepStrictEqualBounded}=require('../scripts/quality_audit/bounded_assert.cjs');
const succeeds=(fn,a,b)=>{try{fn(a,b);return true;}catch(error){if(!(error instanceof assert.AssertionError))throw error;return false;}};

test('bounded diagnostic preserves strict deep comparison success and failure',()=>{
 const cyclicA={name:'same'},cyclicB={name:'same'};cyclicA.self=cyclicA;cyclicB.self=cyclicB;
 const pairs=[
  [null,null],[undefined,undefined],[null,undefined],[1,'1'],[NaN,NaN],[0,-0],
  [{a:1,b:[2,{id:'P1'}]},{b:[2,{id:'P1'}],a:1}],
  [{a:1,b:[2,{id:'P1'}]},{a:1,b:[2,{id:'P2'}]}],
  [[1,2],[2,1]],[[1,2],[1,2,3]],[[,1],[undefined,1]],
  [new Date('2026-01-01'),new Date('2026-01-01')],
  [new Map([['a',1]]),new Map([['a',2]])],
  [new Set([1,2]),new Set([2,1])],[cyclicA,cyclicB],
  [Object.assign(Object.create(null),{a:1}),{a:1}]
 ];
 for(const [a,b] of pairs)assert.equal(succeeds(deepStrictEqualBounded,a,b),succeeds(assert.deepStrictEqual,a,b));
});

test('a large mismatched catalog fails with bounded diagnostics and unchanged input',()=>{
 const actual=Array.from({length:2013},(_,i)=>({playerId:'P'+i,detail:{history:['PRIVATE_SENTINEL_'+i]}}));
 const expected=Array.from({length:1842},(_,i)=>({playerId:'P'+i,detail:{history:['PRIVATE_SENTINEL_'+i]}}));
 const before=JSON.stringify(actual);
 assert.throws(()=>deepStrictEqualBounded(actual,expected,'Catalog differs; comparison scope unchanged'),error=>{
  assert.ok(error instanceof assert.AssertionError);
  assert.equal(error.actual,false);assert.equal(error.expected,true);
  assert.ok(error.message.length<100);
  assert.doesNotMatch(error.message,/PRIVATE_SENTINEL|playerId/);
  return true;
 });
 assert.equal(JSON.stringify(actual),before);
});

test('equal full catalogs still pass every identity field comparison',()=>{
 const source=Array.from({length:2013},(_,i)=>({playerId:'P'+i,identity:{name:'Name '+i},history:[2025,2026]}));
 deepStrictEqualBounded(source,JSON.parse(JSON.stringify(source)));
 const changed=JSON.parse(JSON.stringify(source));changed[2000].identity.name='Changed';
 assert.throws(()=>deepStrictEqualBounded(source,changed),assert.AssertionError);
});
