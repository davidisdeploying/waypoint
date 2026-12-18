import 'fake-indexeddb/auto';
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {textSha256} from '../core.js';
import * as current from '../store.js';
test('actual prior 1.0.1 store API with only open-version compatibility reads original evidence and retains pending transcript',async()=>{
 const binding={epoch:'original-private-workspace'};await current.saveSetting('binding',binding);
 const event={id:'original-event',device_id:'device',visit_id:'visit',sequence:0};await current.queueEvent(event,binding.epoch);
 const capture={id:'original-image',visit_id:'visit',event_id:event.id,sha256:'a'.repeat(64),captured_at:'2026-12-01T01:00:00Z',png_base64:'original-private-png'};await current.queueCapture(capture,binding.epoch,'source');
 const text='The publisher transcript remains queued through a compatible emergency code rollback.';
 await current.queueTranscript({id:'pending-transcript',source:{url:'https://skillbuilder.aws/learn/lesson',title:'Lesson'},video_key:'b'.repeat(64),text,sha256:await textSha256(text),observed_at:'2026-12-01T01:00:00Z',language:'en',extractor:'rise-accordion-v1'},binding.epoch);
 const original=fs.readFileSync(new URL('./fixtures/store-v1.fixture',import.meta.url),'utf8');assert.ok(original.includes("indexedDB.open('waypoint-companion-v1',1)"));
 const patched=original.replace("indexedDB.open('waypoint-companion-v1',1)","indexedDB.open('waypoint-companion-v1',2)");
 // Resolve the historical fixture's core import for this isolated data-URL loader;
 // this is not a runtime behavior change to the rollback source.
 const loadable=patched.replace("'./core.js'",JSON.stringify(new URL('../core.js',import.meta.url).href));
 const prior=await import('data:text/javascript;base64,'+Buffer.from(loadable).toString('base64'));
 assert.deepEqual(await prior.setting('binding'),binding);assert.deepEqual((await prior.rows('events'))[0].data,event);assert.deepEqual((await prior.rows('captures'))[0].data,capture);
 assert.equal((await prior.database()).version,2);assert.equal((await current.pendingTranscriptMetadata()).length,1);assert.equal((await current.transcriptById('pending-transcript')).data.text,text);
});
