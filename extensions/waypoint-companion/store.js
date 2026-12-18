import {MAX_LOCAL_BYTES,normalizeTranscript,textSha256} from './core.js';
let opened;
const emptyUsage=()=>({pendingEvents:0,pendingCaptures:0,captureCount:0,localBytes:0,pendingTranscripts:0,transcriptCount:0,transcriptBytes:0});
export function database() {
  if(!opened)opened=new Promise((resolve,reject)=>{
    const r=indexedDB.open('waypoint-companion-v1',2);
    r.onupgradeneeded=()=>{
      for(const name of ['settings','events','captures','captureMeta']){
        if(r.result.objectStoreNames.contains(name))continue;
        const store=r.result.createObjectStore(name,{keyPath:'id'});
        if(name==='events'){
          store.createIndex('visit-sequence',['data.device_id','data.visit_id','data.sequence'],{unique:true});
          store.createIndex('visit','data.visit_id');store.createIndex('pending','pending');
        }
        if(name==='captureMeta'){
          store.createIndex('source-hash',['epoch','sourceKey','sha256']);
          store.createIndex('captured','captured_at');store.createIndex('pending','pending');
        }
      }
      if(!r.result.objectStoreNames.contains('transcripts'))r.result.createObjectStore('transcripts',{keyPath:'id'});
      if(!r.result.objectStoreNames.contains('transcriptMeta')){
        const meta=r.result.createObjectStore('transcriptMeta',{keyPath:'id'});
        meta.createIndex('source-video-hash',['epoch','sourceKey','video_key','sha256'],{unique:true});
        meta.createIndex('pending','pending');meta.createIndex('observed','observed_at');
      }
    };
    r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);
  });
  return opened;
}
const request=r=>new Promise((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
export async function transact(names,mode,fn) {
  const d=await database(),tx=d.transaction(names,mode);
  const done=new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||Error('Local storage transaction stopped.'));});
  try{const value=await fn(tx);await done;return value;}catch(e){try{tx.abort();}catch{}await done.catch(()=>{});throw e;}
}
export async function setting(id,fallback=null){return transact(['settings'],'readonly',async tx=>(await request(tx.objectStore('settings').get(id)))?.value??fallback);}
export async function saveSetting(id,value){return transact(['settings'],'readwrite',tx=>request(tx.objectStore('settings').put({id,value})));}
async function usage(tx,change){
  const s=tx.objectStore('settings'),current=(await request(s.get('usage')))?.value??emptyUsage();
  for(const [key,value] of Object.entries(change))current[key]=Math.max(0,(current[key]||0)+value);
  await request(s.put({id:'usage',value:current}));
}
async function putEvent(tx,event,epoch){
  const s=tx.objectStore('events'),prior=await request(s.get(event.id)),raw=JSON.stringify(event);
  if(prior&&(prior.raw!==raw||prior.epoch!==epoch))throw Error('Conflicting local study event.');
  if(!prior){if(await request(s.count())>=20000)throw Error('Local event storage is full. Sync and clear synced local copies before recording more.');await request(s.add({id:event.id,data:event,epoch,raw,acked:false,pending:1}));await usage(tx,{pendingEvents:1});}
}
export async function queueEvent(event,epoch){return transact(['events','settings'],'readwrite',tx=>putEvent(tx,event,epoch));}
export async function commitObservation(result,epoch,captureContext){
  return transact(['events','settings'],'readwrite',async tx=>{
    for(const event of result.events)await putEvent(tx,event,epoch);
    await request(tx.objectStore('settings').put({id:'tracker',value:result.state}));
    if(captureContext)await request(tx.objectStore('settings').put({id:'captureContext',value:captureContext}));
  });
}
export async function queueCapture(capture,epoch,sourceKey,{maxLocalBytes=MAX_LOCAL_BYTES}={}){
  return transact(['captures','captureMeta','settings'],'readwrite',async tx=>{
    const s=tx.objectStore('captures'),meta=tx.objectStore('captureMeta'),prior=await request(meta.get(capture.id));
    const signature=JSON.stringify({visit_id:capture.visit_id,event_id:capture.event_id,sha256:capture.sha256,captured_at:capture.captured_at});
    if(prior){if(prior.signature!==signature||prior.epoch!==epoch||prior.sourceKey!==sourceKey)throw Error('Conflicting local capture.');return {saved:false,id:prior.id};}
    const duplicate=await request(meta.index('source-hash').get([epoch,sourceKey,capture.sha256]));if(duplicate)return {saved:false,id:duplicate.id};
    const used=(await request(tx.objectStore('settings').get('usage')))?.value?.localBytes??0;
    if(used+capture.png_base64.length>maxLocalBytes)throw Error('Local slide storage is full. Sync and clear synced local copies before capturing more.');
    await request(s.add({id:capture.id,data:capture,epoch,sourceKey,acked:false}));
    await request(meta.add({id:capture.id,sourceKey,epoch,sha256:capture.sha256,signature,acked:false,pending:1,byteLength:capture.png_base64.length,captured_at:capture.captured_at,event_id:capture.event_id}));
    await usage(tx,{captureCount:1,pendingCaptures:1,localBytes:capture.png_base64.length});return {saved:true,id:capture.id};
  });
}
export async function rows(name){return transact([name],'readonly',tx=>request(tx.objectStore(name).getAll()));}
export async function eventById(id){return transact(['events'],'readonly',tx=>request(tx.objectStore('events').get(id)));}
export async function eventsForVisit(id){return transact(['events'],'readonly',tx=>request(tx.objectStore('events').index('visit').getAll(id)));}
export async function pendingCaptureMetadata(){return transact(['captureMeta'],'readonly',tx=>request(tx.objectStore('captureMeta').index('pending').getAll(1)));}
export async function captureById(id){return transact(['captures'],'readonly',tx=>request(tx.objectStore('captures').get(id)));}
export async function galleryRows(limit=12){
  return transact(['captureMeta','captures'],'readonly',async tx=>{
    const out=[];await new Promise((resolve,reject)=>{
      const cursor=tx.objectStore('captureMeta').index('captured').openCursor(null,'prev');
      cursor.onerror=()=>reject(cursor.error);
      cursor.onsuccess=()=>{const c=cursor.result;if(!c||out.length>=limit){resolve();return;}const r=tx.objectStore('captures').get(c.value.id);r.onerror=()=>reject(r.error);r.onsuccess=()=>{if(r.result)out.push(r.result);c.continue();};};
    });return out;
  });
}
export async function acknowledge(name,ids){
  const stores=name==='captures'?['captures','captureMeta','settings']:['events','settings'];
  return transact(stores,'readwrite',async tx=>{
    const s=tx.objectStore(name);
    for(const id of new Set(ids)){
      if(name==='captures'){
        const meta=await request(tx.objectStore('captureMeta').get(id));if(!meta||meta.acked)continue;meta.acked=true;meta.pending=0;await request(tx.objectStore('captureMeta').put(meta));
        const row=await request(s.get(id));if(row){row.acked=true;await request(s.put(row));}await usage(tx,{pendingCaptures:-1});
      }else{const row=await request(s.get(id));if(!row||row.acked)continue;row.acked=true;row.pending=0;await request(s.put(row));await usage(tx,{pendingEvents:-1});}
    }
  });
}
export async function clearSynced(protectedEvent=null,protectedVisit=null){
  return transact(['events','captures','captureMeta','settings','transcripts','transcriptMeta'],'readwrite',async tx=>{
    const metas=await request(tx.objectStore('captureMeta').getAll()),references=new Set(metas.filter(r=>!r.acked).map(r=>r.event_id));
    const events=tx.objectStore('events');for(const row of await request(events.getAll()))if(row.acked&&row.id!==protectedEvent&&row.data.visit_id!==protectedVisit&&!references.has(row.id))await request(events.delete(row.id));
    for(const meta of await request(tx.objectStore('transcriptMeta').getAll()))if(meta.acked&&meta.byteLength){await request(tx.objectStore('transcripts').delete(meta.id));await usage(tx,{transcriptBytes:-meta.byteLength});meta.byteLength=0;await request(tx.objectStore('transcriptMeta').put(meta));}
    for(const meta of metas)if(meta.acked){await request(tx.objectStore('captures').delete(meta.id));await request(tx.objectStore('captureMeta').delete(meta.id));await usage(tx,{captureCount:-1,localBytes:-meta.byteLength});}
  });
}
export async function summary(){return {...emptyUsage(),...await setting('usage',emptyUsage())};}

// Transcript bodies are bounded independently; small retained ACK metadata prevents
// the publisher panel from being uploaded again after clearing synced local copies.
export async function queueTranscript(data,epoch,{maxBytes=16*1024*1024,maxCount=512,maxMetadata=4096}={}){
  const text=normalizeTranscript(data.text,data.extractor);
  if(text!==data.text||await textSha256(text)!==data.sha256||!/^([0-9a-f]{64})$/.test(data.video_key))throw Error('Invalid publisher transcript checksum or video identity.');
  const sourceKey=data.source.url,raw=await textSha256(JSON.stringify(data)),byteLength=new TextEncoder().encode(text).length;
  return transact(['transcripts','transcriptMeta','settings'],'readwrite',async tx=>{
    const bodies=tx.objectStore('transcripts'),meta=tx.objectStore('transcriptMeta'),prior=await request(meta.get(data.id));
    if(prior){if(prior.raw!==raw||prior.epoch!==epoch)throw Error('Conflicting local transcript.');return {saved:false,id:prior.id,acked:prior.acked,canonicalId:prior.canonicalId};}
    const duplicate=await request(meta.index('source-video-hash').get([epoch,sourceKey,data.video_key,data.sha256]));
    if(duplicate)return {saved:false,id:duplicate.id,acked:duplicate.acked,canonicalId:duplicate.canonicalId};
    const used=(await request(tx.objectStore('settings').get('usage')))?.value?.transcriptBytes??0;
    if(used+byteLength>maxBytes||await request(bodies.count())>=maxCount||await request(meta.count())>=maxMetadata)throw Error('Local transcript storage is full. Existing records remain intact. Sync and clear acknowledged local text; a full retained dedup index requires reconciliation.');
    await request(bodies.add({id:data.id,data,epoch}));
    // No publisher text in metadata/status. raw digest detects immutable-ID conflicts.
    await request(meta.add({id:data.id,epoch,sourceKey,video_key:data.video_key,sha256:data.sha256,observed_at:data.observed_at,raw,byteLength,acked:false,pending:1}));
    await usage(tx,{pendingTranscripts:1,transcriptCount:1,transcriptBytes:byteLength});return {saved:true,id:data.id,acked:false};
  });
}
export async function pendingTranscriptMetadata(){return transact(['transcriptMeta'],'readonly',tx=>request(tx.objectStore('transcriptMeta').index('pending').getAll(1)));}
export async function transcriptById(id){return transact(['transcripts'],'readonly',tx=>request(tx.objectStore('transcripts').get(id)));}
export async function acknowledgeTranscript(id,canonicalId){
  return transact(['transcriptMeta','settings'],'readwrite',async tx=>{
    const s=tx.objectStore('transcriptMeta'),row=await request(s.get(id));if(!row||row.acked)return;
    row.acked=true;row.pending=0;row.canonicalId=canonicalId;await request(s.put(row));await usage(tx,{pendingTranscripts:-1});
  });
}

export async function transcriptMetadataById(id){return transact(['transcriptMeta'],'readonly',tx=>request(tx.objectStore('transcriptMeta').get(id)));}
