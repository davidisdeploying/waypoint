import {cleanSourceUrl,normalizeRect,canonicalSource,consumeSample,closeVisit,WAYPOINT_ORIGIN,MAX_CAPTURE_BYTES,measuredSeconds,captureSnapshot,captureSize,normalizeTranscript,textSha256,cleanYouTubeUrl,transcriptUploadParts} from './core.js';
import {setting,saveSetting,commitObservation,queueCapture,rows,acknowledge,clearSynced,summary,galleryRows,eventsForVisit,eventById,pendingCaptureMetadata,captureById,queueTranscript,pendingTranscriptMetadata,transcriptById,acknowledgeTranscript,transcriptMetadataById} from './store.js';
let serial=Promise.resolve(),syncing=false,offscreenCreating=null,captureIntent=0,recoveryTimer=null;
const ordered=fn=>{const next=serial.then(fn);serial=next.catch(()=>{});return next;};
const errorText=e=>String(e?.message||e||'Unknown companion error').slice(0,300);
const CAPTURE_SESSION=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const captureSender=sender=>sender.id===chrome.runtime.id&&!sender.tab&&sender.url===chrome.runtime.getURL('offscreen.html');
async function sameCaptureSession(id){return typeof id==='string'&&CAPTURE_SESSION.test(id)&&id===await setting('captureSessionId');}
async function invalidateCaptureSession(){if(recoveryTimer){clearTimeout(recoveryTimer);recoveryTimer=null;}const id=await setting('captureSessionId');await saveSetting('captureSessionId',null);await saveSetting('captureHealth',null);await saveSetting('captureRestartPending',false);await saveSetting('captureRestartAnchor',null);return id;}
function healthDimensions(value){if(!value||typeof value!=='object'||!['width','height'].every(k=>Number.isInteger(value[k])&&value[k]>=0&&value[k]<=16384))return null;return {width:value.width,height:value.height};}
function healthDiagnostics(value,at){
  if(!value||typeof value!=='object'||!['processor','video-callback','none'].includes(value.frameSource)||!Number.isInteger(value.frameCount)||value.frameCount<0||value.frameCount>1000000000)return null;
  if(value.lastFrameAt!==null&&(!Number.isSafeInteger(value.lastFrameAt)||value.lastFrameAt<0||value.lastFrameAt>at+2000))return null;
  if(value.frameCount===0&&value.lastFrameAt!==null)return null;
  return {frameSource:value.frameSource,frameCount:value.frameCount,lastFrameAt:value.lastFrameAt};
}
const RECOVERY_STAGES=['stop-previous','validate-source','request-stream','start-stream','confirm-layout','update-context'];
const RECOVERY_REASONS=['permission-denied','stream-busy','timeout','constraints','source-changed','not-foreground','browser-error','retry-limit'];
function healthDetail(value){return value&&RECOVERY_STAGES.includes(value.stage)&&RECOVERY_REASONS.includes(value.reason)?{stage:value.stage,reason:value.reason}:null;}
function recoveryDetail(stage,e){
  const text=errorText(e);let reason='browser-error';
  if(/permission|denied|not.allowed|not been invoked|has not been invoked|activeTab/i.test(text))reason='permission-denied';
  else if(/already (?:being )?captur|(?:active|pending|duplicate).*captur|captur.*(?:active|pending|duplicate|busy)/i.test(text))reason='stream-busy';
  else if(/timed? ?out|in time|did not (?:provide|stop|respond)/i.test(text))reason='timeout';
  else if(/constraint|overconstrained/i.test(text))reason='constraints';
  else if(e?.code==='not-foreground'||/foreground|whole.*visible/i.test(text))reason='not-foreground';
  else if(e?.code==='cancelled'||/source changed|session changed/i.test(text))reason='source-changed';
  return healthDetail({stage,reason});
}
async function captureHealth(report){
  if(!await setting('capturing',false)||!await sameCaptureSession(report?.captureSessionId)||!['ready','recovering','blocked'].includes(report.state)||typeof report.message!=='string'||report.message.length>180||!Number.isFinite(report.at)||report.at<Date.now()-30000||report.at>Date.now()+2000)return false;
  const viewport=healthDimensions(report.viewport),frame=healthDimensions(report.frame);
  if(!viewport||!frame||report.state==='ready'&&[viewport.width,viewport.height,frame.width,frame.height].some(n=>n===0))return false;
  if(report.state==='ready'){
    const current=await setting('captureContext');
    if(!current?.rect||current.captureSessionId!==report.captureSessionId||viewport.width!==current.viewport?.width||viewport.height!==current.viewport?.height||Math.abs((frame.width/frame.height)/current.rect.aspect-1)>=.01)return false;
  }
  const previous=await setting('captureHealth');if(previous?.captureSessionId===report.captureSessionId&&previous.at>report.at)return false;
  const diagnostics=report.diagnostics===undefined&&previous?.captureSessionId===report.captureSessionId?healthDiagnostics(previous.diagnostics,report.at):healthDiagnostics(report.diagnostics,report.at);
  await saveSetting('captureHealth',{captureSessionId:report.captureSessionId,state:report.state,message:report.message,at:report.at,viewport,frame,diagnostics,restartRequired:report.state==='blocked'&&report.restartRequired===true});
  if(report.state==='ready'){const ledger=await setting('captureRestartLedger',{});await saveSetting('captureRestartLedger',{attempts:ledger.attempts||[],incidents:[]});}
  else if(report.state==='blocked'&&report.restartRequired===true)scheduleRecovery(report.captureSessionId);
  await badge((await setting('armed'))?((await setting('tracker'))?'REC':'ON'):'');return true;
}
async function captureContextReply(response,context,captureSessionId){
  if(response?.ok===true)return;
  const state=response?.state==='recovering'||response?.recovering===true?'recovering':'blocked';
  const message=String(response?.message||response?.error||(state==='recovering'?'Adjusting slide capture to the new window size…':'Slide capture needs attention. Keep the whole video visible, or select Waypoint on the video to try again.')).slice(0,180);
  const previous=await setting('captureHealth');
  await captureHealth({captureSessionId,state,message,at:Date.now(),viewport:healthDimensions(response?.viewport)||healthDimensions(context?.viewport)||previous?.viewport||{width:0,height:0},frame:healthDimensions(response?.frame)||previous?.frame||{width:0,height:0},restartRequired:response?.restartRequired===true});
}
async function updateCaptureContext(context){
  const captureSessionId=await setting('captureSessionId');if(!captureSessionId||!await setting('capturing',false))return;
  try{await captureContextReply(await bounded(chrome.runtime.sendMessage({target:'offscreen',type:'capture-context',captureSessionId,context}),1000,'Slide capture did not respond.'),context,captureSessionId);}
  catch{await captureContextReply({ok:false,state:'blocked',message:'Slide capture is not responding. Select Waypoint on the video to try again.'},context,captureSessionId);}
}
// Chrome retains the toolbar-selected tab grant across same-tab stream restarts.
// Only a verified persistent geometry failure may use it; learner visits never restart.
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function bounded(operation,ms,label){let timer;try{return await Promise.race([operation,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(label)),ms);})]);}finally{clearTimeout(timer);}}
function geometryKey(c){return JSON.stringify([c?.source,c?.mediaKey,c?.viewport,c?.rect]);}
async function rememberGeometry(context){
  if(!context?.foreground||!context.rect||!context.viewport)return;
  const signature=geometryKey(context),old=await setting('captureGeometry');
  await saveSetting('captureGeometry',{signature,since:old?.signature===signature?old.since:Date.now(),incidentId:old?.signature===signature&&old.incidentId?old.incidentId:crypto.randomUUID()});
  let health=await setting('captureHealth');
  if(await setting('captureRestartPending',false)){
    const anchor=await setting('captureRestartAnchor');
    if(!anchor||JSON.stringify([context.source,context.mediaKey,context.epoch,context.tabId])!==JSON.stringify([anchor.source,anchor.mediaKey,anchor.epoch,anchor.tabId])){await blockRecovery(context.captureSessionId,context,'The study source changed. Select Waypoint on the current study video to enable slide capture.');return;}
    health={captureSessionId:context.captureSessionId,state:'recovering',restartRequired:true,message:'Adjusting slide capture to the new window size…',at:Date.now(),viewport:context.viewport,frame:{width:0,height:0}};
    await saveSetting('captureHealth',health);
  }
  if(health?.restartRequired&&health.captureSessionId===context.captureSessionId)scheduleRecovery(context.captureSessionId);
}
function scheduleRecovery(id,delay=0){
  if(recoveryTimer)return;
  recoveryTimer=setTimeout(()=>{recoveryTimer=null;ordered(()=>recoverCapture(id)).catch(error);},delay);
}
function recoveryError(message,code='cancelled',context=null){return Object.assign(Error(message),{code,context});}
async function captureRecoveryEnabled(){return await setting('capturing',false)||await setting('captureRestartPending',false);}
async function freshRecoveryContext(expected,id,intent){
  if(captureIntent!==intent||!await sameCaptureSession(id)||!await captureRecoveryEnabled()||await setting('quarantined',false))throw recoveryError('Slide recovery was cancelled.');
  const armed=await setting('armed'),binding=await setting('binding'),current=await setting('captureContext');
  if(!armed||armed.tabId!==expected.tabId||binding?.epoch!==expected.epoch||!current||current.captureSessionId!==id||geometryKey(current)!==geometryKey(expected))throw recoveryError('The study source changed during slide recovery.');
  const tab=await chrome.tabs.get(armed.tabId),env=await currentEnvironment(armed.tabId);
  if(!cleanSourceUrl(tab.url)||cleanYouTubeUrl(armed.sourceUrl)&&cleanSourceUrl(tab.url)!==armed.sourceUrl)throw recoveryError('The study source changed during slide recovery.');
  if(!env.active||!env.focused||env.locked)throw recoveryError('Keep the selected study video in the foreground.','not-foreground');
  const sample=await bounded(chrome.tabs.sendMessage(armed.tabId,{type:'observe-now'}),1000,'The study video did not respond.');
  const rect=normalizeRect(sample?.rect),viewport=sampleViewport(sample);
  if(!sample?.supported||sample.ad||sample.media_key!==expected.mediaKey||JSON.stringify(canonicalSource(sample.source))!==JSON.stringify(expected.source))throw recoveryError('The study source changed during slide recovery.');
  if(!sample.visible||!rect)throw recoveryError('Keep the whole study video visible.','not-foreground');
  captureSize(viewport);
  if(captureIntent!==intent||!await sameCaptureSession(id)||(await setting('binding'))?.epoch!==expected.epoch||await setting('quarantined',false))throw recoveryError('Slide recovery was cancelled.');
  const fresh={...current,rect,viewport,seenAt:Date.now(),foreground:true,position:Number.isFinite(sample.position)?sample.position:null};
  if(JSON.stringify(viewport)!==JSON.stringify(expected.viewport)||['x','y','width','height','aspect'].some(k=>Math.abs(rect[k]-expected.rect[k])>.001))throw recoveryError('The window size changed again.','geometry-superseded',fresh);
  return fresh;
}
// Stopping/starting Chrome capture can itself resize the content viewport.
// During that owned gap, fresh geometry may change without changing the grant.
async function renewalContext(expected,id,intent){
  let fresh;
  try{fresh=await freshRecoveryContext(expected,id,intent);}catch(e){if(e.code!=='geometry-superseded')throw e;fresh=e.context;}
  const next={...fresh,automatic:false};await saveSetting('captureContext',next);return next;
}
async function blockRecovery(id,context,message,detail=null){
  if(!await sameCaptureSession(id))return;
  await saveSetting('capturing',false);await saveSetting('captureRestartPending',false);await saveSetting('captureRestartAnchor',null);await saveSetting('captureContext',null);
  await saveSetting('captureHealth',{captureSessionId:id,state:'blocked',message,detail:healthDetail(detail),at:Date.now(),viewport:context?.viewport||{width:0,height:0},frame:{width:0,height:0}});await badge('!');
  void chrome.runtime.sendMessage({target:'offscreen',type:'stop-capture',captureSessionId:id}).catch(()=>{});
}
async function supersedeGeometry(id,context,intent){
  if(!await sameCaptureSession(id)||captureIntent!==intent||(await setting('binding'))?.epoch!==context.epoch||await setting('quarantined',false))return;
  await saveSetting('capturing',false);await saveSetting('captureRestartPending',true);await saveSetting('captureRestartAnchor',{source:context.source,mediaKey:context.mediaKey,epoch:context.epoch,tabId:context.tabId});await saveSetting('captureContext',context);
  await rememberGeometry(context);
  await saveSetting('captureHealth',{captureSessionId:id,state:'recovering',restartRequired:true,message:'Adjusting slide capture to the new window size…',at:Date.now(),viewport:context.viewport,frame:{width:0,height:0}});
  try{await bounded(chrome.runtime.sendMessage({target:'offscreen',type:'stop-capture',captureSessionId:id}),1000,'The previous video capture did not stop.');}catch{}
  scheduleRecovery(id,755);
}
async function recoverCapture(oldId){
  const health=await setting('captureHealth'),expected=await setting('captureContext');
  if(!await sameCaptureSession(oldId)||!await captureRecoveryEnabled()||!['blocked','recovering'].includes(health?.state)||health.restartRequired!==true||!expected?.foreground||expected.captureSessionId!==oldId)return;
  const signature=geometryKey(expected),geometry=await setting('captureGeometry'),ledger=await setting('captureRestartLedger',{}),now=Date.now();
  if(geometry?.signature!==signature||JSON.stringify(health.viewport)!==JSON.stringify(expected.viewport))return;
  const attempts=(ledger.attempts||[]).filter(at=>Number.isFinite(at)&&now-at<60000&&at<=now),incidents=(ledger.incidents||[]).filter(x=>typeof x==='string').slice(-10);
  if(incidents.includes(geometry.incidentId)||attempts.length>=10){if(await setting('captureRestartPending',false))await blockRecovery(oldId,expected,'Slide capture could not adjust automatically. Select Waypoint on the study video to enable it again. Study time continues.',{stage:'request-stream',reason:'retry-limit'});return;}
  const wait=Math.max(0,750-(now-geometry.since),1000-(now-(attempts.at(-1)||0)));
  if(wait>0){scheduleRecovery(oldId,wait+5);return;}
  const intent=captureIntent;let current;
  try{current=await freshRecoveryContext(expected,oldId,intent);}catch(e){if(e.code==='geometry-superseded')await supersedeGeometry(oldId,e.context,intent);else if(await setting('captureRestartPending',false)&&e.code!=='not-foreground')await blockRecovery(oldId,expected,'The study source changed. Select Waypoint on the current study video to enable slide capture.');return;}
  await saveSetting('captureRestartLedger',{attempts:[...attempts,Date.now()],incidents:[...incidents,geometry.incidentId].slice(-10)});
  const id=crypto.randomUUID();await saveSetting('captureSessionId',id);
  current={...current,captureSessionId:id};await saveSetting('captureContext',current);
  await saveSetting('captureHealth',{captureSessionId:id,state:'recovering',message:'Adjusting slide capture to the new window size…',at:Date.now(),viewport:current.viewport,frame:{width:0,height:0}});
  const automaticEligibility=current.automatic;let stage='stop-previous';
  try{
    await bounded(chrome.runtime.sendMessage({target:'offscreen',type:'stop-capture',captureSessionId:oldId}),1000,'The previous video capture did not stop.');
    stage='validate-source';current=await renewalContext(current,id,intent);
    let streamId;
    for(let attempt=0;attempt<3;attempt++){
      try{stage='request-stream';streamId=await bounded(chrome.tabCapture.getMediaStreamId({targetTabId:current.tabId}),1500,'Chrome did not provide the selected video stream.');break;}
      catch(e){if(attempt===2||!/already (?:being )?captur|(?:active|pending|duplicate).*captur|captur.*(?:active|pending|duplicate|busy)/i.test(errorText(e)))throw e;await pause(attempt===0?250:500);stage='validate-source';current=await renewalContext(current,id,intent);}
    }
    stage='validate-source';current=await renewalContext(current,id,intent);
    stage='start-stream';const response=await bounded(chrome.runtime.sendMessage({target:'offscreen',type:'start-capture',streamId,viewport:current.viewport,captureSessionId:id,initialContext:{...current,automatic:false}}),3000,'Chrome could not refresh slide capture in time.');
    if(!response?.ok)throw Error(response?.error||'Chrome could not refresh slide capture.');
    stage='confirm-layout';current=await renewalContext(current,id,intent);current={...current,automatic:automaticEligibility};
    stage='update-context';await saveSetting('capturing',true);await saveSetting('captureRestartPending',false);await saveSetting('captureRestartAnchor',null);await saveSetting('captureContext',current);await updateCaptureContext(current);
  }catch(e){
    if(e.code==='geometry-superseded'){await supersedeGeometry(id,e.context,intent);return;}
    // Retain the failed nonce as an ownership fence; no late frame may revive it.
    await blockRecovery(id,current,'Slide capture could not restart. Select Waypoint on the study video to enable it again. Study time continues.',recoveryDetail(stage,e));
  }
}
async function error(e){await saveSetting('error',errorText(e));await badge('!');}
async function badge(text){if(text&&(await setting('captureHealth'))?.state==='blocked')text='!';await chrome.action.setBadgeText({text});await chrome.action.setBadgeBackgroundColor({color:text==='!'?'#9d5635':'#35675b'});}
async function offscreen(){
  const url=chrome.runtime.getURL('offscreen.html');const existing=await chrome.runtime.getContexts({contextTypes:['OFFSCREEN_DOCUMENT'],documentUrls:[url]});
  if(existing.length)return;
  if(!offscreenCreating)offscreenCreating=chrome.offscreen.createDocument({url:'offscreen.html',reasons:['USER_MEDIA'],justification:'Sample the user-selected study video tab into private cropped slide candidates.'}).finally(()=>{offscreenCreating=null;});
  await offscreenCreating;
}
async function sendOffscreen(message){await offscreen();return chrome.runtime.sendMessage({target:'offscreen',...message});}
async function ensureDevice(){let id=await setting('device');if(!id){id=crypto.randomUUID();await saveSetting('device',id);}return id;}
async function currentEnvironment(tabId){
  const tab=await chrome.tabs.get(tabId);const win=await chrome.windows.get(tab.windowId);const state=await chrome.idle.queryState(120);
  return {active:Boolean(tab.active&&cleanSourceUrl(tab.url)),focused:Boolean(win.focused),locked:state==='locked',reading:await setting('reading',false)};
}
async function approvedWaypointTab(){
  const tabs=await chrome.tabs.query({url:WAYPOINT_ORIGIN+'/*'});
  return tabs.find(t=>t.url?.startsWith(WAYPOINT_ORIGIN+'/v2/'))||tabs[0]||null;
}
async function bridge(type,body){
  const tab=await approvedWaypointTab();if(!tab)throw Error('Open Waypoint and sign in, then choose Connect Waypoint. Pending work stays on this computer.');
  let response;try{response=await chrome.tabs.sendMessage(tab.id,{type,body});}catch{throw Error('Refresh the signed-in Waypoint tab, then reconnect.');}
  if(!response?.ok){const e=Error(response?.error||'Waypoint did not acknowledge this operation.');e.status=response?.status||0;throw e;}return response.data;
}
async function quarantine(){
  captureIntent++;
  const captureSessionId=await invalidateCaptureSession();
  await saveSetting('quarantined',true);await saveSetting('tracker',null);await saveSetting('captureContext',null);await saveSetting('reading',false);await saveSetting('armed',null);await saveSetting('capturing',false);
  try{await sendOffscreen({type:'stop-capture',captureSessionId});}catch{}
  await badge('!');
}
async function connect(){
  const data=await bridge('bridge-connect');const epoch=data.workspaceEpoch;if(typeof epoch!=='string'||epoch.length<8)throw Error('Waypoint did not return a valid workspace binding.');
  const binding=await setting('binding');if(binding&&binding.epoch!==epoch){await quarantine();throw Error('The Waypoint workspace changed. Pending records are preserved and need reconciliation; they were not rebound.');}
  if(!binding)await saveSetting('binding',{epoch,connectedAt:new Date().toISOString()});
  await saveSetting('authAt',Date.now());await saveSetting('error',null);await saveSetting('quarantined',false);return data;
}
async function status(){
  const [counts,binding,armed,tracker,lastError,quarantined,capturing,authAt]=await Promise.all([summary(),setting('binding'),setting('armed'),setting('tracker'),setting('error'),setting('quarantined',false),setting('capturing',false),setting('authAt',0)]);
  const currentEvents=tracker?(await eventsForVisit(tracker.visit_id)).map(r=>r.data):[];
  const captureSessionId=await setting('captureSessionId'),health=await setting('captureHealth');const currentHealth=captureSessionId&&health?.captureSessionId===captureSessionId?{state:health.state,message:health.message,at:health.at,viewport:health.viewport,frame:health.frame,diagnostics:healthDiagnostics(health.diagnostics,health.at),detail:healthDetail(health.detail)}:null;
  return {...counts,captureHealth:currentHealth,activeSeconds:measuredSeconds(currentEvents),installed:true,version:chrome.runtime.getManifest().version,connected:Boolean(binding&&!quarantined&&Date.now()-authAt<120000),linked:Boolean(binding),armed:Boolean(armed),capturing:Boolean(capturing),recording:Boolean(tracker),reading:await setting('reading',false),title:tracker?.source?.title||armed?.title||'Open your study video',error:lastError,quarantined,lastSyncAt:await setting('lastSyncAt'),sourceUrl:tracker?.source?.url||armed?.sourceUrl||null,transcript:await transcriptStatus()};
}
async function transcriptStatus(){
  const state=await setting('transcriptState');if(!state)return {state:'waiting'};
  if(state.id){const meta=await transcriptMetadataById(state.id);if(meta?.acked)return {...state,state:'synced'};}
  return state;
}
async function collectTranscript(tab,sample,env){
  if(!env.active||!env.focused||env.locked||!sample.visible||sample.ad)return;
  const binding=await setting('binding'),armed=await setting('armed');if(!binding||!armed||armed.tabId!==tab.id||await setting('quarantined',false))return;
  const source=canonicalSource(sample.source),key=JSON.stringify(source),last=await setting('transcriptCheck');
  if(last?.key!==key){await saveSetting('transcriptState',{state:'waiting',sourceKey:key});await saveSetting('armed',{...armed,title:source.title});}
  if(last?.key===key&&Date.now()-last.at<3000)return;
  await saveSetting('transcriptCheck',{key,at:Date.now()});
  // Only the selected, armed foreground tab may open the publisher accordion.
  const candidate=await chrome.tabs.sendMessage(tab.id,{type:'transcript-observe',enabled:true,source});
  const currentArmed=await setting('armed'),currentBinding=await setting('binding'),freshTab=await chrome.tabs.get(tab.id),freshEnv=await currentEnvironment(tab.id);
  if(!currentArmed||currentArmed.tabId!==tab.id||currentBinding?.epoch!==binding.epoch||await setting('quarantined',false)||!cleanSourceUrl(freshTab.url)||!freshEnv.active||!freshEnv.focused||freshEnv.locked)return;
  const fresh=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});
  if(!fresh?.supported||fresh.ad||!fresh.visible||JSON.stringify(canonicalSource(fresh.source))!==key)return;
  if(candidate?.state!=='ready'){await saveSetting('transcriptState',{state:['waiting','ambiguous','unavailable','oversized','incomplete','source-changed','ineligible'].includes(candidate?.state)?candidate.state:'unavailable',sourceKey:key});return;}
  if(JSON.stringify(canonicalSource(candidate.source))!==key||candidate.extractor!==(cleanYouTubeUrl(source.url)?'youtube-transcript-panel-v1':'rise-accordion-v1')||typeof candidate.language!=='string'||candidate.language.length>35||!/^[0-9a-f]{64}$/.test(candidate.video_key))throw Error('Publisher transcript context was invalid.');
  if(cleanYouTubeUrl(source.url)&&candidate.video_key!==await textSha256(source.url))throw Error('The YouTube transcript video identity did not match.');
  const verified=await chrome.tabs.sendMessage(tab.id,{type:'transcript-validate',source,video_key:candidate.video_key});
  if(!verified?.valid)return;
  const text=normalizeTranscript(candidate.text,candidate.extractor);if(text!==candidate.text||await textSha256(text)!==candidate.sha256)throw Error('Publisher transcript checksum did not match.');
  const observed=Date.parse(candidate.observed_at);if(!Number.isFinite(observed)||Math.abs(Date.now()-observed)>30000)throw Error('Publisher transcript observation expired.');
  const data={id:crypto.randomUUID(),source,video_key:candidate.video_key,text,sha256:candidate.sha256,observed_at:candidate.observed_at,language:candidate.language,extractor:candidate.extractor};
  try{
    const result=await queueTranscript(data,binding.epoch);
    await saveSetting('transcriptState',{sourceKey:key,state:result.acked?'synced':'queued',id:result.id});
    if(result.saved)void sync();
  }catch(e){await saveSetting('transcriptState',{sourceKey:key,state:'error',error:errorText(e)});throw e;}
}
async function publishStatus(){const s=await status();for(const tab of await chrome.tabs.query({url:WAYPOINT_ORIGIN+'/*'}))chrome.tabs.sendMessage(tab.id,{type:'companion-status',status:s}).catch(()=>{});}
function sampleViewport(sample){return sample?.viewport||{width:sample?.rect?.viewportWidth,height:sample?.rect?.viewportHeight};}
async function captureContextFrom(sample,env,armed,result,binding){
  const latest=result.events.at(-1);const previous=await setting('captureContext');
  let source;try{source=canonicalSource(sample.source);}catch{return null;}
  const captureSessionId=await setting('captureSessionId');const same=previous&&previous.captureSessionId===captureSessionId&&JSON.stringify(previous.source)===JSON.stringify(source);
  return {captureSessionId,source,rect:normalizeRect(sample.rect),viewport:sampleViewport(sample),seenAt:Date.now(),foreground:Boolean(env.active&&env.focused&&!env.locked&&sample.visible),automatic:Boolean(await setting('capturing',false)&&result.state&&sample.playing&&!env.reading&&!await setting('captureBlocked',false)),visitId:latest?.visit_id||(same?previous.visitId:null),eventId:latest?.id||(same?previous.eventId:null),epoch:binding.epoch,position:Number.isFinite(sample.position)?sample.position:null,mediaKey:sample.media_key,tabId:armed.tabId};
}
async function observe(sample,tab){
  const armed=await setting('armed');if(!armed||tab.id!==armed.tabId)return;
  const binding=await setting('binding');if(!binding||await setting('quarantined',false))return;
  const freshTab=await chrome.tabs.get(tab.id);if(!await checkArmedSource(armed,freshTab,sample))return;
  if(sample?.ad){await endVisit('finish');await saveSetting('captureContext',null);return;}
  if(!sample?.supported){await endVisit('finish');await saveSetting('captureContext',null);await saveSetting('error','The native lesson player is not accessible here. No playback time is being inferred.');return;}
  const env=await currentEnvironment(tab.id);const previous=await setting('tracker');const result=consumeSample(previous,sample,env,await ensureDevice());
  const context=await captureContextFrom(sample,env,armed,result,binding);
  await commitObservation(result,binding.epoch,context);
  if(context){await rememberGeometry(context);await updateCaptureContext(context);}
  await badge(result.state?'REC':armed?'ON':'');
  await collectTranscript(tab,sample,env);
  if((await summary()).pendingEvents>=3)void sync();
}
async function endVisit(reason='finish'){
  const state=await setting('tracker');const binding=await setting('binding');
  if(state&&binding){const result=closeVisit(state,reason);const last=result.events.at(-1);const old=await setting('captureContext');const context=old?{...old,automatic:false,foreground:false,eventId:last.id,visitId:last.visit_id}:null;await commitObservation(result,binding.epoch,context);}
  await saveSetting('reading',false);
  await updateCaptureContext(null);
  await badge((await setting('armed'))?'ON':'');
}
async function checkArmedSource(armed,tab,sample=null){
  if(cleanYouTubeUrl(tab?.url)&&!cleanYouTubeUrl(armed?.sourceUrl)){await stop();await saveSetting('error','Enable this YouTube video explicitly with the toolbar icon.');return false;}
  if(armed?.sourceUrl&&cleanYouTubeUrl(armed.sourceUrl)){if(cleanSourceUrl(tab?.url)!==armed.sourceUrl||(sample?.supported&&sample.source?.url!==armed.sourceUrl)){await stop();await saveSetting('error','This YouTube video changed. Select the toolbar icon again to enable the new video.');return false;}}
  if(!cleanSourceUrl(tab?.url)){await stop();return false;}return true;
}
async function startCapture(tab){
  if(!cleanSourceUrl(tab?.url))throw Error('Open the actual study video, then select the Waypoint toolbar icon.');
  const binding=await setting('binding');if(!binding)throw Error('Choose Connect Waypoint first. Then return to this lesson and select the toolbar icon.');
  if(await setting('quarantined',false))throw Error('This browser has records bound to an earlier workspace. Reconcile them before recording.');
  await endVisit('finish');
  const oldCaptureSessionId=await invalidateCaptureSession();await saveSetting('captureGeometry',null);await saveSetting('captureRestartLedger',null);
  await saveSetting('armed',null);await saveSetting('capturing',false);await saveSetting('captureContext',null);
  await offscreen();
  await chrome.runtime.sendMessage({target:'offscreen',type:'stop-capture',captureSessionId:oldCaptureSessionId});
  const sample=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});
  if(!sample?.supported||sample.ad)throw Error('Wait for the actual video (not an ad), then refresh and open an accessible study video before enabling capture.');
  const source=canonicalSource(sample.source),viewport=sampleViewport(sample);
  if(cleanYouTubeUrl(tab.url)&&source.url!==cleanYouTubeUrl(tab.url))throw Error('Wait for the selected YouTube video to finish loading.');
  captureSize(viewport);
  const captureSessionId=crypto.randomUUID();await saveSetting('captureSessionId',captureSessionId);await saveSetting('captureHealth',null);
  try{
    // Must run after the user invokes the action for this active tab.
    const streamId=await chrome.tabCapture.getMediaStreamId({targetTabId:tab.id});
    const freshTab=await chrome.tabs.get(tab.id),env=await currentEnvironment(tab.id),fresh=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});
    if(!await sameCaptureSession(captureSessionId)||await setting('quarantined',false)||(await setting('binding'))?.epoch!==binding.epoch||!cleanSourceUrl(freshTab.url)||!env.active||!env.focused||env.locked||!fresh?.supported||fresh.ad||!fresh.visible||fresh.media_key!==sample.media_key||JSON.stringify(canonicalSource(fresh.source))!==JSON.stringify(source))throw Error('Keep the selected study video in the foreground while capture starts.');
    const freshViewport=sampleViewport(fresh);captureSize(freshViewport);
    const initialContext={captureSessionId,source,rect:normalizeRect(fresh.rect),viewport:freshViewport,seenAt:Date.now(),foreground:true,automatic:false,visitId:null,eventId:null,epoch:binding.epoch,position:Number.isFinite(fresh.position)?fresh.position:null,mediaKey:fresh.media_key,tabId:tab.id};
    const response=await chrome.runtime.sendMessage({target:'offscreen',type:'start-capture',streamId,viewport:freshViewport,captureSessionId,initialContext:initialContext.rect?initialContext:null});
    if(!response?.ok)throw Error(response?.error||'Chrome could not start capture.');
    if(!await sameCaptureSession(captureSessionId)||await setting('quarantined',false))throw Error('The capture session changed while Chrome was starting it.');
    await saveSetting('armed',{tabId:tab.id,windowId:tab.windowId,title:source.title,sourceUrl:source.url});await saveSetting('capturing',true);await saveSetting('reading',false);await saveSetting('error',null);
    try{const fresh=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});await observe(fresh,tab);}catch{await error(Error('Refresh this study video to activate its player observer.'));}
    await badge('ON');
  }catch(e){
    if(await sameCaptureSession(captureSessionId)){
      await invalidateCaptureSession();await saveSetting('armed',null);await saveSetting('capturing',false);await saveSetting('captureContext',null);
    }
    try{await sendOffscreen({type:'stop-capture',captureSessionId});}catch{}
    throw e;
  }
}
async function stop(){await endVisit('finish');const captureSessionId=await invalidateCaptureSession();await saveSetting('armed',null);await saveSetting('capturing',false);await saveSetting('captureContext',null);try{await sendOffscreen({type:'stop-capture',captureSessionId});}catch{}await badge('');void sync();}
async function manualCapture(diagnostic=false){
  if(await setting('quarantined',false))throw Error('The workspace changed. Reconcile the preserved queue before collecting more.');
  const armed=await setting('armed'),captureSessionId=await setting('captureSessionId');if(!armed||!await setting('capturing',false)||!CAPTURE_SESSION.test(captureSessionId||''))throw Error('Return to your study video and select the toolbar icon to enable slide capture.');
  const tab=await chrome.tabs.get(armed.tabId);const env=await currentEnvironment(tab.id);if(!env.active||!env.focused||env.locked)throw Error('Keep the chosen study video tab in the foreground.');
  const sample=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});
  if(!await checkArmedSource(armed,tab,sample)||!sample?.supported||sample.ad)throw Error('No eligible study player is ready; ads cannot be captured.');
  const source=canonicalSource(sample.source),rect=normalizeRect(sample.rect);if(!rect)throw Error('Keep the whole video visible, or choose Select video area.');
  const binding=await setting('binding');let old=await setting('captureContext');
  if(!diagnostic){
    const tracker=await setting('tracker');
    if(tracker){await observe(sample,tab);old=await setting('captureContext');}
    if(!await setting('tracker')||!old||JSON.stringify(old.source)!==JSON.stringify(source)){const result=captureSnapshot(sample,await ensureDevice());const last=result.events.at(-1);old={captureSessionId,source,rect,viewport:sampleViewport(sample),seenAt:Date.now(),foreground:true,automatic:false,visitId:last.visit_id,eventId:last.id,epoch:binding.epoch,position:sample.position,mediaKey:sample.media_key,tabId:armed.tabId};await commitObservation(result,binding.epoch,old);}
  }
  const same=old&&old.captureSessionId===captureSessionId&&JSON.stringify(old.source)===JSON.stringify(source);
  const context={captureSessionId,source,rect,viewport:sampleViewport(sample),seenAt:Date.now(),foreground:true,automatic:false,visitId:same?old.visitId:null,eventId:same?old.eventId:null,epoch:binding.epoch,position:sample.position,mediaKey:sample.media_key,tabId:armed.tabId};
  if(!diagnostic){await saveSetting('captureContext',context);}
  const response=await sendOffscreen({type:diagnostic?'preview-frame':'manual-frame',context});
  if(!response?.ok){await captureContextReply(response,context,captureSessionId);throw Error(response?.error||response?.message||'The frame could not be captured.');}await validateCurrentContext(context);if(!diagnostic){const saved=await saveCapture(response.capture);void sync();return {ok:true,deduplicated:!saved.saved};}return response;
}
async function validateCurrentContext(context){
  if(!await setting('capturing',false)||!await sameCaptureSession(context?.captureSessionId))throw Error('The slide capture session changed.');
  const armed=await setting('armed');if(!armed||context?.tabId!==armed.tabId)throw Error('The capture tab changed.');
  const tab=await chrome.tabs.get(armed.tabId),env=await currentEnvironment(armed.tabId);if(!cleanSourceUrl(tab.url)||!env.active||!env.focused||env.locked)throw Error('The selected lesson is no longer in the foreground.');
  const fresh=await chrome.tabs.sendMessage(armed.tabId,{type:'observe-now'});if(!await checkArmedSource(armed,tab,fresh)||!fresh?.supported||fresh.ad||context.mediaKey&&fresh.media_key!==context.mediaKey||!fresh.visible||JSON.stringify(canonicalSource(fresh.source))!==JSON.stringify(context.source))throw Error('The source changed while this slide was sampled.');
  const rect=normalizeRect(fresh.rect);if(!rect||['x','y','width','height','aspect'].some(k=>Math.abs(rect[k]-context.rect[k])>.005))throw Error('The video layout changed before the crop was saved.');
  return fresh;
}
async function saveCapture(capture){
  if(await setting('quarantined',false))throw Error('The workspace changed; this new capture was not queued.');
  const armed=await setting('armed'),context=await setting('captureContext'),binding=await setting('binding');
  if(!await setting('capturing',false)||!armed||!context||!binding||!await sameCaptureSession(context.captureSessionId)||context.tabId!==armed.tabId||context.epoch!==binding.epoch||Date.now()-context.seenAt>8000||!context.foreground)throw Error('The lesson context changed before this slide could be saved.');
  if(!capture||capture.visit_id!==context.visitId||typeof capture.png_base64!=='string'||capture.png_base64.length>Math.ceil(MAX_CAPTURE_BYTES/3)*4+4)throw Error('Invalid or oversized slide capture.');
  await validateCurrentContext(context);
  const event=await eventById(capture.event_id);
  if(!event||event.epoch!==binding.epoch||event.data.visit_id!==capture.visit_id||JSON.stringify(event.data.source)!==JSON.stringify(context.source))throw Error('The source event is no longer available locally.');
  const bytes=Uint8Array.from(atob(capture.png_base64),x=>x.charCodeAt(0));const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');if(sha!==capture.sha256)throw Error('Slide checksum mismatch.');
  if(await setting('captureBlocked',false))throw Error('Slide storage is full. Sync and clear synced local copies first.');
  try{return await queueCapture(capture,binding.epoch,JSON.stringify(context.source));}catch(e){if(/storage is full/.test(errorText(e))){await saveSetting('captureBlocked',true);await updateCaptureContext(null);await captureContextReply({ok:false,state:'blocked',message:'Slide storage is full. Sync and clear acknowledged local copies before collecting more.'},context,context.captureSessionId);}throw e;}
}
async function sync(){
  if(syncing)return;syncing=true;
  try{
    const binding=await setting('binding');if(!binding||await setting('quarantined',false))return;
    await connect();
    const pending=(await rows('events')).filter(r=>!r.acked);
    for(let i=0;i<pending.length;i+=100){const batch=pending.slice(i,i+100);if(batch.some(r=>r.epoch!==binding.epoch))throw Error('Pending event binding differs from the current workspace.');const data=await bridge('bridge-events',{workspaceEpoch:binding.epoch,events:batch.map(r=>r.data)});if(!Array.isArray(data.saved_event_ids)||batch.some(r=>!data.saved_event_ids.includes(r.id)))throw Error('Waypoint did not acknowledge every event; the batch remains queued.');await acknowledge('events',batch.map(r=>r.id));}
    for(const meta of await pendingCaptureMetadata()){
      const row=await captureById(meta.id);if(!row||row.acked)continue;
      if(row.epoch!==binding.epoch)throw Error('Pending capture binding differs from the current workspace.');
      const data=await bridge('bridge-capture',{workspaceEpoch:binding.epoch,...row.data});if(data.capture?.id!==row.id)throw Error('Waypoint did not acknowledge this slide.');await acknowledge('captures',[row.id]);
    }
    for(const meta of await pendingTranscriptMetadata()){
      const row=await transcriptById(meta.id);if(!row)throw Error('A queued transcript body is unavailable; existing records were preserved.');
      if(row.epoch!==binding.epoch)throw Error('Pending transcript binding differs from the current workspace.');
      const parts=await transcriptUploadParts(row.data);let data;
      if(parts){
        for(const part of parts){data=await bridge('bridge-transcript-chunk',{workspaceEpoch:binding.epoch,...part});if(data.saved_transcript_id!==row.id||data.chunk_index!==part.chunk_index||typeof data.complete!=='boolean')throw Error('Waypoint did not acknowledge this transcript chunk; the complete text remains queued.');if(data.complete){if(typeof data.transcript?.id!=='string')throw Error('The completed transcript receipt is invalid.');break;}}
        if(!data?.complete)throw Error('Waypoint has not acknowledged the complete transcript; all text remains queued.');
      }else data=await bridge('bridge-transcript',{workspaceEpoch:binding.epoch,...row.data});
      if(data.saved_transcript_id!==row.id||typeof data.transcript?.id!=='string')throw Error('Waypoint did not acknowledge this transcript; it remains queued.');
      await acknowledgeTranscript(row.id,data.transcript.id);
    }
    await saveSetting('lastSyncAt',new Date().toISOString());await saveSetting('error',null);
  }catch(e){if(e.status===409&&/workspace|reset|epoch/i.test(errorText(e)))await quarantine();await error(e);}finally{syncing=false;await publishStatus().catch(()=>{});}
}
chrome.action.onClicked.addListener(tab=>{
  captureIntent++;
  // Opening the side panel stays within this explicit user gesture.
  chrome.sidePanel.open({windowId:tab.windowId}).catch(()=>{});
  ordered(()=>startCapture(tab)).catch(error);
});
chrome.commands.onCommand.addListener(command=>{if(command==='capture-slide')ordered(()=>manualCapture(false)).catch(error);});
chrome.runtime.onMessage.addListener((m,sender,respond)=>{
  if(sender.id!==chrome.runtime.id||!m||typeof m.type!=='string')return;
  if(m.target==='offscreen')return;
  if(m.type==='capture-health'){
    if(!captureSender(sender))return;
    ordered(async()=>({ok:true,applied:await captureHealth(m)})).then(respond).catch(()=>respond({ok:false}));return true;
  }
  if(m.type==='observer-sample'){
    if(!sender.tab||sender.frameId!==0||!cleanSourceUrl(sender.tab.url))return;
    ordered(()=>observe(m.sample,sender.tab)).then(()=>respond({ok:true})).catch(async e=>{await error(e);respond({ok:false});});return true;
  }
  if(m.type==='capture-context-now'){
    if(!captureSender(sender))return;
    ordered(async()=>{if(!await setting('capturing',false)||!await sameCaptureSession(m.captureSessionId))return {ok:false,stale:true};if(await setting('quarantined',false))throw Error('The workspace changed; collection is stopped.');const armed=await setting('armed');if(!armed)throw Error('Capture is paused.');const tab=await chrome.tabs.get(armed.tabId),env=await currentEnvironment(tab.id);const sample=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});if(!await checkArmedSource(armed,tab,sample)||!env.active||!env.focused||env.locked||!sample?.supported||sample.ad||!sample.visible){await endVisit('hidden');await saveSetting('captureContext',null);throw Error('The selected native lesson is no longer eligible.');}canonicalSource(sample.source);await observe(sample,tab);if(!await setting('capturing',false)||!await sameCaptureSession(m.captureSessionId))return {ok:false,stale:true};return {ok:true,context:await setting('captureContext')};}).then(respond).catch(e=>respond({ok:false,error:errorText(e)}));return true;
  }
  if(m.type==='captured-frame'){
    if(!captureSender(sender))return;
    ordered(async()=>{
      if(!await setting('capturing',false)||!await sameCaptureSession(m.captureSessionId))return {ok:false,stale:true};await saveCapture(m.capture);void sync();return {ok:true};
    }).then(respond).catch(async e=>{await error(e);respond({ok:false,error:errorText(e)});});return true;
  }
  if(m.type==='capture-stopped'&&captureSender(sender)){ordered(async()=>{
    if(!await setting('capturing',false)||!await sameCaptureSession(m.captureSessionId))return {ok:true,stale:true};
    await endVisit('finish');await saveSetting('capturing',false);await saveSetting('captureContext',null);
    const previous=await setting('captureHealth');
    await saveSetting('captureHealth',{captureSessionId:m.captureSessionId,state:'blocked',message:'Chrome ended slide capture. Select Waypoint on the study video to enable it again.',at:Date.now(),viewport:previous?.viewport||{width:0,height:0},frame:previous?.frame||{width:0,height:0}});
    await badge('!');return {ok:true};
  }).then(respond).catch(error);return true;}
  if(m.type==='panel-status'&&(sender.url===chrome.runtime.getURL('panel.html')||sender.tab?.url?.startsWith(WAYPOINT_ORIGIN+'/'))){status().then(respond);return true;}
  if(sender.url!==chrome.runtime.getURL('panel.html'))return;
  const actions={
    'panel-connect':async()=>{await connect();void sync();return {ok:true};},
    'panel-open-waypoint':async()=>{const tab=await approvedWaypointTab();if(tab)await chrome.tabs.update(tab.id,{active:true});else await chrome.tabs.create({url:WAYPOINT_ORIGIN+'/v2/companion'});return {ok:true};},
    'panel-stop':async()=>{await stop();return {ok:true};},
    'panel-pause':async()=>{await endVisit('pause');const captureSessionId=await invalidateCaptureSession();await saveSetting('armed',null);await saveSetting('capturing',false);await saveSetting('captureContext',null);try{await sendOffscreen({type:'stop-capture',captureSessionId});}catch{}return {ok:true};},
    'panel-reading':async()=>{const armed=await setting('armed');if(!armed)throw Error('Select the toolbar icon on the study video tab first.');await endVisit('finish');await saveSetting('reading',true);const tab=await chrome.tabs.get(armed.tabId);const sample=await chrome.tabs.sendMessage(tab.id,{type:'observe-now'});await observe(sample,tab);return {ok:true};},
    'panel-capture':()=>manualCapture(false),
    'panel-preview':()=>manualCapture(true),
    'panel-region':async()=>{const armed=await setting('armed');if(!armed)throw Error('Enable capture on the study video tab first.');return chrome.tabs.sendMessage(armed.tabId,{type:'select-region'});},
    'panel-sync':async()=>{void sync();return {ok:true};},
    'panel-gallery':async()=>({captures:(await galleryRows(12)).map(r=>({id:r.id,png_base64:r.data.png_base64,captured_at:r.data.captured_at,synced:r.acked}))}),
    'panel-clear-synced':async()=>{const context=await setting('captureContext'),tracker=await setting('tracker');await clearSynced(context?.eventId,tracker?.visit_id);await saveSetting('captureBlocked',false);await saveSetting('error',null);return {ok:true};}
  };
  if(!Object.hasOwn(actions,m.type))return;
  if(['panel-stop','panel-pause'].includes(m.type))captureIntent++;
  ordered(actions[m.type]).then(respond).catch(async e=>{await error(e);respond({ok:false,error:errorText(e)});});return true;
});
chrome.tabs.onActivated.addListener(({tabId})=>ordered(async()=>{const armed=await setting('armed');if(armed&&armed.tabId!==tabId)await endVisit('hidden');}).catch(error));
chrome.windows.onFocusChanged.addListener(id=>ordered(async()=>{const armed=await setting('armed');if(armed&&armed.windowId!==id)await endVisit('hidden');}).catch(error));
chrome.idle.onStateChanged.addListener(state=>{if(state==='locked')ordered(()=>endVisit('hidden')).catch(error);});
chrome.tabs.onUpdated.addListener((id,change)=>{if(change.status==='loading'||change.url)ordered(async()=>{const armed=await setting('armed');if(armed?.tabId===id){const tab=await chrome.tabs.get(id);if(!await checkArmedSource(armed,tab))return;if(cleanYouTubeUrl(armed.sourceUrl)){if(change.url&&cleanYouTubeUrl(change.url)===armed.sourceUrl&&change.status!=='loading')return;}await endVisit('pagehide');await saveSetting('captureContext',null);await updateCaptureContext(null);if(change.url&&!cleanSourceUrl(change.url))await stop();}}).catch(error);});
chrome.tabs.onRemoved.addListener(id=>ordered(async()=>{if((await setting('armed'))?.tabId===id)await stop();}).catch(error));
async function resetRuntimeCapture(){
  // Reload/update destroys the old stream. Close only at its last supported sample.
  const captureSessionId=await invalidateCaptureSession();await saveSetting('capturing',false);
  await endVisit('finish');await saveSetting('armed',null);await saveSetting('captureContext',null);await saveSetting('captureGeometry',null);
  try{await bounded(sendOffscreen({type:'stop-capture',captureSessionId}),1000,'The previous video capture did not stop.');}catch{}
  await badge('');chrome.alarms.create('companion-sync',{periodInMinutes:1});
}
chrome.runtime.onInstalled.addListener(()=>{captureIntent++;chrome.idle.setDetectionInterval(120);ordered(resetRuntimeCapture).catch(error);});
chrome.runtime.onStartup.addListener(()=>{captureIntent++;ordered(resetRuntimeCapture).catch(error);});
chrome.alarms.onAlarm.addListener(alarm=>{if(alarm.name==='companion-sync')void sync();});
