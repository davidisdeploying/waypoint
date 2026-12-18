import copy
import hashlib
import json
import sqlite3
import unittest
import uuid
from datetime import timedelta
from unittest.mock import patch

from lib import db, skillbuilder_companion as companion, study_activity, study_visits, transcript_notebook
from lib.api_logic import ApiError
import test_companion as fixtures


class PublisherTranscriptTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.CompanionTests();self.fixture.setUp();self.c=self.fixture.c;self.base=self.fixture.base
        self.addCleanup(self.fixture.fixed.stop)
        self.text='Publisher source: cloud systems can distribute workloads across isolated locations.\nThe exact wording remains private and unchanged.'

    def tearDown(self):self.fixture.tearDown()

    def body(self,text=None,**changes):
        text=self.text if text is None else text
        result={'workspaceEpoch':'epoch','id':str(uuid.uuid4()),'source':{'url':'https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html?actor=PRIVATE_ACTOR#/lessons/safe_lesson','title':'PRIVATE PUBLISHER HEADING'},'video_key':'a'*64,'text':text,'sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),'observed_at':self.base.isoformat(),'language':'en-US','extractor':'rise-accordion-v1'}
        result.update(changes);return result

    def error(self,code,call):
        with self.assertRaises(ApiError) as raised:call()
        self.assertEqual(raised.exception.status,code)

    def test_save_exact_retry_and_private_detail_preserve_exact_source(self):
        body=self.body();saved=companion.save_transcript(self.c,body);summary=saved['transcript']
        self.assertEqual(saved['saved_transcript_id'],body['id']);self.assertEqual(summary['id'],body['id']);self.assertEqual(summary['association_status'],'unmatched')
        self.assertEqual(summary['char_count'],len(self.text));self.assertEqual(summary['word_count'],len(self.text.split()));self.assertNotIn('text',summary)
        self.assertNotIn('PRIVATE_ACTOR',json.dumps(summary));self.assertEqual(summary['sha256'],body['sha256'])
        self.assertEqual(companion.save_transcript(self.c,body),saved)
        detail=companion.get_transcript(self.c,summary['id'])['transcript'];self.assertEqual(detail['text'],self.text)
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],1);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_requests').fetchone()[0],1)

    def test_alias_dedup_acknowledges_request_id_and_keeps_canonical_metadata(self):
        first=self.body();saved=companion.save_transcript(self.c,first);alias=self.body(observed_at=(self.base+timedelta(seconds=10)).isoformat(),source={**first['source'],'title':'Other device observed title'})
        aliased=companion.save_transcript(self.c,alias)
        self.assertEqual(aliased['saved_transcript_id'],alias['id']);self.assertEqual(aliased['transcript'],saved['transcript']);self.assertEqual(companion.save_transcript(self.c,alias),aliased)
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],1);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_requests').fetchone()[0],2)
        changed=self.body(self.text+' Added different content.',id=alias['id'])
        self.error(409,lambda:companion.save_transcript(self.c,changed))
        self.assertEqual(companion.get_transcript(self.c,first['id'])['transcript']['text'],self.text)

    def test_same_id_changed_valid_metadata_or_content_is_immutable_conflict(self):
        body=self.body();companion.save_transcript(self.c,body)
        variations=[self.body(self.text+' revised',id=body['id']),{**body,'language':'en'},{**body,'video_key':'b'*64},{**body,'observed_at':(self.base+timedelta(seconds=1)).isoformat()},{**body,'source':{**body['source'],'title':'Changed title'}}]
        for changed in variations:
            with self.subTest(changed=changed):self.error(409,lambda:companion.save_transcript(self.c,changed))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],1)

    def test_changed_publisher_text_is_a_new_version_and_other_video_is_distinct(self):
        first=companion.save_transcript(self.c,self.body())['transcript']
        second=companion.save_transcript(self.c,self.body(self.text+' A publisher revision.',observed_at=(self.base+timedelta(seconds=10)).isoformat()))['transcript']
        other=companion.save_transcript(self.c,self.body(video_key='b'*64))['transcript']
        self.assertEqual(len({first['id'],second['id'],other['id']}),3)
        overview=companion.overview(self.c);self.assertEqual(overview['transcript_count'],3);self.assertEqual(overview['transcripts'][0]['id'],second['id'])
        self.assertEqual(companion.get_transcript(self.c,first['id'])['transcript']['text'],self.text)

    def test_wrong_epoch_and_prereset_timestamp_fail_without_ack_or_evidence(self):
        self.error(409,lambda:companion.save_transcript(self.c,self.body(workspaceEpoch='old')))
        missing=self.body();del missing['workspaceEpoch'];self.error(409,lambda:companion.save_transcript(self.c,missing))
        self.error(409,lambda:companion.save_transcript(self.c,self.body(observed_at='2026-10-01T00:00:00Z')))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],0)

    def test_new_generation_hides_previous_source_but_preserves_rows(self):
        body=self.body();saved=companion.save_transcript(self.c,body);original=tuple(self.c.execute('SELECT * FROM companion_transcripts').fetchone())
        self.c.execute("UPDATE learning_workspace SET epoch='next'");self.c.commit()
        self.assertEqual(companion.overview(self.c)['transcripts'],[]);self.assertEqual(companion.overview(self.c)['transcript_count'],0)
        self.error(404,lambda:companion.get_transcript(self.c,saved['transcript']['id']))
        self.error(409,lambda:companion.save_transcript(self.c,{**body,'workspaceEpoch':'next'}))
        new=companion.save_transcript(self.c,self.body(workspaceEpoch='next'))
        self.assertNotEqual(new['transcript']['id'],saved['transcript']['id']);self.assertEqual(tuple(self.c.execute('SELECT * FROM companion_transcripts WHERE id=?',(body['id'],)).fetchone()),original)

    def test_validation_controls_hash_fields_source_uuid_timestamp_and_language(self):
        cases=[({'sha256':'0'*64},400),({'sha256':'A'*64},400),({'video_key':'B'*64},400),({'extractor':'generated-by-ai'},400),({'language':'x'*36},400),({'language':'en\n'},400),({'id':'not-a-uuid'},400),({'observed_at':'2026-11-30T18:00:00'},400),({'observed_at':'2027-01-01T00:00:00Z'},400),({'source':{'url':'https://auth.skillbuilder.aws/login','title':'bad'}},400),({'source':{'url':'https://skillbuilder.aws/learn/../parseAuth','title':'bad'}},400)]
        for changes,status in cases:
            with self.subTest(changes=changes):self.error(status,lambda:companion.save_transcript(self.c,self.body(**changes)))
        for text in ('short',' '*40,self.text+'\x00',self.text+'\x1b',self.text+'\x7f',self.text+'\x85'):
            with self.subTest(text=text):self.error(400,lambda:companion.save_transcript(self.c,self.body(text)))
        surrogate=self.body();surrogate['text']=self.text+'\ud800';self.error(400,lambda:companion.save_transcript(self.c,surrogate))
        extra=self.body();extra['generated_answer']='not a publisher field';self.error(400,lambda:companion.save_transcript(self.c,extra))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_requests').fetchone()[0],0)

    def test_exact_utf8_hash_preserves_unicode_instead_of_server_normalization(self):
        text=('Cafe\u0301 source wording remains decomposed, with tabs\tand lines.\n'*2)
        body=self.body(text);saved=companion.save_transcript(self.c,body)
        self.assertEqual(companion.get_transcript(self.c,saved['transcript']['id'])['transcript']['text'],text)
        self.assertEqual(saved['transcript']['sha256'],hashlib.sha256(text.encode()).hexdigest())

    def test_text_size_limits_allow_exact_boundary_and_reject_multibyte_excess(self):
        self.error(413,lambda:companion.save_transcript(self.c,self.body('x'*200001)))
        self.error(413,lambda:companion.save_transcript(self.c,self.body('\u7f51'*150000)))
        saved=companion.save_transcript(self.c,self.body('\u00e9'*200000))
        self.assertEqual(saved['transcript']['char_count'],200000);self.assertEqual(len(companion.get_transcript(self.c,saved['transcript']['id'])['transcript']['text'].encode()),400000)

    def test_new_version_quota_keeps_exact_retries_and_alias_dedup_available(self):
        body=self.body();saved=companion.save_transcript(self.c,body)
        with patch.object(companion,'TRANSCRIPT_VERSION_LIMIT',1):
            self.assertEqual(companion.save_transcript(self.c,body),saved)
            self.error(429,lambda:companion.save_transcript(self.c,self.body(self.text+' revised')))
            self.assertEqual(companion.save_transcript(self.c,self.body())['transcript']['id'],saved['transcript']['id'])
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],1)

    def test_alias_request_quota_is_separate_and_exact_retries_remain_free(self):
        body=self.body();saved=companion.save_transcript(self.c,body)
        with patch.object(companion,'TRANSCRIPT_REQUEST_LIMIT',1):
            self.assertEqual(companion.save_transcript(self.c,body),saved)
            self.error(429,lambda:companion.save_transcript(self.c,self.body()))
            self.error(429,lambda:companion.save_transcript(self.c,self.body(self.text+' revised')))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_transcript_requests').fetchone()[0],1)

    def test_overview_bounded_metadata_never_reads_full_text_and_gets_never_write(self):
        body=self.body();saved=companion.save_transcript(self.c,body)
        def deny_text(action,table,column,*unused):return sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and table=='companion_transcripts' and column=='text' else sqlite3.SQLITE_OK
        before=self.c.total_changes;self.c.set_authorizer(deny_text)
        try:
            overview=companion.overview(self.c);self.assertEqual(overview['transcript_count'],1);self.assertNotIn('text',overview['transcripts'][0])
        finally:self.c.set_authorizer(None)
        for _ in range(3):companion.get_transcript(self.c,saved['transcript']['id']);companion.overview(self.c)
        self.assertEqual(self.c.total_changes,before)

    def test_overview_latest_summary_cap_is_100_while_total_counts_every_version(self):
        # Two server days preserve a real 100/day limit rather than bypassing it.
        for index in range(100):companion.save_transcript(self.c,self.body(self.text+' version '+str(index)))
        with patch.object(companion,'now',return_value=self.base+timedelta(days=1,hours=1)):
            last=companion.save_transcript(self.c,self.body(self.text+' version 100',observed_at=(self.base+timedelta(days=1)).isoformat()))
        result=companion.overview(self.c);self.assertEqual(result['transcript_count'],101);self.assertEqual(len(result['transcripts']),100);self.assertEqual(result['transcripts'][0]['id'],last['transcript']['id'])

    def test_transcripts_create_no_time_visits_capture_or_shared_learning_evidence(self):
        before={table:[tuple(row) for row in self.c.execute('SELECT * FROM '+table)] for table in ('companion_visits','companion_events','companion_intervals','companion_captures','transcript_study_events','shared_learning_updates','transcript_checks','study_sessions','personal_course_progress')}
        companion.save_transcript(self.c,self.body())
        for table,rows in before.items():self.assertEqual([tuple(row) for row in self.c.execute('SELECT * FROM '+table)],rows,table)
        self.assertEqual(study_activity.summary(self.c)['studySeconds'],0);self.assertEqual(study_visits.project(self.c)['updates'],[]);self.assertEqual(transcript_notebook.shared_timeline(self.c)['updates'],[])


class TranscriptMigrationTests(unittest.TestCase):
    def test_additive_schema32_preserves_exact_every_old_table_and_existing_capture(self):
        fixture=fixtures.CompanionTests();fixture.setUp();self.addCleanup(fixture.fixed.stop);self.addCleanup(fixture.tearDown);c=fixture.c
        event=fixture.event(0,0);fixture.send([event]);companion.save_capture(c,fixture.body(event))
        c.execute('DROP TABLE companion_transcript_requests');c.execute('DROP TABLE companion_transcripts');c.execute("UPDATE schema_meta SET value='31' WHERE key='schema_version'");c.commit()
        original={row[0]:[tuple(r) for r in c.execute('SELECT * FROM "'+row[0]+'"')] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if row[0]!='schema_meta'}
        db.init_db(c);db.init_db(c)
        for table,rows in original.items():self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM "'+table+'"')],rows,table)
        self.assertEqual(db.get_schema_version(c),'33');self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertEqual(c.execute('SELECT count(*) FROM companion_transcripts').fetchone()[0],0);self.assertEqual(c.execute('SELECT count(*) FROM companion_transcript_requests').fetchone()[0],0)


class TranscriptHttpTests(unittest.TestCase):
    def setUp(self):
        import test_network_workspace_policy as http_fixtures
        self.http=http_fixtures.NetworkOnlyHttpTests();self.http.setUp()
        self.fixture=PublisherTranscriptTests();self.fixture.setUp();self.addCleanup(self.fixture.fixture.fixed.stop)

    def tearDown(self):self.http.tearDown();self.fixture.tearDown()

    def test_csrf_service_auth_epoch_and_private_full_text_route(self):
        import app,urllib.error,urllib.request
        body=self.fixture.body(workspaceEpoch='fresh')
        status,result=self.http.call('/api/companion/transcripts',body);self.assertEqual(status,200);identity=result['transcript']['id']
        status,detail=self.http.call('/api/companion/transcripts/'+identity);self.assertEqual(status,200);self.assertEqual(detail['transcript']['text'],body['text']);self.assertEqual(detail['workspaceEpoch'],'fresh')
        with urllib.request.urlopen(self.http.base+'/api/companion/transcripts/'+identity) as response:self.assertEqual(response.headers['Cache-Control'],'private, no-store')
        self.assertEqual(self.http.call('/api/companion/transcripts',{**body,'id':str(uuid.uuid4()),'workspaceEpoch':'old'})[0],409)
        req=urllib.request.Request(self.http.base+'/api/companion/transcripts',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as raised:urllib.request.urlopen(req)
        self.assertEqual(raised.exception.code,403)
        with patch.object(app,'SERVICE_TOKEN','fixture-service-token'):
            self.assertEqual(self.http.call('/api/companion/transcripts/'+identity)[0],401)
        c=db.connect(self.http.path);c.execute("UPDATE learning_workspace SET epoch='next'");c.commit();c.close()
        self.assertEqual(self.http.call('/api/companion/transcripts/'+identity)[0],404)
