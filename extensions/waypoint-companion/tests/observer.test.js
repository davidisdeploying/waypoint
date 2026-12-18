import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {JSDOM} from 'jsdom';
import {randomUUID,webcrypto} from 'node:crypto';
const script=fs.readFileSync(new URL('../observer.js',import.meta.url),'utf8');
function fixture({crossOrigin=false}={}){
 const dom=new JSDOM('<!doctype html><iframe id="course"></iframe>',{url:'https://skillbuilder.aws/renderer/?actor=must-not-leak',runScripts:'outside-only',pretendToBeVisual:true});const w=dom.window;const frame=w.document.getElementById('course');
 frame.src=crossOrigin?'https://example.invalid/player':'https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html?actor=must-not-leak&openid=must-not-leak#/lessons/lesson_2';
 const doc=frame.contentDocument;doc.open();doc.write('<!doctype html><head><title>Source course</title></head><body><h1>Define the Benefits of the AWS Cloud</h1><video></video></body>');doc.close();
 const video=doc.querySelector('video'),h=doc.querySelector('h1');
 frame.getBoundingClientRect=()=>({left:100,top:100,width:800,height:450});Object.defineProperty(frame,'offsetWidth',{get:()=>800});Object.defineProperty(frame,'offsetHeight',{get:()=>450});
 h.getBoundingClientRect=()=>({left:0,top:0,width:500,height:30});video.getBoundingClientRect=()=>({left:20,top:10,width:760,height:400});
 const state={paused:true,ended:false,seeking:false,currentTime:15,readyState:4,playbackRate:1};for(const key of Object.keys(state))Object.defineProperty(video,key,{get:()=>state[key],configurable:true});Object.defineProperty(video,'currentSrc',{configurable:true,get:()=> 'https://skillbuilder.aws/media/lesson.mp4?signature=must-not-leak'});
 Object.defineProperty(w,'innerWidth',{value:1200});Object.defineProperty(w,'innerHeight',{value:800});w.crypto.randomUUID=randomUUID;Object.defineProperty(w.crypto,'subtle',{value:webcrypto.subtle});w.TextEncoder=TextEncoder;const sent=[],timers=[];let listener;
 w.setInterval=fn=>{timers.push(fn);return timers.length;};w.chrome={runtime:{id:'fixture',sendMessage:async m=>{sent.push(structuredClone(m));return {ok:true};},getURL:path=>'chrome-extension://fixture/'+path,onMessage:{addListener:fn=>{listener=fn;}}}};
 w.eval(script);return {dom,w,doc,video,state,sent,timers,request:(m,sender={id:'fixture',url:'chrome-extension://fixture/worker.js'})=>new Promise(resolve=>{const accepted=listener(m,sender,resolve);if(!accepted)resolve(undefined);})};
}
test('actual observer extracts same-origin renderer/CDS h1/native video and strips identity query parameters',()=>{
 const f=fixture();const sample=f.sent.at(-1).sample;assert.equal(sample.supported,true);assert.equal(sample.source.title,'Define the Benefits of the AWS Cloud');assert.ok(sample.source.url.endsWith('#/lessons/lesson_2'));assert.equal(JSON.stringify(sample).includes('must-not-leak'),false);assert.equal(sample.rect.x,120);assert.equal(sample.rect.y,110);assert.equal(sample.position,15);f.dom.window.close();
});
test('native pause fired while seeking reports seek rather than ending a visit',()=>{
 const f=fixture();f.state.paused=false;f.state.seeking=true;f.video.dispatchEvent(new f.doc.defaultView.Event('pause'));assert.equal(f.sent.at(-1).sample.reason,'seek');assert.equal(f.sent.at(-1).sample.playing,false);f.dom.window.close();
});
test('an inaccessible/non-admitted player origin does not create supported playback evidence',()=>{
 const f=fixture({crossOrigin:true});assert.equal(f.sent.at(-1).sample.supported,false);f.dom.window.close();
});

const para='The publisher explains how availability zones and fault tolerance keep cloud applications available during a failure.';
function transcriptPanel(f,{collapsed=false,lazy=false}={}){
 const button=f.doc.createElement('button');button.id='transcript-control';button.textContent='Video Transcript';button.setAttribute('aria-controls','transcript-panel');button.setAttribute('aria-expanded',String(!collapsed));f.doc.body.append(button);
 let clicks=0;
 const add=()=>{const section=f.doc.createElement('section');section.id='transcript-panel';section.setAttribute('aria-labelledby',button.id);section.innerHTML='<div class="blocks-accordion__description"><div class="fr-view"><p>  '+para+'  </p><p>Second paragraph preserves its source boundary.</p></div></div>';f.doc.body.append(section);};
 if(!lazy)add();button.addEventListener('click',()=>{clicks++;button.setAttribute('aria-expanded','true');if(lazy)f.w.setTimeout(add,30);});return {button,clicks:()=>clicks};
}
function extract(f){return f.request({type:'transcript-observe',enabled:true,source:f.sent[0].sample.source});}
test('expanded publisher accordion yields stable paragraphs and clean video identity without clicking',async()=>{
 const f=fixture(),panel=transcriptPanel(f);const result=await extract(f);assert.equal(result.state,'ready');assert.equal(panel.clicks(),0);assert.equal(result.text,para+'\n\nSecond paragraph preserves its source boundary.');assert.equal(result.extractor,'rise-accordion-v1');assert.match(result.video_key,/^[0-9a-f]{64}$/);assert.equal(JSON.stringify(result).includes('must-not-leak'),false);f.dom.window.close();
});
test('armed worker opens only exact lazy Video Transcript button and leaves it open',async()=>{
 const f=fixture(),panel=transcriptPanel(f,{collapsed:true,lazy:true});const result=await extract(f);assert.equal(result.state,'ready');assert.equal(panel.clicks(),1);assert.equal(panel.button.getAttribute('aria-expanded'),'true');assert.equal(f.state.paused,true);assert.equal(f.state.currentTime,15);f.dom.window.close();
});
test('transcript collection remains independent of viewport crop and scrolling',async()=>{
 const f=fixture();transcriptPanel(f);f.video.getBoundingClientRect=()=>({left:0,top:-1100,width:760,height:400});const result=await extract(f);assert.equal(result.state,'ready');f.dom.window.close();
});
test('source changes while publisher text settles discard the previous lesson text',async()=>{
 const f=fixture();transcriptPanel(f);f.w.setTimeout(()=>{f.doc.defaultView.location.hash='#/lessons/replaced';},30);const result=await extract(f);assert.equal(result.state,'source-changed');assert.equal(result.text,undefined);f.dom.window.close();
});
test('ambiguous videos or transcript buttons never open a panel',async()=>{
 for(const kind of ['video','button']){const f=fixture(),panel=transcriptPanel(f,{collapsed:true});if(kind==='video'){const second=f.video.cloneNode();second.getBoundingClientRect=f.video.getBoundingClientRect;f.doc.body.append(second);}else{const second=panel.button.cloneNode(true);second.id='other';f.doc.body.append(second);}assert.equal((await extract(f)).state,'ambiguous');assert.equal(panel.clicks(),0);f.dom.window.close();}
});
test('unarmed, hidden, page and panel callers cannot trigger publisher accordion clicks',async()=>{
 const f=fixture(),panel=transcriptPanel(f,{collapsed:true});assert.equal((await f.request({type:'transcript-observe',enabled:false})).state,'ineligible');
 for(const sender of [{id:'foreign',url:'https://evil.example'},{id:'fixture',url:'https://skillbuilder.aws/renderer/',tab:{id:1}},{id:'fixture',url:'chrome-extension://fixture/panel.html'}])assert.equal(await f.request({type:'transcript-observe',enabled:true,source:f.sent[0].sample.source},sender),undefined);
 Object.defineProperty(f.w.document,'visibilityState',{get:()=> 'hidden'});assert.equal((await extract(f)).state,'ineligible');assert.equal(panel.clicks(),0);f.dom.window.close();
});
test('oversized publisher text is refused without returning the body',async()=>{
 const f=fixture();transcriptPanel(f);f.doc.querySelector('.fr-view p').textContent='a'.repeat(200001);const result=await extract(f);assert.equal(result.state,'oversized');assert.equal(result.text,undefined);f.dom.window.close();
});

test('observed Rise no-id button uses its exact nested accordion title as controlled section label',async()=>{
 const f=fixture(),panel=transcriptPanel(f,{collapsed:true});panel.button.removeAttribute('id');panel.button.innerHTML='<div class="blocks-accordion__title" id="title-cmx3zlyln00003b7pf0voylou"><div>Video Transcript</div></div>';
 f.doc.getElementById('transcript-panel').setAttribute('aria-labelledby','title-cmx3zlyln00003b7pf0voylou');
 const result=await extract(f);assert.equal(result.state,'ready');assert.equal(panel.clicks(),1);f.dom.window.close();
});
test('stable video key ignores signed query rotation and rejects a replaced native video source',async()=>{
 const f=fixture();transcriptPanel(f);let media='https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/assets/lesson.mp4?token=one';Object.defineProperty(f.video,'currentSrc',{get:()=>media,configurable:true});
 const first=await extract(f);media=media.replace('token=one','token=two');const second=await extract(f);assert.equal(first.video_key,second.video_key);
 media=media.replace('/lesson.mp4','/different.mp4');assert.equal((await f.request({type:'transcript-validate',source:first.source,video_key:first.video_key})).valid,false);f.dom.window.close();
});
test('blob video identity falls back to source plus ordinal, independent of ephemeral blob IDs',async()=>{
 const f=fixture();transcriptPanel(f);let media='blob:https://skillbuilder.aws/session-one';Object.defineProperty(f.video,'currentSrc',{get:()=>media,configurable:true});
 const first=await extract(f);media='blob:https://skillbuilder.aws/session-two';const second=await extract(f);assert.equal(first.video_key,second.video_key);assert.equal(first.text,second.text);f.dom.window.close();
});

test('a hidden transcript control is never opened even when its text matches',async()=>{
 const f=fixture(),panel=transcriptPanel(f,{collapsed:true});panel.button.style.display='none';assert.equal((await extract(f)).state,'unavailable');assert.equal(panel.clicks(),0);f.dom.window.close();
});

test('native waiting may report playing while readyState has not fallen; core must treat its reason as suspended',()=>{
 const f=fixture();f.state.paused=false;f.state.readyState=4;f.video.dispatchEvent(new f.doc.defaultView.Event('waiting'));const sample=f.sent.at(-1).sample;assert.equal(sample.reason,'buffering');assert.equal(sample.playing,true);assert.equal(sample.buffering,false);f.dom.window.close();
});
