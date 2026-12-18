import io,json,os,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
from lib import tutor_provider as provider

class TutorProviderTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'.env.local'
  self.env=patch.dict(os.environ,{'WAYPOINT_TUTOR_ENV_FILE':str(self.path)});self.env.start()
  self.packet={'sources':[{'id':'book','kind':'book','text':'Frames use MAC addresses.','title':'Data link','href':'/network-plus/1.1?stage=read'}]}
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def response(self,answer=None,**kwargs):
  value={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps(answer or {'answer':'A frame uses MAC addressing.','citation_ids':['book']})}]}],'usage':{'input_tokens':200,'output_tokens':20,'total_tokens':220}}
  value.update(kwargs);return io.BytesIO(json.dumps(value).encode())
 def test_key_file_requires_private_regular_non_symlink_and_never_exports(self):
  self.assertFalse(provider.status()['configured'])
  self.path.write_text('OPENAI_API_KEY=sk-fixture'+('x'*40)+'\n');os.chmod(self.path,0o600)
  self.assertTrue(provider.status()['configured']);self.assertNotIn('OPENAI_API_KEY',os.environ)
  os.chmod(self.path,0o644);self.assertFalse(provider.status()['configured'])
  self.path.unlink();target=Path(self.tmp.name)/'other';target.write_text('OPENAI_API_KEY=sk-fixture'+('x'*40));os.chmod(target,0o600);self.path.symlink_to(target)
  self.assertFalse(provider.status()['configured'])
 def test_minimal_bounded_structured_request_no_hosted_tools_or_server_response_store(self):
  with patch.object(provider,'_key',return_value='fixture-credential'),patch.object(provider._OPENER,'open',return_value=self.response()) as send:
   result=provider.generate(self.packet,[], 'Why use MAC addresses?')
  request=send.call_args.args[0];body=json.loads(request.data)
  self.assertEqual(body['model'],'gpt-6-luna');self.assertIs(body['store'],False);self.assertNotIn('tools',body);self.assertNotIn('previous_response_id',body)
  self.assertEqual(body['max_output_tokens'],1800);self.assertTrue(body['text']['format']['strict']);self.assertEqual(result['citation_ids'],['book'])
  self.assertEqual(result['usage']['total_tokens'],220)
 def test_unknown_citation_and_unvalidated_answer_fail_closed(self):
  for value in [{'answer':'Invented','citation_ids':['unrelated']},{'answer':'','citation_ids':[]},{'answer':'ok','citation_ids':'book'}]:
   with self.subTest(value=value),patch.object(provider,'_key',return_value='fixture'),patch.object(provider._OPENER,'open',return_value=self.response(value)):
    with self.assertRaises(provider.ProviderError) as error:provider.generate(self.packet,[],'Why?')
    self.assertEqual(error.exception.code,'invalid_response')
 def test_refusals_and_incomplete_answers_are_not_saved_as_success(self):
  values=[self.response(status='incomplete'),self.response(output=[{'type':'message','content':[{'type':'refusal','refusal':'Cannot answer'}]}])]
  for value in values:
   with patch.object(provider,'_key',return_value='fixture'),patch.object(provider._OPENER,'open',return_value=value),self.assertRaises(provider.ProviderError):provider.generate(self.packet,[],'Why?')
 def test_http_failures_have_safe_messages_and_no_automatic_retry(self):
  for status,code,expected in [(401,'invalid_api_key','authentication'),(429,'credit_balance_exhausted','credits_exhausted'),(429,'rate_limit_exceeded','rate_limited'),(403,'access_denied','model_access'),(500,'internal','provider_unavailable')]:
   error=urllib.error.HTTPError(provider.ENDPOINT,status,'sensitive raw body',{},io.BytesIO(json.dumps({'error':{'code':code,'message':'DO NOT EXPOSE THIS'}}).encode()))
   with patch.object(provider,'_key',return_value='fixture'),patch.object(provider._OPENER,'open',side_effect=error) as send,self.assertRaises(provider.ProviderError) as caught:provider.generate(self.packet,[],'Why?')
   self.assertEqual(caught.exception.code,expected);self.assertNotIn('DO NOT EXPOSE',str(caught.exception));self.assertEqual(send.call_count,1)
 def test_oversized_context_and_empty_sources_never_reach_network(self):
  for packet in [{'sources':[]},{'sources':[{'id':'book','text':'x'*33000}]}]:
   with patch.object(provider._OPENER,'open') as send,self.assertRaises(provider.ProviderError):provider.generate(packet,[],'Question')
   send.assert_not_called()
 def test_secret_bearing_requests_are_never_redirected(self):
  self.assertIsNone(provider._NoRedirect().redirect_request(None,None,302,"moved",{},"https://another.invalid"))
 def test_history_is_bounded_to_recent_complete_turns(self):
  history=[{'user_text':str(i),'answer':'a'*2000} for i in range(20)]
  result=provider._history(history)
  self.assertLessEqual(sum(len(item['content']) for item in result),12000);self.assertNotIn('0',[item['content'] for item in result]);self.assertEqual(result[-2]['content'],'19')

if __name__=='__main__':unittest.main()
