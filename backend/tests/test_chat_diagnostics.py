import contextlib
import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from app.main import app
from app.chat_diagnostics import chat_info
from scripts.diagnose_chat import collect_local, probe, check_server, redact
from test_retrieval import country


class ChatDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.country = country('andorra')
        self.country['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Alcohol laws', 'text': 'It is illegal to drink alcohol in the street.'},
            {'heading': 'Road travel', 'text': 'You must carry snow chains during the winter season in Andorra.'}]
        env = patch.dict(os.environ, {'GOOGLE_API_KEY': 'test-secret', 'GOOGLE_MODEL': 'test-model', 'GOOGLE_API_MODE': 'generate-content'})
        env.start();self.addCleanup(env.stop)
        with patch('app.destinations.find_destination', return_value=self.country):
            self.local = collect_local('andorra', 'Posso beber na rua?')

    def test_local_inspection_proves_expected_text_is_in_serialized_prompt(self):
        self.assertTrue(all(c['present_in_prompt'] for c in self.local['checks']))
        self.assertEqual(self.local['info']['method'], 'country_documents_v1')
        self.assertIn('illegal to drink alcohol', self.local['prompt'])

    def test_fingerprint_is_stable_and_changes_with_documents(self):
        first = chat_info(self.country)
        self.assertEqual(first, chat_info(self.country))
        self.country['official_report']['pages']['safety-and-security']['sections'][0]['text'] += ' Added original text.'
        self.assertNotEqual(first['source_fingerprint'], chat_info(self.country)['source_fingerprint'])

    def test_diagnostic_endpoint_is_read_only_and_has_no_local_paths_or_keys(self):
        with patch('app.main.find_destination', return_value=self.country), patch('requests.get') as get, patch('requests.Session.post') as post:
            response = TestClient(app).get('/api/v1/destination/andorra/chat-info')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.local['info'])
        self.assertNotIn('test-secret', response.text)
        self.assertNotIn('backend_dir', response.text)
        get.assert_not_called();post.assert_not_called()

    def test_probe_stops_after_failed_literal_reading(self):
        generator = Mock(return_value={'found': False, 'quote': '', 'answer_pt': 'Não há informação.'})
        with contextlib.redirect_stdout(io.StringIO()):
            status = probe(self.local, 'Posso beber na rua?', 'test-model', 'test-secret', generator)
        self.assertEqual(status, 1)
        generator.assert_called_once()

    def test_actual_chat_call_is_captured_without_history_and_can_expose_abstention(self):
        source = self.local['sample']['text']
        generator = Mock(side_effect=[{'found': True, 'quote': source, 'answer_pt': 'É proibido beber na rua.'},
                                      {'answerable': False, 'claims': [], 'reply_type': 'unavailable',
                                       'message_pt': 'Não há informação suficiente.'}])
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            status = probe(self.local, 'Posso beber na rua?', 'test-model', 'test-secret', generator)
        self.assertEqual(status, 1)
        self.assertEqual(generator.call_count, 2)
        prompt = generator.call_args.args[0]
        payload = json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
        self.assertEqual(payload['conversation'], [])
        self.assertIn('"expected_source_in_prompt": true', stream.getvalue())
        self.assertIn('insufficient_evidence', stream.getvalue())
        self.assertNotIn('test-secret', stream.getvalue())

    def test_server_comparison_detects_different_process_data(self):
        response = Mock(status_code=200)
        response.json.return_value = self.local['info'].copy()
        with patch('requests.get', return_value=response):
            self.assertEqual(check_server(self.local)['status'], 'MATCH')
            response.json.return_value['chunks'] += 1
            self.assertEqual(check_server(self.local)['status'], 'DIFFERENT_BUILD_OR_DATA')

    def test_known_secret_is_redacted_recursively(self):
        self.assertEqual(redact({'message': ['prefix test-secret suffix']}, 'test-secret'),
                         {'message': ['prefix [chave omitida] suffix']})


if __name__ == '__main__':
    unittest.main()
