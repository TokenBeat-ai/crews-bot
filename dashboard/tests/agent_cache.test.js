const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('Agents cache lasts 30 minutes and manual dashboard refresh bypasses it', async () => {
  const source = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
  const table = { children: [], append(node) { this.children.push(node); } };
  const element = () => ({dataset:{}, append(){}, querySelector:()=>table});
  const events = {}, calls = [];
  let now = 0;
  const ctx = vm.createContext({
    window: {addEventListener:(key, listener)=>events[key]=listener},
    document: {getElementById:element,createElement:element,addEventListener(){}},
    Date: {now:()=>now}, location: {hash:'#agents'}, checking:false, el:element,
    mutate:async()=>{},
    fetch:async (url, options) => {
      assert.equal(url,'/agents');
      calls.push(JSON.parse(options.body).group);
      return {ok:true,json:async()=>[{status:'Connected'}]};
    }
  });
  const settle = () => new Promise(resolve=>setImmediate(resolve));
  vm.runInContext(source('agents_ui.js'),ctx);
  vm.runInContext(source('template.html').match(/^async function checkSnapshot\(\).*$/m)[0],ctx);
  const visit = hash => {ctx.location.hash=hash;events.hashchange();};
  visit('#agents');
  await settle();
  assert.deepEqual(calls,['codex','claude','grok']);
  now=1799999;
  visit('#skills');visit('#agents');
  assert.equal(calls.length,3);
  now++;
  visit('#agents');await settle();
  assert.equal(calls.length,6);
  visit('#progress');await ctx.checkSnapshot();await settle();
  assert.equal(calls.length,9);
  visit('#agents');
  assert.equal(calls.length,9);
  await ctx.checkSnapshot();await settle();
  assert.equal(calls.length,12);
  assert.equal(table.children.length,3);
});
