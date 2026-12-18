(() => {
  if(location.origin!=='https://www.youtube.com'||window.__waypointCompanionYouTube)return;
  window.__waypointCompanionYouTube=true;
  const metadata=new WeakMap();let route=clean(location.href),routeAt=performance.now(),oldMedia=null,lastMedia=null,requiresSwap=false,settleKey='',settleAt=performance.now();
  const clockId=crypto.randomUUID(),nativeIds=new WeakMap(),watched=new WeakSet(),guarded=new WeakSet();let generation=0,lastSignature='',lastInteraction=performance.now(),manualRect=null,extracting=false,selecting=false;
  function clean(raw){try{if(typeof raw!=='string'||!/^https:\/\/www\.youtube\.com\//.test(raw))return null;const u=new URL(raw),v=u.searchParams.getAll('v');if(u.origin==='https://www.youtube.com'&&!u.username&&!u.password&&!u.port&&u.pathname==='/watch'&&v.length===1&&/^[A-Za-z0-9_-]{11}$/.test(v[0]))return 'https://www.youtube.com/watch?v='+v[0];}catch{}return null;}
  function rendered(node){if(!node)return false;for(let n=node;n&&n.nodeType===1;n=n.parentElement){const css=getComputedStyle(n);if(n.hidden||n.getAttribute('aria-hidden')==='true'||css.display==='none'||css.visibility==='hidden')return false;}return true;}
  function identity(video){const raw=video.currentSrc||video.getAttribute('src')||'';let state=nativeIds.get(video);if(!state||state.raw!==raw){state={raw,key:'native-'+(++generation)};nativeIds.set(video,state);}return state.key;}
  function syncRoute(){const url=clean(location.href);if(url!==route){route=url;routeAt=performance.now();oldMedia=lastMedia;requiresSwap=Boolean(oldMedia);settleKey='';manualRect=null;}return url;}
  function selection(){
    const url=syncRoute();if(!url)return null;const id=new URL(url).searchParams.get('v');
    const roots=Array.from(document.querySelectorAll('ytd-watch-flexy[video-id]')).filter(r=>r.getAttribute('video-id')===id&&rendered(r));if(roots.length!==1)return null;
    const root=roots[0],players=Array.from(root.querySelectorAll('#movie_player')).filter(rendered);if(players.length!==1)return null;const player=players[0];
    const canonical=document.querySelector('link[rel="canonical"]');if(canonical&&clean(canonical.href)!==url)return null;
    const candidates=Array.from(player.querySelectorAll('video.html5-main-video')).filter(v=>rendered(v)&&v.getBoundingClientRect().width>=100&&v.getBoundingClientRect().height>=60);if(candidates.length!==1||player.closest('ytd-miniplayer')||player.classList.contains('ytp-player-minimized'))return null;
    if(!guarded.has(player)){guarded.add(player);new MutationObserver(()=>report()).observe(player,{attributes:true,attributeFilter:['class']});new MutationObserver(()=>report()).observe(root,{attributes:true,attributeFilter:['video-id']});}
    const video=candidates[0],titleNode=root.querySelector('ytd-watch-metadata h1')||root.querySelector('#title h1');const title=titleNode?.textContent?.replace(/\s+/g,' ').trim().slice(0,200);if(!title)return null;
    const ad=player.classList.contains('ad-showing')||player.classList.contains('ad-interrupting')||Array.from(player.querySelectorAll('.ytp-ad-player-overlay,.ytp-ad-preview-container')).some(n=>rendered(n)&&n.getBoundingClientRect().height>0);
    const live=player.classList.contains('ytp-live')||root.hasAttribute('is-live')||Array.from(player.querySelectorAll('.ytp-live-badge')).some(n=>rendered(n)&&n.getBoundingClientRect().height>0)||!Number.isFinite(video.duration)||video.duration<=0;
    const nativeKey=identity(video),loaded=metadata.get(video);lastMedia=nativeKey;
    if(requiresSwap&&nativeKey===oldMedia&&!(loaded?.route===url&&loaded.at>=routeAt))return null;
    const settled=url+'|'+nativeKey;if(settleKey!==settled){settleKey=settled;settleAt=performance.now();return null;}
    if(performance.now()-settleAt<750||video.readyState<2)return null;requiresSwap=false;
    return {root,player,video,source:{url,title},ad,live,media_key:url+'|'+nativeKey};
  }
  function snapshot(reason='sample'){
    const found=selection();if(!found)return {supported:false,reason:'pagehide'};const {video,source,ad,live,media_key}=found;
    if(!watched.has(video)){watched.add(video);for(const e of ['play','playing','pause','waiting','stalled','seeking','seeked','ended','ratechange'])video.addEventListener(e,()=>report(e==='seeking'?'seek':['waiting','stalled'].includes(e)?'buffering':e==='ended'?'ended':e==='pause'?(video.ended?'ended':video.seeking?'seek':'pause'):'sample'),{passive:true});}
    if(live)return {supported:false,reason:'finish',blocked:'live'};
    if(source.url!==lastSignature.split('|')[0])manualRect=null;
    const box=manualRect||video.getBoundingClientRect(),r={x:box.x??box.left,y:box.y??box.top,width:box.width,height:box.height};
    const rect=!selecting&&!ad&&r.x>=0&&r.y>=0&&r.x+r.width<=innerWidth+1&&r.y+r.height<=innerHeight+1?{...r,viewportWidth:innerWidth,viewportHeight:innerHeight}:null;
    return {supported:true,clock_id:clockId,recorded_at:new Date().toISOString(),mono_ms:performance.now(),source,reason:ad?'finish':reason,ad,playing:Boolean(!ad&&!video.paused&&!video.ended&&!video.seeking&&video.readyState>=3),position:!ad&&Number.isFinite(video.currentTime)?video.currentTime:null,rate:video.playbackRate||1,paused:video.paused,ended:video.ended,seeking:video.seeking,buffering:!video.paused&&video.readyState<3,visible:document.visibilityState==='visible',recentInteraction:performance.now()-lastInteraction<120000,media_key,hasVideo:true,rect,viewport:{width:innerWidth,height:innerHeight}};
  }
  function report(reason='sample'){const sample=snapshot(reason);chrome.runtime.sendMessage({type:'observer-sample',sample}).catch(()=>{});return sample;}
  const sha=async text=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))),n=>n.toString(16).padStart(2,'0')).join('');
  function same(initial){const current=selection();return current&&!current.ad&&!current.live&&document.visibilityState==='visible'&&current.video===initial.video&&current.media_key===initial.media_key&&JSON.stringify(current.source)===JSON.stringify(initial.source)?current:null;}
  function panel(){
    const candidates=Array.from(document.querySelectorAll('ytd-engagement-panel-section-list-renderer')).filter(p=>rendered(p)&&p.getAttribute('visibility')==='ENGAGEMENT_PANEL_VISIBILITY_EXPANDED'&&(p.getAttribute('target-id')==='engagement-panel-searchable-transcript'||p.querySelector('yt-section-list-renderer[data-target-id="PAmodern_transcript_view"][panel-content-visible]')));
    if(candidates.length!==1)return null;const p=candidates[0],modern=p.querySelector('yt-section-list-renderer[data-target-id="PAmodern_transcript_view"][panel-content-visible]');
    if(modern&&!Array.from(p.querySelectorAll('[aria-selected="true"]')).some(n=>n.textContent.trim()==='Transcript'))return null;
    if(Array.from(p.querySelectorAll('input,textarea')).some(n=>n.value?.trim()))return null;
    if(p.querySelector('[aria-busy="true"],tp-yt-paper-spinner[active],yt-spinner[active],ytd-continuation-item-renderer'))return null;
    return {element:p,modern:Boolean(modern)};
  }
  function seconds(stamp){const parts=stamp.trim().split(':');if(parts.length<2||parts.length>3||parts.some(p=>!/^\d{1,3}$/.test(p)))return null;const nums=parts.map(Number);if(nums.at(-1)>59||nums.at(-2)>59&&parts.length===3)return null;return nums.reduce((total,n)=>total*60+n,0);}
  function transcript(initial){
    const p=panel();if(!p)return {state:'waiting'};const selector=p.modern?'transcript-segment-view-model':'ytd-transcript-segment-renderer';const rows=Array.from(p.element.querySelectorAll(selector));if(!rows.length)return {state:'waiting'};if(rows.length>50000)return {state:'oversized'};
    const rowCount=p.element.querySelector('[aria-rowcount]')?.getAttribute('aria-rowcount');if(rowCount&&Number(rowCount)!==rows.length)return {state:'incomplete'};
    const lines=[];let previous=-1,first=null,last=null,bytes=0,chars=0;
    for(const row of rows){const stamp=row.querySelector(p.modern?'.ytwTranscriptSegmentViewModelTimestamp':'.segment-timestamp')?.textContent?.trim(),text=row.querySelector(p.modern?'span.ytAttributedStringHost[role="text"]':'.segment-text')?.textContent?.normalize('NFC').replace(/\s+/g,' ').trim();const time=stamp?seconds(stamp):null;
      if(time===null||time<=previous||previous>=0&&time-previous>120||!text)return {state:'incomplete'};previous=time;first??=time;last=time;const line='['+stamp+'] '+text;bytes+=new TextEncoder().encode(line).length+2;for(const point of line)chars++;chars+=2;if(bytes>4*1024*1024||chars>2000000)return {state:'oversized'};lines.push(line);
    }
    // A filtered, virtualized window or unfinished list must not masquerade as a full transcript.
    if(first>60||last>initial.video.duration+1||initial.video.duration-last>120)return {state:'incomplete'};
    const labels=Array.from(p.element.querySelectorAll('#language-menu #label,#language-menu .yt-dropdown-menu,#language-selector')).filter(rendered).map(n=>n.textContent.replace(/\s+/g,' ').trim()).filter(Boolean);
    const label=labels.length===1&&labels[0].length<=35?labels[0]:'';
    return {state:'ready',text:lines.join('\n\n'),language:label,rows:rows.length};
  }
  async function extractTranscript(source){
    if(extracting)return {state:'waiting'};const initial=selection();if(!initial||initial.ad||initial.live||document.visibilityState!=='visible'||JSON.stringify(initial.source)!==JSON.stringify(source))return {state:'ineligible'};
    extracting=true;
    try{
      if(!panel()){
        let buttons=Array.from(initial.root.querySelectorAll('ytd-watch-metadata #description button,ytd-watch-metadata #description tp-yt-paper-button,ytd-watch-metadata ytd-video-description-transcript-section-renderer button')).filter(b=>rendered(b)&&!b.disabled&&b.getAttribute('aria-disabled')!=='true'&&(b.getAttribute('aria-label')==='Show transcript'||b.textContent.replace(/\s+/g,' ').trim()==='Show transcript'));
        if(!buttons.length){const more=Array.from(initial.root.querySelectorAll('ytd-watch-metadata #description tp-yt-paper-button#expand')).filter(b=>rendered(b)&&['more','...more','Show more'].includes(b.textContent.replace(/\s+/g,' ').trim()));if(more.length===1&&same(initial)){more[0].click();await new Promise(r=>setTimeout(r,150));buttons=Array.from(initial.root.querySelectorAll('ytd-watch-metadata #description button,ytd-watch-metadata #description tp-yt-paper-button,ytd-watch-metadata ytd-video-description-transcript-section-renderer button')).filter(b=>rendered(b)&&!b.disabled&&b.getAttribute('aria-disabled')!=='true'&&(b.getAttribute('aria-label')==='Show transcript'||b.textContent.replace(/\s+/g,' ').trim()==='Show transcript'));}}
        if(buttons.length!==1)return {state:buttons.length?'ambiguous':'unavailable'};if(!same(initial))return {state:'source-changed'};buttons[0].click();
      }
      let previous='',stable=0;
      for(let i=0;i<9;i++){
        if(!same(initial))return {state:'source-changed'};const result=transcript(initial);
        if(['oversized','incomplete'].includes(result.state))return {state:result.state};
        const signature=result.state==='ready'?result.rows+'|'+result.language+'|'+result.text:'';stable=signature&&signature===previous?stable+1:0;previous=signature;
        if(result.state==='ready'&&stable>=2){const video_key=await sha(initial.source.url),sha256=await sha(result.text);if(!same(initial))return {state:'source-changed'};return {state:'ready',source:initial.source,video_key,sha256,text:result.text,language:result.language,extractor:'youtube-transcript-panel-v1',observed_at:new Date().toISOString()};}
        if(i<8)await new Promise(r=>setTimeout(r,250));
      }
      return {state:'waiting'};
    }finally{extracting=false;}
  }
  function selectRegion(){
    if(selecting)return;selecting=true;const cover=document.createElement('div');cover.setAttribute('role','dialog');cover.setAttribute('aria-label','Select only the study video. Escape cancels.');Object.assign(cover.style,{position:'fixed',inset:'0',zIndex:'2147483647',cursor:'crosshair',background:'rgba(16,24,32,.15)',touchAction:'none'});
    const label=document.createElement('div');label.textContent='Drag around only the study video. Escape cancels.';Object.assign(label.style,{position:'absolute',top:'16px',left:'16px',padding:'12px',background:'#172632',color:'#fff',font:'16px system-ui'});cover.append(label);let start=null,box=null;
    const cancel=()=>{cover.remove();document.removeEventListener('keydown',keydown,true);selecting=false;report();};const keydown=e=>{if(e.key==='Escape'){e.preventDefault();cancel();}};document.addEventListener('keydown',keydown,true);
    cover.addEventListener('pointerdown',e=>{start={x:e.clientX,y:e.clientY};cover.setPointerCapture(e.pointerId);box=document.createElement('div');Object.assign(box.style,{position:'absolute',border:'2px solid white'});cover.append(box);});
    cover.addEventListener('pointermove',e=>{if(start)Object.assign(box.style,{left:Math.min(start.x,e.clientX)+'px',top:Math.min(start.y,e.clientY)+'px',width:Math.abs(start.x-e.clientX)+'px',height:Math.abs(start.y-e.clientY)+'px'});});
    cover.addEventListener('pointerup',e=>{if(!start)return;const r={x:Math.min(start.x,e.clientX),y:Math.min(start.y,e.clientY),width:Math.abs(start.x-e.clientX),height:Math.abs(start.y-e.clientY)};if(r.width>=160&&r.height>=90)manualRect=r;cancel();});document.documentElement.append(cover);report();
  }
  chrome.runtime.onMessage.addListener((m,sender,respond)=>{
    if(sender.id!==chrome.runtime.id||sender.tab)return;const base=chrome.runtime.getURL('');if(sender.url&&sender.url!==base&&sender.url!==base+'worker.js')return;
    if(m?.type==='observe-now'){respond(snapshot(m.reason||'sample'));return;}
    if(m?.type==='select-region'){selectRegion();respond({ok:true});return;}
    if(m?.type==='transcript-observe'){if(m.enabled!==true){respond({state:'ineligible'});return;}extractTranscript(m.source).then(respond).catch(()=>respond({state:'unavailable'}));return true;}
    if(m?.type==='transcript-validate'){const selected=selection();if(!selected||selected.ad||selected.live||document.visibilityState!=='visible'||JSON.stringify(selected.source)!==JSON.stringify(m.source)){respond({valid:false});return;}sha(selected.source.url).then(hash=>respond({valid:hash===m.video_key&&Boolean(same(selected))}));return true;}
  });
  for(const event of ['pointerdown','keydown','wheel','touchstart'])document.addEventListener(event,()=>{lastInteraction=performance.now();},{passive:true,capture:true});
  document.addEventListener('loadedmetadata',event=>{if(event.target?.tagName==='VIDEO'){const observedRoute=syncRoute();metadata.set(event.target,{route:observedRoute,at:performance.now()});report();}},{capture:true});
  document.addEventListener('yt-navigate-finish',()=>report());
  document.addEventListener('visibilitychange',()=>report(document.hidden?'hidden':'sample'));window.addEventListener('pagehide',()=>report('pagehide'));window.addEventListener('resize',()=>{manualRect=null;report();});document.addEventListener('fullscreenchange',()=>{manualRect=null;report();});
  setInterval(()=>{const sample=snapshot(),signature=(sample.source?.url||'')+'|'+sample.ad+'|'+sample.media_key;if(signature!==lastSignature){lastSignature=signature;manualRect=null;chrome.runtime.sendMessage({type:'observer-sample',sample}).catch(()=>{});}},1000);setInterval(()=>report(),5000);report();
})();
