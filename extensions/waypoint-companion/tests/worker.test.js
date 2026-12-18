import 'fake-indexeddb/auto';
import test from 'node:test';
import assert from 'node:assert/strict';
import {rows,setting,saveSetting,transact} from '../store.js';
import {measuredSeconds} from '../core.js';
const extension='fixture-extension';const origin='chrome-extension://'+extension+'/';
let contextsHook=null,contextLookups=0;
let streamHook=null;
let installed,startup,streamCalls=0,streamFailures=[],startHook=null,contextReply=null,stopHook=null;
let listener,click,currentTop='https://skillbuilder.aws/renderer/',focused=true,navigateDuringPreview=false,layoutDuringPreview=false,navigateDuringManual=false,failEventsOnce=false,currentSample,serial=0;
const fixedSource={url:'https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html#/lessons/lesson-2',title:'Define the Benefits of the AWS Cloud'};
function makeSample(extra={}){return {supported:true,source:fixedSource,clock_id:'11111111-1111-4111-8111-111111111111',recorded_at:new Date().toISOString(),mono_ms:1000+serial++,position:10,rate:1,playing:false,paused:true,visible:true,recentInteraction:true,media_key:'fixture-video',reason:'sample',rect:{x:0,y:0,width:800,height:450,viewportWidth:1200,viewportHeight:800},...extra};}
const event=()=>({addListener:()=>{}});let updated;let partialChunks=false,failChunkOnce=false,adDuringManual=false;const chunkUploads=[];
const captureStarts=[];let transcriptCandidate=null,failTranscriptOnce=false;const transcriptUploads=[];const capturesUploaded=[],eventBatches=[];let serverEpoch='fixture-epoch-generation';
globalThis.chrome={
 runtime:{id:extension,getURL:path=>origin+path,getManifest:()=>({version:'1.0.0'}),getContexts:async()=>{contextLookups++;return contextsHook?contextsHook():[{contextType:'OFFSCREEN_DOCUMENT'}];},onMessage:{addListener:fn=>{listener=fn;}},onInstalled:{addListener:fn=>{installed=fn;}},onStartup:{addListener:fn=>{startup=fn;}},sendMessage:async m=>{
  if(m.target!=='offscreen')return {};
  if(m.type==='start-capture'){captureStarts.push(structuredClone(m));if(startHook)return startHook(m);}
  if(m.type==='capture-context'&&contextReply)return structuredClone(contextReply);
  if(m.type==='stop-capture'&&stopHook)return stopHook(m);
  if(m.type==='preview-frame'){if(navigateDuringPreview){currentTop='https://skillbuilder.aws/parseAuth';currentSample={supported:false};}if(layoutDuringPreview)currentSample.rect.width-=100;return {ok:true,diagnostic:true,preview:'data:image/png;base64,fixture-preview'};}
  if(m.type==='manual-frame'){if(adDuringManual)currentSample={...currentSample,ad:true,playing:false,position:null};if(navigateDuringManual){currentTop='https://skillbuilder.aws/parseAuth';currentSample={supported:false};}const bytes=new TextEncoder().encode('synthetic-test-png');const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');return {ok:true,capture:{id:crypto.randomUUID(),visit_id:m.context.visitId,event_id:m.context.eventId,captured_at:new Date().toISOString(),png_base64:btoa('synthetic-test-png'),sha256:sha}};}
  return {ok:true};
 }},
 action:{onClicked:{addListener:fn=>{click=fn;}},setBadgeText:async()=>{},setBadgeBackgroundColor:async()=>{}},
 sidePanel:{open:async()=>{}},offscreen:{createDocument:async()=>{}},
 tabs:{get:async id=>({id,url:currentTop,windowId:1,active:true}),query:async()=>[{id:2,url:'https://waypoint.example.com/v2/companion'}],sendMessage:async(id,m)=>{
  if(m.type==='observe-now')return structuredClone(currentSample);
  if(m.type==='transcript-validate')return {valid:true};
  if(m.type==='transcript-observe')return transcriptCandidate?structuredClone(transcriptCandidate):{state:'unavailable'};
  if(m.type==='bridge-transcript-chunk'){chunkUploads.push(structuredClone(m.body));if(failChunkOnce&&m.body.chunk_index===1){failChunkOnce=false;return {ok:false,error:'Synthetic lost chunk acknowledgement',status:0};}const complete=!partialChunks&&m.body.chunk_index===m.body.chunk_count-1;return {ok:true,data:{saved_transcript_id:m.body.id,chunk_index:m.body.chunk_index,complete,...(complete?{transcript:{id:'33333333-3333-4333-8333-333333333333'}}:{})}};}
  if(m.type==='bridge-transcript'){transcriptUploads.push(structuredClone(m.body));if(failTranscriptOnce){failTranscriptOnce=false;return {ok:false,error:'Synthetic lost transcript acknowledgement',status:0};}return {ok:true,data:{saved_transcript_id:m.body.id,transcript:{id:'22222222-2222-4222-8222-222222222222'}}};}
  if(m.type==='bridge-connect')return {ok:true,data:{workspaceEpoch:serverEpoch}};
  if(m.type==='bridge-events'){eventBatches.push(m.body.events.map(e=>e.id));if(failEventsOnce){failEventsOnce=false;return {ok:false,error:'Synthetic lost acknowledgement',status:0};}return {ok:true,data:{saved_event_ids:m.body.events.map(e=>e.id)}};}
  if(m.type==='bridge-capture'){capturesUploaded.push(m.body);return {ok:true,data:{capture:{id:m.body.id}}};}
  return {ok:true};
 },update:async()=>{},create:async()=>{},onActivated:event(),onUpdated:{addListener:fn=>{updated=fn;}},onRemoved:event()},
 windows:{get:async()=>({focused}),onFocusChanged:event()},idle:{queryState:async()=> 'active',onStateChanged:event(),setDetectionInterval:()=>{}},
 tabCapture:{getMediaStreamId:async()=>{streamCalls++;if(streamFailures.length)throw Error(streamFailures.shift());if(streamHook)await streamHook();return 'synthetic-stream-id';}},commands:{onCommand:event()},alarms:{create:()=>{},onAlarm:event()}
};
await import('../worker.js');
const sender={id:extension,url:origin+'panel.html'};
function panel(type){return new Promise(resolve=>listener({type},sender,resolve));}
async function reset(){streamHook=null;contextsHook=null;contextLookups=0;streamCalls=0;streamFailures=[];startHook=null;contextReply=null;stopHook=null;await transact(['settings','events','captures','captureMeta','transcripts','transcriptMeta'],'readwrite',tx=>{for(const s of ['settings','events','captures','captureMeta','transcripts','transcriptMeta'])tx.objectStore(s).clear();});currentTop='https://skillbuilder.aws/renderer/';currentSample=makeSample();serverEpoch='fixture-epoch-generation';focused=true;navigateDuringPreview=false;layoutDuringPreview=false;navigateDuringManual=false;failEventsOnce=false;capturesUploaded.length=0;eventBatches.length=0;captureStarts.length=0;transcriptUploads.length=0;transcriptCandidate=null;failTranscriptOnce=false;partialChunks=false;failChunkOnce=false;adDuringManual=false;chunkUploads.length=0;await saveSetting('binding',{epoch:'fixture-epoch-generation'});}
async function arm(){click({id:1,url:currentTop,windowId:1,active:true});return panel('panel-preview');}
test('Check capture previews a paused native player without any study event, capture row or upload',async()=>{
 await reset();const result=await arm();assert.equal(result.ok,true);assert.equal(result.diagnostic,true);assert.ok(result.preview.startsWith('data:image/'));
 assert.equal((await rows('events')).length,0);assert.equal((await rows('captures')).length,0);assert.equal(capturesUploaded.length,0);
});
test('navigation during asynchronous PNG preview invalidates the preview instead of showing a login crop',async()=>{
 await reset();await arm();navigateDuringPreview=true;const result=await panel('panel-preview');assert.equal(result.ok,false);assert.equal(result.preview,undefined);assert.equal((await rows('captures')).length,0);assert.equal((await rows('events')).length,0);
});
test('manual paused capture uses a fresh zero-time source snapshot and exact PNG deduplication',async()=>{
 await reset();await arm();let result=await panel('panel-capture');assert.equal(result.ok,true);assert.equal(result.deduplicated,false);
 const events=(await rows('events')).map(r=>r.data).sort((a,b)=>a.sequence-b.sequence);assert.equal(events.length,2);assert.equal(measuredSeconds(events),0);assert.equal(events[0].playing,false);assert.equal(events[1].reason,'finish');assert.equal((await rows('captures')).length,1);
 currentSample=makeSample({mono_ms:2000});result=await panel('panel-capture');assert.equal(result.ok,true);assert.equal(result.deduplicated,true);assert.equal((await rows('captures')).length,1);
});
test('offscreen freshness request cannot return an old source after the top page becomes unsupported',async()=>{
 await reset();await arm();currentTop='https://skillbuilder.aws/parseAuth';currentSample={supported:false};const result=await new Promise(async resolve=>listener({type:'capture-context-now',captureSessionId:await setting('captureSessionId')},{id:extension,url:origin+'offscreen.html'},resolve));
 assert.equal(result.ok,false);assert.equal(await setting('captureContext'),null);
});
test('webpage and foreign extension messages cannot invoke panel controls',async()=>{
 await reset();let responded=false;const value=listener({type:'panel-connect'},{id:'other',url:'https://evil.example'},()=>{responded=true;});assert.equal(value,undefined);assert.equal(responded,false);
 listener({type:'panel-stop'},{id:extension,url:'https://skillbuilder.aws/renderer/',tab:{id:1,url:currentTop}},()=>{responded=true;});assert.equal(responded,false);assert.equal((await rows('events')).length,0);
});

async function waitUntil(check){for(let i=0;i<200;i++){if(await check())return;await new Promise(r=>setTimeout(r,2));}throw Error('Fixture operation did not settle: '+await setting('error')); }
test('layout changes during diagnostic PNG generation reject preview without recording anything',async()=>{
 await reset();await arm();layoutDuringPreview=true;const result=await panel('panel-preview');assert.equal(result.ok,false);assert.equal(result.preview,undefined);assert.equal((await rows('events')).length,0);assert.equal((await rows('captures')).length,0);
});
test('navigation during manual PNG generation discards the image and cannot manufacture elapsed time',async()=>{
 await reset();await arm();navigateDuringManual=true;const result=await panel('panel-capture');assert.equal(result.ok,false);assert.equal((await rows('captures')).length,0);assert.equal(measuredSeconds((await rows('events')).map(r=>r.data)),0);
});
test('lost server acknowledgement retains original event IDs and retries idempotently',async()=>{
 await reset();await arm();failEventsOnce=true;const stamp=Date.now();
 for(let i=0;i<3;i++){
  currentSample=makeSample({playing:true,paused:false,mono_ms:10000+i*5000,position:10+i*5,recorded_at:new Date(stamp+i*5000).toISOString()});
  await new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,url:currentTop,frameId:0,tab:{id:1,url:currentTop,windowId:1,active:true}},resolve));
 }
 await waitUntil(async()=>String(await setting('error')).includes('lost acknowledgement'));
 const first=(await rows('events')).filter(r=>!r.acked).map(r=>r.id).sort();assert.equal(first.length,3);assert.equal(eventBatches.length,1);
 await panel('panel-sync');await waitUntil(async()=>(await rows('events')).every(r=>r.acked));assert.deepEqual(eventBatches[0].slice().sort(),first);assert.deepEqual(eventBatches[1].slice().sort(),first);
});

test('workspace generation change stops inflight collection while preserving the old queue',async()=>{
 await reset();await arm();await panel('panel-capture');await waitUntil(async()=>(await rows('captures')).every(r=>r.acked));
 const oldEvents=(await rows('events')).length,oldCaptures=(await rows('captures')).length;serverEpoch='replacement-generation';const changed=await panel('panel-connect');assert.equal(changed.ok,false);assert.equal(await setting('quarantined'),true);assert.equal(await setting('captureContext'),null);assert.equal(await setting('armed'),null);
 const snapshot=await new Promise(async resolve=>listener({type:'capture-context-now',captureSessionId:await setting('captureSessionId')},{id:extension,url:origin+'offscreen.html'},resolve));assert.equal(snapshot.ok,false);assert.equal((await panel('panel-capture')).ok,false);assert.equal((await rows('events')).length,oldEvents);assert.equal((await rows('captures')).length,oldCaptures);
});

test('capture startup forwards the observed tall viewport instead of assuming a widescreen stream',async()=>{
 await reset();currentSample=makeSample({viewport:{width:1413,height:1293},rect:{x:200,y:200,width:1000,height:562,viewportWidth:1413,viewportHeight:1293}});
 const result=await arm();assert.equal(result.ok,true);assert.deepEqual(captureStarts.at(-1).viewport,{width:1413,height:1293});assert.equal((await panel('panel-status')).title,fixedSource.title);assert.equal((await rows('events')).length,0);
});

async function publisherCandidate(){const text='The publisher explains the relationship between availability zones and cloud fault tolerance.\n\nThis original paragraph stays separate.';return {state:'ready',source:fixedSource,text,sha256:Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),v=>v.toString(16).padStart(2,'0')).join(''),video_key:'a'.repeat(64),observed_at:new Date().toISOString(),language:'en',extractor:'rise-accordion-v1'};}
test('armed paused publisher transcript sync creates no visit, events or elapsed time; canonical dedup ACK is accepted',async()=>{
 await reset();transcriptCandidate=await publisherCandidate();await arm();await waitUntil(async()=>transcriptUploads.length===1&&(await panel('panel-status')).pendingTranscripts===0);
 assert.equal((await rows('events')).length,0);assert.equal((await rows('captures')).length,0);assert.equal((await rows('transcripts')).length,1);assert.equal((await panel('panel-status')).transcript.state,'synced');
 assert.equal((await panel('panel-status')).activeSeconds,0);assert.equal(transcriptUploads[0].workspaceEpoch,'fixture-epoch-generation');
});
test('lost transcript ACK keeps exact immutable request ID and text across retry and quarantined generations preserve queue',async()=>{
 await reset();transcriptCandidate=await publisherCandidate();failTranscriptOnce=true;await arm();await waitUntil(async()=>String(await setting('error')).includes('lost transcript acknowledgement'));
 const before=(await rows('transcripts'))[0];assert.equal((await panel('panel-status')).pendingTranscripts,1);assert.equal((await panel('panel-status')).transcript.state,'queued');
 await panel('panel-sync');await waitUntil(async()=>(await panel('panel-status')).pendingTranscripts===0);assert.deepEqual(transcriptUploads[0],transcriptUploads[1]);assert.equal(transcriptUploads[1].id,before.id);
 serverEpoch='different-generation';assert.equal((await panel('panel-connect')).ok,false);assert.equal(await setting('quarantined'),true);assert.equal((await rows('transcripts')).length,1);
});
test('unarmed or background source samples cannot collect publisher text',async()=>{
 await reset();transcriptCandidate=await publisherCandidate();await new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,frameId:0,tab:{id:1,url:currentTop}},resolve));assert.equal((await rows('transcripts')).length,0);
 focused=false;await arm();assert.equal((await rows('transcripts')).length,0);assert.equal(transcriptUploads.length,0);
});

const youtubeSource={url:'https://www.youtube.com/watch?v=7HKot-brXFE',title:'Recorded certification course'};
async function setYouTube({long=false}={}){
 currentTop=youtubeSource.url;currentSample=makeSample({source:youtubeSource,media_key:youtubeSource.url+'|native-1'});
 if(long){const text='[0:00] '+('Long cloud course captions with Unicode 漢🙂. '.repeat(12000).trim())+'\n\n[13:46:23] The final caption remains complete.';const sha=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),v=>v.toString(16).padStart(2,'0')).join('');transcriptCandidate={state:'ready',source:youtubeSource,text,sha256:await sha(text),video_key:await sha(youtubeSource.url),observed_at:new Date().toISOString(),language:'',extractor:'youtube-transcript-panel-v1'};}
}
test('YouTube video-ID navigation disarms and releases capture; tracking-only query changes retain the selected video',async()=>{
 await reset();await setYouTube();await arm();const stamp=Date.now();currentSample=makeSample({source:youtubeSource,media_key:youtubeSource.url+'|native-1',playing:true,paused:false,mono_ms:10000,recorded_at:new Date(stamp).toISOString()});
 await new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,frameId:0,tab:{id:1,url:currentTop}},resolve));const visit=(await setting('tracker')).visit_id;
 currentTop=youtubeSource.url+'&t=42&feature=share';updated(1,{url:currentTop});await panel('panel-preview');assert.equal((await setting('tracker')).visit_id,visit);assert.equal((await setting('armed')).sourceUrl,youtubeSource.url);
 currentTop='https://www.youtube.com/watch?v=abcdefghijk';updated(1,{url:currentTop});await waitUntil(async()=>await setting('armed')===null);assert.equal(await setting('tracker'),null);assert.equal(await setting('captureContext'),null);assert.equal(await setting('capturing'),false);
});
test('an ad start with plausible-looking progress credits no ambiguous tail and ad PNG races save no image',async()=>{
 await reset();await setYouTube();await arm();const stamp=Date.now();currentSample=makeSample({source:youtubeSource,media_key:youtubeSource.url+'|native-1',playing:true,paused:false,mono_ms:10000,position:15,recorded_at:new Date(stamp).toISOString()});
 const sample=()=>new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,frameId:0,tab:{id:1,url:currentTop}},resolve));await sample();currentSample={...currentSample,ad:true,position:19,mono_ms:14000,recorded_at:new Date(stamp+4000).toISOString()};await sample();assert.equal(measuredSeconds((await rows('events')).map(r=>r.data)),0);assert.equal(await setting('captureContext'),null);
 currentSample=makeSample({source:youtubeSource,media_key:youtubeSource.url+'|native-1'});adDuringManual=true;assert.equal((await panel('panel-capture')).ok,false);assert.equal((await rows('captures')).length,0);
});
test('long transcript partial ACKs never clear its complete queued body and full retry preserves every chunk ID/hash',async()=>{
 await reset();await setYouTube({long:true});partialChunks=true;await arm();await waitUntil(async()=>String(await setting('error')).includes('complete transcript'));
 const original=(await rows('transcripts'))[0];assert.equal((await panel('panel-status')).pendingTranscripts,1);assert.ok(chunkUploads.length>1);assert.equal(chunkUploads.map(p=>p.text).join(''),original.data.text);const first=structuredClone(chunkUploads);assert.ok(first.every(p=>p.id===original.id&&p.sha256===original.data.sha256));
 partialChunks=false;await panel('panel-sync');await waitUntil(async()=>(await panel('panel-status')).pendingTranscripts===0);assert.deepEqual(chunkUploads.slice(first.length),first);assert.equal((await panel('panel-status')).transcript.state,'synced');assert.equal((await rows('events')).length,0);
});
test('lost mid-upload chunk ACK restarts immutable chunks without changing the queued transcript identity',async()=>{
 await reset();await setYouTube({long:true});failChunkOnce=true;await arm();await waitUntil(async()=>String(await setting('error')).includes('lost chunk acknowledgement'));const original=(await rows('transcripts'))[0];assert.equal((await panel('panel-status')).pendingTranscripts,1);assert.equal(chunkUploads.length,2);
 await panel('panel-sync');await waitUntil(async()=>(await panel('panel-status')).pendingTranscripts===0);assert.deepEqual(chunkUploads[0],chunkUploads[2]);assert.deepEqual(chunkUploads[1],chunkUploads[3]);assert.equal((await rows('transcripts'))[0].id,original.id);assert.equal(transcriptUploads.length,0);
});

test('an existing legacy AWS armed tab cannot silently become an enabled YouTube video after upgrade',async()=>{
 await reset();await arm();const armed=await setting('armed');delete armed.sourceUrl;await saveSetting('armed',armed);await setYouTube();
 await new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,frameId:0,tab:{id:1,url:currentTop}},resolve));assert.equal(await setting('armed'),null);assert.equal(await setting('capturing'),false);assert.equal((await rows('events')).length,0);assert.equal((await rows('transcripts')).length,0);
});

test('AWS to YouTube same-tab onUpdated disarms immediately before any new-video sample',async()=>{
 await reset();await arm();assert.ok((await setting('armed')).sourceUrl.startsWith('https://skillbuilder.aws/'));currentTop=youtubeSource.url;updated(1,{url:currentTop});await waitUntil(async()=>await setting('armed')===null);assert.equal(await setting('capturing'),false);assert.equal((await rows('events')).length,0);
});

const offscreenSender={id:extension,url:origin+'offscreen.html'};
function offscreenMessage(message,from=offscreenSender){return new Promise(resolve=>{const accepted=listener(message,from,resolve);if(accepted!==true)resolve(undefined);});}
async function healthReport(state='blocked',extra={}){return {type:'capture-health',captureSessionId:await setting('captureSessionId'),state,message:state==='ready'?'Ready':'Frames need adjustment',at:Date.now(),viewport:structuredClone(currentSample.viewport||{width:1200,height:800}),frame:{width:1200,height:800},...extra};}
async function sampleNow(){return new Promise(resolve=>listener({type:'observer-sample',sample:currentSample},{id:extension,frameId:0,tab:{id:1,url:currentTop,windowId:1,active:true}},resolve));}
async function stableGeometry(){const g=await setting('captureGeometry');await saveSetting('captureGeometry',{...g,since:Date.now()-1000});}

test('capture health validates offscreen sender, nonce, bounds and time without trusting webpage messages',async()=>{
 await reset();await arm();const message=await healthReport();assert.equal((await offscreenMessage(message)).applied,true);
 assert.equal((await panel('panel-status')).captureHealth.state,'blocked');
 for(const from of [{id:'other',url:origin+'offscreen.html'},{...offscreenSender,tab:{id:1}},{id:extension,url:origin+'panel.html'}])assert.equal(await offscreenMessage({...message,state:'ready'},from),undefined);
 for(const extra of [{captureSessionId:crypto.randomUUID()},{state:'invented'},{message:'x'.repeat(181)},{at:Date.now()-31000},{at:Date.now()+3000},{frame:{width:100000,height:20}},{state:'ready',frame:{width:0,height:0}}])assert.equal((await offscreenMessage({...message,...extra})).applied,false);
 assert.equal((await panel('panel-status')).captureHealth.state,'blocked');
});
test('fire-and-forget start health never deadlocks the ordered worker and success sync cannot clear a blocked warning',async()=>{
 await reset();let pending;
 startHook=async m=>{assert.equal(await setting('captureSessionId'),m.captureSessionId);pending=offscreenMessage({...await healthReport('blocked'),captureSessionId:m.captureSessionId});return {ok:true};};
 await arm();assert.equal((await pending).applied,true);await panel('panel-connect');await panel('panel-sync');await waitUntil(async()=>await setting('lastSyncAt'));
 assert.equal((await panel('panel-status')).error,null);assert.equal((await panel('panel-status')).captureHealth.state,'blocked');
 assert.equal((await offscreenMessage(await healthReport('ready',{at:Date.now()+1}))).applied,true);assert.equal((await panel('panel-status')).captureHealth.state,'ready');
});
test('context recovery ACK failure does not interrupt supported watch samples or transcript sync',async()=>{
 await reset();await arm();transcriptCandidate=await publisherCandidate();await saveSetting('transcriptCheck',null);contextReply={ok:false,state:'recovering',message:'Adjusting frames'};
 const stamp=Date.now();for(let i=0;i<2;i++){currentSample=makeSample({playing:true,paused:false,mono_ms:10000+i*5000,position:10+i*5,recorded_at:new Date(stamp+i*5000).toISOString()});assert.equal((await sampleNow()).ok,true);}
 await waitUntil(async()=>transcriptUploads.length===1);assert.equal(measuredSeconds((await rows('events')).map(r=>r.data)),5);assert.equal((await panel('panel-status')).captureHealth.state,'recovering');
});
test('stop, explicit pause and workspace quarantine invalidate old health and PNG callbacks',async()=>{
 for(const operation of ['panel-stop','panel-pause','quarantine']){
  await reset();await arm();const old=await setting('captureSessionId');await offscreenMessage(await healthReport());
  if(operation==='quarantine'){serverEpoch='changed-generation';await panel('panel-connect');}else await panel(operation);
  assert.equal(await setting('captureSessionId'),null);assert.equal((await panel('panel-status')).captureHealth,null);
  assert.equal((await offscreenMessage({...await healthReport('ready'),captureSessionId:old})).applied,false);
  assert.equal((await offscreenMessage({type:'captured-frame',captureSessionId:old,capture:{}})).stale,true);assert.equal((await rows('captures')).length,0);
 }
});
test('old callbacks cannot overwrite a replacement stream or enqueue a same-source stale PNG',async()=>{
 await reset();await arm();const old=await setting('captureSessionId');await arm();const current=await setting('captureSessionId');assert.notEqual(current,old);
 assert.equal((await offscreenMessage({...await healthReport('ready'),captureSessionId:old})).applied,false);
 assert.equal((await offscreenMessage({type:'capture-stopped',captureSessionId:old})).stale,true);
 assert.equal((await offscreenMessage({type:'captured-frame',captureSessionId:old,capture:{}})).stale,true);assert.equal(await setting('capturing'),true);assert.equal(await setting('captureSessionId'),current);
});
test('one bounded same-tab geometry restart uses a new nonce and flexible viewport without ending the learner visit',async()=>{
 await reset();await arm();currentSample=makeSample({playing:true,paused:false,mono_ms:10000});await sampleNow();await stableGeometry();
 const tracker=structuredClone(await setting('tracker')),context=structuredClone(await setting('captureContext')),events=structuredClone(await rows('events')),old=await setting('captureSessionId');
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>captureStarts.length===2);await panel('panel-status');
 assert.notEqual(await setting('captureSessionId'),old);assert.equal(captureStarts[1].layoutMode,undefined);assert.deepEqual(captureStarts[1].viewport,{width:1200,height:800});
 assert.deepEqual(await setting('tracker'),tracker);assert.equal((await setting('captureContext')).visitId,context.visitId);assert.equal((await setting('captureContext')).eventId,context.eventId);assert.deepEqual(await rows('events'),events);assert.equal(streamCalls,2);
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await new Promise(r=>setTimeout(r,50));assert.equal(captureStarts.length,2,'same incident must not recursively restart');
 await offscreenMessage(await healthReport('ready'));assert.equal((await panel('panel-status')).captureHealth.state,'ready');assert.equal((await setting('captureRestartLedger')).attempts.length,1);
});
test('geometry recovery validates native source, media, foreground and workspace before obtaining any replacement stream',async()=>{
 for(const mutate of [()=>{focused=false;},()=>{currentSample.media_key='different';},()=>{currentSample.source={...fixedSource,title:'Different source'};},()=>{currentSample.rect.width-=50;},async()=>{await saveSetting('binding',{epoch:'new-epoch'});}]){
  await reset();await arm();await stableGeometry();await mutate();await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await new Promise(r=>setTimeout(r,25));assert.equal(streamCalls,1);assert.equal(captureStarts.length,1);
 }
});
test('automatic restart denies a lost tab grant once, preserves study/queues and rejects late failed-stream frames',async()=>{
 await reset();await arm();currentSample=makeSample({playing:true,paused:false,mono_ms:10000});await sampleNow();await stableGeometry();const tracker=await setting('tracker'),events=await rows('events');streamFailures=['Extension has not been invoked for the current page'];
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>await setting('capturing')===false);const failed=await setting('captureSessionId');
 assert.equal(streamCalls,2);assert.deepEqual(await setting('tracker'),tracker);assert.deepEqual(await rows('events'),events);assert.ok(await setting('armed'));assert.equal((await panel('panel-status')).captureHealth.state,'blocked');
 assert.equal((await offscreenMessage(await healthReport('ready'))).applied,false);assert.equal((await offscreenMessage({type:'captured-frame',captureSessionId:failed,capture:{}})).stale,true);assert.equal((await offscreenMessage({type:'capture-stopped',captureSessionId:failed})).stale,true);assert.deepEqual(await setting('tracker'),tracker);
 await panel('panel-sync');await waitUntil(async()=>await setting('lastSyncAt'));assert.equal((await panel('panel-status')).captureHealth.state,'blocked');
});
test('automatic restart retries only the old-stream registry busy response with a bounded retry budget',async()=>{
 await reset();await arm();await stableGeometry();streamFailures=['Cannot capture a tab with an active stream.'];await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>captureStarts.length===2);assert.equal(streamCalls,3);
});
test('recovery global resource cap and geometry cooldown never start an unbounded stream loop',async()=>{
 await reset();await arm();await stableGeometry();await saveSetting('captureRestartLedger',{attempts:Array(10).fill(Date.now()),incidents:[]});await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await new Promise(r=>setTimeout(r,25));assert.equal(streamCalls,1);
 await saveSetting('captureRestartLedger',{attempts:[Date.now()],incidents:[]});await offscreenMessage(await healthReport('blocked',{restartRequired:true,at:Date.now()+1}));await new Promise(r=>setTimeout(r,25));assert.equal(streamCalls,1);await panel('panel-stop');
});
test('update/install and browser startup close stale armed visits at last evidence and preserve pending rows and binding',async()=>{
 for(const lifecycle of [installed,startup]){
  await reset();await arm();currentSample=makeSample({playing:true,paused:false,mono_ms:10000});await sampleNow();
  const before=await rows('events'),binding=await setting('binding');await offscreenMessage(await healthReport());lifecycle({reason:'update'});await panel('panel-status');await waitUntil(async()=>await setting('armed')===null);
  assert.equal(await setting('tracker'),null);assert.equal(await setting('capturing'),false);assert.equal(await setting('captureSessionId'),null);assert.equal((await panel('panel-status')).captureHealth,null);assert.deepEqual(await setting('binding'),binding);
  const after=await rows('events');assert.equal(after.length,before.length+1);assert.deepEqual(after.find(x=>x.id===before[0].id),before[0]);assert.equal(measuredSeconds(after.map(x=>x.data)),0);assert.equal(after.find(x=>x.data.reason==='finish').data.recorded_at,before.at(-1).data.recorded_at);
 }
});

test('queued supported native samples stay chronological while a delayed recovery validates fresh geometry only',async()=>{
 await reset();await arm();const stamp=Date.now();currentSample=makeSample({playing:true,paused:false,mono_ms:10000,position:10,recorded_at:new Date(stamp).toISOString()});await sampleNow();await stableGeometry();const visit=(await setting('tracker')).visit_id;
 let release;startHook=()=>new Promise(resolve=>{release=resolve;});await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>Boolean(release));
 currentSample=makeSample({playing:true,paused:false,mono_ms:15000,position:15,recorded_at:new Date(stamp+5000).toISOString()});const first=sampleNow();
 currentSample=makeSample({playing:true,paused:false,mono_ms:20000,position:20,recorded_at:new Date(stamp+10000).toISOString()});const second=sampleNow();release({ok:true});await Promise.all([first,second]);
 const events=(await rows('events')).map(x=>x.data).sort((a,b)=>a.sequence-b.sequence);assert.equal((await setting('tracker')).visit_id,visit);assert.deepEqual(events.map(x=>x.mono_ms),[10000,15000,20000]);assert.equal(measuredSeconds(events),10);assert.equal(new Set(events.map(x=>x.visit_id)).size,1);
});
test('source changes during replacement start reject the new stream without adding learner evidence',async()=>{
 await reset();await arm();await stableGeometry();const events=await rows('events');startHook=async()=>{currentSample.media_key='changed-during-start';return {ok:true};};await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>await setting('capturing')===false);
 assert.equal((await panel('panel-status')).captureHealth.state,'blocked');assert.deepEqual(await rows('events'),events);assert.equal(await setting('captureContext'),null);
});
test('an explicit pause received during recovery cancels replacement and late ready cannot re-arm it',async()=>{
 await reset();await arm();await stableGeometry();let release;startHook=()=>new Promise(resolve=>{release=resolve;});await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>Boolean(release));const id=await setting('captureSessionId');
 const paused=panel('panel-pause');release({ok:true});await paused;assert.equal(await setting('capturing'),false);assert.equal(await setting('armed'),null);assert.equal(await setting('captureSessionId'),null);assert.equal((await offscreenMessage({...await healthReport('ready'),captureSessionId:id})).applied,false);
});
test('explicit capture start failure clears its ownership and retains existing queues',async()=>{
 await reset();await arm();await panel('panel-capture');await waitUntil(async()=>(await rows('captures')).every(r=>r.acked));const before=await rows('captures');streamFailures=['User denied tab capture'];click({id:1,url:currentTop,windowId:1,active:true});await panel('panel-status');await waitUntil(async()=>String(await setting('error')).includes('denied'));
 assert.equal(await setting('captureSessionId'),null);assert.equal(await setting('capturing'),false);assert.equal(await setting('captureHealth'),null);assert.deepEqual(await rows('captures'),before);
});

test('Chrome stream ending retains an actionable inactive warning without accepting late health or images',async()=>{
 await reset();await arm();const id=await setting('captureSessionId');await offscreenMessage(await healthReport('ready'));assert.equal((await offscreenMessage({type:'capture-stopped',captureSessionId:id})).ok,true);
 const state=await panel('panel-status');assert.equal(state.capturing,false);assert.equal(state.captureHealth.state,'blocked');assert.match(state.captureHealth.message,/Chrome ended/);assert.equal(await setting('captureContext'),null);
 assert.equal((await offscreenMessage(await healthReport('ready'))).applied,false);assert.equal((await offscreenMessage({type:'captured-frame',captureSessionId:id,capture:{}})).stale,true);assert.equal(streamCalls,1);
});

test('recovery never awaits document discovery that could deliver a stale start after cancellation',async()=>{
 await reset();await arm();await stableGeometry();const before=contextLookups;contextsHook=()=>new Promise(()=>{});
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>captureStarts.length===2);await panel('panel-status');
 assert.equal(contextLookups,before,'existing stream recovery must use direct offscreen messages');assert.equal(await setting('capturing'),true);assert.equal(captureStarts.at(-1).layoutMode,undefined);contextsHook=null;
});
async function waitRecovery(check){for(let i=0;i<1600;i++){if(await check())return;await new Promise(r=>setTimeout(r,2));}throw Error('Recovery fixture did not settle: '+JSON.stringify(await panel('panel-status')));}
function resizeSample(width,height){currentSample={...currentSample,viewport:{width,height},rect:{x:0,y:0,width:800,height:450,viewportWidth:width,viewportHeight:height}};}

test('viewport changes during replacement update fresh geometry in place with no extra stream or study evidence',async()=>{
 await reset();await arm();currentSample=makeSample({playing:true,paused:false,mono_ms:10000});await sampleNow();await stableGeometry();const events=await rows('events'),tracker=await setting('tracker');
 startHook=async()=>{resizeSample(1000,900);return {ok:true};};await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitRecovery(async()=>captureStarts.length===2&&await setting('capturing')===true);await panel('panel-status');
 assert.equal(await setting('captureRestartPending'),false);assert.deepEqual((await setting('captureContext')).viewport,{width:1000,height:900});assert.deepEqual(await setting('tracker'),tracker);assert.deepEqual(await rows('events'),events);assert.equal(streamCalls,2);
});
test('native UI viewport growth on stop and shrink on start uses exactly one flexible renewal and its final fresh crop',async()=>{
 await reset();resizeSample(1934,1299);await arm();currentSample={...currentSample,playing:true,paused:false,mono_ms:10000};await sampleNow();await stableGeometry();const tracker=await setting('tracker'),events=await rows('events'),old=await setting('captureSessionId');
 stopHook=async()=>{resizeSample(1934,1355);return {ok:true};};startHook=async m=>{assert.equal(m.layoutMode,undefined);assert.deepEqual(m.viewport,{width:1934,height:1355});assert.deepEqual(m.initialContext.viewport,m.viewport);assert.equal(m.initialContext.automatic,false);resizeSample(1934,1299);return {ok:true};};
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitRecovery(async()=>captureStarts.length===2&&await setting('capturing')===true);await panel('panel-status');
 const final=await setting('captureContext');assert.deepEqual(final.viewport,{width:1934,height:1299});assert.equal(final.rect.aspect,1934/1299);assert.equal(await setting('captureRestartPending'),false);assert.equal(streamCalls,2);assert.deepEqual(await setting('tracker'),tracker);assert.deepEqual(await rows('events'),events);assert.equal((await offscreenMessage({type:'captured-frame',captureSessionId:old,capture:{}})).stale,true);await new Promise(r=>setTimeout(r,30));assert.equal(captureStarts.length,2);
});
test('rapid native geometry changes during the owned renewal gap are adopted in place without a stop loop',async()=>{
 await reset();await arm();await stableGeometry();const before=await rows('events');let stops=0;stopHook=async()=>{stops++;resizeSample(1000,900);return {ok:true};};streamHook=async()=>resizeSample(1100,1000);startHook=async m=>{assert.deepEqual(m.viewport,{width:1100,height:1000});resizeSample(1200,800);return {ok:true};};
 await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitRecovery(async()=>captureStarts.length===2&&await setting('capturing')===true);await panel('panel-status');assert.equal(stops,1);assert.equal(streamCalls,2);assert.deepEqual((await setting('captureContext')).viewport,{width:1200,height:800});assert.deepEqual(await rows('events'),before);
});
async function enterPendingGeometry(){const report=await healthReport('blocked',{restartRequired:true});resizeSample(1000,900);await offscreenMessage(report);await waitUntil(async()=>await setting('captureRestartPending')===true);}
test('a pre-renewal geometry incident still debounces and a later A geometry can recover without a ready frame',async()=>{
 await reset();await arm();await stableGeometry();await enterPendingGeometry();const incident=(await setting('captureGeometry')).incidentId;resizeSample(1200,800);await sampleNow();assert.notEqual((await setting('captureGeometry')).incidentId,incident);await waitRecovery(async()=>captureStarts.length===2&&await setting('capturing')===true);assert.deepEqual(captureStarts.at(-1).viewport,{width:1200,height:800});assert.equal((await rows('events')).length,0);
});
test('pending pre-renewal geometry stops at the global budget, and source or media changes never re-arm it',async()=>{
 for(const mode of ['budget','source','media']){
  await reset();await arm();await stableGeometry();await enterPendingGeometry();
  if(mode==='budget')await saveSetting('captureRestartLedger',{attempts:Array(10).fill(Date.now()),incidents:[]});else if(mode==='source')currentSample={...currentSample,source:{...fixedSource,title:'Changed source'}};else currentSample.media_key='new-media';
  await waitRecovery(async()=>await setting('captureRestartPending')===false);assert.equal(await setting('capturing'),false);assert.equal((await panel('panel-status')).captureHealth.state,'blocked');assert.match((await panel('panel-status')).captureHealth.message,mode==='budget'?/could not adjust/:/source changed/);assert.equal(captureStarts.length,1);assert.equal((await rows('events')).length,0);
 }
});
test('Stop cancels a deferred pre-renewal geometry restart and clears its inactive transitional health',async()=>{
 await reset();await arm();await stableGeometry();await enterPendingGeometry();await panel('panel-stop');assert.equal(await setting('captureRestartPending'),false);assert.equal(await setting('captureSessionId'),null);assert.equal((await panel('panel-status')).captureHealth,null);await new Promise(r=>setTimeout(r,800));assert.equal(captureStarts.length,1);
});
test('a real observer sample during pending B recovery adopts final C geometry and eventually captures C automatically',async()=>{
 await reset();await arm();await stableGeometry();await enterPendingGeometry();resizeSample(1100,1000);assert.equal((await sampleNow()).ok,true);assert.deepEqual((await panel('panel-status')).captureHealth.viewport,{width:1100,height:1000});assert.equal((await rows('events')).length,0);
 await waitRecovery(async()=>captureStarts.length===2&&await setting('capturing')===true);assert.deepEqual(captureStarts.at(-1).viewport,{width:1100,height:1000});assert.equal(await setting('captureRestartPending'),false);assert.equal((await rows('events')).length,0);
});
test('a pending observer cannot silently adopt another source, native media, or workspace for slide recovery',async()=>{
 for(const mode of ['source','media','epoch']){
  await reset();await arm();await stableGeometry();await enterPendingGeometry();
  if(mode==='source')currentSample.source={...fixedSource,title:'Another lesson'};else if(mode==='media')currentSample.media_key='another-native-video';else await saveSetting('binding',{epoch:'different-generation'});
  await sampleNow();assert.equal(await setting('captureRestartPending'),false);assert.equal(await setting('capturing'),false);assert.equal((await panel('panel-status')).captureHealth.state,'blocked');assert.match((await panel('panel-status')).captureHealth.message,/source changed/);assert.equal(captureStarts.length,1);await panel('panel-stop');
 }
});
test('paused initial capture passes a freshly validated non-recording context before its first native presentation',async()=>{
 await reset();await arm();const start=captureStarts[0],c=start.initialContext;assert.equal(c.captureSessionId,start.captureSessionId);assert.deepEqual(c.source,fixedSource);assert.deepEqual(c.viewport,start.viewport);assert.equal(c.foreground,true);assert.equal(c.automatic,false);assert.equal(c.visitId,null);assert.equal(c.eventId,null);assert.equal(c.mediaKey,'fixture-video');assert.equal(c.rect.width,800/1200);assert.ok(Math.abs(Date.now()-c.seenAt)<1000);assert.equal((await rows('events')).length,0);
});
test('initial capture rejects a changed source, native media or lost foreground after Chrome issues a stream id',async()=>{
 for(const mode of ['source','media','foreground']){
  await reset();streamHook=async()=>{if(mode==='source')currentSample.source={...fixedSource,title:'Changed while acquiring stream'};else if(mode==='media')currentSample.media_key='replacement-video';else focused=false;};
  await arm();assert.equal(captureStarts.length,0);assert.equal(await setting('captureSessionId'),null);assert.equal((await rows('events')).length,0);assert.equal((await rows('captures')).length,0);
 }
});
test('bounded flexible recovery seeds its native layout barrier without automatic capture or synthetic time',async()=>{
 await reset();await arm();await stableGeometry();const before=await rows('events');await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>captureStarts.length===2);const start=captureStarts.at(-1);assert.equal(start.initialContext.captureSessionId,start.captureSessionId);assert.deepEqual(start.initialContext.viewport,start.viewport);assert.equal(start.initialContext.foreground,true);assert.equal(start.initialContext.automatic,false);assert.deepEqual(await rows('events'),before);
});

test('bounded native-frame diagnostics are picked privately without revealing session or arbitrary payload fields',async()=>{
 await reset();await arm();const at=Date.now(),diagnostics={frameSource:'processor',frameCount:1,lastFrameAt:at,arbitrary:'never expose this',captureSessionId:'private-owner'};
 assert.equal((await offscreenMessage(await healthReport('ready',{at,diagnostics}))).applied,true);let s=await panel('panel-status');assert.deepEqual(s.captureHealth.diagnostics,{frameSource:'processor',frameCount:1,lastFrameAt:at});assert.equal(Object.hasOwn(s.captureHealth,'captureSessionId'),false);
 await panel('panel-sync');await waitUntil(async()=>await setting('lastSyncAt'));assert.deepEqual((await panel('panel-status')).captureHealth.diagnostics,s.captureHealth.diagnostics);
 for(const invalid of [{frameSource:'unknown',frameCount:1,lastFrameAt:at},{frameSource:'processor',frameCount:1000000001,lastFrameAt:at},{frameSource:'processor',frameCount:0,lastFrameAt:at},{frameSource:'processor',frameCount:1,lastFrameAt:at+4000},{frameSource:'processor',frameCount:1,lastFrameAt:'now'}]){
  await offscreenMessage(await healthReport('ready',{at:Date.now()+1,diagnostics:invalid}));assert.equal((await panel('panel-status')).captureHealth.diagnostics,null);
 }
 await offscreenMessage(await healthReport('recovering',{at:Date.now()+2,diagnostics:{frameSource:'none',frameCount:0,lastFrameAt:null}}));assert.deepEqual((await panel('panel-status')).captureHealth.diagnostics,{frameSource:'none',frameCount:0,lastFrameAt:null});
});

test('recovery failures retain a safe stage/category without storing raw browser errors or stream identifiers',async()=>{
 for(const [failure,reason] of [['Extension has not been invoked for the current page','permission-denied'],['Constraint not satisfied','constraints'],['private-stream-123 https://example.test/?token=secret-bearer sk-fake-private','browser-error']]){
  await reset();await arm();await stableGeometry();streamFailures=[failure];await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>await setting('capturing')===false);
  const s=await panel('panel-status');assert.deepEqual(s.captureHealth.detail,{stage:'request-stream',reason});assert.equal(JSON.stringify(await setting('captureHealth')).includes(failure),false);assert.equal(JSON.stringify(s.captureHealth).includes('private-stream'),false);assert.equal(JSON.stringify(s.captureHealth).includes('secret-bearer'),false);assert.equal(JSON.stringify(s.captureHealth).includes('sk-fake'),false);
 }
});
test('capture status rejects unrecognized recovery detail fields and arbitrary strings',async()=>{
 await reset();await arm();const id=await setting('captureSessionId');await saveSetting('captureHealth',{captureSessionId:id,state:'blocked',message:'Capture paused',at:Date.now(),viewport:{width:1200,height:800},frame:{width:1200,height:800},detail:{stage:'https://private.example/stream-secret',reason:'secret'.repeat(1000)}});assert.equal((await panel('panel-status')).captureHealth.detail,null);
});

test('same-session ready reports for a superseded viewport or mismatched frame aspect cannot overwrite current recovery',async()=>{
 await reset();await arm();await stableGeometry();stopHook=async()=>{resizeSample(1200,856);return {ok:true};};startHook=async()=>{resizeSample(1200,800);return {ok:true};};await offscreenMessage(await healthReport('blocked',{restartRequired:true}));await waitUntil(async()=>captureStarts.length===2);await panel('panel-status');
 const old=await healthReport('ready',{viewport:{width:1200,height:856},frame:{width:1200,height:856},at:Date.now()+1});assert.equal((await offscreenMessage(old)).applied,false);assert.notEqual((await panel('panel-status')).captureHealth.state,'ready');
 assert.equal((await offscreenMessage(await healthReport('ready',{frame:{width:1920,height:1080},at:Date.now()+2}))).applied,false);
 assert.equal((await offscreenMessage(await healthReport('ready',{frame:{width:1200,height:799},at:Date.now()+3}))).applied,true);assert.equal((await panel('panel-status')).captureHealth.state,'ready');
});
