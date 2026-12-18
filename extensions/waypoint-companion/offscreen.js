import {SlideSelector,frameFeatures,MAX_CAPTURE_BYTES,captureSize} from './core.js';
let stream=null,reader=null,processor=null,latest=null,context=null,measurement=null,busy=null,owner=0,layoutVersion=0,sessionId=null,layout=null,frameSerial=0,healthKey='',selector=new SlideSelector();
let sourceStartedAt=0,firstTimestamp=null,lastTimestamp=null,frameCount=0,lastFrameAt=null,frameDimensions={width:0,height:0};
const leases=new Set(),LIMITS={minWidth:16,minHeight:16,maxWidth:2560,maxHeight:1440,minFrameRate:2,maxFrameRate:5};
const analysis=document.createElement('canvas');analysis.width=480;analysis.height=270;const analysisCtx=analysis.getContext('2d',{willReadFrequently:true});
function close(frame){try{frame?.close();}catch{}}
function dropLatest(){close(latest?.frame);latest=null;}
function cancelLeases(){for(const lease of leases){lease.closed=true;close(lease.frame);}leases.clear();}
function health(state,message,c=measurement,restartRequired=false){
  if(!sessionId)return;const viewport={width:Number(c?.viewport?.width)||0,height:Number(c?.viewport?.height)||0},frame={...frameDimensions};const key=JSON.stringify([sessionId,state,message,restartRequired,viewport,frame]);if(key===healthKey)return;healthKey=key;
  chrome.runtime.sendMessage({type:'capture-health',captureSessionId:sessionId,state,restartRequired,message:message.slice(0,180),at:Date.now(),viewport,frame,diagnostics:{frameSource:processor?'processor':'none',frameCount:Math.min(frameCount,1e9),lastFrameAt}}).catch(()=>{});
}
function stop(){
  busy=null;owner++;layoutVersion++;context=null;measurement=null;layout=null;sessionId=null;healthKey='';selector.reset();cancelLeases();dropLatest();
  const previous=reader;reader=null;processor=null;if(previous)Promise.resolve().then(()=>previous.cancel()).catch(()=>{});
  if(stream){for(const track of stream.getTracks())track.stop();stream=null;}
}
function owned(token){return Boolean(stream&&sessionId===token.session&&owner===token.owner&&layoutVersion===token.layout);}
function token(){return {session:sessionId,owner,layout:layoutVersion};}
function geometryKey(c){return JSON.stringify([c.source,c.mediaKey||'',c.rect,c.viewport]);}
function fresh(c){
  if(!stream||!c||c.captureSessionId!==sessionId||!c.foreground||Date.now()-c.seenAt>8000||Date.now()<c.seenAt-1000||!c.rect)return false;
  const r=c.rect;return ['x','y','width','height','aspect'].every(k=>Number.isFinite(r[k]))&&r.x>=0&&r.y>=0&&r.width>0&&r.height>0&&r.x+r.width<=1.001&&r.y+r.height<=1.001&&r.aspect>0&&Math.abs(r.aspect/(c.viewport.width/c.viewport.height)-1)<.001;
}
function matching(c,frame=latest){return Boolean(fresh(c)&&frame&&frame.width>=16&&frame.height>=16&&Math.abs((frame.width/frame.height)/c.rect.aspect-1)<.01);}
function frameFreshForLayout(frame=latest){return Boolean(frame&&layout&&frame.serial>layout.afterFrame&&frame.captureLowerBound>=layout.adoptedAt&&performance.now()-frame.receivedAt<=3000&&performance.now()>=frame.receivedAt&&performance.now()-frame.captureLowerBound<=8000);}
function valid(c,frame=latest){return Boolean(layout?.ready&&matching(c,frame)&&frameFreshForLayout(frame)&&geometryKey(c)===layout.key);}
function evaluate(){
  if(!stream||!layout||!fresh(measurement))return;
  if(!matching(measurement)||!frameFreshForLayout()){
    if(layout.ready){layout.ready=false;layout.blocked=false;layout.deadline=performance.now()+2500;cancelLeases();health('recovering','Waiting for a fresh source frame at the current layout.');}
    if(layout.blocked)health('blocked','Slide capture is waiting for fresh matching source frames; study time continues.',measurement,true);return;
  }
  layout.ready=true;layout.blocked=false;health('ready','Slide capture is ready.');
}
function fenceReader(activeReader,own,session,message){
  if(owner!==own||sessionId!==session||reader!==activeReader)return;reader=null;processor=null;dropLatest();cancelLeases();if(layout){layout.ready=false;layout.blocked=true;}health('blocked',message,measurement,fresh(measurement));
}
async function pump(activeReader,own,session){
  let incoming=null;try{
    while(owner===own&&sessionId===session&&reader===activeReader&&stream){
      const result=await activeReader.read(),frame=result.value;incoming=frame;
      if(owner!==own||sessionId!==session||reader!==activeReader||!stream){close(frame);incoming=null;return;}
      if(result.done){close(frame);incoming=null;fenceReader(activeReader,own,session,'The source frame reader ended; capture is adjusting.');return;}
      if(!frame)continue;frameCount++;lastFrameAt=Date.now();const width=Number(frame.displayWidth),height=Number(frame.displayHeight),stamp=frame.timestamp;frameDimensions={width:Number.isFinite(width)?width:0,height:Number.isFinite(height)?height:0};
      const now=performance.now(),delta=firstTimestamp===null?0:(stamp-firstTimestamp)/1000;
      if(!Number.isSafeInteger(stamp)||stamp<0||lastTimestamp!==null&&stamp<=lastTimestamp||!Number.isFinite(delta)||delta<0||delta>now-sourceStartedAt+5||!Number.isFinite(width)||!Number.isFinite(height)||width<16||height<16){
        close(frame);incoming=null;dropLatest();cancelLeases();if(layout){layout.ready=false;layout.blocked=true;}health('blocked','The source frame timing could not be verified; capture is adjusting.',measurement,fresh(measurement));continue;
      }
      if(firstTimestamp===null)firstTimestamp=stamp;lastTimestamp=stamp;
      // S precedes acquisition. The first captured frame is no earlier than S,
      // so timestamp DELTAS yield a conservative lower bound on capture time.
      // Never compare the source's absolute timestamp to Date/performance clocks.
      const captureLowerBound=sourceStartedAt+(stamp-firstTimestamp)/1000;
      dropLatest();latest={frame,width,height,timestamp:stamp,captureLowerBound,receivedAt:now,serial:++frameSerial,owner:own,session};incoming=null;evaluate();
    }
  }catch{fenceReader(activeReader,own,session,'The source frame reader stopped; capture is adjusting.');}
  finally{close(incoming);try{await activeReader.cancel();}catch{}try{activeReader.releaseLock();}catch{}}
}
async function start(streamId,viewport,captureSessionId,fixedViewport=false,initialContext=null){
  if(typeof captureSessionId!=='string'||captureSessionId.length<8||captureSessionId.length>100)throw Error('A new capture session is required.');
  const size=captureSize(viewport);stop();sessionId=captureSessionId;const own=owner;firstTimestamp=null;lastTimestamp=null;frameCount=0;lastFrameAt=null;frameDimensions={width:0,height:0};
  const bounds=fixedViewport?{minWidth:size.width,maxWidth:size.width,minHeight:size.height,maxHeight:size.height,minFrameRate:2,maxFrameRate:5}:LIMITS;
  if(initialContext)adopt({...initialContext,automatic:false});
  let media;try{
    if(typeof MediaStreamTrackProcessor!=='function')throw Error('This browser does not expose a source-frame reader.');
    sourceStartedAt=performance.now();media=await navigator.mediaDevices.getUserMedia({audio:false,video:{mandatory:{chromeMediaSource:'tab',chromeMediaSourceId:streamId,...bounds}}});
    if(own!==owner||sessionId!==captureSessionId){media.getTracks().forEach(track=>track.stop());throw Error('Capture start was superseded.');}
    stream=media;const track=media.getVideoTracks()[0];if(!track)throw Error('The selected video track is unavailable.');
    track.addEventListener('ended',()=>{if(stream===media){const endedSession=sessionId;stop();chrome.runtime.sendMessage({type:'capture-stopped',captureSessionId:endedSession}).catch(()=>{});}});
    processor=new MediaStreamTrackProcessor({track,maxBufferSize:1});reader=processor.readable.getReader();health('recovering','Waiting for a fresh captured source frame.',initialContext||{viewport});void pump(reader,own,captureSessionId);
  }catch(e){if(own===owner&&sessionId===captureSessionId){health('blocked','Source frame capture could not start. Enable capture again from the video tab.',{viewport});stop();}else if(media)media.getTracks().forEach(track=>track.stop());throw e;}
}
function adopt(c,store=true){
  if(!sessionId||c?.captureSessionId!==sessionId)throw Error('The capture session changed.');captureSize(c.viewport);const key=geometryKey(c);
  if(!layout||layout.key!==key){layoutVersion++;cancelLeases();selector.reset();layout={key,adoptedAt:performance.now(),afterFrame:frameSerial,ready:false,attempted:false,deadline:performance.now()+2500,pending:null};health('recovering','Waiting for a fresh captured frame at the current layout.',c);}
  measurement=c;if(store)context=c;evaluate();return token();
}
async function awaitLayout(own){
  if(!owned(own))throw Error('The capture layout changed.');if(valid(measurement))return;const current=layout;if(current.pending)return current.pending;
  current.pending=(async()=>{
    const kickAt=performance.now()+250;
    while(owned(own)&&fresh(measurement)&&performance.now()<current.deadline){
      if(valid(measurement))return;
      if(!current.attempted&&performance.now()>=kickAt){current.attempted=true;const track=stream.getVideoTracks()[0];if(track)Promise.resolve().then(()=>{if(owned(own))return track.applyConstraints({width:{min:16,max:2560},height:{min:16,max:1440},frameRate:{min:2,max:5},resizeMode:'none'});}).catch(()=>{});}
      await new Promise(resolve=>setTimeout(resolve,25));
    }
    if(!owned(own))throw Error('The capture layout changed.');if(valid(measurement))return;current.blocked=true;health('blocked','Slide capture is waiting for fresh matching source frames; study time continues.',measurement,fresh(measurement));throw Error('A fresh matching source frame is not ready yet.');
  })();try{return await current.pending;}finally{current.pending=null;}
}
function leaseFrame(c,own){
  if(!owned(own)||!valid(c)||typeof latest.frame.clone!=='function')throw Error('A fresh owned source frame is required.');const lease={...latest,frame:latest.frame.clone(),closed:false,own};leases.add(lease);return lease;
}
function release(lease){if(!lease.closed){lease.closed=true;close(lease.frame);}leases.delete(lease);}
function assertFrame(c,own,lease){if(!owned(own)||lease?.closed||!valid(c,lease))throw Error('The source, layout or frame lease changed.');}
function crop(c,own,lease){assertFrame(c,own,lease);const r=c.rect,x=Math.round(r.x*lease.width),y=Math.round(r.y*lease.height),w=Math.floor(r.width*lease.width),h=Math.floor(r.height*lease.height);if(w<160||h<90)throw Error('The video is too small to capture clearly.');return {x,y,w,h};}
function features(c,own,lease){const r=crop(c,own,lease);analysisCtx.drawImage(lease.frame,r.x,r.y,r.w,r.h,0,0,analysis.width,analysis.height);return frameFeatures(analysisCtx.getImageData(0,0,analysis.width,analysis.height).data,analysis.width,analysis.height);}
async function png(c,own,lease){
  const r=crop(c,own,lease),scale=Math.min(1,2560/r.w,1440/r.h),canvas=document.createElement('canvas');canvas.width=Math.floor(r.w*scale);canvas.height=Math.floor(r.h*scale);let blob;
  for(let attempt=0;attempt<5;attempt++){assertFrame(c,own,lease);canvas.getContext('2d').drawImage(lease.frame,r.x,r.y,r.w,r.h,0,0,canvas.width,canvas.height);blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));assertFrame(c,own,lease);if(blob&&blob.size<=MAX_CAPTURE_BYTES)break;canvas.width=Math.floor(canvas.width*.8);canvas.height=Math.floor(canvas.height*.8);}
  if(!blob||blob.size>MAX_CAPTURE_BYTES||canvas.width<160||canvas.height<90)throw Error('This slide exceeds the safe upload size.');const bytes=new Uint8Array(await blob.arrayBuffer());assertFrame(c,own,lease);let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),value=>value.toString(16).padStart(2,'0')).join('');assertFrame(c,own,lease);return {png_base64:btoa(binary),sha256:sha};
}
async function frame(c,manual=false,preview=false){
  const own=adopt(c,false);await awaitLayout(own);const lease=leaseFrame(c,own);
  try{const f=features(c,own,lease),at=performance.now(),decision=selector.consider(f,at,{manual});if(!decision.save&&!preview)return {ok:true,saved:false,reason:decision.reason};if(f.variance<.001)throw Error('The captured frame is blank or protected. No slide was saved.');const image=await png(c,own,lease);if(preview)return {ok:true,preview:'data:image/png;base64,'+image.png_base64,diagnostic:true};if(!c.visitId||!c.eventId)throw Error('A recorded study visit is required before saving a slide.');return {ok:true,capture:{id:crypto.randomUUID(),visit_id:c.visitId,event_id:c.eventId,captured_at:new Date().toISOString(),...image},features:f,at,own};}finally{release(lease);}
}
setInterval(async()=>{
  if(busy||!context?.automatic||!fresh(context))return;const busyLease={};busy=busyLease;
  try{const c=structuredClone(context),own=token();await awaitLayout(own);const probe=leaseFrame(c,own);let decision;try{decision=selector.consider(features(c,own,probe),performance.now());}finally{release(probe);}if(!decision.save)return;
    const current=await chrome.runtime.sendMessage({type:'capture-context-now',captureSessionId:sessionId});if(!owned(own)||!current?.ok||current.context?.captureSessionId!==sessionId||!current.context?.automatic||geometryKey(current.context)!==geometryKey(c))return;const result=await frame(current.context,true);if(result.capture&&owned(result.own)){const ack=await chrome.runtime.sendMessage({type:'captured-frame',captureSessionId:sessionId,capture:result.capture});if(ack?.ok&&owned(result.own))selector.accept(result.features,result.at);}
  }catch{}finally{if(busy===busyLease)busy=null;}
},1000);
chrome.runtime.onMessage.addListener((m,sender,respond)=>{
  if(sender.id!==chrome.runtime.id||sender.tab||m?.target!=='offscreen')return;const base=chrome.runtime.getURL('');if(sender.url&&sender.url!==base&&sender.url!==base+'worker.js')return;
  if(m.type==='start-capture'){start(m.streamId,m.viewport,m.captureSessionId,m.layoutMode==='fixed'||m.fixedViewport===true,m.initialContext).then(()=>respond({ok:true,state:'recovering',recovering:true})).catch(e=>respond({ok:false,state:'blocked',error:e.message}));return true;}
  if(m.type==='stop-capture'){if(m.captureSessionId&&m.captureSessionId!==sessionId){respond({ok:false,error:'The capture session changed.'});return;}stop();respond({ok:true});return;}
  if(m.type==='capture-context'){
    if(m.captureSessionId!==sessionId){respond({ok:false,state:'blocked',error:'The capture session changed.'});return;}
    if(!m.context){context=null;measurement=null;layout=null;layoutVersion++;cancelLeases();selector.reset();health('recovering','Waiting for a fresh visible video layout.');respond({ok:true,state:'recovering',recovering:true});return;}
    try{const own=adopt(m.context),ready=valid(m.context);respond({ok:true,state:ready?'ready':'recovering',recovering:!ready});if(!ready)void awaitLayout(own).catch(()=>{});}catch(e){respond({ok:false,state:'blocked',error:e.message});}return;
  }
  if(['manual-frame','preview-frame'].includes(m.type)){
    if(busy){respond({ok:false,error:'A slide is already being sampled. Try again in a moment.'});return;}const busyLease={};busy=busyLease;
    frame(m.context,true,m.type==='preview-frame').then(result=>{if(result.capture&&owned(result.own))selector.accept(result.features,result.at);respond({ok:true,...(result.capture?{capture:result.capture}:{preview:result.preview,diagnostic:true})});}).catch(e=>respond({ok:false,state:'blocked',error:e.message})).finally(()=>{if(busy===busyLease)busy=null;});return true;
  }
});
