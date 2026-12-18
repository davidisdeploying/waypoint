import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from lib import db, transcript_notebook as n
from lib.api_logic import ApiError

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6z8AAAAASUVORK5CYII=')

class NotebookTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(':memory:'); db.init_db(self.conn)
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        (self.root/'image.png').write_bytes(PNG)
        self.text = 'First 🌲. Scale resources when needed.'
        self.data = {'import_id':'test-import','next_action':'Review scaling','study_plan':None,'metadata':[],
            'lessons':[{'id':'l1','title':'Scaling','certification':'CLF-C02','domain':'Cloud concepts','transcript':self.text,'summary':'Resources','transcript_sha256':n.digest(self.text.encode()),'objectives_json':'[]','clarifications_json':'[]','learning_status':'completed_user_report; understanding_not_assessed'}],
            'media_assets':[{'id':'a1','lesson_id':'l1','original_path':'image.png','crop_path':'image.png','source_sha256':n.digest(PNG),'crop_sha256':n.digest(PNG)}],
            'media_transcript_links':[{'asset_id':'a1','lesson_id':'l1','start_char':9,'end_char':len(self.text),'anchor_quote':self.text[9:]}],
            'review_prompts':[{'id':'p1','lesson_id':'l1','prompt':'Explain scaling','answer_guidance':'Reference answer'}],
            'study_events':[{'id':'e1','active_duration_seconds':None,'observed_span_seconds':1039,'evidence_json':'{}'}]}
    def tearDown(self):
        self.conn.close(); self.temp.cleanup()
    def load(self):
        (self.root/'records.json').write_text(json.dumps(self.data))
        return n.import_bundle(self.conn,self.root)
    def test_preserves_unicode_anchors_images_and_unknown_duration(self):
        self.load()
        item=n.lesson(self.conn,'l1')
        self.assertEqual(item['transcript'],self.text)
        self.assertEqual(item['media'][0]['start_char'],9)
        self.assertEqual(n.media(self.conn,'a1','original'),PNG)
        self.assertEqual(n.overview(self.conn,'🌲')['lessons'][0]['id'],'l1')
        self.assertIsNone(n.overview(self.conn)['events'][0]['active_duration_seconds'])
        self.assertEqual(self.conn.execute('select count(*) from study_sessions').fetchone()[0],0)
    def test_retry_and_conflict_preserve_originals(self):
        self.load(); self.assertEqual(self.load()['status'],'already_imported')
        self.data['lessons'][0]['title']='Changed'
        with self.assertRaises(ValueError): self.load()
        self.assertEqual(n.lesson(self.conn,'l1')['title'],'Scaling')
        self.assertEqual(self.conn.execute('select count(*) from transcript_media').fetchone()[0],1)
    def test_bad_anchor_or_hash_cannot_partially_import(self):
        self.data['media_transcript_links'][0]['anchor_quote']='Wrong'
        with self.assertRaises(ValueError): self.load()
        self.assertEqual(n.overview(self.conn)['lessons'],[])
        self.data['media_transcript_links'][0]['anchor_quote']=self.text[9:]
        self.data['media_assets'][0]['source_sha256']='0'*64
        with self.assertRaises(ValueError): self.load()
        self.assertEqual(n.overview(self.conn)['asset_count'],0)
    def test_path_escape_and_invented_active_duration_rejected(self):
        self.data['media_assets'][0]['original_path']='../image.png'
        with self.assertRaises(ValueError): self.load()
        self.data['media_assets'][0]['original_path']='image.png'
        self.data['study_events'][0]['active_duration_seconds']=1039
        with self.assertRaises(ValueError): self.load()
    def test_guidance_requires_an_answer_and_retries_do_not_duplicate_it(self):
        self.load()
        self.assertNotIn('answer_guidance',n.lesson(self.conn,'l1')['prompts'][0])
        with self.assertRaises(ApiError): n.save_attempt(self.conn,'p1',{'answer':' ','request_id':'test-answer'})
        body={'answer':'My explanation','request_id':'test-answer'}
        self.assertEqual(n.save_attempt(self.conn,'p1',body)['understanding'],'not_assessed')
        n.save_attempt(self.conn,'p1',body)
        self.assertEqual(n.overview(self.conn)['attempt_count'],1)
        self.assertEqual(n.lesson(self.conn,'l1')['prompts'][0]['answer_guidance'],'Reference answer')
        with self.assertRaises(ApiError): n.save_attempt(self.conn,'p1',dict(body,answer='Changed answer'))
        self.assertEqual(self.conn.execute('select count(*) from objective_mastery').fetchone()[0],0)

    def test_public_update_is_an_allowlisted_summary_without_raw_material(self):
        self.data['public_updates']=[{'id':'update-1','study_date':'2026-11-10','lesson_ids':['l1'],'title':'Completed scaling','summary':'Reviewed resource scaling.','topics':['Scaling'],'transcript':'THIS MUST STAY PRIVATE','answer_guidance':'PRIVATE GUIDANCE','original_png':'PRIVATE PIXELS'}]
        self.load()
        update=n.shared_timeline(self.conn)['updates'][0]
        self.assertNotIn('transcript',update)
        self.assertNotIn('answer_guidance',update)
        self.assertNotIn('original_png',update)
        self.assertEqual(update['completed_lessons'],1)
        self.assertIsNone(update['active_duration_seconds'])
        self.load()
        self.assertEqual(len(n.shared_timeline(self.conn)['updates']),1)

    def test_featured_crops_and_reported_time_are_bounded_and_idempotent(self):
        self.data['media_assets'][0].update(title='Scaling',alt_text='Scaling diagram')
        self.data['public_updates']=[{'id':'u1','study_date':'2026-11-10','lesson_ids':['l1'],'title':'Study','summary':'Studied scaling','topics':['Scaling']}]
        self.load()
        with self.assertRaises(ApiError):n.shared_media(self.conn,'a1')
        selection={'featured_diagrams':[{'asset_id':'a1','caption':'Scaling example'}],'reported_time':{'start_local':'2026-11-10T18:00:00','end_local':'2026-11-10T18:17:00','active_seconds':1020,'basis':'user_report','approximate':True}}
        self.assertEqual(n.set_shared_presentation(self.conn,'u1',selection,0)['revision'],1)
        self.assertEqual(n.shared_media(self.conn,'a1'),PNG)
        self.assertEqual(n.shared_timeline(self.conn)['updates'][0]['timing']['reported']['active_seconds'],1020)
        self.assertEqual(n.set_shared_presentation(self.conn,'u1',selection,0)['status'],'already_applied')
        self.assertEqual(self.conn.execute('select count(*) from study_sessions').fetchone()[0],1)
        history=self.conn.execute('select occurred_at,duration_minutes from study_sessions').fetchone()
        self.assertEqual(tuple(history),('2026-11-11T00:00:00Z',17))
        self.assertEqual(n.overview(self.conn)['events'][0]['reported_time']['active_seconds'],1020)
        with self.assertRaises(ApiError):n.shared_media(self.conn,'unselected')
        with self.assertRaises(ApiError):n.set_shared_presentation(self.conn,'u1',{'featured_diagrams':[{'asset_id':'elsewhere'}]},1)
        self.assertEqual(self.conn.execute('select count(*) from objective_mastery').fetchone()[0],0)
    def test_overlapping_time_and_unconfirmed_basis_do_not_add_evidence(self):
        self.data['public_updates']=[{'id':'u1','study_date':'2026-11-10','lesson_ids':['l1'],'title':'Study','summary':'Study','topics':[]}]
        self.load()
        report={'start_local':'2026-11-10T18:00:00','end_local':'2026-11-10T18:17:00','active_seconds':1020,'basis':'screenshot_span'}
        with self.assertRaises(ApiError):n.set_shared_presentation(self.conn,'u1',{'reported_time':report},0)
        from lib import api_logic
        api_logic.create_session(self.conn,'2026-11-11T00:05:00Z',5)
        report['basis']='user_report'
        with self.assertRaises(ApiError):n.set_shared_presentation(self.conn,'u1',{'reported_time':report},0)
        self.assertEqual(self.conn.execute('select count(*) from study_sessions').fetchone()[0],1)
        self.assertEqual(self.conn.execute('select count(*) from shared_learning_update_presentations').fetchone()[0],0)
