import test from 'node:test';
import assert from 'node:assert/strict';
import { createSSEParser } from '../src/lib/sse.js';
import { emptyCart, rupees, dietName } from '../src/lib/format.js';

test('stream parser handles split tool calls and CRLF',()=>{
  const events=[];
  const parser=createSSEParser(e=>events.push(e));
  parser.push('data: {"type":"tool_');
  parser.push('call","tool":"get_menu"}\r\n');
  parser.push('\r\ndata: {"type":"final","awaiting_confirmation":true}\n\n');
  parser.finish();
  assert.deepEqual(events,[{type:'tool_call',tool:'get_menu'},{type:'final',awaiting_confirmation:true}]);
});
test('stream parser handles multiple data lines and done marker',()=>{
  const events=[];
  const parser=createSSEParser(e=>events.push(e));
  parser.push(': comment\n\ndata: {"type":\ndata: "final"}\n\ndata: [DONE]\n\n');
  parser.finish();
  assert.deepEqual(events,[{type:'final'}]);
});
test('stream parser handles trailing record',()=>{
  const events=[];const parser=createSSEParser(e=>events.push(e));
  parser.push('data: {"reply":"done"}');parser.finish();assert.deepEqual(events,[{reply:'done'}]);
});
test('empty cart and formatting',()=>{
  assert.equal(emptyCart().total_amount,0);
  assert.equal(dietName('jain'),'Jain');
  assert.ok(rupees(300).includes('300'));
});
