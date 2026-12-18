import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import fs from 'node:fs';
const source=fs.readFileSync(new URL('../bridge.js',import.meta.url),'utf8');
function fixture(){
 let listener;const calls=[],published=[];const window={dispatchEvent:e=>published.push(e)};window.top=window;
 const chrome={runtime:{id:'fixture-extension',getURL:path=>'chrome-extension://fixture-extension/'+path,getManifest:()=>({version:'1.0.0'}),onMessage:{addListener:fn=>{listener=fn;}},sendMessage:async()=>({connected:false})}};
 const fetch=async(path,options)=>{calls.push({path,options});return {ok:true,status:200,headers:{get:()=> 'application/json'},json:async()=>path.includes('csrf-token')?{csrf_token:'synthetic-csrf'}:{workspaceEpoch:'synthetic-epoch',saved_event_ids:['one']}};};
 const context={window,document:{documentElement:{dataset:{}}},location:{origin:'https://waypoint.example.com'},chrome,fetch,AbortController,setTimeout,clearTimeout,CustomEvent:class{constructor(type,{detail}){this.type=type;this.detail=detail;}}};vm.runInNewContext(source,context);
 return {calls,published,context,listener:()=>listener,call:(message,sender={id:'fixture-extension',url:'chrome-extension://fixture-extension/worker.js'})=>new Promise(resolve=>listener(message,sender,resolve))};
}
test('bridge rejects another extension sender without performing any authenticated fetch',()=>{
 const f=fixture();let response=false;assert.equal(f.listener()({type:'bridge-connect'},{id:'different-extension'},()=>{response=true;}),undefined);assert.equal(response,false);assert.equal(f.calls.length,0);
});
test('bridge uses only fixed private endpoints with same-origin CSRF and redirect refusal',async()=>{
 const f=fixture();const r=await f.call({type:'bridge-events',path:'https://evil.example/steal',body:{workspaceEpoch:'fixture',events:[]}});assert.equal(r.ok,true);assert.deepEqual(f.calls.map(c=>c.path),['/api/v2/study/csrf-token','/api/v2/study/companion/events']);
 for(const c of f.calls){assert.equal(c.options.credentials,'same-origin');assert.equal(c.options.redirect,'error');}
 assert.equal(f.calls[1].options.headers['X-CSRF-Token'],'synthetic-csrf');
 let response=false;f.listener()({type:'fetch-any-url',url:'https://evil.example'},{id:'fixture-extension'},()=>{response=true;});assert.equal(response,false);assert.equal(f.calls.length,2);
});
test('bridge publishes bounded UX status only, never the workspace epoch or arbitrary sender data',async()=>{
 const f=fixture();await f.call({type:'companion-status',status:{connected:true,pendingEvents:2,pendingCaptures:3,epoch:'must-not-leak',privateAnswers:'must-not-leak'}});
 const detail=f.published.at(-1).detail;assert.deepEqual(Object.keys(detail).sort(),['connected','installed','pendingCaptures','pendingEvents','pendingTranscripts','version']);assert.equal(JSON.stringify(detail).includes('must-not-leak'),false);
});

test('bridge denies Skill Builder content-script and panel senders even when their extension id is correct',()=>{
 const f=fixture();for(const sender of [{id:'fixture-extension',tab:{id:1,url:'https://skillbuilder.aws/renderer/'},url:'https://skillbuilder.aws/renderer/'},{id:'fixture-extension',url:'chrome-extension://fixture-extension/panel.html'}]){let responded=false;assert.equal(f.listener()({type:'bridge-events',body:{events:[]}},sender,()=>{responded=true;}),undefined);assert.equal(responded,false);}assert.equal(f.calls.length,0);
});

test('transcript sync uses one fixed CSRF-protected route and exposes no text in page status',async()=>{
 const f=fixture();await f.call({type:'bridge-transcript',body:{workspaceEpoch:'synthetic',text:'private publisher source'},url:'https://evil.example'});
 assert.deepEqual(f.calls.map(c=>c.path),['/api/v2/study/csrf-token','/api/v2/study/companion/transcripts']);
 await f.call({type:'companion-status',status:{pendingTranscripts:2,text:'private publisher source',transcript:{text:'private publisher source'}}});
 assert.equal(f.published.at(-1).detail.pendingTranscripts,2);assert.equal(JSON.stringify(f.published.at(-1)).includes('private publisher source'),false);
});

test('long transcript chunks use the fixed first-party route and cannot choose another URL',async()=>{
 const f=fixture();await f.call({type:'bridge-transcript-chunk',path:'https://evil.example',body:{workspaceEpoch:'synthetic',id:'request',text:'private caption chunk',chunk_index:0,chunk_count:2}});assert.deepEqual(f.calls.map(c=>c.path),['/api/v2/study/csrf-token','/api/v2/study/companion/transcripts/chunks']);assert.equal(f.calls[1].options.credentials,'same-origin');assert.equal(f.calls[1].options.redirect,'error');
});
