import hashlib,json,shutil,subprocess,tempfile,unittest
from pathlib import Path
from lib import db,network_course,network_slides
from lib.api_logic import ApiError
@unittest.skipUnless(shutil.which('ffmpeg'),'Media intake requires ffmpeg for its real JPEG fixture')
class NetworkSlidesTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.c=db.connect(':memory:');db.init_db(self.c);self.vid='AYgXr1dynKU';self.sha='a'*64
  cat={'units':[{'videos':[{'videoId':self.vid,'title':'OSI model','durationSeconds':60,'url':'https://www.professormesser.com/lesson/','youtubeUrl':'https://www.youtube.com/watch?v='+self.vid}]}]}
  self.c.execute('INSERT INTO network_course_imports VALUES (?,?,?,?,?)',(network_course.IMPORT_ID,'fixture',json.dumps(cat),1,'fixture'))
  self.c.execute('INSERT INTO network_course_video_sources VALUES (?,?,?,?,?)',(self.vid,network_course.IMPORT_ID,'{}','source','fixture'));self.c.commit()
  subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=white:s=1280x720','-frames:v','1',str(self.root/'frame.jpg')],check=True,timeout=10)
  self.raw=(self.root/'frame.jpg').read_bytes();frame={'videoId':self.vid,'timestampSeconds':12.5,'file':'frame.jpg','sha256':hashlib.sha256(self.raw).hexdigest(),'sourceVideoSha256':self.sha,'width':1280,'height':720,'reviewStatus':'stable_auto_detected','sampleCount':3,'method':'fixture','ocrText':'Seven OSI layers'}
  self.frames={'videoId':self.vid,'sourceSha256':self.sha,'durationSeconds':60,'sourceHeight':1080,'frames':[frame]};self.manifest={'id':'network-slides-fixture-v1','videos':[{'videoId':self.vid,'framesFile':'frames.json','sourceVideoSha256':self.sha}]};self.write()
 def write(self):
  (self.root/'frames.json').write_text(json.dumps(self.frames));(self.root/'slides-import.json').write_text(json.dumps(self.manifest))
 def tearDown(self):self.c.close();self.tmp.cleanup()
 def test_intake_and_read_are_idempotent_without_activity(self):
  self.assertEqual(network_slides.import_frames(self.c,self.root)['frames'],1);self.assertEqual(network_slides.import_frames(self.c,self.root)['status'],'already_imported')
  listing=network_slides.listing(self.c,self.vid);f=listing['frames'][0];self.assertEqual(f['timestampSeconds'],12.5);self.assertTrue(f['youtubeUrl'].endswith('&t=12'));self.assertEqual(network_slides.image(self.c,f['id']),self.raw)
  self.assertEqual(self.c.execute('select count(*) from personal_course_progress').fetchone()[0],0);self.assertEqual(self.c.execute('select count(*) from study_sessions').fetchone()[0],0);self.assertEqual(self.c.execute('select count(*) from shared_learning_updates').fetchone()[0],0)
  self.manifest['new']='changed';self.write()
  with self.assertRaises(ValueError):network_slides.import_frames(self.c,self.root)
 def test_tamper_and_incomplete_coverage_fail_before_writes(self):
  (self.root/'frame.jpg').write_bytes(self.raw+b'bad')
  with self.assertRaises(ValueError):network_slides.import_frames(self.c,self.root)
  self.assertEqual(self.c.execute('select count(*) from network_slide_imports').fetchone()[0],0)
  (self.root/'frame.jpg').write_bytes(self.raw);self.manifest['videos']=[];self.write()
  with self.assertRaises(ValueError):network_slides.import_frames(self.c,self.root)
 def test_invalid_timestamp_and_outside_root_fail(self):
  self.frames['frames'][0]['timestampSeconds']=61;self.write()
  with self.assertRaises(ValueError):network_slides.import_frames(self.c,self.root)
  self.frames['frames'][0]['timestampSeconds']=12.5;self.frames['frames'][0]['file']='../outside.jpg';self.write()
  with self.assertRaises(ValueError):network_slides.import_frames(self.c,self.root)
  with self.assertRaises(ApiError):network_slides.listing(self.c,'unknown0000')
  with self.assertRaises(ApiError):network_slides.image(self.c,'0'*32)
