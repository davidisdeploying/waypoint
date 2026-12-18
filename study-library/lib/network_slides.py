"""Private, immutable video-frame intake. Preparation never creates learner evidence."""
import hashlib,json,re
from pathlib import Path
from . import network_course,transcript_checks
from .api_logic import ApiError

def jpeg_size(data):
 if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):raise ValueError('Incomplete JPEG')
 i=2
 while i<len(data)-4:
  if data[i]!=255:raise ValueError('Invalid JPEG marker')
  while i<len(data) and data[i]==255:i+=1
  marker=data[i];i+=1
  if marker in range(0xd0,0xda):continue
  size=int.from_bytes(data[i:i+2],'big')
  if size<2 or i+size>len(data):raise ValueError('Invalid JPEG segment')
  if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
   if size<7:raise ValueError('Invalid JPEG frame')
   return int.from_bytes(data[i+5:i+7],'big'),int.from_bytes(data[i+3:i+5],'big')
  i+=size
 raise ValueError('JPEG has no supported size header')

def listing(conn,video_id):
 if not conn.execute('SELECT 1 FROM network_course_video_sources WHERE video_id=?',(video_id,)).fetchone():raise ApiError(404,'Unknown course video')
 frames=[]
 for r in conn.execute('SELECT id,metadata_json FROM network_video_frames WHERE video_id=? ORDER BY timestamp_seconds,id',(video_id,)):
  m=json.loads(r['metadata_json']);m['id']=r['id'];m['imageUrl']='/api/v2/study/network-course/frames/'+r['id'];frames.append(m)
 return {'videoId':video_id,'frames':frames,'scope':'Private source captures; automated detection may include progressive states and miss brief animation states.','stableCount':sum(f['reviewStatus']=='stable_auto_detected' for f in frames)}
def image(conn,frame_id):
 r=conn.execute('SELECT image_jpeg FROM network_video_frames WHERE id=?',(frame_id,)).fetchone()
 if not r:raise ApiError(404,'Frame not found')
 return bytes(r[0])
def contained(root,name):
 p=(root/name).resolve()
 if not p.is_relative_to(root) or not p.is_file():raise ValueError('Frame source must stay inside its reviewed input root')
 return p

def import_frames(conn,input_root):
 root=Path(input_root).resolve();raw=(root/'slides-import.json').read_bytes();manifest=json.loads(raw);identity=manifest['id'];digest=hashlib.sha256(raw).hexdigest()
 if not re.fullmatch(r'network-slides-[a-zA-Z0-9_-]{1,70}',identity):raise ValueError('Invalid slide import identity')
 prior=conn.execute('SELECT * FROM network_slide_imports WHERE id=?',(identity,)).fetchone()
 if prior:
  if prior['manifest_sha256']!=digest:raise ValueError('Import identity already binds a different immutable manifest')
  return {'status':'already_imported','videos':prior['video_count'],'frames':prior['frame_count'],'learner_activity_created':False}
 course=network_course.catalog(conn);expected={v['videoId']:v for u in course['units'] for v in u['videos']};sources=manifest['videos']
 if len(sources)!=len(expected) or {v['videoId'] for v in sources}!=set(expected):raise ValueError('Complete course video coverage is required')
 prepared=[]
 for source in sources:
  vid=source['videoId'];data=json.loads(contained(root,source['framesFile']).read_text());video=expected[vid]
  if data['videoId']!=vid or data['sourceSha256']!=source['sourceVideoSha256'] or not re.fullmatch(r'[a-f0-9]{64}',data['sourceSha256']):raise ValueError('Video identity/hash mismatch')
  if abs(data['durationSeconds']-video['durationSeconds'])>max(20,video['durationSeconds']*.03):raise ValueError('Video duration does not match the course')
  if data['sourceHeight']<720 or not data['frames'] or len(data['frames'])>250:raise ValueError('Unusable source resolution or frame inventory')
  folder=contained(root,source['framesFile']).parent
  for f in data['frames']:
   at=f['timestampSeconds']
   if isinstance(at,bool) or not isinstance(at,(float,int)) or not 0<=at<data['durationSeconds'] or f['videoId']!=vid or f['sourceVideoSha256']!=data['sourceSha256']:raise ValueError('Frame provenance/timestamp mismatch')
   p=contained(root,str((folder/f['file']).relative_to(root)));content=p.read_bytes()
   if not 1000<=len(content)<=5_000_000 or hashlib.sha256(content).hexdigest()!=f['sha256']:raise ValueError('Frame bytes/hash mismatch')
   width,height=jpeg_size(content)
   if (width,height)!=(f['width'],f['height']) or not 720<=width<=4096 or not 400<=height<=2304:raise ValueError('Invalid frame image')
   frame_id=hashlib.sha256((vid+':'+str(at)+':'+f['sha256']).encode()).hexdigest()[:32]
   meta={k:f[k] for k in ('timestampSeconds','width','height','sourceVideoSha256','sha256','reviewStatus','sampleCount','method')};meta.update({'videoTitle':video['title'],'sourceUrl':video['url'],'youtubeUrl':video['youtubeUrl']+'&t='+str(int(at)),'ocrText':str(f.get('ocrText',''))[:20000],'caption':video['title']+' · '+str(int(at)//60)+':'+str(int(at)%60).zfill(2),'creator':'Professor Messer / Messer Studios; original attribution retained in image'})
   if meta['reviewStatus'] not in ('stable_auto_detected','transition_or_short_state_candidate'):raise ValueError('Unknown capture review status')
   prepared.append((frame_id,vid,identity,at,f['sha256'],content,json.dumps(meta,ensure_ascii=False)))
 if len(prepared)>12000 or len({f[0] for f in prepared})!=len(prepared):raise ValueError('Invalid/duplicate frame set')
 conn.execute('BEGIN IMMEDIATE')
 try:
  conn.execute('INSERT INTO network_slide_imports VALUES (?,?,?,?,?)',(identity,digest,len(sources),len(prepared),transcript_checks.iso(transcript_checks.now())))
  conn.executemany('INSERT OR IGNORE INTO network_video_frames VALUES (?,?,?,?,?,?,?)',prepared);conn.commit()
 except Exception:conn.rollback();raise
 return {'status':'imported','videos':len(sources),'frames':len(prepared),'learner_activity_created':False}
