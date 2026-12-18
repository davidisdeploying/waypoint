import copy,json,unittest
import test_server_api as fixtures

class NetworkWorkspaceGatewayTests(unittest.TestCase):
 mode="network-only"
 def setUp(self):
  self.fixture=fixtures.ServerApiTests();self.fixture.setUp();self.state=fixtures.valid_state();self.state['certs'][0].update(id='netplus',name='Network+',code='N10-009');self.state['networkWorkspace']={'mode':self.mode,'epoch':'fixture-reset','resetAt':'2026-11-16T00:00:00Z'};self.fixture.server.state_store.save(self.state,0)
 def tearDown(self):self.fixture.tearDown()
 def test_private_legacy_static_sources_are_retired(self):
  headers={'Host':'waypoint.example.com'}
  for path in ('/ops/server.py','/study-library/sources/lesson_checks/clf-c02-d1-l2.json','/styles.css','/js/app.js','/css/styles.css','/sw.js'):
   for method in ('GET','HEAD'):self.assertEqual(self.fixture.request(method,path,headers=headers)[0],404,(method,path))
  status,headers,_=self.fixture.request('GET','/index.html',headers=headers);self.assertEqual(status,302);self.assertEqual(headers['Location'],'/v2/')
  for path in ('/v2/network-plus','/reports/degree-plan.html','/favicon.ico'):self.assertEqual(self.fixture.request('GET',path)[0],200,path)
 def test_stale_legacy_milestones_cannot_restore_previous_browser_state(self):
  stale=copy.deepcopy(self.state);del stale['networkWorkspace'];status,_,_=self.fixture.post_state(1,stale);self.assertEqual(status,409);self.assertEqual(self.fixture.server.state_store.get()['revision'],1)
  raw=json.dumps({'state':self.state,'expected_revision':1,'workspaceEpoch':'fixture-reset'}).encode();headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:'+str(self.fixture.port),'X-Waypoint-CSRF':'1'}
  status,_,body=self.fixture.request('POST','/api/waypoint/state',raw,headers);self.assertEqual(status,200);self.assertEqual(json.loads(body)['revision'],2)
 def test_public_write_is_still_blocked_even_with_current_workspace(self):
  raw=json.dumps({'state':self.state,'expected_revision':1,'workspaceEpoch':'fixture-reset'}).encode();status,_,_=self.fixture.request('POST','/api/waypoint/state',raw,{'Host':'waypointjourney.example.com'});self.assertEqual(status,404)

 def test_public_timeline_strips_private_workspace_epoch_from_upstream(self):
  import threading
  from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
  from unittest.mock import patch
  from ops import server as gateway
  class Upstream(BaseHTTPRequestHandler):
   def do_GET(self):
    body=json.dumps({'updates':[],'workspaceEpoch':'private-reset-marker'}).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
   def log_message(self,*args):pass
  upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);thread=threading.Thread(target=upstream.serve_forever,daemon=True);thread.start()
  try:
   with patch.object(gateway,'STUDY_LIBRARY_HOST','127.0.0.1'),patch.object(gateway,'STUDY_LIBRARY_PORT',upstream.server_address[1]):
    status,_,private=self.fixture.request('GET','/api/v2/study/learning-timeline');self.assertEqual(status,200);self.assertEqual(json.loads(private)['workspaceEpoch'],'private-reset-marker')
    status,_,public=self.fixture.request('GET','/api/v2/study/learning-timeline',headers={'Host':'waypointjourney.example.com'});self.assertEqual(status,200);self.assertEqual(json.loads(public),{'updates':[]})
  finally:upstream.shutdown();upstream.server_close();thread.join(timeout=2)

class CloudWorkspaceGatewayTests(NetworkWorkspaceGatewayTests):
 mode="cloud-practitioner"
