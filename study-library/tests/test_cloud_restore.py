import copy
import json
import sqlite3
import unittest
from lib import cloud_restore

class CloudRestoreTests(unittest.TestCase):
 def test_numeric_collision_preserves_existing_and_is_idempotent(self):
  c=sqlite3.connect(':memory:');self.addCleanup(c.close);c.row_factory=sqlite3.Row
  c.execute('create table events(id integer primary key, owner text, revision integer, payload text, unique(owner,revision))')
  c.execute("insert into events values(1,'network',1,'keep')")
  row={'id':1,'owner':'cloud','revision':1,'payload':'original'}
  identity,added=cloud_restore._insert(c,'events',row,'id',numeric=True)
  self.assertTrue(added);self.assertNotEqual(identity,1)
  self.assertEqual(c.execute('select payload from events where id=1').fetchone()[0],'keep')
  self.assertEqual(cloud_restore._insert(c,'events',row,'id',numeric=True),(identity,False))
  self.assertEqual(c.execute('select count(*) from events').fetchone()[0],2)
 def test_string_conflict_fails_without_overwrite(self):
  c=sqlite3.connect(':memory:');self.addCleanup(c.close);c.row_factory=sqlite3.Row
  c.execute('create table records(id text primary key,payload text)');c.execute("insert into records values('same','keep')")
  with self.assertRaises(ValueError):cloud_restore._insert(c,'records',{'id':'same','payload':'different'},'id')
  self.assertEqual(c.execute('select payload from records').fetchone()[0],'keep')
 def test_state_switch_preserves_academics_network_and_fence(self):
  current={'certs':[{'id':'netplus','status':'studying','order':1,'started':'2026-11-16','actualHours':2}, {'id':'secplus','status':'todo','order':2}], 'networkWorkspace':{'mode':'network-only','epoch':'test-fence','resetAt':'original-reset'},'courses':[{'code':'D282','status':'done'}],'degreePlan':{'official':51},'log':[{'certId':'netplus','hours':2}]}
  source={'certs':[{'id':'aws-clf-c02','status':'paused','cu':3,'order':1,'started':'2026-11-10'},{'id':'aplus','status':'passed'}]}
  original=copy.deepcopy(current);result=cloud_restore._state(current,source)
  self.assertEqual(current,original);self.assertEqual(result['certs'][0]['id'],'aws-clf-c02');self.assertEqual(result['certs'][0]['status'],'studying');self.assertEqual(result['certs'][0]['cu'],0)
  self.assertEqual(result['certs'][1]['status'],'paused');self.assertEqual(result['certs'][1]['actualHours'],2)
  for k in ['courses','degreePlan','log']:self.assertEqual(result[k],current[k])
  self.assertEqual(result['networkWorkspace'],{**current['networkWorkspace'],'mode':'cloud-practitioner'})
  self.assertNotIn('aplus',[c['id'] for c in result['certs']])
  self.assertEqual(cloud_restore._state(result,source),result)
 def test_completed_network_credential_is_not_downgraded(self):
  state={'certs':[{'id':'netplus','status':'passed','order':1}],'networkWorkspace':{'mode':'network-only'}}
  source={'certs':[{'id':'aws-clf-c02','status':'paused','order':1}]}
  self.assertEqual(cloud_restore._state(state,source)['certs'][1]['status'],'passed')
 def test_wrong_source_is_rejected(self):
  import tempfile
  from pathlib import Path
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'wrong.db';p.write_bytes(b'not-a-source')
   with self.assertRaises(ValueError):cloud_restore._source(p)
