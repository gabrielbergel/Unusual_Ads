import json
from pathlib import Path
import tempfile
import unittest

import requests

from app.fcdo_collector import CollectionError, collect_country, parse_page
from scripts.ingest_safety import save_snapshot

ROOT = "https://www.gov.uk/foreign-travel-advice/lebanon"


def fixture(country="Lebanon", dates=True, warning=True, regional=True):
    metadata = '''<script type="application/ld+json">{"@type":"Article",
        "datePublished":"2013-02-22T00:00:00+00:00",
        "dateModified":"2026-08-10T14:51:12+01:00"}</script>
        <dl class="gem-c-metadata"><dt>Still current at:</dt><dd>11 October 2026</dd>
        <dt>Updated:</dt><dd>10 August 2026</dd></dl>''' if dates else ""
    alerts = '''<div class="gem-c-warning-text"><strong class="govuk-warning-text__text">
        <span class="govuk-visually-hidden">Warning</span>
        FCDO advises against all travel to parts of Lebanon.</strong></div>''' if warning else ""
    links = f'<a href="{ROOT}/regional-risks">Regional risks</a>' if regional else ""
    return f'''<html><head></head><body><nav>MENU NÃO EDITORIAL</nav>
        <main><h1>{country}</h1><h1>Warnings and insurance</h1>{metadata}
        <div class="gem-c-govspeak">{alerts}</div>
        <div class="gem-c-govspeak"><p>Introdução oficial.</p>
        <h2 id="regions">Areas where FCDO advises against travel</h2>
        <h3 id="beirut">Areas in Beirut</h3><p>Advice excluding Route 51.</p>
        <ul><li>Área A</li><li>Área B</li></ul>
        <h2 id="crime">Crime</h2><p>{'Texto completo. ' * 150}</p></div>
        <a href="{ROOT}/safety-and-security">Safety and security</a>{links}</main>
        <footer>RODAPÉ NÃO EDITORIAL</footer></body></html>'''


class CollectorTests(unittest.TestCase):
    def test_all_blocks_full_text_regions_and_dates(self):
        page = parse_page(fixture(), ROOT)
        self.assertGreater(len(page["text"]), 1000)
        self.assertIn("Área B", page["text"])
        self.assertIn("excluding Route 51", page["text"])
        self.assertNotIn("MENU NÃO EDITORIAL", page["text"])
        self.assertNotIn("RODAPÉ NÃO EDITORIAL", page["text"])
        self.assertEqual(page["source_dates"]["still_current_at"], "2026-10-11")
        self.assertEqual(page["source_dates"]["updated_at"], "2026-08-10T14:51:12+01:00")
        region = next(s for s in page["sections"] if s["heading"] == "Areas in Beirut")
        self.assertEqual(region["parent_heading"], "Areas where FCDO advises against travel")
        self.assertTrue(region["source_url"].endswith("#beirut"))
        self.assertEqual(page["warnings"][0]["text"], "FCDO advises against all travel to parts of Lebanon.")

    def test_missing_dates_are_null_not_collection_date(self):
        page = parse_page(fixture(dates=False), ROOT)
        self.assertTrue(all(date is None for date in page["source_dates"].values()))

    def test_missing_body_is_failure(self):
        with self.assertRaises(CollectionError):
            parse_page('<main><h1>Lebanon</h1><div class="gem-c-govspeak"></div></main>', ROOT)

    def test_http_error_is_unavailable(self):
        def fetch(url):
            raise requests.HTTPError("503")
        result = collect_country("lebanon", fetch)
        self.assertEqual(result["collection_status"], "unavailable")
        self.assertEqual(result["pages"], {})
        self.assertEqual(result["official_warnings"], [])
        self.assertEqual(len(result["errors"]), 1)

    def test_partial_keeps_valid_page_and_records_failed_section(self):
        def fetch(url):
            if url.endswith("/safety-and-security"):
                raise requests.Timeout()
            return fixture()
        result = collect_country("lebanon", fetch)
        self.assertEqual(result["collection_status"], "partial")
        self.assertEqual(len(result["pages"]), 2)
        self.assertEqual(result["errors"][0]["page"], "safety-and-security")

    def test_country_mismatch_is_not_merged(self):
        result = collect_country("lebanon", lambda url: fixture(
            country="Lebanon" if url == ROOT else "Other country"))
        self.assertEqual(result["collection_status"], "partial")
        self.assertEqual(len(result["pages"]), 1)

    def test_no_warning_does_not_create_safe_score(self):
        result = collect_country("lebanon", lambda url: fixture(warning=False, regional=False))
        self.assertEqual(result["official_warnings"], [])
        self.assertNotIn("risk_score", result)
        self.assertEqual(result["regional_page_status"], "not_listed")

    def test_slug_is_not_a_url_or_path(self):
        for slug in ["../lebanon", "https://example.org", "lebanon/health", ""]:
            with self.assertRaises(ValueError):
                collect_country(slug)

    def test_output_does_not_modify_other_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            original = root / "final_dataset.json"
            original.write_text('[{"country":"Original"}]')
            result = collect_country("lebanon", lambda url: fixture())
            output = root / "fcdo/lebanon.json"
            save_snapshot(result, output)
            self.assertEqual(json.loads(output.read_text())["collection_status"], "ok")
            self.assertEqual(json.loads(original.read_text()), [{"country": "Original"}])
            self.assertEqual(list(output.parent.glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
