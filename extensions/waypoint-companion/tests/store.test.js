import 'fake-indexeddb/auto';
import test,{beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {transact,commitObservation,queueCapture,rows,setting,acknowledge,clearSynced,saveSetting,summary,galleryRows} from '../store.js';
beforeEach(async()=>{await transact(['settings','events','captures','captureMeta','transcripts','transcriptMeta'],'readwrite',tx=>{for(const s of ['settings','events','captures','captureMeta','transcripts','transcriptMeta'])tx.objectStore(s).clear();});});
const event=(id,visit='visit',sequence=0)=>({id,device_id:'device',visit_id:visit,sequence,source:{url:'https://skillbuilder.aws/learn/a',title:'Lesson'}});
const capture=(id,sha='a'.repeat(64),event_id='source-event')=>({id,visit_id:'visit',event_id,sha256:sha,png_base64:'YWJjZGVmZ2g=',captured_at:'2026-11-30T19:00:00.000Z'});
test('observation and recovery snapshot commit atomically and survive a module restart',async()=>{
 const state={visit_id:'visit',sequence:1};await commitObservation({events:[event('one')],state},'epoch',{eventId:'one'});
 const restarted=await import('../store.js?restart-test');assert.deepEqual(await restarted.setting('tracker'),state);assert.equal((await restarted.rows('events'))[0].data.id,'one');
 assert.equal((await restarted.setting('captureContext')).eventId,'one');
});
test('conflicting event sequence aborts the whole transaction rather than advancing the recovery cursor',async()=>{
 await commitObservation({events:[event('one')],state:{sequence:1}},'epoch',null);
 await assert.rejects(commitObservation({events:[event('two')],state:{sequence:2}},'epoch',null));
 assert.equal((await rows('events')).length,1);assert.deepEqual(await setting('tracker'),{sequence:1});
});
test('same capture retry returns a stable acknowledgement, changed immutable context fails',async()=>{
 assert.equal((await queueCapture(capture('one'),'epoch','source')).saved,true);
 assert.deepEqual(await queueCapture(capture('one'),'epoch','source'),{saved:false,id:'one'});
 await assert.rejects(queueCapture({...capture('one'),captured_at:'2026-11-30T19:01:00Z'},'epoch','source'),/Conflicting/);
 assert.equal((await rows('captures')).length,1);
});
test('full PNG SHA suppresses automatic/manual duplicates only within the same source and generation',async()=>{
 await queueCapture(capture('auto'),'epoch','source-a');
 assert.deepEqual(await queueCapture(capture('manual'),'epoch','source-a'),{saved:false,id:'auto'});
 assert.equal((await queueCapture(capture('different-lesson'),'epoch','source-b')).saved,true);
 assert.equal((await queueCapture(capture('different-epoch'),'new-epoch','source-a')).saved,true);
 assert.equal((await rows('captures')).length,3);
});
test('storage full refuses a new capture without deleting any unsynced source',async()=>{
 await queueCapture(capture('one'),'epoch','source',{maxLocalBytes:16});
 await assert.rejects(queueCapture(capture('two','b'.repeat(64)),'epoch','source',{maxLocalBytes:16}),/storage is full/);
 const data=await rows('captures');assert.equal(data.length,1);assert.equal(data[0].id,'one');assert.equal(data[0].acked,false);
});
test('clear synced copies retains active-visit events, current capture context and pending capture dependencies',async()=>{
 await commitObservation({events:[event('context','closed-a'),event('dependency','closed-b'),event('active','active'),event('retired','closed-c')],state:{visit_id:'active'}},'epoch',null);
 await acknowledge('events',['context','dependency','active','retired']);
 await queueCapture({...capture('pending'),event_id:'dependency'},'epoch','source');
 await clearSynced('context','active');
 assert.deepEqual((await rows('events')).map(r=>r.id).sort(),['active','context','dependency']);
 assert.equal((await rows('captures')).length,1);
 await acknowledge('captures',['pending']);await clearSynced();assert.equal((await rows('captures')).length,0);assert.equal((await rows('events')).length,0);
});
test('a workspace rebinding cannot overwrite an existing immutable event',async()=>{
 await commitObservation({events:[event('one')],state:{sequence:1}},'original',null);
 await assert.rejects(commitObservation({events:[event('one')],state:{sequence:1}},'replacement',null),/Conflicting/);
 assert.equal((await rows('events'))[0].epoch,'original');
});

test('status metadata and bounded gallery do not scan every stored image blob',async()=>{
 for(let i=0;i<13;i++)await queueCapture({...capture('image-'+i,i.toString(16).padStart(64,'0')),captured_at:new Date(Date.parse('2026-11-30T19:00:00Z')+i*1000).toISOString()},'epoch','source');
 const original=IDBObjectStore.prototype.getAll;IDBObjectStore.prototype.getAll=function(...args){if(this.name==='captures')throw Error('Unbounded PNG scan');return original.apply(this,args);};
 try{const status=await summary();assert.equal(status.captureCount,13);assert.equal(status.pendingCaptures,13);assert.equal(status.localBytes,13*capture('one').png_base64.length);const gallery=await galleryRows(12);assert.equal(gallery.length,12);assert.equal(gallery.some(r=>r.id==='image-0'),false);}finally{IDBObjectStore.prototype.getAll=original;}
 await acknowledge('captures',['image-1']);await acknowledge('captures',['image-1']);assert.equal((await summary()).pendingCaptures,12);await clearSynced();assert.equal((await summary()).captureCount,12);
});
