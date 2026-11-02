import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.destinations import find_destination, load_destinations
from app.main import app


class DestinationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "fcdo").mkdir()
        (self.root / "final_dataset.json").write_text(json.dumps([
            {"country": "Albania", "daily_cost_usd": 45, "tier": "Cheap"},
            {"country": "Lebanon", "daily_cost_usd": 50, "tier": "Cheap"}
        ]))
        self.report = {"country": "Lebanon", "country_slug": "lebanon", "collection_status": "ok",
                       "official_warnings": [{"text": "Aviso oficial regional", "source_url": "https://www.gov.uk/foreign-travel-advice/lebanon"}],
                       "source_dates": {"updated_at": "2026-08-10"}, "pages": {}, "errors": []}
        (self.root / "fcdo/lebanon.json").write_text(json.dumps(self.report))

    def tearDown(self):
        self.folder.cleanup()

    def test_snapshot_is_deduplicated_and_aliases_work(self):
        self.assertEqual(len(load_destinations(self.root)), 2)
        for query in ["Líbano", "libano", "Lebanon", "lebanon", " LÍBANO "]:
            item = find_destination(query, self.root)
            self.assertEqual(item["display_name"], "Líbano")
            self.assertEqual(item["official_report"], self.report)

    def test_daily_cost_is_not_housing_price(self):
        item = find_destination("Lebanon", self.root)
        self.assertEqual(item["daily_cost_usd"], 50)
        self.assertEqual(item["housing"], {"status": "unavailable", "price": None})

    def test_snapshot_without_costs_keeps_country(self):
        (self.root / "final_dataset.json").unlink()
        item = find_destination("libano", self.root)
        self.assertIsNone(item["daily_cost_usd"])
        self.assertEqual(item["country"], "Lebanon")

    def test_partial_or_unavailable_status_is_preserved(self):
        for status in ["partial", "unavailable"]:
            report = {**self.report, "collection_status": status}
            (self.root / "fcdo/lebanon.json").write_text(json.dumps(report))
            self.assertEqual(find_destination("libano", self.root)["official_report"]["collection_status"], status)

    def test_routes_return_official_data_without_calling_ai(self):
        with patch("app.main.load_destinations", lambda: load_destinations(self.root)), \
             patch("app.main.find_destination", lambda query: find_destination(query, self.root)), \
             patch("app.main.analisar_risco_com_ia", side_effect=AssertionError("IA não deve ser chamada")):
            client = TestClient(app)
            response = client.get("/api/destinations")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[0]["display_name"], "Líbano")
            response = client.get("/api/v1/destination/Líbano")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["official_report"], self.report)
            self.assertEqual(client.get("/api/v1/destination/Unknown").status_code, 404)


if __name__ == "__main__":
    unittest.main()
