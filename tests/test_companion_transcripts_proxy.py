import unittest
from unittest.mock import patch
import test_server_api as fixtures
from ops import server as gateway
class CompanionTranscriptProxyTests(unittest.TestCase):
 def setUp(self):
  self.fixture=fixtures.ServerApiTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
 def test_transcript_routes_never_reachable_on_public_share_host(self):
  for method in ('GET','HEAD','POST'):
   for path in ('/api/v2/study/companion/transcripts/chunks','/api/v2/study/companion/transcripts','/api/v2/study/companion/transcripts/44444444-4444-4444-8444-444444444444'):
    self.assertEqual(self.fixture.request(method,path,headers={'Host':'waypointjourney.example.com'})[0],404)
 def test_private_route_preserves_fixed_upstream_path_without_a_public_exception(self):
  seen=[]
  def proxy(handler,**kwargs):
   seen.append(handler._upstream_path());handler._send_json(200,{'fixture':'private transcript route'})
  with patch.object(gateway.Handler,'_proxy_upstream',proxy):
   path='/api/v2/study/companion/transcripts/44444444-4444-4444-8444-444444444444'
   self.assertEqual(self.fixture.request('GET',path,headers={'Host':'waypoint.example.com'})[0],200)
   self.assertEqual(self.fixture.request('POST','/api/v2/study/companion/transcripts',headers={'Host':'waypoint.example.com'})[0],200)
  self.assertEqual(seen,['/api/companion/transcripts/44444444-4444-4444-8444-444444444444','/api/companion/transcripts'])

 def test_private_chunk_transport_preserves_fixed_route(self):
  seen=[]
  def proxy(handler,**kwargs):
   seen.append(handler._upstream_path());handler._send_json(200,{'complete':False})
  with patch.object(gateway.Handler,'_proxy_upstream',proxy):
   self.assertEqual(self.fixture.request('POST','/api/v2/study/companion/transcripts/chunks',headers={'Host':'waypoint.example.com'})[0],200)
  self.assertEqual(seen,['/api/companion/transcripts/chunks'])
