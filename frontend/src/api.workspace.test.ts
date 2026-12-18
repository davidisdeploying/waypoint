// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
function store(){const values=new Map<string,string>();return{getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,String(v));},removeItem:(k:string)=>{values.delete(k);},key:(n:number)=>[...values.keys()][n]??null,get length(){return values.size;}};}
let local:ReturnType<typeof store>,session:ReturnType<typeof store>;
beforeEach(()=>{vi.resetModules();local=store();session=store();Object.defineProperty(window,'localStorage',{configurable:true,value:local});Object.defineProperty(window,'sessionStorage',{configurable:true,value:session});});
afterEach(()=>vi.unstubAllGlobals());
function response(payload:unknown){return Promise.resolve(new Response(JSON.stringify(payload),{status:200,headers:{'Content-Type':'application/json'}}));}
it('injects the current workspace generation into study and milestone writes',async()=>{
 const calls:Array<{path:string;body:any}>=[];vi.stubGlobal('fetch',vi.fn((path:string,init?:RequestInit)=>{if(path.endsWith('csrf-token'))return response({csrf_token:'fixture-token',workspaceEpoch:'new-reset'});calls.push({path,body:JSON.parse(String(init?.body))});return response({ok:true});}));
 const api=await import('./api');await api.studyPost('network-course/progress',{action:'save',expected_revision:3});await api.saveWaypointState({networkWorkspace:{mode:'network-only',epoch:'new-reset'}} as any,4);
 expect(calls[0].body.workspaceEpoch).toBe('new-reset');expect(calls[0].body.expected_revision).toBe(3);expect(calls[1].body.workspaceEpoch).toBe('new-reset');expect(calls[1].body.expected_revision).toBe(4);
});
it('clears owned old reading offsets once per reset while preserving appearance and new progress',async()=>{
 local.setItem('waypoint:book-reader-section:network-n10-009-exam-cram-8e','old chapter');session.setItem('waypoint:session-paused-at:1','old time');local.setItem('waypoint:appearance','night');
 vi.stubGlobal('fetch',vi.fn(()=>response({revision:2,state:{networkWorkspace:{mode:'network-only',epoch:'fresh'}}})));
 const api=await import('./api');await api.getWaypointState();expect(local.getItem('waypoint:book-reader-section:network-n10-009-exam-cram-8e')).toBeNull();expect(session.getItem('waypoint:session-paused-at:1')).toBeNull();expect(local.getItem('waypoint:appearance')).toBe('night');
 local.setItem('waypoint:book-reader-section:network-n10-009-exam-cram-8e','new chapter');await api.getWaypointState();expect(local.getItem('waypoint:book-reader-section:network-n10-009-exam-cram-8e')).toBe('new chapter');
});

it('binds the first loaded epoch and rejects a reset before the first save or later retries',async()=>{
 const calls:string[]=[];vi.stubGlobal('fetch',vi.fn((path:string)=>{calls.push(path);return response(path.endsWith('csrf-token')?{csrf_token:'new-token',workspaceEpoch:'new'}:{progress:{revision:0},workspaceEpoch:'old'});}));
 const api=await import('./api');await api.studyGet('network-course');
 for(let attempt=0;attempt<2;attempt++)await expect(api.studyPost('network-course/progress',{expected_revision:0,draft:'stale draft'})).rejects.toMatchObject({status:409});
 expect(calls.filter(path=>path.endsWith('/progress'))).toHaveLength(0);
});
it('does not upgrade the loaded generation after a backend conflict clears csrf',async()=>{
 let csrf=0,posts=0;vi.stubGlobal('fetch',vi.fn((path:string,init?:RequestInit)=>{
  if(path.endsWith('csrf-token'))return response({csrf_token:'token',workspaceEpoch:++csrf===1?'old':'new'});
  if(init?.method==='POST'){posts++;return Promise.resolve(new Response(JSON.stringify({error:'reset'}),{status:409}));}
  return response({workspaceEpoch:'old'});
 }));
 const api=await import('./api');await api.studyGet('network-course');await expect(api.studyPost('network-course/progress',{expected_revision:0})).rejects.toMatchObject({status:409});await expect(api.studyPost('network-course/progress',{expected_revision:0})).rejects.toMatchObject({status:409});expect(posts).toBe(1);
});
