import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.retrieval import retrieve, make_chunks, spans
from app.source_coverage import explicit_vatican_report


def country(slug='poland'):
    root=f'https://www.gov.uk/foreign-travel-advice/{slug}'
    report={'country':slug.title(),'country_slug':slug,'source':'FCDO / GOV.UK','collection_status':'ok',
            'collected_at':'2026-10-27T12:00:00Z','source_dates':{'updated_at':'2026-10-20'},
            'url':root,'official_warnings':[], 'pages':{'safety-and-security':{'url':root+'/safety-and-security',
            'source_dates':{'updated_at':'2026-10-21'},'sections':[
            {'heading':'Crime on public transport','text':'Pickpocketing and theft can occur on trains and at rail stations. Keep valuables out of sight.','source_url':root+'/safety-and-security#crime'},
            {'heading':'Political situation','text':'Political demonstrations can become violent. Avoid protests and large gatherings.','source_url':root+'/safety-and-security#political-situation'},
            {'heading':'Earthquakes','parent_heading':'Natural disasters','text':'Earthquakes can damage infrastructure in some regions. Follow the advice of local authorities.','source_url':root+'/safety-and-security#earthquakes'}]}}}
    return {'country':slug.title(),'country_slug':slug,'display_name':'Polônia' if slug=='poland' else slug.title(),
            'official_report':report,'official_reports':[report]}


class RetrievalTests(unittest.TestCase):
    def test_portuguese_question_matches_english_theft_and_trains(self):
        result=retrieve(country(),'Quais os riscos de furtos nos trens?',3)
        self.assertEqual(result['status'],'ok')
        self.assertIn('trains',result['chunks'][0]['text'])
        self.assertIn('theft',result['query_concepts'])
        self.assertIn('rail',result['query_concepts'])
    def test_different_questions_change_rank(self):
        theft=retrieve(country(),'Furtos nos trens',1)['chunks'][0]
        protests=retrieve(country(),'Como estão as manifestações?',1)['chunks'][0]
        self.assertNotEqual(theft['chunk_id'],protests['chunk_id'])
        self.assertIn('demonstrations',protests['text'])
    def test_conflict_question_finds_mines_without_treating_armed_drivers_as_war(self):
        data=country('albania')
        data['official_report']['pages']['safety-and-security']['sections']=[
            {'heading':'Dangers of driving','text':'Minor traffic disputes can quickly escalate, especially as some motorists could be armed.'},
            {'heading':'Landmines','text':'There are still unexploded landmines in some remote areas around hill towns on the northern border with Kosovo. Follow warning signs.'}]
        result=retrieve(data,'Alguma advertência em relação à guerras e conflitos?',4)
        self.assertEqual(result['status'],'ok')
        self.assertEqual([c['heading'] for c in result['chunks']],['Landmines'])
        self.assertIn('northern border with Kosovo',result['chunks'][0]['text'])
        self.assertEqual(retrieve(data,'Guerras',1)['chunks'][0]['heading'],'Landmines')
    def test_conflict_search_still_matches_explicit_war_and_invasion(self):
        data=country('ukraine')
        data['official_report']['pages']['safety-and-security']['sections']=[
            {'heading':'War','text':'The ongoing invasion has caused a war and military operations. Follow the official travel warning.'}]
        self.assertEqual(retrieve(data,'guerras e conflitos',1)['chunks'][0]['heading'],'War')
    def test_exact_text_dates_origin_and_country_are_preserved(self):
        data=country();chunk=retrieve(data,'terremotos',1)['chunks'][0]
        original=data['official_report']['pages']['safety-and-security']['sections'][2]['text']
        self.assertEqual(chunk['text'],original[chunk['source_start']:chunk['source_end']])
        self.assertEqual(chunk['country_slug'],'poland');self.assertEqual(chunk['source_origin'],'uk')
        self.assertEqual(chunk['source_dates']['updated_at'],'2026-10-21')
        self.assertEqual(chunk['collected_at'],'2026-10-27T12:00:00Z')
    def test_empty_search_does_not_claim_safety(self):
        result=retrieve(country(),'fotossintese clorofila',4)
        self.assertEqual(result['status'],'no_results');self.assertEqual(result['chunks'],[])
        self.assertIn('não confirma ausência de risco',result['message'])
    def test_tools_are_distinguished_from_document_retrieval(self):
        self.assertEqual(retrieve(country(),'Qual o clima em Varsóvia amanhã?')['tool'],'weather')
        self.assertEqual(retrieve(country(),'Qual o preço de um hotel?')['tool'],'housing')
        result=retrieve(country(),'Como está o clima político?')
        self.assertEqual(result['status'],'ok');self.assertIn('Political',result['chunks'][0]['text'])
        self.assertNotEqual(retrieve(country(),'Quanto tempo demora o trem?')['status'],'needs_tool')
    def test_chunks_are_bounded_contiguous_stable_and_keep_scope_context(self):
        data=country();page=data['official_report']['pages']['safety-and-security']
        text='This warning applies only to the eastern border region.\n'+('Do not approach checkpoints without permission. '*130)
        page['sections']=[{'heading':'Eastern border','text':text}]
        chunks=make_chunks(data)
        self.assertGreater(len(chunks),2)
        for chunk in chunks:
            self.assertLessEqual(len(chunk['text']),1400)
            self.assertEqual(chunk['text'],text[chunk['source_start']:chunk['source_end']])
        self.assertEqual(chunks[1]['section_context'],'This warning applies only to the eastern border region.')
        self.assertEqual([c['chunk_id']for c in chunks],[c['chunk_id']for c in make_chunks(data)])
        self.assertLess(chunks[1]['source_start'],chunks[0]['source_end'])
    def test_unbroken_long_text_does_not_loop(self):
        ranges=list(spans('x'*5000));self.assertLess(len(ranges),10);self.assertEqual(ranges[-1][1],5000)
    def test_duplicate_source_text_does_not_fill_results(self):
        data=country();sections=data['official_report']['pages']['safety-and-security']['sections'];sections.append(sections[0].copy())
        texts=[c['text']for c in retrieve(data,'furtos trens',8)['chunks']]
        self.assertEqual(len(texts),len(set(texts)))
    def test_american_origin_and_individual_dates_are_preserved(self):
        data=country();us=json.loads(json.dumps(data['official_report']));us.update(source_origin='us',source='Department of State',collected_at='2026-10-26T12:00:00Z')
        us['pages']={'advisory':{'url':'https://travel.state.gov/en/international-travel/travel-advisories/poland.html','sections':[{'heading':'Protests','text':'Avoid demonstrations and protests that could turn violent.'}]}}
        data['official_reports'].append(us)
        origins={c['source_origin']for c in retrieve(data,'manifestações',8)['chunks']}
        self.assertEqual(origins,{'uk','us'})
    def test_vatican_context_is_limited_and_keeps_italian_authorship(self):
        italy=country('italy')['official_report'];italy['pages']['safety-and-security']['sections'].append({'heading':'Coverage','text':'This travel advice also covers Vatican City.'})
        derived=explicit_vatican_report(italy)
        data={'country':'Vatican City','country_slug':'vatican-city','display_name':'Vaticano','official_reports':[derived],'coverage_status':'limited','coverage_note':derived['coverage_note']}
        self.assertEqual(retrieve(data,'furtos nos trens')['status'],'no_results')
        chunk=make_chunks(data)[0]
        self.assertEqual(chunk['country_slug'],'vatican-city');self.assertEqual(chunk['document_country'],'Italy')
        self.assertIn('limitada',chunk['coverage_note'])
    def test_accidentally_mixed_foreign_report_is_not_relabelled(self):
        data=country('poland');foreign=country('france')['official_report']
        foreign['pages']['safety-and-security']['sections']=[{'heading':'Foreignmarker','text':'Unique foreignmarker information from a different country.'}]
        data['official_reports'].append(foreign)
        self.assertEqual(retrieve(data,'foreignmarker')['status'],'no_results')
        self.assertTrue(all(c['document_country']=='Poland' for c in make_chunks(data)))
    def test_endpoint_is_country_scoped_and_makes_no_external_calls(self):
        client=TestClient(app)
        def selected(name):return country('poland') if name.casefold()=='poland' else None
        with patch('app.main.find_destination',selected),patch('requests.get') as get,patch('requests.post') as post:
            response=client.post('/api/v1/destination/poland/retrieve',json={'question':'furtos em trens','top_k':2})
            self.assertEqual(response.status_code,200)
            self.assertTrue(all(c['country_slug']=='poland' for c in response.json()['chunks']))
            self.assertEqual(client.post('/api/v1/destination/lebanon/retrieve',json={'question':'furtos em trens'}).status_code,404)
            get.assert_not_called();post.assert_not_called()
    def test_endpoint_rejects_invalid_inputs(self):
        client=TestClient(app)
        for body in [{'question':'   '},{'question':'x'*601},{'question':45},{'question':'furto','top_k':9},{'question':'furto','top_k':True}]:
            with self.subTest(body=body):self.assertEqual(client.post('/api/v1/destination/poland/retrieve',json=body).status_code,422)
