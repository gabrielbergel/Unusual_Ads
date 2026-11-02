import json
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import requests
from scripts.diagnose_ia import probe, main


def response(status, body):
    value=Mock(status_code=status, ok=status<400)
    value.json.return_value=body
    return value


class DiagnosticTests(unittest.TestCase):
    def test_generate_content_uses_official_url_header_and_plain_response(self):
        session=Mock()
        session.post.return_value=response(200,{'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'OK'}]}}]})
        result=probe(session,{'model':'gemini-3.6-flash','input':'Responda OK.'},'secret-key','generate-content')
        self.assertTrue(result['ok'])
        args,kwargs=session.post.call_args
        self.assertTrue(args[0].endswith('/models/gemini-3.6-flash:generateContent'))
        self.assertNotIn('secret-key',args[0])
        self.assertEqual(kwargs['headers']['x-goog-api-key'],'secret-key')
        self.assertEqual(kwargs['json']['contents'][0]['parts'][0]['text'],'Responda OK.')
        self.assertNotIn('store',kwargs['json'])

    def test_generate_content_structured_output_and_truncation(self):
        session=Mock()
        payload={'model':'gemini-3.6-flash','input':'JSON','response_format':{}}
        session.post.return_value=response(200,{'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'{"ok":true}'}]}}]})
        self.assertTrue(probe(session,payload,'test-key','generate-content')['ok'])
        self.assertEqual(session.post.call_args.kwargs['json']['generationConfig']['responseMimeType'],'application/json')
        session.post.return_value=response(200,{'candidates':[{'finishReason':'MAX_TOKENS','content':{'parts':[{'text':'{"ok":true}'}]}}]})
        self.assertFalse(probe(session,payload,'test-key','generate-content')['ok'])

    def test_generate_content_429_stops_without_retry_and_exposes_only_safe_details(self):
        session=Mock()
        session.post.return_value=response(429,{'error':{'status':'RESOURCE_EXHAUSTED','message':'Quota limit: 0, private secret-key'}})
        result=probe(session,{'model':'gemini-3.6-flash','input':'OK'},'secret-key','generate-content')
        self.assertEqual(result['http'],429)
        self.assertEqual(result['reported_limits'],[0])
        self.assertNotIn('secret-key',json.dumps(result))
        session.post.assert_called_once()

    def test_interactions_daily_quota_code_and_safe_limit_are_extracted(self):
        session=Mock()
        session.post.return_value=response(429,{'error':{'code':'quota_exceeded','message':'Quota limit: 20. secret-key private text'}})
        result=probe(session,{},'secret-key')
        self.assertEqual(result['provider_code'],'quota_exceeded')
        self.assertEqual(result['category'],'DAILY_QUOTA')
        self.assertEqual(result['reported_limits'],[20])
        self.assertNotIn('secret-key',json.dumps(result))
        self.assertNotIn('private text',json.dumps(result))

    def test_short_term_limit_and_retry_header_are_distinguished(self):
        session=Mock()
        session.post.return_value=response(429,{'error':{'code':'rate_limit_exceeded','message':'Too many requests'}})
        session.post.return_value.headers={'Retry-After':'45'}
        result=probe(session,{},'test-key')
        self.assertEqual(result['category'],'SHORT_TERM_RATE_LIMIT')
        self.assertEqual(result['retry_seconds'],45)

    def test_retry_from_message_and_unknown_codes_do_not_expose_secrets(self):
        session=Mock()
        session.post.return_value=response(429,{'error':{'code':'secret-key','message':'Please retry in 46.2s. secret-key'}})
        result=probe(session,{},'secret-key')
        self.assertEqual(result['retry_seconds'],46.2)
        self.assertNotIn('provider_code',result)
        self.assertNotIn('secret-key',json.dumps(result))

    def test_503_is_reported_without_sensitive_provider_text_or_retries(self):
        session=Mock()
        session.post.return_value=response(503, {'error':{'status':'UNAVAILABLE','message':'Overloaded secret-key private text'}})
        result=probe(session,{'model':'test'},'secret-key')
        self.assertEqual(result['http'],503)
        self.assertEqual(result['category'],'CAPACITY')
        self.assertNotIn('secret-key',json.dumps(result))
        self.assertNotIn('private text',json.dumps(result))
        session.post.assert_called_once()

    def test_minimal_text_response_is_validated(self):
        session=Mock()
        session.post.return_value=response(200,{'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':'OK'}]}]})
        self.assertTrue(probe(session,{},'test-key')['ok'])

    def test_structured_response_is_validated(self):
        session=Mock()
        session.post.return_value=response(200,{'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':'{"ok":true}'}]}]})
        self.assertTrue(probe(session,{'response_format':{}},'test-key')['ok'])
        session.post.return_value=response(200,{'status':'completed','steps':[]})
        self.assertFalse(probe(session,{'response_format':{}},'test-key')['ok'])

    def test_timeout_is_not_retried(self):
        session=Mock();session.post.side_effect=requests.ReadTimeout('secret-key')
        self.assertEqual(probe(session,{},'secret-key')['status'],'TIMEOUT')
        session.post.assert_called_once()

    def test_non_json_response_is_handled(self):
        session=Mock();session.post.return_value=Mock(status_code=502)
        session.post.return_value.json.side_effect=ValueError('private text')
        self.assertEqual(probe(session,{},'test-key')['status'],'NON_JSON_RESPONSE')

    def test_default_cli_does_not_call_api(self):
        with patch.dict(sys.modules,{'dotenv':SimpleNamespace(load_dotenv=Mock())}), \
             patch.dict(os.environ,{},clear=True), \
             patch.object(sys,'argv',['diagnose_ia','--country','unknown']), \
             patch('scripts.diagnose_ia.requests.Session') as session, patch('builtins.print'):
            self.assertEqual(main(),0)
            session.assert_not_called()

    def test_cli_stops_after_first_503_without_second_probe(self):
        session=Mock();session.post.return_value=response(503,{'error':{'status':'UNAVAILABLE'}})
        manager=Mock();manager.__enter__=Mock(return_value=session);manager.__exit__=Mock(return_value=False)
        with patch.dict(sys.modules,{'dotenv':SimpleNamespace(load_dotenv=Mock())}), \
             patch.dict(os.environ,{'GOOGLE_API_KEY':'secret-key'},clear=True), \
             patch.object(sys,'argv',['diagnose_ia','--country','unknown','--probe']), \
             patch('scripts.diagnose_ia.requests.Session',return_value=manager), patch('builtins.print'):
            self.assertEqual(main(),1)
            session.post.assert_called_once()
