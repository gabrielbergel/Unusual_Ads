from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from app.destinations import find_destination
from app.freshness import freshness, failed_since
from scripts.ingest_countries import ingest_countries
from scripts.refresh_data import refresh_data


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 11, 15, 0, tzinfo=timezone.utc)

    def test_boundary_is_24_hours_since_collection(self):
        before = self.now - timedelta(hours=24) + timedelta(seconds=1)
        boundary = self.now - timedelta(hours=24)
        self.assertEqual(freshness(before.isoformat(), self.now)["status"], "recent")
        self.assertEqual(freshness(boundary.isoformat(), self.now)["status"], "stale")

    def test_timezone_offsets_represent_same_instant(self):
        self.assertEqual(freshness("2026-10-11T12:00:00-03:00", self.now)["age_hours"], 0)
        self.assertEqual(freshness("2026-10-11T15:00:00Z", self.now)["age_hours"], 0)

    def test_unknown_dates_are_not_recent(self):
        for value in [None, "invalid", "2026-10-11", "2026-10-11T15:00:00", "2026-10-12T15:00:00Z"]:
            self.assertEqual(freshness(value, self.now)["status"], "unknown")

    def test_failures_compared_by_instant_not_string_order(self):
        self.assertTrue(failed_since({"attempted_at": "2026-10-11T12:01:00-03:00"}, "2026-10-11T15:00:00Z"))
        self.assertFalse(failed_since({"attempted_at": "2026-10-11T14:59:00Z"}, "2026-10-11T12:00:00-03:00"))


def country(slug, status="ok", collected_at="2026-10-11T15:00:00Z"):
    return {"country_slug": slug, "country": "Japan", "collection_status": status,
            "collected_at": collected_at, "pages": {}, "official_warnings": [], "errors": []}


def news_feed():
    return b'''<rss><channel><item><title>Manchete de teste</title>
    <link>https://agenciabrasil.ebc.com.br/internacional/noticia/2026-10/teste</link>
    <pubDate>Sun, 11 Oct 2026 12:00:00 -0300</pubDate></item></channel></rss>'''


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_country_failure_does_not_prevent_news_update(self):
        result = refresh_data(["japan"], self.root, lambda slug: country(slug, "partial"), news_feed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["news"]["status"], "ok")
        self.assertTrue((self.root / "news/headlines.json").exists())
        self.assertFalse((self.root / "fcdo/japan.json").exists())

    def test_joint_update_publishes_both_without_ai(self):
        result = refresh_data(["japan"], self.root, country, news_feed)
        self.assertTrue(result["ok"])
        self.assertTrue((self.root / "fcdo/japan.json").exists())
        self.assertTrue((self.root / "news/headlines.json").exists())

    def test_newer_complete_collection_clears_old_failure_warning(self):
        ingest_countries(["japan"], self.root, country)
        ingest_countries(["japan"], self.root, lambda slug: country(slug, "partial", "2026-10-11T15:01:00Z"))
        self.assertTrue(find_destination("japao", self.root)["last_update_failed"])
        ingest_countries(["japan"], self.root, lambda slug: country(slug, "ok", "2026-10-11T15:02:00Z"))
        self.assertFalse(find_destination("japao", self.root)["last_update_failed"])
        self.assertEqual(json.loads((self.root / "fcdo/japan.json").read_text())["collection_status"], "ok")


if __name__ == "__main__":
    unittest.main()
