import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from app.report_summary import build_sources, build_evidence, generate_with_gemini, read_timeout_seconds, summarize_report, summary_requirements, validate_summary


def report():
    return {"country": "Lebanon", "country_slug": "lebanon", "collection_status": "ok",
        "source_dates": {"updated_at": "2026-08-10"}, "collected_at": "2026-10-11",
        "official_warnings": [{"text": "FCDO advises against all travel to parts of Lebanon.",
                               "source_url": "https://www.gov.uk/foreign-travel-advice/lebanon"}],
        "pages": {"warnings-and-insurance": {"url": "https://www.gov.uk/foreign-travel-advice/lebanon",
            "sections": [{"heading": "Areas", "source_url": "https://www.gov.uk/foreign-travel-advice/lebanon#areas",
                          "text": "FCDO advises against all travel to parts of Lebanon, excluding Route 51."}]}}}


def generated():
    fact = {"text_pt": "O órgão orienta evitar viagens a partes do Líbano.",
            "source_id": "warnings-and-insurance:0",
            "evidence_quote": "FCDO advises against all travel to parts of Lebanon"}
    return {"overview": fact.copy(), "key_points": [fact.copy()],
            "translated_warnings": [{"warning_index": 0,
                "text_pt": "O FCDO recomenda evitar todas as viagens a partes do Líbano."}]}


def http_response(status, retry_after=None):
    response = Mock(status_code=status, headers={} if retry_after is None else {"Retry-After": retry_after})
    if status >= 400:
        error_response = requests.Response(); error_response.status_code = status
        response.raise_for_status.side_effect = requests.HTTPError(response=error_response)
    else:
        response.json.return_value = {"status": "completed", "steps": [{"type": "model_output",
            "content": [{"type": "text", "text": json.dumps(generated())}]}]}
    return response


def mock_session(responses):
    session = Mock()
    session.post.side_effect = responses
    manager = Mock()
    manager.__enter__ = Mock(return_value=session)
    manager.__exit__ = Mock(return_value=False)
    return manager, session


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.cache = Path(self.folder.name)
        self.environment = patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=True)
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.folder.cleanup()

    def test_missing_key_does_not_call_provider(self):
        os.environ.pop("GOOGLE_API_KEY")
        provider = Mock()
        self.assertEqual(summarize_report(report(), self.cache, provider)["status"], "not_configured")
        provider.assert_not_called()

    def detailed_report_and_summary(self):
        data=report();value=generated()
        page=data['pages']['warnings-and-insurance']
        examples=[('Political situation','Avoid demonstrations because local protests can become violent.'),
                  ('Crime','Street robbery and pickpocketing are common in tourist areas.'),
                  ('Laws and customs','Do not photograph military installations without permission.'),
                  ('Road travel','Take care when travelling by road, particularly at night.'),
                  ('Earthquakes','Earthquakes may damage infrastructure and pose a risk to life.'),
                  ('Swimming and beaches','Children should always be supervised near swimming pools.'),
                  ('Travel insurance','Get appropriate insurance that covers all planned activities.')]
        for index,(heading,text) in enumerate(examples,1):
            page['sections'].append({'heading':heading,'text':text,'source_url':page['url']})
            value['key_points'].append({'text_pt':'Informação em português fundamentada no trecho: '+heading,
                'source_id':f'warnings-and-insurance:{index}','evidence_quote':text})
        return data,value

    def test_detailed_summary_accepts_more_than_six_points_and_covers_available_topics(self):
        data,value=self.detailed_report_and_summary()
        checked=validate_summary(value,build_sources(data),data['official_warnings'])
        self.assertEqual(len(checked['key_points']),8)
        self.assertEqual(len(summary_requirements(build_sources(data))['required_topics']),7)

    def test_detailed_summary_omitting_an_existing_topic_is_rejected(self):
        data,value=self.detailed_report_and_summary()
        value['key_points']=[p for p in value['key_points'] if p.get('source_id')!='warnings-and-insurance:5']
        with self.assertRaisesRegex(ValueError,'TOPIC_COVERAGE'):
            validate_summary(value,build_sources(data),data['official_warnings'])

    def test_secondary_topic_omission_does_not_reject_supported_summary(self):
        data,value=self.detailed_report_and_summary()
        value['key_points']=[p for p in value['key_points'] if p.get('source_id')!='warnings-and-insurance:7']
        checked=validate_summary(value,build_sources(data),data['official_warnings'])
        self.assertEqual(len(checked['key_points']),7)

    def test_core_topic_evidence_under_generic_heading_is_recognized(self):
        data,value=self.detailed_report_and_summary()
        page=data['pages']['warnings-and-insurance']
        page['sections'].append({'heading':'Official advisory','text':'Earthquakes may damage infrastructure and pose a risk to life.', 'source_url':page['url']})
        for point in value['key_points']:
            if point.get('source_id')=='warnings-and-insurance:5':
                point['source_id']='warnings-and-insurance:8'
        validate_summary(value,build_sources(data),data['official_warnings'])

    def test_long_documents_require_more_points_but_short_documents_do_not(self):
        data=report()
        self.assertEqual(summary_requirements(build_sources(data))['minimum_points'],1)
        page=data['pages']['warnings-and-insurance']
        for index in range(60):
            page['sections'].append({'heading':f'Official context {index}',
                'text':'This official document contains substantive information on local conditions. '+('Additional reliable source context. '*4)})
        self.assertEqual(summary_requirements(build_sources(data))['minimum_points'],12)
        result=summarize_report(data,self.cache,lambda *args:generated())
        self.assertEqual(result['error_code'],'SUMMARY_TOO_SHORT')
        self.assertEqual(list(self.cache.glob('*.json')),[])

    def test_prompt_includes_coverage_requirements_and_complete_source_text(self):
        data,value=self.detailed_report_and_summary()
        provider=Mock(return_value=value)
        self.assertEqual(summarize_report(data,self.cache,provider)['status'],'ok')
        prompt=provider.call_args.args[0]
        self.assertIn('REQUISITOS DE COBERTURA',prompt)
        self.assertIn('maximum_points',prompt)
        self.assertIn('24',prompt)
        for section in data['pages']['warnings-and-insurance']['sections']:
            self.assertIn(section['text'],prompt)

    def test_generate_content_preserves_structured_schema_and_key_header(self):
        response = Mock(status_code=200)
        response.json.return_value = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(generated())}]}}]}
        session = Mock(); session.post.return_value = response
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        with patch.dict(os.environ, {"GOOGLE_API_MODE": "generate-content"}), \
             patch("app.report_summary.requests.Session", return_value=manager):
            self.assertEqual(generate_with_gemini("prompt", "gemini-3.6-flash", "test-key"), generated())
        args, kwargs = session.post.call_args
        self.assertTrue(args[0].endswith("/models/gemini-3.6-flash:generateContent"))
        self.assertNotIn("test-key", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "test-key")
        self.assertEqual(kwargs["json"]["contents"][0]["parts"][0]["text"], "prompt")
        config = kwargs["json"]["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertEqual(set(config["responseJsonSchema"]["required"]), {"overview", "key_points", "translated_warnings"})
        self.assertEqual(kwargs["timeout"], (10, 120))

    def test_generate_content_rejects_truncated_json_even_if_parseable(self):
        response = Mock(status_code=200)
        response.json.return_value = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": json.dumps(generated())}]}}]}
        session = Mock(); session.post.return_value = response
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        with patch.dict(os.environ, {"GOOGLE_API_MODE": "generate-content"}), \
             patch("app.report_summary.requests.Session", return_value=manager):
            result = summarize_report(report(), self.cache)
        self.assertEqual(result["error_code"], "GENERATION_INCOMPLETE")
        self.assertEqual(list(self.cache.glob("*.json")), [])

    def test_api_mode_changes_cache_and_invalid_mode_does_not_call_provider(self):
        provider = Mock(return_value=generated())
        summarize_report(report(), self.cache, provider)
        with patch.dict(os.environ, {"GOOGLE_API_MODE": "generate-content"}):
            result = summarize_report(report(), self.cache, provider)
            self.assertFalse(result["cached"])
            self.assertEqual(provider.call_count, 2)
            self.assertTrue(summarize_report(report(), self.cache, provider)["cached"])
        with patch.dict(os.environ, {"GOOGLE_API_MODE": "invalid"}):
            result = summarize_report(report(), self.cache, provider)
            self.assertEqual(result["error_code"], "API_MODE_INVALID")
            self.assertEqual(provider.call_count, 2)

    def test_evidence_id_uses_server_original_quote_and_url(self):
        data = report()
        sources = build_sources(data)
        evidence = build_evidence(sources)
        evidence_id = next(iter(evidence))
        value = generated()
        value["overview"] = {"text_pt": "O órgão orienta evitar viagens a partes do Líbano.", "evidence_id": evidence_id}
        value["key_points"] = [value["overview"].copy()]
        checked = validate_summary(value, sources, data["official_warnings"])
        self.assertEqual(checked["overview"]["evidence_quote"], evidence[evidence_id]["quote"])
        self.assertEqual(checked["overview"]["source_url"], sources[evidence[evidence_id]["source_id"]]["url"])

    def test_invalid_evidence_id_has_safe_diagnostic_and_is_not_cached(self):
        value = generated()
        value["overview"] = {"text_pt": "Texto com referência incorreta.", "evidence_id": "invented"}
        result = summarize_report(report(), self.cache, lambda *args: value)
        self.assertEqual(result["error_code"], "EVIDENCE_REFERENCE")
        self.assertEqual(len(result["reference"]), 8)
        self.assertEqual(list(self.cache.glob("*.json")), [])

    def test_long_evidence_fragments_remain_exact_source_substrings(self):
        source = {"test:0": {"text": ("A sentence with many words that remains literal. " * 70)}}
        evidence = build_evidence(source)
        self.assertTrue(evidence)
        for item in evidence.values():
            self.assertLessEqual(len(item["quote"]), 800)
            self.assertIn(item["quote"], source["test:0"]["text"])

    def test_timeout_is_explicit_without_automatic_retry(self):
        provider = Mock(side_effect=requests.ReadTimeout("contains test-key"))
        result = summarize_report(report(), self.cache, provider)
        self.assertEqual(result["error_code"], "TIMEOUT")
        self.assertEqual(result["retry_after_seconds"], 10)
        self.assertNotIn("test-key", json.dumps(result))
        provider.assert_called_once()

    def test_provider_unavailable_is_distinct_from_invalid_response(self):
        response = requests.Response(); response.status_code = 503
        result = summarize_report(report(), self.cache, Mock(side_effect=requests.HTTPError(response=response)))
        self.assertEqual(result["error_code"], "PROVIDER_UNAVAILABLE")
        self.assertEqual(result["http_status"], 503)
        self.assertTrue(result["automatic_retry"])

    def test_provider_unavailable_preserves_long_retry_after_for_manual_retry(self):
        response = requests.Response()
        response.status_code = 503
        response.headers["Retry-After"] = "60"
        provider = Mock(side_effect=requests.HTTPError(response=response))
        result = summarize_report(report(), self.cache, provider)
        self.assertEqual(result["retry_after_seconds"], 60)
        self.assertFalse(result["automatic_retry"])

    def test_partial_collection_is_not_sent(self):
        data = report(); data["collection_status"] = "partial"
        provider = Mock()
        self.assertEqual(summarize_report(data, self.cache, provider)["status"], "unavailable")
        provider.assert_not_called()

    def test_nonexistent_evidence_is_rejected(self):
        value = generated(); value["overview"]["evidence_quote"] = "A statement not present in any official source."
        with self.assertRaises(ValueError):
            validate_summary(value, build_sources(report()), report()["official_warnings"])

    def test_unknown_source_is_rejected(self):
        value = generated(); value["overview"]["source_id"] = "invented:0"
        with self.assertRaises(ValueError):
            validate_summary(value, build_sources(report()), report()["official_warnings"])

    def test_missing_warning_translation_is_rejected(self):
        value = generated(); value["translated_warnings"] = []
        self.assertEqual(summarize_report(report(), self.cache, lambda *args: value)["status"], "invalid_response")

    def test_valid_result_keeps_original_and_assigned_source_url(self):
        result = summarize_report(report(), self.cache, lambda *args: generated())
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["content"]["translated_warnings"][0]["original_text"], report()["official_warnings"][0]["text"])
        self.assertTrue(result["content"]["overview"]["source_url"].endswith("#areas"))
        self.assertNotIn("risk_score", result)

    def test_cache_avoids_repeat_calls_and_does_not_store_key(self):
        provider = Mock(return_value=generated())
        first = summarize_report(report(), self.cache, provider)
        second = summarize_report(report(), self.cache, provider)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(provider.call_count, 1)
        self.assertNotIn("test-key", next(self.cache.glob("*.json")).read_text())

    def test_collection_time_only_does_not_invalidate_but_source_update_does(self):
        provider = Mock(return_value=generated())
        data = report(); summarize_report(data, self.cache, provider)
        data["collected_at"] = "2026-10-12"
        self.assertTrue(summarize_report(data, self.cache, provider)["cached"])
        data["source_dates"]["updated_at"] = "2026-10-12"
        self.assertFalse(summarize_report(data, self.cache, provider)["cached"])
        self.assertEqual(provider.call_count, 2)

    def test_corrupt_cache_is_not_displayed(self):
        provider = Mock(return_value=generated())
        summarize_report(report(), self.cache, provider)
        next(self.cache.glob("*.json")).write_text("not json")
        self.assertEqual(summarize_report(report(), self.cache, provider)["status"], "ok")
        self.assertEqual(provider.call_count, 2)

    def test_new_fcdo_current_date_reuses_cache_until_the_document_changes(self):
        provider = Mock(return_value=generated())
        data = report()
        data["source_dates"] = {"uk": {"updated_at": "2026-08-10", "still_current_at": "2026-11-06"}}
        self.assertFalse(summarize_report(data, self.cache, provider)["cached"])
        data["source_dates"]["uk"]["still_current_at"] = "2026-11-07"
        self.assertTrue(summarize_report(data, self.cache, provider)["cached"])
        data["pages"]["warnings-and-insurance"]["sections"][0]["text"] += " Check the current route restrictions."
        self.assertFalse(summarize_report(data, self.cache, provider)["cached"])
        self.assertEqual(provider.call_count, 2)

    def test_quota_error_is_explicit_and_not_cached(self):
        response = requests.Response(); response.status_code = 429
        provider = Mock(side_effect=requests.HTTPError(response=response))
        result = summarize_report(report(), self.cache, provider)
        self.assertEqual(result["status"], "provider_error")
        self.assertIn("Limite gratuito", result["message"])
        self.assertEqual(list(self.cache.glob("*.json")), [])

    def test_rest_uses_header_and_structured_output(self):
        response = Mock()
        response.json.return_value = {"status": "completed", "steps": [{"type": "model_output",
            "content": [{"type": "text", "text": json.dumps(generated())}]}]}
        session = Mock(); session.post.return_value = response
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        with patch("app.report_summary.requests.Session", return_value=manager):
            self.assertEqual(generate_with_gemini("prompt", "gemini-3.8-flash", "test-key"), generated())
        args, kwargs = session.post.call_args
        self.assertNotIn("test-key", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "test-key")
        self.assertFalse(kwargs["json"]["store"])
        self.assertEqual(kwargs["json"]["response_format"]["mime_type"], "application/json")
        self.assertEqual(kwargs["timeout"], (10, 120))
        self.assertEqual(kwargs["json"]["generation_config"], {"thinking_level": "low"})
        session.post.assert_called_once()

    def test_timeout_configuration_is_bounded_and_invalid_values_use_default(self):
        for value, expected in [("180", 180), ("30", 30), ("300", 300),
                                ("", 120), ("abc", 120), ("0", 120),
                                ("-1", 120), ("301", 120), ("1.5", 120)]:
            with self.subTest(value=value), patch.dict(os.environ, {"GOOGLE_TIMEOUT_SECONDS": value}):
                self.assertEqual(read_timeout_seconds(), expected)

    def test_custom_timeout_reaches_http_client_and_other_model_keeps_defaults(self):
        response = Mock()
        response.json.return_value = {"status": "completed", "steps": [{"type": "model_output",
            "content": [{"type": "text", "text": json.dumps(generated())}]}]}
        session = Mock(); session.post.return_value = response
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        with patch("app.report_summary.requests.Session", return_value=manager), \
             patch.dict(os.environ, {"GOOGLE_TIMEOUT_SECONDS": "180"}):
            generate_with_gemini("prompt", "other-model", "test-key")
        self.assertEqual(session.post.call_args.kwargs["timeout"], (10, 180))
        self.assertNotIn("generation_config", session.post.call_args.kwargs["json"])

    def test_503_then_success_retries_once_with_same_payload_and_saves_cache(self):
        first = http_response(503)
        manager, session = mock_session([first, http_response(200)])
        with patch("app.report_summary.requests.Session", return_value=manager), \
             patch("app.report_summary.time.sleep") as sleep, \
             patch("app.report_summary.random.uniform", return_value=0.5):
            result = summarize_report(report(), self.cache)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(session.post.call_count, 2)
        self.assertEqual(session.post.call_args_list[0], session.post.call_args_list[1])
        first.close.assert_called_once()
        sleep.assert_called_once_with(2.5)
        self.assertEqual(len(list(self.cache.glob("*.json"))), 1)

    def test_persistent_503_stops_after_two_requests_and_does_not_cache_failure(self):
        manager, session = mock_session([http_response(503), http_response(503)])
        with patch("app.report_summary.requests.Session", return_value=manager), \
             patch("app.report_summary.time.sleep") as sleep:
            result = summarize_report(report(), self.cache)
        self.assertEqual(result["error_code"], "PROVIDER_UNAVAILABLE")
        self.assertEqual(session.post.call_count, 2)
        sleep.assert_called_once()
        self.assertEqual(list(self.cache.glob("*.json")), [])

    def test_other_http_errors_are_not_retried(self):
        for status in [400, 401, 403, 404, 429, 500, 502, 504]:
            with self.subTest(status=status):
                manager, session = mock_session([http_response(status)])
                with patch("app.report_summary.requests.Session", return_value=manager), \
                     patch("app.report_summary.time.sleep") as sleep:
                    result = summarize_report(report(), self.cache)
                self.assertEqual(result["status"], "provider_error")
                session.post.assert_called_once()
                sleep.assert_not_called()

    def test_timeout_or_network_error_is_not_retried_by_http_client(self):
        for error in [requests.ReadTimeout(), requests.ConnectTimeout(), requests.ConnectionError()]:
            with self.subTest(error=type(error).__name__):
                manager, session = mock_session([error])
                with patch("app.report_summary.requests.Session", return_value=manager), \
                     patch("app.report_summary.time.sleep") as sleep:
                    result = summarize_report(report(), self.cache)
                self.assertEqual(result["error_code"], "TIMEOUT" if isinstance(error, requests.Timeout) else "NETWORK")
                session.post.assert_called_once()
                sleep.assert_not_called()

    def test_timeout_on_second_attempt_stops_without_third_request(self):
        manager, session = mock_session([http_response(503), requests.ReadTimeout()])
        with patch("app.report_summary.requests.Session", return_value=manager), \
             patch("app.report_summary.time.sleep") as sleep:
            result = summarize_report(report(), self.cache)
        self.assertEqual(result["error_code"], "TIMEOUT")
        self.assertEqual(session.post.call_count, 2)
        sleep.assert_called_once()
        self.assertEqual(list(self.cache.glob("*.json")), [])

    def test_retry_after_is_respected_or_deferred_to_manual_retry(self):
        for header, calls in [("7", 2), ("60", 1), ("-1", 1), ("invalid", 1)]:
            with self.subTest(header=header):
                manager, session = mock_session([http_response(503, header), http_response(503)])
                with patch("app.report_summary.requests.Session", return_value=manager), \
                     patch("app.report_summary.time.sleep") as sleep:
                    result = summarize_report(report(), self.cache)
                self.assertEqual(result["error_code"], "PROVIDER_UNAVAILABLE")
                self.assertEqual(session.post.call_count, calls)
                if calls == 2:
                    sleep.assert_called_once_with(7)
                else:
                    sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
