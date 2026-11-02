import json
from pathlib import Path
import tempfile
import unittest

from scripts.export_dataset import export_dataset


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "fcdo").mkdir()
        (self.root / "final_dataset.json").write_text(json.dumps([
            {"country": "Albania", "risk_score": 99, "daily_cost_usd": 45},
            {"country": "Afghanistan", "daily_cost_usd": 25}]))

    def tearDown(self):
        self.folder.cleanup()

    def test_official_snapshot_supersedes_legacy_without_exporting_scores_or_costs(self):
        report = {"country": "Albania", "country_slug": "albania", "collection_status": "ok",
                  "collected_at": "2026-10-11T15:00:00Z", "official_warnings": [], "pages": {}}
        (self.root / "fcdo/albania.json").write_text(json.dumps(report))
        result = export_dataset(self.root)
        value = json.loads((self.root / "countries_dataset.json").read_text())
        self.assertEqual(result["count"], 1)
        self.assertEqual(value["countries"][0]["display_name"], "Albânia")
        self.assertEqual(value["countries"][0]["official_report"], report)
        self.assertNotIn('risk_score',json.dumps(value))
        self.assertNotIn('daily_cost_usd',json.dumps(value))
        self.assertEqual(value["excluded_records"], 1)

    def test_partial_snapshot_is_excluded(self):
        report = {"country": "Albania", "country_slug": "albania", "collection_status": "partial", "pages": {}}
        (self.root / "fcdo/albania.json").write_text(json.dumps(report))
        self.assertEqual(export_dataset(self.root)["count"], 0)

    def test_export_keeps_source_collection_date_distinct_from_export_time(self):
        report = {"country": "Albania", "country_slug": "albania", "collection_status": "ok",
                  "collected_at": "2020-01-01T00:00:00Z", "pages": {}}
        (self.root / "fcdo/albania.json").write_text(json.dumps(report))
        export_dataset(self.root)
        value = json.loads((self.root / "countries_dataset.json").read_text())
        self.assertEqual(value["countries"][0]["official_report"]["collected_at"], report["collected_at"])
        self.assertNotEqual(value["exported_at"], report["collected_at"])


if __name__ == "__main__":
    unittest.main()
