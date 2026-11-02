from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import requests
from app import weather
from app.natural_disasters import parse_feed, disaster_complement, has_hazard_guidance
from app.us_advisories import combined_report
from app.report_summary import build_sources, build_evidence, validate_summary
from scripts.ingest_disasters import ingest

NOW=datetime.now(timezone.utc)
def feed(iso='AND', current='true', url='https://www.gdacs.org/report.aspx?eventtype=EQ&amp;eventid=12'):
    date=NOW.strftime('%a, %d %b %Y %H:%M:%S GMT')
    return f'''<rss xmlns:g="http://www.gdacs.org"><channel><item><title>Earthquake in Andorra</title>
    <description>An earthquake was recorded in a specific area of Andorra.</description><link>{url}</link>
    <g:iso3>{iso}</g:iso3><g:iscurrent>{current}</g:iscurrent><pubDate>{date}</pubDate>
    <g:eventid>12</g:eventid><g:eventtype>EQ</g:eventtype><g:country>Andorra</g:country><g:alertlevel>Green</g:alertlevel>
    </item></channel></rss>'''.encode()
def official(text='General advice about the destination.'):
    return {'collection_status':'ok','source_origin':'uk','pages':{'security':{'url':'https://www.gov.uk/foreign-travel-advice/andorra/safety-and-security',
        'sections':[{'heading':'Information','text':text}]}},'official_warnings':[]}
def forecast():
    return {'timezone':'Europe/Andorra','daily_units':{'temperature_2m_min':'°C','temperature_2m_max':'°C','precipitation_probability_max':'%','precipitation_sum':'mm'},
    'daily':{'time':[f'2026-10-{d:02d}' for d in range(14,21)],'weather_code':[0]*7,'temperature_2m_min':[8]*7,'temperature_2m_max':[18]*7,'precipitation_probability_max':[20]*7,'precipitation_sum':[0.5]*7}}

class DisasterTests(unittest.TestCase):
    def test_country_current_and_safe_link_are_required(self):
        self.assertEqual(len(parse_feed(feed(),NOW)['events']),1)
        for content in [feed(iso=''),feed(current='false'),feed(url='https://www.gdacs.org.evil.test/'),feed(url='https://www.gdacs.org@evil.test/')]:
            self.assertEqual(parse_feed(content,NOW)['events'],[])
    def test_entities_and_invalid_feed_rejected(self):
        for content in [b'<!DOCTYPE rss><rss/>',b'<rss>',b'<html/>']:
            with self.assertRaises(ValueError): parse_feed(content,NOW)
    def test_existing_guidance_prevents_complement(self):
        report=official('There is a risk of earthquakes in some areas.')
        self.assertTrue(has_hazard_guidance([report]))
        self.assertEqual(disaster_complement('andorra',[report])[1]['status'],'covered')
    def test_exact_iso_and_staleness(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'gdacs').mkdir()
            data=parse_feed(feed(),NOW);path=root/'gdacs/events.json';path.write_text(json.dumps(data))
            report,status=disaster_complement('andorra',[official()],root)
            self.assertEqual(status['status'],'ok');self.assertEqual(report['source_origin'],'gdacs')
            self.assertEqual(disaster_complement('japan',[official()],root)[1]['status'],'no_events')
            data['collected_at']=(NOW-timedelta(days=2)).isoformat();path.write_text(json.dumps(data))
            self.assertEqual(disaster_complement('andorra',[official()],root)[1]['status'],'stale')
    def test_failed_collection_preserves_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);ingest(root,lambda:feed());p=root/'gdacs/events.json';before=p.read_bytes()
            with self.assertRaises(ValueError):ingest(root,lambda:b'<rss>')
            self.assertEqual(p.read_bytes(),before)
    def test_gdacs_is_in_summary_and_citation_is_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);ingest(root,lambda:feed())
            gdacs,_=disaster_complement('andorra',[official()],root)
            report=combined_report({'country':'Andorra','official_reports':[official(),gdacs]})
            sources=build_sources(report);evidence=build_evidence(sources)
            uk=next(k for k,v in evidence.items() if sources[v['source_id']]['source_origin']=='uk')
            gd=next(k for k,v in evidence.items() if sources[v['source_id']]['source_origin']=='gdacs')
            translations=[{'warning_index':0,'text_pt':'Evento informado pelo GDACS no país.'}]
            value={'overview':{'text_pt':'Informações gerais sobre o destino.','evidence_id':uk},'key_points':[{'text_pt':'Evento sísmico informado pelo GDACS.','evidence_id':uk}],'translated_warnings':translations}
            with self.assertRaisesRegex(ValueError,'SOURCE_COVERAGE'):validate_summary(value,sources,report['official_warnings'])
            value['key_points'][0]['evidence_id']=gd
            self.assertIn('gdacs.org',validate_summary(value,sources,report['official_warnings'])['key_points'][0]['source_url'])

class WeatherTests(unittest.TestCase):
    def setUp(self):weather._cache.clear();weather._failures.clear()
    def test_complete_units_and_nulls(self):
        data=forecast();data['daily']['precipitation_sum'][0]=None
        self.assertIsNone(weather.parse_forecast(data)['days'][0]['precipitation_sum'])
    def test_incomplete_or_wrong_units_rejected(self):
        data=forecast();data['daily']['time']=[]
        with self.assertRaises(ValueError):weather.parse_forecast(data)
        data=forecast();data['daily_units']['temperature_2m_max']='°F'
        with self.assertRaises(ValueError):weather.parse_forecast(data)
    def test_cache_prevents_repeated_requests(self):
        response=Mock();response.json.return_value=forecast()
        with patch('app.weather.requests.get',return_value=response) as get:
            first=weather.get_weather('andorra');second=weather.get_weather('andorra')
            self.assertEqual(first['status'],'ok');self.assertTrue(second['cached']);self.assertEqual(get.call_count,1)
            self.assertEqual(get.call_args.kwargs['params']['latitude'],42.507)
    def test_failure_has_cooldown_and_keeps_core_independent(self):
        with patch('app.weather.requests.get',side_effect=requests.Timeout) as get:
            self.assertEqual(weather.get_weather('japan')['status'],'unavailable')
            self.assertEqual(weather.get_weather('japan')['status'],'unavailable')
            self.assertEqual(get.call_count,1)
            self.assertEqual(weather.get_weather('unknown')['status'],'unavailable')

class WeatherFallbackTests(unittest.TestCase):
    def setUp(self):
        weather._cache.clear()
        weather._failures.clear()

    def test_rate_limit_has_diagnostic_and_public_reference_without_expired_data(self):
        response = requests.Response()
        response.status_code = 429
        error = requests.HTTPError(response=response)
        with patch('app.weather.requests.get', side_effect=error) as get:
            first = weather.get_weather('france')
            second = weather.get_weather('france')
        self.assertEqual(first['status'], 'unavailable')
        self.assertEqual(first['error_code'], 'UPSTREAM_HTTP_429')
        self.assertEqual(second['error_code'], 'UPSTREAM_HTTP_429')
        self.assertTrue(first['forecast_url'].startswith('https://api.open-meteo.com/v1/forecast?'))
        self.assertNotIn('days', first)
        self.assertEqual(get.call_count, 1)

    def test_unknown_destination_does_not_create_a_forecast_url(self):
        self.assertIsNone(weather.forecast_url('unknown'))
        with patch('app.weather.requests.get') as get:
            self.assertNotIn('forecast_url', weather.get_weather('unknown'))
            get.assert_not_called()
