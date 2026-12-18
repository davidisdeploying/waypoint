"""Access-protected, bounded MP4 byte ranges from the verified Tensor video store."""
import hashlib,json,os,re
from pathlib import Path
from datetime import datetime,timezone
from .api_logic import ApiError
from . import network_course
ROOT=Path(os.environ.get('WAYPOINT_NETWORK_MEDIA_ROOT','/data/primary/scalar/active/apps/waypoint/media/network-course-videos'))
def metadata(conn,video_id):
 row=conn.execute('SELECT metadata_json FROM network_video_assets WHERE video_id=?',(video_id,)).fetchone()
 if not row:raise ApiError(404,'Hosted video is not available')
 data=json.loads(row[0]);data.pop('filename',None);data.update({'mediaUrl':'/api/v2/study/network-course/videos/'+video_id+'/media','serverTime':datetime.now(timezone.utc).isoformat()})
 poster=conn.execute('SELECT id FROM network_video_frames WHERE video_id=? ORDER BY timestamp_seconds LIMIT 1',(video_id,)).fetchone()
 last=conn.execute('SELECT metadata_json FROM network_watch_sessions WHERE video_id=? ORDER BY last_recorded_at DESC LIMIT 1',(video_id,)).fetchone()
 data['resumePosition']=json.loads(last[0]).get('lastPosition',0) if last else 0
 data['posterUrl']='/api/v2/study/network-course/frames/'+poster[0] if poster else None
 return data

def file_path(conn,video_id):
 if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):raise ApiError(404,'Video not found')
 m=metadata(conn,video_id);p=(ROOT/(video_id+'.mp4')).resolve();root=ROOT.resolve()
 if p.parent!=root or not p.is_file() or p.stat().st_size!=m['byteSize']:raise ApiError(503,'Verified video file is unavailable')
 return p,m

def byte_range(value,size,etag,if_range=None):
 if not value or (if_range and if_range!=etag):return 200,0,size-1
 if len(value)>100:return 416,0,-1
 match=re.fullmatch(r'bytes=(\d*)-(\d*)',value.strip())
 if not match or not any(match.groups()):return 416,0,-1
 a,b=match.groups()
 if not a:
  length=int(b)
  if length<=0:return 416,0,-1
  return 206,max(0,size-length),size-1
 begin=int(a);end=min(size-1,int(b)) if b else size-1
 if begin>=size or end<begin:return 416,0,-1
 return 206,begin,end

def import_assets(conn,manifest,media_root=None):
 root=Path(media_root or ROOT).resolve();items=manifest['videos'];expected={v['videoId'] for u in network_course.catalog(conn)['units'] for v in u['videos']}
 if len(items)!=len(expected) or {v['videoId'] for v in items}!=expected:raise ValueError('Complete hosted-video coverage required')
 prepared=[]
 for item in items:
  vid=item['videoId'];m=item['playback'];p=(root/(vid+'.mp4')).resolve()
  if p.parent!=root or not p.is_file() or p.stat().st_size!=m['byteSize'] or hashlib.file_digest(p.open('rb'),'sha256').hexdigest()!=m['sha256']:raise ValueError('Hosted video bytes/hash mismatch')
  if m['codec']!='h264' or m['audioCodec']!='aac' or m['height']<720 or m['durationSeconds']<=0:raise ValueError('Hosted MP4 must be compatible H.264/AAC')
  raw=json.dumps(m,sort_keys=True);prior=conn.execute('SELECT metadata_json FROM network_video_assets WHERE video_id=?',(vid,)).fetchone()
  if prior and prior[0]!=raw:raise ValueError('Hosted asset is immutable; a reviewed new asset version is required')
  prepared.append((vid,item['sourceVideoSha256'],m['sha256'],raw,datetime.now(timezone.utc).isoformat()))
 conn.executemany('INSERT OR IGNORE INTO network_video_assets VALUES (?,?,?,?,?)',prepared)
 return len(prepared)
