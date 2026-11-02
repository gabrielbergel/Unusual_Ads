import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from app.destinations import DISPLAY_NAMES, find_destination
from scripts.ingest_countries import DEFAULT_COUNTRIES, ingest_countries


def snapshot(slug, status="ok"):
    return {"country_slug": slug, "country": {"japan": "Japan", "brazil": "Brazil"}.get(slug, slug),
            "collection_status": status, "pages": {}, "official_warnings": [], "errors": []}


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_complete_snapshots_appear_with_portuguese_aliases(self):
        results = ingest_countries(["japan", "brazil"], self.root, snapshot)
        self.assertTrue(all(result["published"] for result in results))
        for query in ["Japão", "japao", "Japan"]:
            self.assertEqual(find_destination(query, self.root)["country_slug"], "japan")
        self.assertEqual(find_destination("Brasil", self.root)["country_slug"], "brazil")

    def test_expanded_catalog_has_30_unique_countries_with_portuguese_names(self):
        self.assertEqual(len(DEFAULT_COUNTRIES), 30)
        self.assertEqual(len(set(DEFAULT_COUNTRIES)), 30)
        ingest_countries(DEFAULT_COUNTRIES, self.root, snapshot)
        for slug in DEFAULT_COUNTRIES:
            self.assertIn(slug, DISPLAY_NAMES)
            with self.subTest(slug=slug):
                self.assertEqual(find_destination(DISPLAY_NAMES[slug], self.root)["country_slug"], slug)

    def test_usa_official_slug_and_common_aliases_resolve_to_same_report(self):
        ingest_countries(["usa"], self.root, snapshot)
        for query in ["usa", "EUA", "Estados Unidos", "United States",
                      "United States of America", "united-states"]:
            with self.subTest(query=query):
                self.assertEqual(find_destination(query, self.root)["country_slug"], "usa")

    def test_partial_attempt_preserves_exact_previous_file(self):
        ingest_countries(["japan"], self.root, snapshot)
        path = self.root / "fcdo/japan.json"
        original = path.read_bytes()
        result = ingest_countries(["japan"], self.root, lambda slug: snapshot(slug, "partial"))[0]
        self.assertFalse(result["published"])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(json.loads((self.root / "fcdo_attempts/japan.json").read_text())["collection_status"], "partial")

    def test_first_failed_country_is_not_published_and_batch_continues(self):
        def collector(slug):
            return snapshot(slug, "unavailable" if slug == "japan" else "ok")
        results = ingest_countries(["japan", "brazil"], self.root, collector)
        self.assertEqual([r["published"] for r in results], [False, True])
        self.assertIsNone(find_destination("Japan", self.root))
        self.assertIsNotNone(find_destination("Brasil", self.root))

    def test_duplicates_are_collected_only_once(self):
        collector = Mock(side_effect=snapshot)
        self.assertEqual(len(ingest_countries(["japan", "japan"], self.root, collector)), 1)
        collector.assert_called_once_with("japan")

    def test_all_slugs_validated_before_any_collection(self):
        collector = Mock()
        for countries in [[], ["japan", "../escape"], ["Japan"]]:
            with self.assertRaises(ValueError):
                ingest_countries(countries, self.root, collector)
        collector.assert_not_called()


if __name__ == "__main__":
    unittest.main()
