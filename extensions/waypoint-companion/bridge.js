(() => {
  if(location.origin!=='https://waypoint.example.com'||window!==window.top)return;
  const VERSION=chrome.runtime.getManifest().version;
  document.documentElement.dataset.waypointCompanionVersion=VERSION;
  const publish=status=>window.dispatchEvent(new CustomEvent('waypoint-companion:status',{detail:{installed:true,version:VERSION,connected:Boolean(status?.connected),pendingEvents:Math.max(0,Number(status?.pendingEvents)||0),pendingTranscripts:Math.max(0,Number(status?.pendingTranscripts)||0),pendingCaptures:Math.max(0,Number(status?.pendingCaptures)||0)}}));
  async function json(path,body){
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),15000);
    try{
      const headers={'Accept':'application/json'};
      if(body){const csrf=await fetch('/api/v2/study/csrf-token',{credentials:'same-origin',redirect:'error',signal:controller.signal});if(!csrf.ok)throw Error('Sign in to Waypoint normally, then reconnect.');const data=await csrf.json();if(typeof data.csrf_token!=='string')throw Error('Waypoint sign-in is required.');headers['Content-Type']='application/json';headers['X-CSRF-Token']=data.csrf_token;}
      const response=await fetch(path,{method:body?'POST':'GET',body:body?JSON.stringify(body):undefined,headers,credentials:'same-origin',redirect:'error',signal:controller.signal});
      if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Open Waypoint and complete its normal sign-in.');
      const data=await response.json();if(!response.ok){const e=new Error(data.error||'Waypoint could not save this batch.');e.status=response.status;throw e;}return data;
    }finally{clearTimeout(timeout);}
  }
  chrome.runtime.onMessage.addListener((m,sender,respond)=>{
    if(sender.id!==chrome.runtime.id||sender.tab)return;const base=chrome.runtime.getURL('');if(sender.url&&sender.url!==base&&sender.url!==base+'worker.js')return;
    if(m?.type==='companion-status'){publish(m.status);respond({ok:true});return;}
    // This is deliberately not a fetch proxy. A page cannot invoke this
    // isolated runtime channel, and messages cannot choose URLs or headers.
    const paths={'bridge-connect':'/api/v2/study/companion','bridge-events':'/api/v2/study/companion/events','bridge-capture':'/api/v2/study/companion/captures','bridge-transcript':'/api/v2/study/companion/transcripts','bridge-transcript-chunk':'/api/v2/study/companion/transcripts/chunks'};
    if(!Object.hasOwn(paths,m?.type))return;
    if(m.type!=='bridge-connect'&&(!m.body||typeof m.body!=='object'||JSON.stringify(m.body).length>1000000)){respond({ok:false,error:'Invalid private sync message.'});return;}
    json(paths[m.type],m.type==='bridge-connect'?null:m.body).then(data=>respond({ok:true,data})).catch(e=>respond({ok:false,error:e.message,status:e.status||0}));return true;
  });
  chrome.runtime.sendMessage({type:'panel-status'}).then(publish).catch(()=>publish(null));
})();
