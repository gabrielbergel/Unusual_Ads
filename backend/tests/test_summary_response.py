import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from app.report_summary import summarize_report, validate_summary, build_sources, response_schema, SCHEMA
from tests.test_report_summary import report, generated


class SummaryResponseTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.cache=Path(self.folder.name)
        self.environment=patch.dict(os.environ,{'GOOGLE_API_KEY':'test-key','GOOGLE_MODEL':'gemini-3.5-flash-lite','GOOGLE_API_MODE':'generate-content'},clear=True)
        self.environment.start()
    def tearDown(self):self.environment.stop();self.folder.cleanup()
    def result(self,value):return summarize_report(report(),self.cache,lambda *args:value)
    def test_wrong_warning_count_has_specific_diagnostic_and_no_cache(self):
        value=generated();value['translated_warnings']=[]
        provider=Mock(return_value=value)
        result=summarize_report(report(),self.cache,provider)
        self.assertEqual(result['error_code'],'WARNING_COUNT')
        self.assertEqual(result['validation_details'],{'expected':1,'actual':0})
        self.assertEqual(provider.call_count,1);self.assertFalse(list(self.cache.glob('*.json')))
    def test_wrong_warning_index_is_not_silently_shifted(self):
        for index in [1,'0',True,None]:
            value=generated();value['translated_warnings'][0]['warning_index']=index
            self.assertEqual(self.result(value)['error_code'],'WARNING_INDEX')
    def test_complete_explicit_warning_ids_can_be_reordered(self):
        data=report();data['official_warnings'].append({'text':'Second official warning with its own scope.','source_url':'https://www.gov.uk/foreign-travel-advice/lebanon#second'})
        value=generated();first=value['translated_warnings'][0]
        value['translated_warnings']=[{'warning_index':1,'text_pt':'Tradução do segundo aviso oficial.'},first]
        checked=validate_summary(value,build_sources(data),data['official_warnings'])
        self.assertEqual([w['warning_index']for w in checked['translated_warnings']],[0,1])
        self.assertEqual(checked['translated_warnings'][1]['text_pt'],'Tradução do segundo aviso oficial.')
        self.assertEqual(checked['translated_warnings'][1]['original_text'],data['official_warnings'][1]['text'])
    def test_duplicate_warning_ids_are_rejected(self):
        data=report();data['official_warnings']*=2;value=generated();value['translated_warnings']*=2
        with self.assertRaisesRegex(ValueError,'WARNING_INDEX'):validate_summary(value,build_sources(data),data['official_warnings'])
    def test_overlong_text_is_not_truncated_or_logged(self):
        value=generated();value['overview']['text_pt']='PRIVATE_RESPONSE_MARKER'*80
        with self.assertLogs('app.report_summary',level='WARNING') as logs:result=self.result(value)
        self.assertEqual(result['error_code'],'POINT_TEXT')
        self.assertNotIn('PRIVATE_RESPONSE_MARKER',' '.join(logs.output))
        self.assertNotIn('PRIVATE_RESPONSE_MARKER',json.dumps(result))
        self.assertEqual(result['validation_details']['actual_length'],1840)
    def test_unknown_source_and_mismatched_quote_are_distinct(self):
        value=generated();value['overview']['source_id']='missing-source'
        self.assertEqual(self.result(value)['error_code'],'SOURCE_REFERENCE')
        value=generated();value['overview']['evidence_quote']='An unsupported claim with no matching source.'
        self.assertEqual(self.result(value)['error_code'],'EVIDENCE_MISMATCH')
    def test_invalid_json_has_its_own_code_without_retry(self):
        provider=Mock(side_effect=json.JSONDecodeError('Invalid JSON','PRIVATE_RESPONSE_MARKER',0))
        with self.assertLogs('app.report_summary',level='WARNING') as logs:result=summarize_report(report(),self.cache,provider)
        self.assertEqual(result['error_code'],'JSON_INVALID');self.assertEqual(provider.call_count,1)
        self.assertNotIn('PRIVATE_RESPONSE_MARKER',' '.join(logs.output))
    def test_generate_content_request_constrains_single_warning_to_zero(self):
        self.assert_production_schema('generate-content')
    def test_interactions_request_uses_the_same_country_constraints(self):
        self.assert_production_schema('interactions')
    def assert_production_schema(self,mode):
        value=generated();response=Mock(status_code=200)
        response.json.return_value=({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(value)}]}}]} if mode=='generate-content' else {'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':json.dumps(value)}]}]})
        session=Mock();session.post.return_value=response
        manager=Mock();manager.__enter__=Mock(return_value=session);manager.__exit__=Mock(return_value=False)
        with patch.dict(os.environ,{'GOOGLE_API_MODE':mode}),patch('app.report_summary.requests.Session',return_value=manager):
            self.assertEqual(summarize_report(report(),self.cache)['status'],'ok')
        payload=session.post.call_args.kwargs['json']
        schema=payload['generationConfig']['responseJsonSchema'] if mode=='generate-content' else payload['response_format']['schema']
        warnings=schema['properties']['translated_warnings']
        self.assertEqual(warnings['minItems'],1);self.assertEqual(warnings['maxItems'],1)
        self.assertEqual(warnings['items']['properties']['warning_index']['enum'],[0])
        prompt=payload['contents'][0]['parts'][0]['text'] if mode=='generate-content' else payload['input']
        self.assertIn('AVISOS PARA TRADUZIR',prompt)
        self.assertEqual(session.post.call_count,1)
    def test_zero_warnings_has_an_empty_array_and_does_not_modify_global_schema(self):
        original=copy.deepcopy(SCHEMA)
        schema=response_schema([],{'minimum_points':6})
        self.assertEqual(schema['properties']['translated_warnings']['maxItems'],0)
        self.assertEqual(schema['properties']['key_points']['minItems'],6)
        self.assertEqual(SCHEMA,original)
