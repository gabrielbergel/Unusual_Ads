import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app.destinations import load_destinations, find_destination
from app.us_advisories import combined_report, load_us_report
from app.source_coverage import explicit_vatican_report
from app.report_summary import build_sources
from scripts.ingest_us_advisories import ingest_us_advisories
from scripts.ingest_safety import save_snapshot
from tests.test_us_advisories import feed, item


class EuropeExpansionTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.root=Path(self.folder.name)
        self.scope={'region':'europe','countries':[
            {'slug':'united-kingdom','name_pt':'Reino Unido','name_en':'United Kingdom','fcdo_slug':None},
            {'slug':'vatican-city','name_pt':'Vaticano','name_en':'Vatican City','fcdo_slug':None},
            {'slug':'italy','name_pt':'Itália','name_en':'Italy','fcdo_slug':'italy'}]}
        save_snapshot(self.scope,self.root/'dataset_scope.json')
    def tearDown(self):self.folder.cleanup()
    def italy(self,mention=True):
        return {'country':'Italy','country_slug':'italy','source':'FCDO / GOV.UK','collection_status':'ok',
            'url':'https://www.gov.uk/foreign-travel-advice/italy','collected_at':'2026-10-27T12:00:00+00:00',
            'source_dates':{'updated_at':'2026-10-20'},'official_warnings':[{'text':'A warning that refers only to Italy.'}],
            'pages':{'warnings-and-insurance':{'url':'https://www.gov.uk/foreign-travel-advice/italy','sections':[
                {'heading':'Warnings and insurance','source_url':'https://www.gov.uk/foreign-travel-advice/italy',
                 'text':('This travel advice also covers Vatican City.\n' if mention else '')+'Unrelated guidance for Naples and Sicily.'}]},
                'safety-and-security':{'url':'https://www.gov.uk/foreign-travel-advice/italy/safety-and-security','sections':[
                    {'heading':'Crime in Naples','text':'Crime information applying to Naples only.'}]}}}
    def test_us_collection_bootstraps_uk_without_fcdo_snapshot(self):
        url='https://travel.state.gov/en/international-travel/travel-advisories/united-kingdom.html'
        results=ingest_us_advisories(self.root,lambda:feed(item(country='United Kingdom',url=url)))
        self.assertEqual(next(r for r in results if r['country_slug']=='united-kingdom')['status'],'ok')
        country=find_destination('Reino Unido',self.root)
        self.assertEqual(country['official_report']['source_origin'],'us')
        self.assertEqual(len(country['official_reports']),1)
        self.assertEqual(country['uk_source_status']['status'],'not_applicable')
        self.assertTrue(all(s['source_origin']=='us' for s in build_sources(combined_report(country)).values()))
    def test_vatican_keeps_original_authorship_and_only_explicit_text(self):
        original=self.italy();report=explicit_vatican_report(original)
        self.assertEqual(report['country'],'Italy');self.assertEqual(report['country_slug'],'italy')
        self.assertEqual(report['coverage_for'],'vatican-city')
        self.assertEqual(report['official_warnings'],[])
        self.assertNotIn('Naples',json.dumps(report['pages']))
        self.assertIn('Naples',json.dumps(original['pages']))
        self.assertEqual(report['source_dates'],original['source_dates'])
    def test_no_explicit_mention_means_no_fabricated_vatican_report(self):
        self.assertIsNone(explicit_vatican_report(self.italy(False)))
        save_snapshot(self.italy(False),self.root/'fcdo/italy.json')
        self.assertIsNone(find_destination('Vaticano',self.root))
    def test_vatican_published_as_limited_with_scope_passed_to_summary(self):
        save_snapshot(self.italy(),self.root/'fcdo/italy.json')
        country=find_destination('Santa Sé',self.root)
        self.assertEqual(country['country_slug'],'vatican-city')
        self.assertEqual(country['coverage_status'],'limited')
        sources=build_sources(combined_report(country))
        self.assertEqual(len(sources),1)
        source=next(iter(sources.values()))
        self.assertEqual(source['document_country'],'Italy')
        self.assertIn('limitada',source['coverage_note'])
        self.assertIn('gov.uk/foreign-travel-advice/italy',source['url'])
    def test_shared_us_coverage_does_not_relabel_italian_report(self):
        ingest_us_advisories(self.root,lambda:feed(item(country='Italy',url='https://travel.state.gov/en/international-travel/travel-advisories/italy.html')))
        self.assertFalse((self.root/'us_state/vatican-city.json').exists())
        report,status=load_us_report('vatican-city',self.root)
        self.assertIsNone(report);self.assertEqual(status['status'],'covered_elsewhere')
        self.assertIn('italy.html',status['source_url'])
    def test_failed_us_refresh_keeps_uk_previous_snapshot(self):
        url='https://travel.state.gov/en/international-travel/travel-advisories/united-kingdom.html'
        ingest_us_advisories(self.root,lambda:feed(item(country='United Kingdom',url=url)))
        before=(self.root/'us_state/united-kingdom.json').read_bytes()
        ingest_us_advisories(self.root,lambda:b'<rss>')
        self.assertEqual((self.root/'us_state/united-kingdom.json').read_bytes(),before)
        self.assertTrue(find_destination('UK',self.root)['last_update_failed'])
