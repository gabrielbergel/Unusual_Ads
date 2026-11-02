from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import requests

from app.main import app
from app.news import load_news, parse_feed, update_news


def feed():
    return b'''<rss version="2.0"><channel><title>Fonte de teste</title>
    <item><title>Manchete antiga</title><link>https://agenciabrasil.ebc.com.br/internacional/noticia/2026-10/antiga</link><pubDate>Fri, 09 Oct 2026 10:00:00 -0300</pubDate></item>
    <item><title><![CDATA[<b>Manchete</b> recente]]></title><link>https://agenciabrasil.ebc.com.br/internacional/noticia/2026-10/recente</link><pubDate>Sat, 10 Oct 2026 10:00:00 -0300</pubDate></item>
    <item><title>Duplicada</title><link>https://agenciabrasil.ebc.com.br/internacional/noticia/2026-10/recente</link></item>
    <item><title>Link externo</title><link>https://example.com/noticia</link></item>
    </channel></rss>'''


class NewsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_headlines_deduplicated_sorted_and_html_removed(self):
        items = parse_feed(feed())
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "Manchete recente")
        self.assertEqual(items[0]["published_at"], "2026-10-10T13:00:00+00:00")
        self.assertNotIn("description", items[0])

    def test_unknown_date_is_null_not_collection_time(self):
        payload = feed().replace(b"Sat, 10 Oct 2026 10:00:00 -0300", b"invalid")
        self.assertIsNone(next(item for item in parse_feed(payload) if item["title"] == "Manchete recente")["published_at"])

    def test_invalid_or_unsafe_documents_rejected(self):
        for payload in [b"<html>error</html>", b"<rss><channel /></rss>",
                        b'<!DOCTYPE rss [<!ENTITY x "value">]><rss><channel /></rss>']:
            with self.assertRaises(ValueError):
                parse_feed(payload)

    def test_failed_update_keeps_previous_and_reports_failure(self):
        self.assertEqual(update_news(self.root, feed)["status"], "ok")
        path = self.root / "news/headlines.json"
        original = path.read_bytes()
        def fail():
            raise requests.Timeout()
        self.assertEqual(update_news(self.root, fail)["status"], "failed")
        self.assertEqual(path.read_bytes(), original)
        self.assertTrue(load_news(self.root)["last_update_failed"])
        self.assertEqual(update_news(self.root, feed)["status"], "ok")
        self.assertFalse(load_news(self.root)["last_update_failed"])

    def test_missing_or_corrupt_snapshot_is_explicit(self):
        self.assertEqual(load_news(self.root)["status"], "unavailable")
        (self.root / "news").mkdir()
        (self.root / "news/headlines.json").write_text("invalid json")
        self.assertEqual(load_news(self.root)["items"], [])

    def test_api_reads_snapshot_without_collecting_on_request(self):
        update_news(self.root, feed)
        with patch("app.main.load_news", lambda: load_news(self.root)), \
             patch("app.news.fetch_feed", side_effect=AssertionError("GET não deve coletar")):
            response = TestClient(app).get("/api/news")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["items"]), 2)


if __name__ == "__main__":
    unittest.main()
