import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.destinations import load_destinations, find_destination
from app.dataset_scope import load_scope, scoped_collection_countries
from scripts.ingest_countries import ingest_countries
from scripts.export_dataset import export_dataset
from scripts.refresh_data import refresh_data
from tests.test_ingest_countries import snapshot


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.root=Path(self.folder.name)
        ingest_countries(['japan','portugal','ukraine'],self.root,snapshot)
        self.foreign=(self.root/'fcdo/japan.json').read_bytes()
        self.scope={'region':'europe','countries':[
            {'slug':'portugal','name_pt':'Portugal','name_en':'Portugal','fcdo_slug':'portugal'},
            {'slug':'ukraine','name_pt':'Ucrânia','name_en':'Ukraine','fcdo_slug':'ukraine'},
            {'slug':'united-kingdom','name_pt':'Reino Unido','name_en':'United Kingdom','fcdo_slug':None}]}
        (self.root/'dataset_scope.json').write_text(json.dumps(self.scope))
    def tearDown(self): self.folder.cleanup()
    def test_only_available_scoped_snapshots_and_no_deletion(self):
        self.assertEqual({x['country_slug'] for x in load_destinations(self.root)}, {'portugal','ukraine'})
        self.assertIsNone(find_destination('Japan',self.root))
        self.assertIsNotNone(find_destination('Ucrânia',self.root))
        self.assertEqual((self.root/'fcdo/japan.json').read_bytes(),self.foreign)
        self.assertIsNone(find_destination('Reino Unido',self.root))
    def test_export_filters_and_does_not_fabricate_missing_reports(self):
        self.assertEqual(export_dataset(self.root)['count'],2)
        countries=json.loads((self.root/'countries_dataset.json').read_text())['countries']
        self.assertEqual({x['country_slug'] for x in countries},{'portugal','ukraine'})
    def test_scope_collection_excludes_source_exceptions(self):
        self.assertEqual(scoped_collection_countries(self.root),['portugal','ukraine'])
    def test_invalid_scope_does_not_fall_back_to_world(self):
        self.scope['countries'].append(self.scope['countries'][0])
        (self.root/'dataset_scope.json').write_text(json.dumps(self.scope))
        with self.assertRaises(ValueError):load_scope(self.root)
    def test_refresh_rejects_foreign_country_before_network(self):
        with self.assertRaises(ValueError):refresh_data(['japan'],self.root)
    def test_foreign_country_cannot_generate_summary(self):
        with patch('app.main.find_destination',lambda name:find_destination(name,self.root)), patch('app.main.summarize_report') as generate:
            response=TestClient(app).post('/api/v1/destination/Japan/summary')
            self.assertEqual(response.status_code,404);generate.assert_not_called()
    def test_legacy_samples_do_not_bypass_scope(self):
        (self.root/'final_dataset.json').write_text(json.dumps([{'country':'Japan'}]))
        self.assertEqual(len(load_destinations(self.root)),2)
