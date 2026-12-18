import concurrent.futures,copy,hashlib,json,sqlite3,tempfile,unittest,uuid
from datetime import timedelta
from unittest.mock import patch
from lib import db,skillbuilder_companion as companion,study_activity,transcript_notebook
from lib.api_logic import ApiError
import test_companion as fixtures
import test_companion_transcripts as transcript_fixtures

URL='https://www.youtube.com/watch?v=AbCdEf12_-3'
TEXT='00:00 Publisher video introduction and networking principles.\n00:05 Follow the packet through each network layer.\n'

class YouTubeTests(unittest.TestCase):
 def setUp(self):
  self.f=fixtures.CompanionTests();self.f.setUp();self.c=self.f.c;self.addCleanup(self.f.fixed.stop)
 def tearDown(self):self.f.tearDown()
 def body(self,text=TEXT,**changes):
  b={'workspaceEpoch':'epoch','id':str(uuid.uuid4()),'source':{'url':URL+'&t=12&actor=PRIVATE_TOKEN','title':'PRIVATE YOUTUBE TITLE'},'video_key':hashlib.sha256(URL.encode()).hexdigest(),'text':text,'sha256':hashlib.sha256(text.encode()).hexdigest(),'observed_at':self.f.base.isoformat(),'language':'en','extractor':companion.YT_EXTRACTOR};b.update(changes);return b
 def chunks(self,text=None,**changes):
  text=text or TEXT*2400;body=self.body(text,**changes);parts=[];piece='';size=0
  for char in text:
   n=len(char.encode())
   if size+n>48000:parts.append(piece);piece='';size=0
   piece+=char;size+=n
  if piece:parts.append(piece)
  return [{**body,'text':part,'chunk_index':index,'chunk_count':len(parts),'chunk_sha256':hashlib.sha256(part.encode()).hexdigest(),'full_char_count':len(text),'full_byte_count':len(text.encode())} for index,part in enumerate(parts)]
 def error(self,status,call):self.f.assert_error(status,call)
 def test_exact_youtube_source_canonicalization_and_reject_unsupported_identity(self):
  source=companion._source({'url':URL+'&t=5&list=foo#private','title':'title'});self.assertEqual(source['url'],URL)
  for url in [URL+'&v=AbCdEf12_-3',URL+'&%76=AbCdEf12_-3','http://www.youtube.com/watch?v=AbCdEf12_-3','https://www.youtube.com:443/watch?v=AbCdEf12_-3','https://@www.youtube.com/watch?v=AbCdEf12_-3','https://user:pw@www.youtube.com/watch?v=AbCdEf12_-3','https://youtube.com/watch?v=AbCdEf12_-3','https://m.youtube.com/watch?v=AbCdEf12_-3','https://www.youtube.com/shorts/AbCdEf12_-3','https://www.youtube.com/embed/AbCdEf12_-3','https://www.youtube.com/results?search_query=foo','https://www.youtube.com/watch?v=short']:
   with self.subTest(url=url):self.error(400,lambda:companion._source({'url':url,'title':'title'}))
 def test_small_transcript_provider_identity_hash_and_cross_provider_id_conflicts(self):
  body=self.body();saved=companion.save_transcript(self.c,body);self.assertEqual(saved['transcript']['provider'],'youtube');self.assertEqual(saved['transcript']['source_url'],URL);self.assertEqual(companion.get_transcript(self.c,saved['transcript']['id'])['transcript']['text'],TEXT)
  self.error(400,lambda:companion.save_transcript(self.c,self.body(video_key='0'*64)))
  self.error(400,lambda:companion.save_transcript(self.c,self.body(extractor='rise-accordion-v1')))
  aws=transcript_fixtures.PublisherTranscriptTests();aws.base=self.f.base;aws.text=TEXT
  original=aws.body();companion.save_transcript(self.c,original)
  self.error(409,lambda:companion.save_transcript(self.c,self.body(id=original['id'])))
  self.error(400,lambda:companion.save_transcript(self.c,{**original,'id':str(uuid.uuid4()),'extractor':companion.YT_EXTRACTOR}))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],1)
 def test_youtube_playback_public_label_no_private_title_and_server_interval_guards(self):
  source=self.body()['source'];events=[self.f.event(0,0,source=source),self.f.event(1,5,source=source),self.f.event(2,10,'seek',playing=False,source=source,position=100),self.f.event(3,15,source=source,position=100),self.f.event(4,20,'pause',playing=False,source=source,position=105)]
  self.f.send(events);self.assertEqual(study_activity.summary(self.c)['studySeconds'],10)
  overview=companion.overview(self.c);self.assertEqual(overview['visits'][0]['provider'],'youtube');self.assertEqual(overview['visits'][0]['title'],'YouTube study visit')
  card=transcript_notebook.shared_timeline(self.c)['updates'][0];self.assertEqual(card['title'],'Study visit: YouTube');self.assertNotIn('AWS',json.dumps(card));self.assertNotIn('PRIVATE',json.dumps(card));self.assertNotIn(URL,json.dumps(card));self.assertEqual(card['completed_lessons'],0)
 def test_long_chunks_out_of_order_retry_admit_once_and_preserve_exact_timestamped_text(self):
  parts=self.chunks();full=''.join(p['text'] for p in parts);self.error(413,lambda:companion.save_transcript(self.c,self.body(full)))
  for part in reversed(parts[1:]):
   ack=companion.save_transcript_chunk(self.c,part);self.assertFalse(ack['complete']);self.assertEqual(ack['saved_transcript_id'],part['id'])
  self.assertEqual(companion.overview(self.c)['transcript_count'],0);self.assertEqual(companion.daily_resources(self.c),[])
  ack=companion.save_transcript_chunk(self.c,parts[0]);self.assertTrue(ack['complete']);self.assertEqual(ack['transcript']['char_count'],len(full));self.assertEqual(companion.get_transcript(self.c,ack['transcript']['id'])['transcript']['text'],full)
  self.assertEqual(companion.save_transcript_chunk(self.c,parts[-1])['transcript'],ack['transcript']);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_youtube_transcript_requests').fetchone()[0],1)
 def test_reupload_other_request_dedups_canonical_and_keeps_alias_identity_immutable(self):
  parts=self.chunks();first=None
  for part in parts:first=companion.save_transcript_chunk(self.c,part)
  alias=str(uuid.uuid4());second=None
  for part in parts:second=companion.save_transcript_chunk(self.c,{**part,'id':alias})
  self.assertTrue(second['complete']);self.assertEqual(second['saved_transcript_id'],alias);self.assertEqual(second['transcript'],first['transcript']);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_youtube_transcripts').fetchone()[0],1);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_youtube_transcript_requests').fetchone()[0],2)
  self.error(409,lambda:companion.save_transcript_chunk(self.c,{**parts[0],'id':alias,'language':'fr'}))
 def test_immutable_chunk_upload_metadata_and_cross_route_identity(self):
  parts=self.chunks();companion.save_transcript_chunk(self.c,parts[0]);changed={**parts[0],'text':'x'+parts[0]['text'][1:]};changed['chunk_sha256']=hashlib.sha256(changed['text'].encode()).hexdigest()
  self.error(409,lambda:companion.save_transcript_chunk(self.c,changed))
  self.error(409,lambda:companion.save_transcript_chunk(self.c,{**parts[1],'full_char_count':parts[1]['full_char_count']-1}))
  self.error(409,lambda:companion.save_transcript(self.c,self.body(id=parts[0]['id'])))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_chunks').fetchone()[0],1)
 def test_full_hash_or_counts_mismatch_never_admits_partial_resource(self):
  for changes in ({'sha256':'0'*64},{'full_byte_count':len(TEXT*2400)+1}):
   parts=self.chunks();parts=[{**p,**changes} for p in parts]
   for part in parts[:-1]:companion.save_transcript_chunk(self.c,part)
   self.error(400,lambda:companion.save_transcript_chunk(self.c,parts[-1]))
  self.assertEqual(companion.overview(self.c)['transcript_count'],0);self.assertEqual(companion.daily_resources(self.c),[])
 def test_chunk_limits_bad_hash_controls_source_and_counts_rejected(self):
  part=self.chunks()[0]
  for updates in ({'chunk_count':129},{'chunk_index':128},{'chunk_count':True},{'full_byte_count':4194305},{'full_char_count':2000001},{'chunk_sha256':'0'*64},{'extractor':'rise-accordion-v1'}):
   self.error(400,lambda:companion.save_transcript_chunk(self.c,{**part,**updates}))
  oversized={**part,'text':'x'*48001,'chunk_sha256':hashlib.sha256(b'x'*48001).hexdigest()};self.error(413,lambda:companion.save_transcript_chunk(self.c,oversized))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_uploads').fetchone()[0],0)
 def test_unicode_codepoint_counts_and_utf8_chunk_boundaries(self):
  text='00:00 '+('\U0001f9e0 networking\n'*12000);parts=self.chunks(text)
  self.assertTrue(all(len(p['text'].encode())<=48000 for p in parts))
  for part in parts:result=companion.save_transcript_chunk(self.c,part)
  self.assertTrue(result['complete']);self.assertEqual(result['transcript']['char_count'],len(text));self.assertEqual(companion.get_transcript(self.c,result['transcript']['id'])['transcript']['text'],text)
 def test_staging_daily_and_pending_budgets_preserve_existing_unsynced_chunks(self):
  first=self.chunks();companion.save_transcript_chunk(self.c,first[0])
  with patch.object(companion,'UPLOAD_DAILY_LIMIT',1):self.error(429,lambda:companion.save_transcript_chunk(self.c,{**first[0],'id':str(uuid.uuid4())}))
  with patch.object(companion,'PENDING_UPLOAD_LIMIT',1):self.error(429,lambda:companion.save_transcript_chunk(self.c,{**first[0],'id':str(uuid.uuid4())}))
  with patch.object(companion,'PENDING_UPLOAD_BYTES',first[0]['full_byte_count']):self.error(429,lambda:companion.save_transcript_chunk(self.c,{**first[0],'id':str(uuid.uuid4())}))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_chunks').fetchone()[0],1)
  for part in first[1:]:last=companion.save_transcript_chunk(self.c,part)
  self.assertTrue(last['complete'])
 def test_epoch_quarantine_keeps_old_staging_but_blocks_old_or_rebound_uuid(self):
  parts=self.chunks();companion.save_transcript_chunk(self.c,parts[0]);before=[tuple(r) for r in self.c.execute('SELECT * FROM companion_transcript_chunks')]
  self.c.execute("UPDATE learning_workspace SET epoch='next'");self.c.commit()
  self.error(409,lambda:companion.save_transcript_chunk(self.c,parts[1]));self.error(409,lambda:companion.save_transcript_chunk(self.c,{**parts[1],'workspaceEpoch':'next'}))
  self.assertEqual([tuple(r) for r in self.c.execute('SELECT * FROM companion_transcript_chunks')],before);self.assertEqual(companion.daily_resources(self.c),[])
 def test_final_chunk_concurrency_is_single_canonical_transaction(self):
  parts=self.chunks()
  with tempfile.TemporaryDirectory() as folder:
   path=folder+'/copy.db';c=db.connect(path);db.init_db(c);c.execute("INSERT INTO learning_workspace VALUES(1,'cloud-practitioner','epoch','2026-11-01T00:00:00Z')");c.commit()
   for part in parts[:-1]:companion.save_transcript_chunk(c,part)
   c.close()
   def final():
    local=db.connect(path)
    try:return companion.save_transcript_chunk(local,parts[-1])
    finally:local.close()
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:results=list(executor.map(lambda _:final(),range(2)))
   self.assertTrue(all(r['complete'] for r in results));self.assertEqual(results[0]['transcript'],results[1]['transcript']);c=db.connect(path);self.assertEqual(c.execute('SELECT count(*) FROM companion_youtube_transcripts').fetchone()[0],1);self.assertEqual(c.execute('SELECT count(*) FROM companion_youtube_transcript_requests').fetchone()[0],1);c.close()
 def test_daily_resources_count_private_candidates_and_canonical_versions_on_central_observation_day(self):
  observed='2026-12-01T02:00:00Z'
  with patch.object(companion,'now',return_value=self.f.base+timedelta(days=1)):
   event=self.f.event(0,0,recorded_at=observed);self.f.send([event])
   for status in ('pending','kept','dismissed'):
    capture=companion.save_capture(self.c,self.f.body(event))['capture']
    if status!='pending':companion.review_capture(self.c,capture['id'],{'workspaceEpoch':'epoch','expected_revision':0,'status':status})
   aws=transcript_fixtures.PublisherTranscriptTests();aws.base=self.f.base;aws.text=TEXT;companion.save_transcript(self.c,aws.body(observed_at=observed))
   companion.save_transcript(self.c,self.body(observed_at=observed));companion.save_transcript(self.c,self.body(observed_at=observed))
   companion.save_transcript_chunk(self.c,self.chunks(observed_at=observed)[0])
  result=transcript_notebook.shared_timeline(self.c);self.assertEqual(result['daily_resources'],[{'study_date':'2026-11-30','slides_saved':3,'transcripts_saved':2}]);self.assertEqual(result['updates'],[]);self.assertEqual(study_activity.summary(self.c)['studySeconds'],0)
  self.assertNotIn('PRIVATE',json.dumps(result));self.assertNotIn(URL,json.dumps(result));self.c.execute("UPDATE learning_workspace SET epoch='next'");self.c.commit();self.assertEqual(companion.daily_resources(self.c),[])
 def test_schema33_additive_exact_old_rows_aws_checks_and_foreign_keys(self):
  aws=transcript_fixtures.PublisherTranscriptTests();aws.base=self.f.base;aws.text=TEXT;companion.save_transcript(self.c,aws.body())
  for table in ('companion_transcript_chunks','companion_transcript_uploads','companion_youtube_transcript_requests','companion_youtube_transcripts'):self.c.execute('DROP TABLE '+table)
  self.c.execute("UPDATE schema_meta SET value='32' WHERE key='schema_version'");self.c.commit()
  rows={r[0]:[tuple(x) for x in self.c.execute('SELECT * FROM "'+r[0]+'"')] for r in self.c.execute("SELECT name FROM sqlite_master WHERE type='table'") if r[0]!='schema_meta'}
  aws_schema=self.c.execute("SELECT sql FROM sqlite_master WHERE name='companion_transcripts'").fetchone()[0];db.init_db(self.c);db.init_db(self.c)
  for table,data in rows.items():self.assertEqual([tuple(x) for x in self.c.execute('SELECT * FROM "'+table+'"')],data,table)
  self.assertEqual(self.c.execute("SELECT sql FROM sqlite_master WHERE name='companion_transcripts'").fetchone()[0],aws_schema);self.assertEqual(self.c.execute('PRAGMA foreign_keys').fetchone()[0],1);self.assertEqual(self.c.execute('PRAGMA foreign_key_check').fetchall(),[]);self.assertEqual(db.get_schema_version(self.c),'33')

 def test_ad_ineligible_samples_and_buffering_never_bridge_content_time(self):
  source=self.body()['source'];events=[self.f.event(0,0,source=source),self.f.event(1,5,source=source),self.f.event(2,10,eligible=False,source=source),self.f.event(3,15,eligible=False,source=source),self.f.event(4,20,source=source),self.f.event(5,25,'pause',playing=False,source=source)]
  self.f.send(events);self.assertEqual(study_activity.summary(self.c)['studySeconds'],10)
 def test_yt_overview_excludes_full_text_gets_and_daily_counts_are_readonly(self):
  saved=companion.save_transcript(self.c,self.body())
  def no_text(action,table,column,*unused):return sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and table=='companion_youtube_transcripts' and column=='text' else sqlite3.SQLITE_OK
  before=self.c.total_changes;self.c.set_authorizer(no_text)
  try:self.assertEqual(companion.overview(self.c)['transcript_count'],1);companion.daily_resources(self.c)
  finally:self.c.set_authorizer(None)
  companion.get_transcript(self.c,saved['transcript']['id']);transcript_notebook.shared_timeline(self.c);self.assertEqual(self.c.total_changes,before)
 def test_resource_counts_are_bounded_to_366_recent_observation_dates(self):
  for index in range(367):
   at=self.f.base+timedelta(days=index)
   with patch.object(companion,'now',return_value=at+timedelta(hours=1)):companion.save_transcript(self.c,self.body(TEXT+' version '+str(index),observed_at=at.isoformat()))
  days=companion.daily_resources(self.c);self.assertEqual(len(days),366);self.assertEqual(sum(day['transcripts_saved'] for day in days),366);self.assertTrue(all(set(day)=={'study_date','slides_saved','transcripts_saved'} for day in days))

 def test_pending_upload_reserves_one_shared_request_slot_and_can_finalize_it(self):
  parts=self.chunks()
  with patch.object(companion,'TRANSCRIPT_REQUEST_LIMIT',1):
   companion.save_transcript_chunk(self.c,parts[0]);self.error(429,lambda:companion.save_transcript(self.c,self.body()))
   for part in parts[1:]:result=companion.save_transcript_chunk(self.c,part)
   self.assertTrue(result['complete']);self.assertTrue(companion.save_transcript_chunk(self.c,parts[-1])['complete'])
 def test_daily_canonical_version_quota_is_shared_with_preserved_aws_sources(self):
  aws=transcript_fixtures.PublisherTranscriptTests();aws.base=self.f.base;aws.text=TEXT;original=aws.body();saved=companion.save_transcript(self.c,original)
  with patch.object(companion,'TRANSCRIPT_VERSION_LIMIT',1):
   self.error(429,lambda:companion.save_transcript(self.c,self.body()));self.assertEqual(companion.save_transcript(self.c,original),saved)
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_youtube_transcripts').fetchone()[0],0)

class YouTubeChunkHttpTests(unittest.TestCase):
 def setUp(self):
  import test_network_workspace_policy as http_fixtures
  self.http=http_fixtures.NetworkOnlyHttpTests();self.http.setUp();self.f=YouTubeTests();self.f.setUp();self.addCleanup(self.f.f.fixed.stop)
 def tearDown(self):self.http.tearDown();self.f.tearDown()
 def test_fixed_private_chunk_route_csrf_epoch_and_full_ack_contract(self):
  import app,urllib.error,urllib.request
  parts=self.f.chunks(TEXT*500,workspaceEpoch='fresh');self.assertEqual(len(parts),2)
  status,ack=self.http.call('/api/companion/transcripts/chunks',parts[1]);self.assertEqual(status,200);self.assertFalse(ack['complete']);self.assertEqual(ack['saved_transcript_id'],parts[1]['id'])
  status,root=self.http.call('/api/companion');self.assertEqual(root['transcript_count'],0)
  self.assertEqual(self.http.call('/api/companion/transcripts/chunks',{**parts[0],'workspaceEpoch':'old'})[0],409)
  req=urllib.request.Request(self.http.base+'/api/companion/transcripts/chunks',data=json.dumps(parts[0]).encode(),headers={'Content-Type':'application/json'})
  with self.assertRaises(urllib.error.HTTPError) as raised:urllib.request.urlopen(req)
  self.assertEqual(raised.exception.code,403)
  with patch.object(app,'SERVICE_TOKEN','fixture-token'):self.assertEqual(self.http.call('/api/companion/transcripts/chunks',parts[0])[0],401)
  status,ack=self.http.call('/api/companion/transcripts/chunks',parts[0]);self.assertEqual(status,200);self.assertTrue(ack['complete']);self.assertEqual(ack['transcript']['provider'],'youtube')
  status,detail=self.http.call('/api/companion/transcripts/'+ack['transcript']['id']);self.assertEqual(detail['transcript']['text'],TEXT*500)
