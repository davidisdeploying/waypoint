export const MAX_GAP_MS = 15000;
export const MAX_CAPTURE_BYTES = 700000;
export const MAX_LOCAL_BYTES = 256 * 1024 * 1024;
export const WAYPOINT_ORIGIN = 'https://waypoint.example.com';
export const SKILL_ORIGIN = 'https://skillbuilder.aws';
export const STOP_REASONS = new Set(['pause','hidden','pagehide','ended','finish']);
export function cleanYouTubeUrl(raw){
  try{if(typeof raw!=='string'||!/^https:\/\/www\.youtube\.com\//.test(raw))return null;const u=new URL(raw);if(u.origin!=='https://www.youtube.com'||u.username||u.password||u.port||u.pathname!=='/watch')return null;const ids=u.searchParams.getAll('v');if(ids.length!==1||!/^[-_A-Za-z0-9]{11}$/.test(ids[0]))return null;return 'https://www.youtube.com/watch?v='+ids[0];}catch{return null;}
}
export function cleanSourceUrl(raw) {
  const youtube=cleanYouTubeUrl(raw);if(youtube)return youtube;
  try {
    const u = new URL(raw);
    if (u.origin !== SKILL_ORIGIN || u.username || u.password) return null;
    if (/^\/(learn|learning-plan)\/[A-Za-z0-9/_-]+\/?$/.test(u.pathname) || u.pathname === '/renderer/' || u.pathname === '/renderer') return u.origin + u.pathname;
    if (/^\/cds\/[0-9a-fA-F-]{36}\/index\.html$/.test(u.pathname)) return u.origin + u.pathname + (/^#\/lessons\/[A-Za-z0-9_-]+$/.test(u.hash) ? u.hash : '');
  } catch {}
  return null;
}
export function validTitle(value) { return typeof value === 'string' && value.trim().length > 0 && value.trim().length <= 200 && !/[\x00-\x1f]/.test(value); }
export function canonicalSource(source) {
  const url = cleanSourceUrl(source?.url);
  if (!url || !validTitle(source?.title)) throw new Error('This is not a supported study video.');
  return {url, title:source.title.trim()};
}
export function normalizeRect(rect) {
  if (!rect || !['x','y','width','height','viewportWidth','viewportHeight'].every(k=>Number.isFinite(rect[k]))) return null;
  const {x,y,width,height,viewportWidth,viewportHeight} = rect;
  if (viewportWidth<200 || viewportHeight<150 || width<160 || height<90 || x<0 || y<0 || x+width>viewportWidth+1 || y+height>viewportHeight+1) return null;
  return {x:x/viewportWidth,y:y/viewportHeight,width:width/viewportWidth,height:height/viewportHeight,aspect:viewportWidth/viewportHeight};
}
export function captureSize(viewport) {
  const width=viewport?.width,height=viewport?.height;
  if(!Number.isFinite(width)||!Number.isFinite(height)||width<200||height<150||width>16000||height>16000)throw Error('A fresh lesson viewport is required before enabling capture.');
  const scale=Math.min(1,2560/width,1440/height);
  return {width:Math.max(2,Math.floor(width*scale/2)*2),height:Math.max(2,Math.floor(height*scale/2)*2)};
}
export function eligiblePlayback(sample, env) {
  return Boolean(env.active && env.focused && !env.locked && sample.visible && !sample.ad && sample.playing && Number.isFinite(sample.position) && sample.position >= 0);
}
export function eligibleReading(sample, env) {
  return Boolean(env.active && env.focused && !env.locked && sample.visible && !sample.ad && env.reading && sample.recentInteraction);
}
export function makeEvent(state, sample, reason, playing, eligible) {
  // Native waiting/seeking events can precede changes to paused/readyState.
  // Their explicit reason suspends playback even if the native flags lag.
  if(reason==='seek'||reason==='buffering'){playing=false;eligible=false;}
  return {id:crypto.randomUUID(),device_id:state.device_id,visit_id:state.visit_id,clock_id:state.clock_id,sequence:state.sequence++,recorded_at:sample.recorded_at,mono_ms:sample.mono_ms,source:state.source,mode:state.mode,reason,playing:Boolean(playing),eligible:Boolean(eligible),position:state.mode==='video'&&Number.isFinite(sample.position)?sample.position:null,rate:state.mode==='video'?sample.rate:1};
}
export function closeVisit(state, reason='finish', sample=null) {
  if (!state) return {state:null,events:[]};
  const safe = sample && sample.clock_id===state.clock_id && sample.mono_ms>=state.last.mono_ms && sample.mono_ms-state.last.mono_ms<=MAX_GAP_MS ? sample : state.last;
  return {state:null, events:[makeEvent(structuredClone(state),safe,STOP_REASONS.has(reason)?reason:'finish',false,false)]};
}
export function consumeSample(current, sample, env, device_id) {
  const events=[]; let state=current?structuredClone(current):null;
  let source; try { source=canonicalSource(sample.source); } catch { return closeVisit(state,'pagehide'); }
  if (!Number.isFinite(sample.mono_ms) || sample.mono_ms<0 || !Number.isFinite(Date.parse(sample.recorded_at)) || !sample.clock_id || !Number.isFinite(sample.rate) || sample.rate<.25 || sample.rate>4) return closeVisit(state,'finish');
  const mode=env.reading?'reading':'video';
  const visible=Boolean(env.active && env.focused && !env.locked && sample.visible);
  let active=mode==='video'?eligiblePlayback(sample,env):eligibleReading(sample,env);
  const identity=JSON.stringify(source)+'|'+(sample.media_key||'')+'|'+mode;
  if (state && (state.identity!==identity || state.clock_id!==sample.clock_id || sample.mono_ms<state.last.mono_ms || sample.mono_ms-state.last.mono_ms>MAX_GAP_MS || Math.abs((Date.parse(sample.recorded_at)-Date.parse(state.last.recorded_at))-(sample.mono_ms-state.last.mono_ms))>1250)) {
    events.push(...closeVisit(state,'finish').events);state=null;
  }
  let reason=sample.reason;
  if(mode==='video'){if(sample.ended)reason='ended';else if(sample.seeking)reason='seek';else if(sample.paused)reason='pause';else if(sample.buffering)reason='buffering';}
  if(mode==='video'&&['seek','buffering'].includes(reason))active=false;
  if(sample.ad)return closeVisit(state,'finish');
  if (!visible || mode==='reading'&&!active) reason='hidden';
  const stop=STOP_REASONS.has(reason);
  if (state && stop) {events.push(...closeVisit(state,reason,sample).events);return {state:null,events};}
  if (!state && active && !stop) {
    state={device_id,visit_id:crypto.randomUUID(),clock_id:sample.clock_id,sequence:0,source,mode,identity,last:sample};
    const event=makeEvent(state,sample,'start',mode==='video'&&sample.playing,active);events.push(event);state.last=sample;return {state,events};
  }
  if (state) {
    // Buffering/seeking suspend credit but retain this visit's identity.
    const reasonAllowed=['seek','buffering'].includes(reason)?reason:'sample';
    events.push(makeEvent(state,sample,reasonAllowed,mode==='reading'?false:sample.playing,active));state.last=sample;
  }
  return {state,events};
}
export function frameFeatures(rgba,width,height) {
  const columns=80,lines=45,values=[],sampleWidth=Math.max(1,Math.floor(width*.70));let total=0,total2=0,count=0;
  for(let gy=0;gy<lines;gy++)for(let gx=0;gx<columns;gx++){
    const x0=Math.floor(gx*sampleWidth/columns),x1=Math.max(x0+1,Math.floor((gx+1)*sampleWidth/columns)),y0=Math.floor(gy*height/lines),y1=Math.max(y0+1,Math.floor((gy+1)*height/lines));let sum=0,n=0;
    for(let y=y0;y<Math.min(height,y1);y++)for(let x=x0;x<Math.min(sampleWidth,x1);x++){const i=(y*width+x)*4,v=(rgba[i]*.2126+rgba[i+1]*.7152+rgba[i+2]*.0722)/255;sum+=v;n++;total+=v;total2+=v*v;count++;}
    values.push(sum/Math.max(1,n));
  }
  const mean=total/Math.max(1,count);return {values,mean,variance:Math.max(0,total2/Math.max(1,count)-mean*mean)};
}
export function frameDistance(a,b) {
  if (!a || !b || a.values.length!==b.values.length) return 1;
  return a.values.reduce((n,v,i)=>n+Math.abs(v-b.values[i]),0)/a.values.length;
}
export class SlideSelector {
  constructor(){this.previous=null;this.saved=[];this.stableSince=null;this.lastSavedAt=-Infinity;}
  reset(){this.previous=null;this.saved=[];this.stableSince=null;this.lastSavedAt=-Infinity;}
  consider(features,at,{manual=false}={}) {
    if (!Number.isFinite(at) || !features || features.variance<.001) {this.previous=features;this.stableSince=null;return {save:false,reason:'blank-or-protected'};}
    const stable=frameDistance(features,this.previous)<.0015;
    this.stableSince=stable?(this.stableSince??at):at;this.previous=features;
    if (!manual && (!stable || at-this.stableSince<1500)) return {save:false,reason:'settling'};
    if (!manual && at-this.lastSavedAt<8000) return {save:false,reason:'spacing'};
    if (!manual && this.saved.some(old=>frameDistance(old,features)<.0018)) return {save:false,reason:'duplicate'};
    return {save:true,reason:manual?'manual':'stable-change'};
  }
  accept(features,at){this.saved.push(features);if(this.saved.length>150)this.saved.shift();this.lastSavedAt=at;}
}
export function measuredSeconds(events) {
  const visits=new Map();for(const e of events){const list=visits.get(e.visit_id)||[];list.push(e);visits.set(e.visit_id,list);}
  const ranges=[];
  for(const list of visits.values()){
    list.sort((a,b)=>a.sequence-b.sequence);
    for(let i=1;i<list.length;i++){
      const a=list[i-1],b=list[i],dt=(b.mono_ms-a.mono_ms)/1000,wall=(Date.parse(b.recorded_at)-Date.parse(a.recorded_at))/1000;
      if(b.sequence!==a.sequence+1||b.clock_id!==a.clock_id||dt<=0||dt>15||wall<=0||wall>15||Math.abs(wall-dt)>1.25||a.mode!==b.mode)continue;
      if(!a.eligible||(!b.eligible&&!STOP_REASONS.has(b.reason)&&b.reason!=='buffering')||STOP_REASONS.has(a.reason)||['seek','buffering'].includes(a.reason)||b.reason==='seek')continue;
      let credit=Math.min(dt,wall);
      if(a.mode==='video'){
        if(!a.playing||a.position===null||b.position===null||a.rate!==b.rate)continue;
        const progress=b.position-a.position;if(progress<=0||progress>dt*a.rate+1)continue;credit=Math.min(credit,progress/a.rate);
      }
      if(credit>0)ranges.push([Date.parse(a.recorded_at)/1000,Date.parse(a.recorded_at)/1000+credit]);
    }
  }
  ranges.sort((a,b)=>a[0]-b[0]);let total=0,start=null,end=null;
  for(const [a,b] of ranges){if(start===null){start=a;end=b;}else if(a<=end)end=Math.max(end,b);else{total+=end-start;start=a;end=b;}}
  return total+(start===null?0:end-start);
}
export function captureSnapshot(sample,device_id){
  const mode=Number.isFinite(sample.position)?'video':'reading';
  const state={device_id,visit_id:crypto.randomUUID(),clock_id:sample.clock_id,sequence:0,source:canonicalSource(sample.source),mode};
  return {state:null,events:[makeEvent(state,sample,'start',false,false),makeEvent(state,sample,'finish',false,false)]};
}

export const MAX_TRANSCRIPT_CHARS=200000,MAX_TRANSCRIPT_BYTES=400000;
export function normalizeTranscript(value,extractor='rise-accordion-v1'){
  if(typeof value!=='string')throw Error('Invalid publisher transcript.');
  // Paragraph boundaries remain meaningful; collapse only within each paragraph.
  if(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value)||/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(value))throw Error('Invalid publisher transcript characters.');
  const text=value.normalize('NFC').replace(/\r\n?/g,'\n').split(/\n\s*\n/).map(p=>p.replace(/\s+/g,' ').trim()).filter(Boolean).join('\n\n');
  const youtube=extractor==='youtube-transcript-panel-v1',chars=unicodeLength(text);
  if(chars<40||chars>(youtube?2000000:MAX_TRANSCRIPT_CHARS)||new TextEncoder().encode(text).length>(youtube?4*1024*1024:MAX_TRANSCRIPT_BYTES))throw Error('Publisher transcript is outside the supported text limits.');
  return text;
}
export async function textSha256(value){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),v=>v.toString(16).padStart(2,'0')).join('');}

export function unicodeLength(text){let count=0;for(const point of text)count++;return count;}
export function splitTranscript(text,maxBytes=48000){
  if(!Number.isInteger(maxBytes)||maxBytes<4||maxBytes>48000)throw Error('Invalid transcript chunk bound.');
  const chunks=[];let start=0,index=0,bytes=0;
  for(const point of text){const code=point.codePointAt(0),size=code<=127?1:code<=2047?2:code<=65535?3:4;
    if(bytes+size>maxBytes){chunks.push(text.slice(start,index));start=index;bytes=0;}bytes+=size;index+=point.length;
  }
  if(index>start)chunks.push(text.slice(start));if(!chunks.length||chunks.length>128)throw Error('Transcript exceeds the bounded chunk transport.');return chunks;
}
export async function transcriptUploadParts(data){
  const full_byte_count=new TextEncoder().encode(data.text).length,full_char_count=unicodeLength(data.text);
  if(full_char_count<=MAX_TRANSCRIPT_CHARS&&full_byte_count<=MAX_TRANSCRIPT_BYTES)return null;
  if(data.extractor!=='youtube-transcript-panel-v1'||full_char_count>2000000||full_byte_count>4*1024*1024)throw Error('Transcript exceeds the supported text limits.');
  const chunks=splitTranscript(data.text);return Promise.all(chunks.map(async(text,chunk_index)=>({...data,text,chunk_index,chunk_count:chunks.length,full_char_count,full_byte_count,chunk_sha256:await textSha256(text)})));
}
