(() => {
  if (window.__waypointCompanionObserver) return;
  window.__waypointCompanionObserver = true;
  const clockId=crypto.randomUUID();
  let lastInteraction=performance.now(), selected=null, sourceKey='', selecting=false, manualRect=null;
  const documents=new WeakSet(), videos=new WeakSet();
  function clean(raw){try{const u=new URL(raw);if(u.origin!=='https://skillbuilder.aws'||u.username||u.password)return null;if(/^\/(learn|learning-plan)\/[A-Za-z0-9/_-]+\/?$/.test(u.pathname)||/^\/renderer\/?$/.test(u.pathname))return u.origin+u.pathname;if(/^\/cds\/[0-9a-fA-F-]{36}\/index\.html$/.test(u.pathname))return u.origin+u.pathname+(/^#\/lessons\/[A-Za-z0-9_-]+$/.test(u.hash)?u.hash:'');}catch{}return null;}
  function mapRect(r, transform){return {x:transform.x+r.left*transform.sx,y:transform.y+r.top*transform.sy,width:r.width*transform.sx,height:r.height*transform.sy};}
  function walk(doc, transform={x:0,y:0,sx:1,sy:1}, depth=0, result=[]){
    if(depth>5)return result;
    try{
      if(!documents.has(doc)){documents.add(doc);for(const event of ['pointerdown','keydown','wheel','touchstart'])doc.addEventListener(event,()=>{lastInteraction=performance.now();},{capture:true,passive:true});}
      for(const video of doc.querySelectorAll('video')){
        if(!videos.has(video)){
          videos.add(video);
          for(const event of ['play','playing','pause','waiting','stalled','seeking','seeked','ended','ratechange','timeupdate'])video.addEventListener(event,()=>{
            if(event==='timeupdate')return;
            report(event==='seeking'?'seek':['waiting','stalled'].includes(event)?'buffering':event==='ended'?'ended':event==='pause'?(video.ended?'ended':video.seeking?'seek':'pause'):'sample');
          },{passive:true});
        }
        const css=doc.defaultView.getComputedStyle(video),r=mapRect(video.getBoundingClientRect(),transform);
        if(css.visibility==='hidden'||css.display==='none'||r.width<100||r.height<60)continue;
        const overlap=Math.max(0,Math.min(innerWidth,r.x+r.width)-Math.max(0,r.x))*Math.max(0,Math.min(innerHeight,r.y+r.height)-Math.max(0,r.y));
        if(overlap/(r.width*r.height)<.5)continue;
        const headings=Array.from(doc.querySelectorAll('h1')).filter(h=>h.getBoundingClientRect().height>0);
        const title=(headings.at(-1)?.textContent||doc.title||'').replace(/\s+/g,' ').trim().slice(0,200);
        const url=clean(doc.defaultView.location.href);
        if(url&&title)result.push({video,doc,r,title,url,area:overlap});
      }
      for(const frame of doc.querySelectorAll('iframe')){
        try{
          const child=frame.contentDocument;if(!child||child.defaultView.location.origin!=='https://skillbuilder.aws')continue;
          const r=mapRect(frame.getBoundingClientRect(),transform);if(r.width<100||r.height<80)continue;
          const sx=r.width/Math.max(1,frame.offsetWidth),sy=r.height/Math.max(1,frame.offsetHeight);
          walk(child,{x:r.x+frame.clientLeft*sx,y:r.y+frame.clientTop*sy,sx,sy},depth+1,result);
        }catch{}
      }
    }catch{}
    return result;
  }
  function transcriptSelection(){
    const candidates=[];
    function scan(doc,depth=0){
      if(depth>5)return;
      try{
        const url=clean(doc.defaultView.location.href);const headings=Array.from(doc.querySelectorAll('h1')).filter(h=>h.getBoundingClientRect().height>0);
        const title=(headings.at(-1)?.textContent||'').replace(/\s+/g,' ').trim().slice(0,200);
        if(url&&title)for(const [ordinal,video] of Array.from(doc.querySelectorAll('video')).entries()){
          let hidden=false;for(let node=video;node&&node.nodeType===1;node=node.parentElement){const css=doc.defaultView.getComputedStyle(node);if(node.hidden||node.getAttribute('aria-hidden')==='true'||css.display==='none'||css.visibility==='hidden'){hidden=true;break;}}
          const r=video.getBoundingClientRect();if(hidden||r.width<100||r.height<60)continue;
          candidates.push({doc,video,ordinal,source:{url,title}});
        }
        for(const frame of doc.querySelectorAll('iframe'))if(frame.contentDocument?.defaultView.location.origin==='https://skillbuilder.aws')scan(frame.contentDocument,depth+1);
      }catch{}
    }
    scan(document);
    if(candidates.length!==1)return {state:candidates.length?'ambiguous':'unavailable'};
    const selected=candidates[0],buttons=Array.from(selected.doc.querySelectorAll('button')).filter(b=>b.textContent.replace(/\s+/g,' ').trim()==='Video Transcript');
    if(buttons.length!==1)return {state:buttons.length?'ambiguous':'unavailable'};
    const button=buttons[0],id=button.getAttribute('aria-controls');
    const labels=Array.from(button.querySelectorAll('.blocks-accordion__title[id]')).filter(node=>node.textContent.replace(/\s+/g,' ').trim()==='Video Transcript');
    if(labels.length>1)return {state:'ambiguous'};
    for(let node=button;node&&node.nodeType===1;node=node.parentElement){const css=selected.doc.defaultView.getComputedStyle(node);if(node.hidden||node.getAttribute('aria-hidden')==='true'||css.display==='none'||css.visibility==='hidden')return {state:'unavailable'};}
    const labelIds=[button.id,labels[0]?.id].filter(Boolean);
    if(!labelIds.length||!id||/\s/.test(id)||button.disabled||button.hidden)return {state:'unavailable'};
    return {...selected,button,id,labelIds,state:'selected'};
  }
  function publisherText(section){
    const view=section.querySelector('.blocks-accordion__description .fr-view');if(!view)return '';
    const paragraphs=Array.from(view.querySelectorAll('p')).map(p=>{const copy=p.cloneNode(true);for(const br of copy.querySelectorAll('br'))br.replaceWith(' ');return copy.textContent;}).map(text=>text.normalize('NFC').replace(/\s+/g,' ').trim()).filter(Boolean);
    return paragraphs.join('\n\n');
  }
  const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),v=>v.toString(16).padStart(2,'0')).join('');
  function videoIdentity(selection){
    const raw=selection.video.currentSrc||selection.video.getAttribute('src')||'';
    try{const u=new URL(raw,selection.source.url);if(raw&&!raw.startsWith('blob:')&&u.protocol==='https:'&&!u.username&&!u.password)return u.origin+u.pathname;}catch{}
    return selection.source.url+'#native-video-'+selection.ordinal;
  }
  async function validateTranscript(source,video_key){
    if(document.visibilityState!=='visible'||!clean(location.href))return {valid:false};
    const selected=transcriptSelection();if(selected.state!=='selected'||JSON.stringify(selected.source)!==JSON.stringify(source))return {valid:false};
    const identity=videoIdentity(selected),hash=await digest(identity),fresh=transcriptSelection();
    return {valid:hash===video_key&&fresh.state==='selected'&&fresh.video===selected.video&&JSON.stringify(fresh.source)===JSON.stringify(source)&&videoIdentity(fresh)===identity&&document.visibilityState==='visible'};
  }
  let extracting=false;
  async function extractTranscript(expectedSource){
    if(extracting)return {state:'waiting'};
    if(!clean(location.href)||document.visibilityState!=='visible')return {state:'ineligible'};
    const initial=transcriptSelection();if(initial.state!=='selected')return {state:initial.state};
    if(JSON.stringify(initial.source)!==JSON.stringify(expectedSource))return {state:'source-changed'};
    extracting=true;
    try{
      const identity=videoIdentity(initial);
      const current=()=>{
        if(document.visibilityState!=='visible'||!clean(location.href))return null;
        const next=transcriptSelection();return next.state==='selected'&&next.video===initial.video&&next.button===initial.button&&next.id===initial.id&&JSON.stringify(next.labelIds)===JSON.stringify(initial.labelIds)&&JSON.stringify(next.source)===JSON.stringify(initial.source)&&videoIdentity(next)===identity?next:null;
      };
      if(initial.button.getAttribute('aria-expanded')!=='true'){
        if(!current())return {state:'source-changed'};
        initial.button.click(); // Only the exact publisher transcript accordion; no playback or completion controls.
      }
      let previous='',stable=0;
      for(let attempt=0;attempt<9;attempt++){
        const selected=current();if(!selected)return {state:'source-changed'};
        const section=selected.doc.getElementById(selected.id);
        const valid=section?.tagName==='SECTION'&&selected.labelIds.some(id=>section.getAttribute('aria-labelledby')?.split(/\s+/).includes(id))&&selected.button.getAttribute('aria-expanded')==='true';
        const text=valid?publisherText(section):'';
        if(text.length>200000||new TextEncoder().encode(text).length>400000)return {state:'oversized'};
        stable=text&&text===previous?stable+1:0;previous=text;
        if(text.length>=40&&stable>=2){
          const language=(section.getAttribute('lang')||selected.doc.documentElement.lang||'').trim().slice(0,35);
          const video_key=await digest(identity),sha256=await digest(text);if(!current())return {state:'source-changed'};
          return {state:'ready',source:selected.source,video_key,text,sha256,observed_at:new Date().toISOString(),language,extractor:'rise-accordion-v1'};
        }
        if(attempt<8)await new Promise(resolve=>setTimeout(resolve,250));
      }
      return {state:'waiting'};
    }finally{extracting=false;}
  }
  function readingSource(){
    let candidate=null;
    function scan(doc,depth=0){if(depth>5)return;try{const h=Array.from(doc.querySelectorAll('h1')).find(h=>h.getBoundingClientRect().height>0);const url=clean(doc.defaultView.location.href);const title=h?.textContent?.replace(/\s+/g,' ').trim().slice(0,200);if(url&&title)candidate={url,title};for(const f of doc.querySelectorAll('iframe'))if(f.contentDocument)scan(f.contentDocument,depth+1);}catch{}}
    scan(document);return candidate;
  }
  function snapshot(reason='sample'){
    if(!clean(location.href))return {supported:false,reason:'pagehide'};
    const found=walk(document).sort((a,b)=>b.area-a.area);selected=found[0]??null;
    const source=selected?{url:selected.url,title:selected.title}:readingSource();
    if(!source)return {supported:false,reason:'finish'};
    const key=JSON.stringify(source);
    if(key!==sourceKey){sourceKey=key;manualRect=null;}
    const video=selected?.video;
    const r=manualRect||selected?.r;
    const rect=!selecting&&r&&r.x>=0&&r.y>=0&&r.x+r.width<=innerWidth+1&&r.y+r.height<=innerHeight+1?{...r,viewportWidth:innerWidth,viewportHeight:innerHeight}:null;
    return {supported:true,clock_id:clockId,recorded_at:new Date().toISOString(),mono_ms:performance.now(),source,reason,playing:Boolean(video&&!video.paused&&!video.ended&&!video.seeking&&video.readyState>=3),position:video&&Number.isFinite(video.currentTime)?video.currentTime:null,rate:video?.playbackRate||1,paused:Boolean(video?.paused),ended:Boolean(video?.ended),seeking:Boolean(video?.seeking),buffering:Boolean(video&&!video.paused&&video.readyState<3),visible:document.visibilityState==='visible',recentInteraction:performance.now()-lastInteraction<120000,media_key:video?(video.currentSrc||video.getAttribute('src')||'native-video').split('?')[0]:'reading',rect,hasVideo:Boolean(video),viewport:{width:innerWidth,height:innerHeight}};
  }
  function report(reason='sample'){chrome.runtime.sendMessage({type:'observer-sample',sample:snapshot(reason)}).catch(()=>{});}
  document.addEventListener('visibilitychange',()=>report(document.hidden?'hidden':'sample'));
  window.addEventListener('pagehide',()=>report('pagehide'));
  window.addEventListener('resize',()=>{manualRect=null;report();});
  document.addEventListener('fullscreenchange',()=>{manualRect=null;report();});
  function selectRegion(){
    if(selecting)return;selecting=true;
    const cover=document.createElement('div');cover.setAttribute('role','dialog');cover.setAttribute('aria-label','Select only the lesson video area. Escape cancels.');
    Object.assign(cover.style,{position:'fixed',inset:'0',zIndex:'2147483647',cursor:'crosshair',background:'rgba(16,24,32,.15)',touchAction:'none'});
    const label=document.createElement('div');label.textContent='Drag around only the lesson video. Escape cancels.';Object.assign(label.style,{position:'absolute',top:'16px',left:'16px',padding:'12px',background:'#172632',color:'#fff',font:'16px system-ui',borderRadius:'8px'});cover.append(label);
    let start=null,box=null;
    const cancel=()=>{cover.remove();document.removeEventListener('keydown',keydown,true);selecting=false;};
    const keydown=e=>{if(e.key==='Escape'){e.preventDefault();cancel();}};document.addEventListener('keydown',keydown,true);
    cover.addEventListener('pointerdown',e=>{start={x:e.clientX,y:e.clientY};cover.setPointerCapture(e.pointerId);box=document.createElement('div');Object.assign(box.style,{position:'absolute',border:'2px solid #fff',background:'rgba(60,170,140,.15)'});cover.append(box);});
    cover.addEventListener('pointermove',e=>{if(!start)return;Object.assign(box.style,{left:Math.min(start.x,e.clientX)+'px',top:Math.min(start.y,e.clientY)+'px',width:Math.abs(e.clientX-start.x)+'px',height:Math.abs(e.clientY-start.y)+'px'});});
    cover.addEventListener('pointerup',e=>{if(!start)return;const r={x:Math.min(start.x,e.clientX),y:Math.min(start.y,e.clientY),width:Math.abs(e.clientX-start.x),height:Math.abs(e.clientY-start.y)};if(r.width>=160&&r.height>=90)manualRect=r;cancel();report();});
    document.documentElement.append(cover);report();
  }
  chrome.runtime.onMessage.addListener((m,sender,respond)=>{
    if(sender.id!==chrome.runtime.id||sender.tab)return;const base=chrome.runtime.getURL('');if(sender.url&&sender.url!==base&&sender.url!==base+'worker.js')return;
    if(m?.type==='transcript-validate'){validateTranscript(m.source,m.video_key).then(respond).catch(()=>respond({valid:false}));return true;}
    if(m?.type==='transcript-observe'){if(m.enabled!==true){respond({state:'ineligible'});return;}extractTranscript(m.source).then(respond).catch(()=>respond({state:'unavailable'}));return true;}
    if(m?.type==='observe-now'){respond(snapshot(m.reason||'sample'));return;}
    if(m?.type==='select-region'){selectRegion();respond({ok:true});}
  });
  setInterval(()=>{const old=sourceKey;const sample=snapshot();if(sourceKey!==old)chrome.runtime.sendMessage({type:'observer-sample',sample}).catch(()=>{});},1000);setInterval(()=>report(),5000);report();
})();
