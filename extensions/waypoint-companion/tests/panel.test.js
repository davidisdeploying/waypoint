import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {JSDOM} from 'jsdom';

async function panelFixture(initial={}){
 const dom=new JSDOM(await readFile(new URL('../panel.html',import.meta.url),'utf8'),{runScripts:'outside-only'});
 const style=dom.window.document.createElement('style');style.textContent=await readFile(new URL('../panel.css',import.meta.url),'utf8');dom.window.document.head.append(style);
 let value={title:'Study video',activeSeconds:42,recording:true,armed:true,capturing:true,connected:true,pendingEvents:0,pendingCaptures:0,captureCount:0,localBytes:0,...initial},tick;
 dom.window.chrome={runtime:{sendMessage:async({type})=>type==='panel-status'?structuredClone(value):{captures:[]}}};
 dom.window.setInterval=fn=>{tick=fn;return 1;};
 const code=await readFile(new URL('../panel.js',import.meta.url),'utf8');await dom.window.eval('(async()=>{'+code+'})()');
 return {dom,get:id=>dom.window.document.getElementById(id),update:async patch=>{value={...value,...patch};tick();for(let i=0;i<10;i++)await Promise.resolve();},close:()=>dom.window.close()};
}

test('panel presents capture recovery separately from watch time and sync success',async()=>{
 const panel=await panelFixture({captureHealth:{state:'recovering'}});
 try{
  assert.equal(panel.get('capture-health').textContent,'Adjusting slide capture to the new window size…');assert.equal(panel.get('capture-health').dataset.state,'recovering');assert.match(panel.get('state').textContent,/Recording/);assert.equal(panel.get('time').textContent,'0:42');
  await panel.update({captureHealth:{state:'blocked',message:'Keep the full video visible.'},error:'Sync unavailable'});assert.equal(panel.get('capture-health').dataset.state,'blocked');assert.equal(panel.get('error').hidden,false);
  await panel.update({error:null,lastSyncAt:new Date().toISOString()});assert.equal(panel.get('error').hidden,true);assert.equal(panel.get('capture-health').textContent,'Keep the full video visible.');
  await panel.update({captureHealth:{state:'ready'}});assert.equal(panel.get('capture-health').textContent,'Slide capture ready');assert.equal(panel.get('capture-health').dataset.state,'ready');
 }finally{panel.close();}
});
test('inactive failed capture retains actionable text, while explicit stop clears it and disables image actions',async()=>{
 const panel=await panelFixture({capturing:false,captureHealth:{state:'blocked',message:'Chrome ended slide capture. Select Waypoint on the study video to enable it again.'}});
 try{
  assert.equal(panel.get('capture-health').dataset.state,'blocked');assert.match(panel.get('capture-health').textContent,/Chrome ended/);assert.equal(panel.get('capture').disabled,true);assert.equal(panel.get('preview').disabled,true);assert.match(panel.get('state').textContent,/Recording/);
  await panel.update({armed:false,recording:false,captureHealth:null});assert.equal(panel.get('capture-health').dataset.state,'off');assert.match(panel.get('capture-health').textContent,/Slide capture is off/);
 }finally{panel.close();}
});
test('capture warning is bounded plain text and never interpreted as markup',async()=>{
 const panel=await panelFixture({captureHealth:{state:'blocked',message:'<img src=x onerror=alert(1)>'.repeat(12)}});
 try{assert.equal(panel.get('capture-health').children.length,0);assert.equal(panel.get('capture-health').textContent.length,180);assert.equal(panel.get('capture-health').getAttribute('role'),'status');assert.equal(panel.get('capture-health').getAttribute('aria-live'),'polite');}finally{panel.close();}
});
test('deferred geometry retry displays adjustment status while capture buttons remain disabled',async()=>{
 const panel=await panelFixture({capturing:false,captureHealth:{state:'recovering'}});
 try{assert.equal(panel.get('capture-health').dataset.state,'recovering');assert.equal(panel.get('capture-health').textContent,'Adjusting slide capture to the new window size…');assert.equal(panel.get('capture').disabled,true);assert.match(panel.get('state').textContent,/Recording/);}finally{panel.close();}
});

test('Capture details stays collapsed and presents only bounded last-reported frame/window dimensions',async()=>{
 const panel=await panelFixture({captureHealth:{state:'blocked',message:'Waiting for matching video frames',frame:{width:1920,height:1080},viewport:{width:654,height:1299},at:Date.now(),captureSessionId:'private-session-never-rendered'}});
 try{
  const details=panel.dom.window.document.querySelector('.capture-details');assert.equal(details.open,false);assert.equal(details.querySelector('summary').textContent,'Capture details');assert.equal(panel.get('capture-frame-size').textContent,'1920 × 1080 px');assert.equal(panel.get('capture-viewport-size').textContent,'654 × 1299 px');assert.match(panel.get('capture-measured-at').textContent,/Last reported/);assert.equal(details.textContent.includes('private-session-never-rendered'),false);
  await panel.update({captureHealth:{state:'recovering',frame:{width:0,height:0},viewport:{width:1934,height:1299}}});assert.equal(panel.get('capture-frame-size').textContent,'No decoded frame yet');assert.equal(panel.get('capture-viewport-size').textContent,'1934 × 1299 px');
  await panel.update({captureHealth:{state:'ready',frame:{width:16385,height:100},viewport:{width:'654',height:1299}}});assert.equal(panel.get('capture-frame-size').textContent,'No decoded frame yet');assert.equal(panel.get('capture-viewport-size').textContent,'Not reported yet');
 }finally{panel.close();}
});

test('Capture details labels source-frame diagnostics as cached reports rather than a live heartbeat',async()=>{
 const at=Date.now(),lastFrameAt=at-12000,panel=await panelFixture({captureHealth:{state:'blocked',at,diagnostics:{frameSource:'processor',frameCount:2,lastFrameAt}}});
 try{
  assert.equal(panel.get('capture-frame-source').textContent,'Captured video track');assert.equal(panel.get('capture-frame-count').textContent,'2');assert.equal(panel.get('capture-last-frame').textContent,new Date(lastFrameAt).toLocaleTimeString());assert.equal(panel.get('capture-frame-count').previousElementSibling.textContent,'Frames seen at last report');
  await panel.update({captureHealth:{state:'recovering',at:at+1000,diagnostics:{frameSource:'none',frameCount:0,lastFrameAt:null}}});assert.equal(panel.get('capture-frame-source').textContent,'No frame reader');assert.equal(panel.get('capture-frame-count').textContent,'0');assert.equal(panel.get('capture-last-frame').textContent,'No frame reported yet');
  await panel.update({captureHealth:{state:'ready',at,diagnostics:{frameSource:'unknown',frameCount:-1,lastFrameAt:at+4000}}});assert.equal(panel.get('capture-frame-source').textContent,'Not reported yet');assert.equal(panel.get('capture-frame-count').textContent,'Not reported yet');assert.equal(panel.get('capture-last-frame').textContent,'No frame reported yet');
 }finally{panel.close();}
});

test('Recovery details show mapped safe stage and reason, never arbitrary diagnostic strings',async()=>{
 const panel=await panelFixture({captureHealth:{state:'blocked',detail:{stage:'request-stream',reason:'permission-denied'}}});
 try{assert.equal(panel.get('capture-recovery-detail').hidden,false);assert.equal(panel.dom.window.getComputedStyle(panel.get('capture-recovery-detail')).display,'flex');assert.equal(panel.get('capture-recovery-stage').textContent,'Requesting the selected tab');assert.match(panel.get('capture-recovery-reason').textContent,/Chrome did not allow/);
  await panel.update({captureHealth:{state:'blocked',detail:{stage:'private-stream-id',reason:'https://private.example/?token=secret'}}});assert.equal(panel.get('capture-recovery-detail').hidden,true);assert.equal(panel.dom.window.getComputedStyle(panel.get('capture-recovery-detail')).display,'none');assert.equal(panel.get('capture-recovery-reason-row').hidden,true);assert.equal(panel.get('capture-recovery-stage').textContent,'');assert.equal(panel.get('capture-recovery-reason').textContent,'');
 }finally{panel.close();}
});
