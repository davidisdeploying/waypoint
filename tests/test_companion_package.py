import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import test_server_api as fixtures
from ops import server as gateway
from scripts.package_companion import package

class CompanionPackageTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.source=self.root/'src';self.source.mkdir()
  self.manifest={'manifest_version':3,'name':'Waypoint Companion','version':'0.1.0','permissions':['storage','tabCapture','activeTab','offscreen'],'host_permissions':['https://skillbuilder.aws/*','https://waypoint.example.com/*'],'background':{'service_worker':'worker.js'}}
  (self.source/'manifest.json').write_text(json.dumps(self.manifest));(self.source/'worker.js').write_text('// reviewed local code\n');(self.source/'README.md').write_text('Install reviewed local package.\n')
 def test_deterministic_archive_contains_runtime_only(self):
  (self.source/'tests').mkdir();(self.source/'tests/private-fixture.js').write_text('not runtime');(self.source/'.env').write_text('not package');(self.source/'worker.test.js').write_text('not package')
  first=package(self.source,self.root/'first.zip');second=package(self.source,self.root/'second.zip');self.assertEqual(first['sha256'],second['sha256'])
  with zipfile.ZipFile(first['archive']) as z:self.assertEqual(z.namelist(),['waypoint-companion/README.md','waypoint-companion/manifest.json','waypoint-companion/worker.js'])
 def test_broad_permissions_rejected(self):
  self.manifest['host_permissions']=['<all_urls>'];(self.source/'manifest.json').write_text(json.dumps(self.manifest))
  with self.assertRaises(ValueError):package(self.source,self.root/'bad.zip')
 def test_unrequested_permission_rejected(self):
  self.manifest['permissions'].append('clipboardRead');(self.source/'manifest.json').write_text(json.dumps(self.manifest))
  with self.assertRaises(ValueError):package(self.source,self.root/'bad.zip')
 def test_escaped_runtime_entrypoint_rejected(self):
  self.manifest['background']['service_worker']='../secret.js';(self.source/'manifest.json').write_text(json.dumps(self.manifest))
  with self.assertRaises(ValueError):package(self.source,self.root/'bad.zip')
 def test_symlink_rejected(self):
  (self.source/'secret.js').symlink_to(self.root/'elsewhere')
  with self.assertRaises(ValueError):package(self.source,self.root/'bad.zip')
 def test_download_private_only_with_hash_and_safe_failure(self):
  fixture=fixtures.ServerApiTests();fixture.setUp();self.addCleanup(fixture.tearDown)
  out=self.root/'package.zip';package(self.source,out)
  with patch.object(gateway,'COMPANION_ZIP',out):
   status,headers,body=fixture.request('GET','/api/v2/study/companion/extension.zip',headers={'Host':'waypoint.example.com'})
   self.assertEqual(status,200);self.assertEqual(body,out.read_bytes());self.assertEqual(headers['Content-Type'],'application/zip');self.assertEqual(headers['X-Waypoint-Package-Sha256'],hashlib.sha256(body).hexdigest());self.assertIn('attachment',headers['Content-Disposition'])
   for method in ['GET','HEAD','POST']:
    self.assertEqual(fixture.request(method,'/api/v2/study/companion/extension.zip',headers={'Host':'waypointjourney.example.com'})[0],404)
   self.assertEqual(fixture.request('GET','/extensions/waypoint-companion/manifest.json',headers={'Host':'waypointjourney.example.com'})[0],404)
  with patch.object(gateway,'COMPANION_ZIP',self.root/'absent.zip'):
   self.assertEqual(fixture.request('GET','/api/v2/study/companion/extension.zip')[0],503)

 def test_youtube_runtime_origin_is_narrow_and_packaged(self):
  self.manifest['host_permissions'].append('https://www.youtube.com/*')
  self.manifest['content_scripts']=[{'matches':['https://www.youtube.com/*'],'js':['youtube.js']}]
  (self.source/'youtube.js').write_text('// native selected-video observer\n')
  (self.source/'manifest.json').write_text(json.dumps(self.manifest))
  result=package(self.source,self.root/'youtube.zip')
  with zipfile.ZipFile(result['archive']) as z:self.assertIn('waypoint-companion/youtube.js',z.namelist())
  self.manifest['host_permissions'].append('https://www.youtube.com.evil.test/*')
  (self.source/'manifest.json').write_text(json.dumps(self.manifest))
  with self.assertRaises(ValueError):package(self.source,self.root/'bad-youtube.zip')
