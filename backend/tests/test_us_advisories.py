import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.destinations import load_destinations
from app.main import app
from app.report_summary import build_sources, build_evidence, summarize_report
from app.us_advisories import parse_feed, make_report, combined_report, load_us_report
from scripts.ingest_us_advisories import ingest_us_advisories
from scripts.ingest_safety import save_snapshot
from tests.test_report_summary import report

URL = 'https://travel.state.gov/en/international-travel/travel-advisories/lebanon.html'


def item(country='Lebanon', date='Fri, 21 Aug 2026', url=URL, level=4, detail='to Lebanon due to armed conflict.'):
    labels={1:'Exercise Normal Precautions',4:'Do Not Travel'}
    title=f'{country} - Level {level}: {labels[level]}'
    return f'''<item><title>{title}</title><link>{url}</link><pubDate>{date}</pubDate>
      <description><![CDATA[Do not travel<p>{detail}</p><p><b>Crime</b></p>
      <ul><li>There is a risk of crime throughout Lebanon.</li></ul>]]></description>
      <category domain="Threat-Level">Level {level}: {labels[level]}</category></item>'''


def feed(*items):
    return ('<rss><channel>'+''.join(items)+'</channel></rss>').encode()


class USAdvisoryTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.root=Path(self.folder.name)
        save_snapshot(report(),self.root/'fcdo/lebanon.json')

    def tearDown(self):
        self.folder.cleanup()

    def test_original_level_date_and_description_are_preserved(self):
        entry=parse_feed(feed(item()))['lebanon']
        self.assertEqual(entry['official_level'],4)
        self.assertEqual(entry['updated_at'],'2026-08-21')
        self.assertEqual(entry['sections'][0]['text'],'Do not travel to Lebanon due to armed conflict.')
        self.assertEqual(entry['sections'][1]['heading'],'Crime')
        self.assertIn('There is a risk of crime throughout Lebanon.',entry['sections'][1]['text'])

    def test_standard_rss_datetime_and_title_suffix_are_supported(self):
        entry=parse_feed(feed(item(country='Mexico Travel Advisory',date='Fri, 21 Aug 2026 09:10:00 GMT')))['mexico']
        self.assertEqual(entry['country'],'Mexico')
        self.assertEqual(entry['updated_at'],'2026-08-21')

    def test_unsafe_url_malformed_xml_and_entities_are_rejected(self):
        for data in [feed(item(url='https://travel.state.gov.evil.test/advisory')),
                     feed(item(url='https://travel.state.gov@evil.test/advisory')),
                     b'<rss>',b'<!DOCTYPE rss><rss/>',b'<!ENTITY secret "test"><rss/>']:
            with self.subTest(data=data[:40]),self.assertRaises(ValueError):
                parse_feed(data)

    def test_latest_dated_advisory_wins_regardless_of_feed_order(self):
        old=item(date='Fri, 14 Aug 2026',detail='Older official wording remains here.')
        new=item()
        for data in [feed(old,new),feed(new,old)]:
            self.assertEqual(parse_feed(data)['lebanon']['updated_at'],'2026-08-21')

    def test_same_day_conflict_excludes_only_ambiguous_country(self):
        data=feed(item(),item(detail='Different official wording on the same day.'),item(country='Japan',level=1))
        entries=parse_feed(data)
        self.assertNotIn('lebanon',entries)
        self.assertIn('japan',entries)

    def test_failed_collection_preserves_previous_snapshot_and_marks_failure(self):
        ingest_us_advisories(self.root,lambda:feed(item()))
        path=self.root/'us_state/lebanon.json';original=path.read_bytes()
        result=ingest_us_advisories(self.root,lambda:b'<rss>')
        self.assertEqual(result[0]['status'],'unavailable')
        self.assertEqual(path.read_bytes(),original)
        _,status=load_us_report('lebanon',self.root)
        self.assertTrue(status['last_update_failed'])

    def test_us_does_not_publish_foreign_travel_advisory_for_itself(self):
        save_snapshot({**report(),'country':'USA','country_slug':'usa'},self.root/'fcdo/usa.json')
        result=ingest_us_advisories(self.root,lambda:feed(item()))
        self.assertEqual(next(x for x in result if x['country_slug']=='usa')['status'],'not_applicable')
        self.assertFalse((self.root/'us_state/usa.json').exists())

    def test_merge_keeps_both_original_warnings_distinct_source_ids_and_dates(self):
        ingest_us_advisories(self.root,lambda:feed(item()))
        country=load_destinations(self.root)[0];merged=combined_report(country)
        self.assertEqual(len(country['official_reports']),2)
        self.assertEqual([w['source_origin'] for w in merged['official_warnings']],['uk','us'])
        sources=build_sources(merged)
        self.assertEqual({s['source_origin'] for s in sources.values()},{'uk','us'})
        self.assertIn('uk',merged['source_dates']);self.assertIn('us',merged['source_dates'])
        self.assertIn('parts of Lebanon',merged['official_warnings'][0]['text'])
        self.assertIn('Level 4',merged['official_warnings'][1]['text'])

    def test_ai_citation_uses_selected_agency_url_and_translates_all_warnings(self):
        ingest_us_advisories(self.root,lambda:feed(item()))
        merged=combined_report(load_destinations(self.root)[0])
        sources=build_sources(merged);evidence=build_evidence(sources)
        selected=next(k for k in evidence if k.startswith('us-'))
        uk_selected=next(k for k in evidence if k.startswith('uk-'))
        fact={'text_pt':'O órgão americano orienta não viajar ao Líbano devido ao conflito armado.','evidence_id':selected}
        uk_fact={'text_pt':'O órgão britânico orienta evitar viagens às partes indicadas do país.','evidence_id':uk_selected}
        crime_selected=next(k for k in evidence if k.startswith('us-') and sources[evidence[k]['source_id']]['heading']=='Crime')
        crime_fact={'text_pt':'O órgão americano informa que há risco de criminalidade em todo o Líbano.','evidence_id':crime_selected}
        provider=Mock(return_value={'overview':fact,'key_points':[uk_fact,crime_fact],
            'translated_warnings':[{'warning_index':i,'text_pt':'Tradução de teste do aviso original.'} for i in range(2)]})
        with patch.dict(os.environ,{'GOOGLE_API_KEY':'test-key'},clear=True):
            result=summarize_report(merged,self.root/'cache',provider)
        self.assertEqual(result['status'],'ok')
        self.assertEqual(result['content']['overview']['source_url'],URL)
        self.assertEqual(len(result['content']['translated_warnings']),2)
        self.assertIn('Preserve divergências',provider.call_args.args[0])

    def test_summary_omitting_one_agency_is_rejected_and_not_cached(self):
        ingest_us_advisories(self.root,lambda:feed(item()))
        merged=combined_report(load_destinations(self.root)[0])
        evidence=build_evidence(build_sources(merged))
        selected=next(k for k in evidence if k.startswith('us-'))
        fact={'text_pt':'O órgão americano orienta não viajar ao Líbano.','evidence_id':selected}
        value={'overview':fact,'key_points':[fact],
               'translated_warnings':[{'warning_index':i,'text_pt':'Tradução de teste do aviso original.'} for i in range(2)]}
        with patch.dict(os.environ,{'GOOGLE_API_KEY':'test-key'},clear=True):
            result=summarize_report(merged,self.root/'cache',lambda *args:value)
        self.assertEqual(result['error_code'],'SOURCE_COVERAGE')
        self.assertFalse((self.root/'cache').exists())

    def test_api_returns_both_agencies_and_summary_receives_merged_documents(self):
        ingest_us_advisories(self.root,lambda:feed(item()))
        country=load_destinations(self.root)[0]
        with patch('app.main.find_destination',return_value=country), \
             patch('app.main.summarize_report',return_value={'status':'not_configured'}) as summary:
            client=TestClient(app)
            self.assertEqual(len(client.get('/api/v1/destination/lebanon').json()['official_reports']),2)
            summary.assert_not_called()
            client.post('/api/v1/destination/lebanon/summary')
            self.assertEqual(len(summary.call_args.args[0]['official_warnings']),2)


if __name__=='__main__':
    unittest.main()
