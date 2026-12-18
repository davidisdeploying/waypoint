import test from 'node:test';
import assert from 'node:assert/strict';
import {cleanSourceUrl,normalizeRect,captureSize,consumeSample,closeVisit,captureSnapshot,measuredSeconds,frameFeatures,frameDistance,SlideSelector} from '../core.js';
const url='https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html#/lessons/Abc_1-2';
const base=Date.parse('2026-11-30T19:00:00Z');
const env={active:true,focused:true,locked:false,reading:false};
function sample(ms=0,extra={}){return {supported:true,source:{url,title:'Define the Benefits of the AWS Cloud'},clock_id:'11111111-1111-4111-8111-111111111111',recorded_at:new Date(base+ms).toISOString(),mono_ms:ms,position:ms/1000,rate:1,playing:true,visible:true,recentInteraction:true,media_key:'native-video',reason:'sample',...extra};}
function run(samples,environment=env){let state=null,events=[];for(const s of samples){const r=consumeSample(state,s,environment,'22222222-2222-4222-8222-222222222222');state=r.state;events.push(...r.events);}return {state,events};}
test('source removes actor/openid/registration/query and unknown fragments, preserves only safe lesson hash',()=>{
 assert.equal(cleanSourceUrl(url.replace('#','?actor=private&openid=private&registration=private#')),url);
 assert.equal(cleanSourceUrl('https://skillbuilder.aws/renderer/?actor=private#token'),'https://skillbuilder.aws/renderer/');
 for(const u of ['https://auth.skillbuilder.aws/login','https://skillbuilder.aws/login','https://skillbuilder.aws/parseAuth?x=1','https://evil.example/learn/a','https://skillbuilder.aws.evil.example/learn/a','https://user:password@skillbuilder.aws/learn/a'])assert.equal(cleanSourceUrl(u),null);
 assert.equal(cleanSourceUrl(url.split('#')[0]+'#openid=private'),url.split('#')[0]);
});
test('crop rejects partial/offscreen/nonfinite geometry and normalizes complete player only',()=>{
 const r={x:20,y:100,width:800,height:450,viewportWidth:1200,viewportHeight:800};
 assert.equal(normalizeRect(r).width,2/3);
 for(const bad of [{...r,x:-1},{...r,width:1400},{...r,height:0},{...r,x:NaN}])assert.equal(normalizeRect(bad),null);
});
test('playing video counts without keyboard activity while focus/lock boundaries do not start a visit',()=>{
 const r=run([sample(0,{recentInteraction:false}),sample(5000,{recentInteraction:false}),sample(10000,{recentInteraction:false,reason:'pause',playing:false,paused:true})]);
 assert.equal(measuredSeconds(r.events),10);assert.equal(r.state,null);
 assert.equal(run([sample()],{...env,focused:false}).events.length,0);
 assert.equal(run([sample()],{...env,locked:true}).events.length,0);
});
test('pause ends identity and return creates a new visit, rather than stretching the original',()=>{
 const r=run([sample(),sample(5000),sample(6000,{reason:'pause',paused:true,playing:false}),sample(120000),sample(125000)]);
 const starts=r.events.filter(e=>e.reason==='start');assert.equal(starts.length,2);assert.notEqual(starts[0].visit_id,starts[1].visit_id);assert.equal(measuredSeconds(r.events),11);
});
test('lost pause notification is recovered from the fresh native paused snapshot',()=>{
 const r=run([sample(),sample(5000,{playing:false,paused:true}),sample(10000)]);
 assert.equal(r.events[1].reason,'pause');assert.notEqual(r.events[0].visit_id,r.events[2].visit_id);
});
test('long sleep closes at last supported observation and creates a new visit without away time',()=>{
 const r=run([sample(),sample(5000),sample(3600000),sample(3605000)]);
 assert.equal(r.events[2].recorded_at,new Date(base+5000).toISOString());assert.equal(r.events[2].mono_ms,5000);
 assert.equal(measuredSeconds(r.events),10);assert.equal(r.events.filter(e=>e.reason==='start').length,2);
});
test('document clock restart and 1.3-second UTC drift start fresh identities before poisoning the immutable queue',()=>{
 const r=run([sample(),sample(5000),sample(6000,{recorded_at:new Date(base+7300).toISOString()}),sample(7000,{clock_id:crypto.randomUUID()})]);
 assert.equal(r.events.filter(e=>e.reason==='start').length,3);assert.equal(measuredSeconds(r.events),5);
});
test('seeking and buffering keep visit identity but exclude unsupported intervals',()=>{
 const r=run([sample(),sample(5000,{reason:'seek',seeking:true,playing:false,position:50}),sample(6000,{position:50}),sample(11000,{position:55,reason:'buffering',buffering:true,playing:false}),sample(14000,{position:55}),sample(19000,{position:60})]);
 assert.equal(r.events.filter(e=>e.reason==='start').length,1);assert.equal(measuredSeconds(r.events),10);
});
test('2x video consumes real elapsed seconds, rate transitions do not claim unsupported coverage',()=>{
 const r=run([sample(0,{rate:2}),sample(5000,{position:10,rate:2}),sample(10000,{position:20,rate:1}),sample(15000,{position:25,rate:1})]);
 assert.equal(measuredSeconds(r.events),10);
});
test('reading start never claims native playback, and reading idle closes its own visit',()=>{
 const r=run([sample(),sample(5000),sample(10000,{recentInteraction:false})],{...env,reading:true});
 assert.equal(r.events[0].mode,'reading');assert.equal(r.events[0].playing,false);assert.equal(r.events[0].position,null);
 assert.equal(measuredSeconds(r.events),10);assert.equal(r.events.at(-1).reason,'hidden');
});
test('leave without a fresh native sample closes at exact last-supported UTC/mono, zero tail',()=>{
 const r=run([sample(),sample(5000)]);const closed=closeVisit(r.state,'pagehide');
 assert.equal(closed.events[0].recorded_at,r.events[1].recorded_at);assert.equal(measuredSeconds([...r.events,...closed.events]),5);
});
test('manual paused capture context is a distinct contemporaneous zero-credit snapshot',()=>{
 const r=captureSnapshot(sample(90000,{playing:false,paused:true,position:10}),'22222222-2222-4222-8222-222222222222');
 assert.equal(r.events.length,2);assert.equal(r.events[0].reason,'start');assert.equal(r.events[1].reason,'finish');assert.equal(r.events[0].recorded_at,r.events[1].recorded_at);assert.equal(measuredSeconds(r.events),0);assert.equal(r.events[0].eligible,false);
});
test('overlapping independent source visits are unioned once in local observed totals',()=>{
 const a=run([sample(),sample(5000)]).events,b=run([sample(),sample(5000)]).events;assert.equal(measuredSeconds([...a,...b]),5);
});
function textSlide({bullet=0,presenter=0}={}){
 const w=480,h=270,data=new Uint8ClampedArray(w*h*4);data.fill(255);
 function ink(x,y,width,height,value=25){for(let dy=y;dy<y+height;dy++)for(let dx=x;dx<x+width;dx++){const i=(dy*w+dx)*4;data[i]=data[i+1]=data[i+2]=value;}}
 // Sparse text-like glyphs on a white slide, with a moving presenter band.
 for(let x=18;x<240;x+=12)ink(x,20,7,3);
 for(let line=0;line<3+bullet;line++)for(let x=24;x<210+(line%2)*30;x+=11)ink(x,65+line*24,6,2);
 ink(350+presenter*12,45,45,180,70);return frameFeatures(data,w,h);
}
test('new sparse white-background bullet slide survives dedup while moving presenter produces no repeats',()=>{
 const first=textSlide(),moved=textSlide({presenter:2}),next=textSlide({bullet:1});
 assert.equal(frameDistance(first,moved),0);assert.ok(frameDistance(first,next)>.0018);
 const s=new SlideSelector();assert.equal(s.consider(first,0).save,false);assert.equal(s.consider(first,1000).save,false);assert.equal(s.consider(first,2600).save,true);s.accept(first,2600);
 assert.equal(s.consider(moved,12000).save,false);
 assert.equal(s.consider(next,13000).save,false);assert.equal(s.consider(next,15000).save,true);
});
test('blank/protected frames are not saved and animation changes reset the stability window',()=>{
 const s=new SlideSelector(),blank={values:Array(3600).fill(0),mean:0,variance:0};assert.equal(s.consider(blank,0,{manual:true}).reason,'blank-or-protected');
 const a=textSlide(),b=textSlide({bullet:1});s.consider(a,1000);s.consider(b,2000);assert.equal(s.consider(b,3000).save,false);assert.equal(s.consider(b,4000).save,true);
});

test('viewport capture dimensions preserve tall, wide and high-DPI layouts within bounded output',()=>{
 for(const viewport of [{width:1413,height:1293},{width:2800,height:1000},{width:900,height:1600},{width:7680,height:4320}]){
  const size=captureSize(viewport);assert.ok(size.width<=2560&&size.height<=1440);assert.ok(Math.abs((size.width/size.height)/(viewport.width/viewport.height)-1)<.01);
 }
 for(const viewport of [null,{width:NaN,height:900},{width:100,height:900},{width:17000,height:900}])assert.throws(()=>captureSize(viewport));
});

test('legacy native waiting/seeking reasons suspend future flags even when paused and readyState lag',()=>{
 const device=crypto.randomUUID(),env={active:true,focused:true,locked:false};const base={source:{url:'https://skillbuilder.aws/learn/fixture',title:'Native soft-state fixture'},mono_ms:1000,recorded_at:'2026-12-01T00:00:00.000Z',clock_id:crypto.randomUUID(),rate:1,playing:true,visible:true,position:10,media_key:'synthetic',paused:false,seeking:false,buffering:false,reason:'sample'};
 for(const reason of ['seek','buffering']){
  const first=consumeSample(null,base,env,device),second=consumeSample(first.state,{...base,reason,mono_ms:6000,recorded_at:'2026-12-01T00:00:05.000Z',position:15},env,device);
  assert.equal(second.events[0].reason,reason);assert.equal(second.events[0].playing,false);assert.equal(second.events[0].eligible,false);assert.equal(second.state.visit_id,first.state.visit_id);
  const resume=consumeSample(second.state,{...base,mono_ms:11000,recorded_at:'2026-12-01T00:00:10.000Z',position:20},env,device);
  assert.equal(measuredSeconds([...first.events,...second.events,...resume.events]),reason==='buffering'?5:0);
  assert.equal(consumeSample(null,{...base,reason},env,device).events.length,0);
 }
});
