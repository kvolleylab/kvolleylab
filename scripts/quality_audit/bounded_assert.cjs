'use strict';
const assert=require('node:assert/strict');
const {isDeepStrictEqual}=require('node:util');

function deepStrictEqualBounded(actual,expected,message='Deep strict equality failed; full diff omitted') {
 // Identical comparison semantics to assert.deepStrictEqual. Only failure
 // formatting changes: no inspect/diff of thousands of nested player records.
 assert.ok(isDeepStrictEqual(actual,expected),message);
}

module.exports={deepStrictEqualBounded};
