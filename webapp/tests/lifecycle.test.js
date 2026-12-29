import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classify, registerFavorites } from '../lifecycle.js';

test('Temporary failures and redirects never close a job', () => {
  for (const code of [0, 301, 403, 404, 429, 500, 503]) {
    assert.ok(!classify(code, '').expired);
  }
  assert.ok(!classify(200, '<script>This job has expired</script>').expired);
});

test('Two 404 responses must be at least six hours apart', () => {
  const first = classify(404, '', {}, 0);
  assert.equal(classify(404, '', first, 60000).expired, false);
  assert.equal(classify(404, '', first, 21600000).expired, true);
  assert.equal(classify(200, 'Active', first).missingSince, undefined);
});

test('Recognizes explicit expiration, deadline, and reopening', () => {
  const closed = classify(410, '');
  assert.equal(closed.expired, true);
  assert.equal(classify(200, 'Cette offre a expiré').expired, true);
  assert.equal(classify(200, 'This position has been filled').expired, true);
  const html = '{"@type":"JobPosting","validThrough":"2026-03-01"}';
  assert.equal(classify(200, html, {}, Date.parse('2026-03-01T10:00Z')).expired, false);
  assert.equal(classify(200, html, {}, Date.parse('2026-03-02T10:00Z')).expired, true);
  assert.equal(classify(200, html, closed, Date.parse('2026-02-01')).expired, false);
  assert.equal(classify(503, '', closed).expired, true);
});

function fixture() {
  const store = new Map([['jobs/hash', { uid:'offer', title:'Test', company:'Company',
    location:'Nice', zone:'Sud', track:'startups', chance_pct:75, url:'https://example.org' }]]);
  const log = [];
  function collection(name) {
    return {
      doc: id => ({id, path: name + '/' + id, collection: sub => collection(name+'/'+id+'/'+sub)}),
      orderBy: () => ({ get: async () => ({docs: log.slice().reverse().map((entry,i) => ({
        id:String(i), data:()=>entry,
      }))}) }),
      where: () => ({select: () => ({get: async () => ({docs:[]})})}),
    };
  }
  const db = {collection, runTransaction: fn => fn({
    get: async ref => ({exists:store.has(ref.path), data:()=>store.get(ref.path)}),
    update: (ref, change) => store.set(ref.path, {...store.get(ref.path), ...change}),
    set: (ref, data) => store.set(ref.path,data),
    create: (ref, data) => {assert.ok(ref.path.startsWith('favoriteHistory/me/events/'));log.push(data)},
  })};
  let post, get;
  const auth = () => {};
  registerFavorites({
    post: (_, guard, handler) => { assert.equal(guard,auth); post=handler; },
    get: (_, guard, handler) => { assert.equal(guard,auth); get=handler; },
  },db,auth,()=> 'hash');
  const res = {set(){}, status(n){this.code=n;return this},json(x){this.data=x}};
  const user = {uid:'me'};
  return {store,log,res,change: body=>post({user,body:{jobUid:'offer',...body}},res),
    read:async()=>{await get({user},res);return res.data.events}};
}

test('Add, remove, add are retained, retries do not duplicate, private fields stay private', async () => {
  const f=fixture();
  await f.change({favorite:true});
  f.store.get('jobInteractions/me_hash').notes='private';
  await f.change({favorite:true});
  await f.change({favorite:false,hidden:true});
  await f.change({favorite:true,hidden:false});
  assert.deepEqual(f.log.map(e=>e.favorite),[true,false,true]);
  assert.ok(f.log.every(e=>!('notes' in e)));
  assert.equal(f.store.get('jobInteractions/me_hash').notes,'private');
  assert.equal((await f.read()).length,3);
});

test('Legacy favorite keeps its original snapshot after leaving the feed', async () => {
  const f=fixture();
  await f.change({favorite:true});
  f.log.length=0;
  f.store.delete('jobs/hash');
  await f.change({favorite:false,interactionId:'me_hash'});
  const events=await f.read();
  assert.equal(events[0].favorite,false);
  assert.equal(events[1].at,null);
  assert.equal(events[1].title,'Test');
});

test('No write for other account or mismatched offer',async()=>{
  const f=fixture();
  await f.change({favorite:true,interactionId:'other_hash'});
  assert.equal(f.res.code,400);
  await f.change({favorite:true,jobUid:'wrong'});
  assert.equal(f.res.code,409);
  assert.equal(f.log.length,0);
});
