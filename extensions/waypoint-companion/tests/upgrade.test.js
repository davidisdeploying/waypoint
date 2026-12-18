import 'fake-indexeddb/auto';
import test from 'node:test';
import assert from 'node:assert/strict';
const open=indexedDB.open('waypoint-companion-v1',1);
open.onupgradeneeded=()=>{
 for(const name of ['settings','events','captures','captureMeta']){
  const s=open.result.createObjectStore(name,{keyPath:'id'});
  if(name==='events'){s.createIndex('visit-sequence',['data.device_id','data.visit_id','data.sequence'],{unique:true});s.createIndex('visit','data.visit_id');s.createIndex('pending','pending');}
  if(name==='captureMeta'){s.createIndex('source-hash',['epoch','sourceKey','sha256']);s.createIndex('captured','captured_at');s.createIndex('pending','pending');}
 }
};
const old=await new Promise((resolve,reject)=>{open.onsuccess=()=>resolve(open.result);open.onerror=()=>reject(open.error);});
const tx=old.transaction(['settings','events','captures','captureMeta'],'readwrite');
const fixtures={settings:{id:'binding',value:{epoch:'genuine-existing-epoch'}},events:{id:'real-event',data:{device_id:'device',visit_id:'visit',sequence:0},acked:false,pending:1},captures:{id:'real-capture',data:{png_base64:'original-private-image'},acked:false},captureMeta:{id:'real-capture',sha256:'a'.repeat(64),sourceKey:'real-lesson',epoch:'genuine-existing-epoch',captured_at:'2026-11-30T18:00:00Z',pending:1}};
for(const [name,row] of Object.entries(fixtures))tx.objectStore(name).add(row);
await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);});old.close();
const store=await import('../store.js');
test('additive v1-to-v2 IndexedDB upgrade retains binding and every original event/image byte',async()=>{
 const db=await store.database();assert.equal(db.version,2);
 for(const [name,row] of Object.entries(fixtures))assert.deepEqual((await store.rows(name))[0],row);
 assert.ok(db.objectStoreNames.contains('transcripts'));assert.ok(db.objectStoreNames.contains('transcriptMeta'));
 const counts=await store.summary();assert.equal(counts.pendingTranscripts,0);assert.equal(counts.transcriptBytes,0);
});
