import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from test_retrieval import country


class CountryChatTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_question_uses_only_server_selected_country(self):
        data = country()
        reply = {'status': 'no_results', 'country_slug': 'poland', 'claims': [], 'message': 'Sem trechos.'}
        with patch('app.main.find_destination', return_value=data), patch('app.main.answer_question', return_value=reply) as answer:
            response = self.client.post('/api/v1/destination/poland/chat', json={
                'question': '  Furtos nos trens?  ', 'top_k': 3, 'provider_consent': True,
                'country': 'france', 'chunks': [{'text': 'invented'}], 'history': []})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), reply)
            answer.assert_called_once_with(data, 'Furtos nos trens?', 3, conversation=[])

    def test_unknown_country_never_calls_ai(self):
        with patch('app.main.find_destination', return_value=None), patch('app.main.answer_question') as answer:
            response = self.client.post('/api/v1/destination/lebanon/chat', json={'question': 'furtos nos trens', 'provider_consent': True})
            self.assertEqual(response.status_code, 404)
            answer.assert_not_called()

    def test_requires_explicit_boolean_notice_and_bounded_question(self):
        invalid = [{'question': 'furtos'}, {'question': 'furtos', 'provider_consent': False},
                   {'question': 'furtos', 'provider_consent': 1}, {'question': 'furtos', 'provider_consent': 'true'},
                   {'question': ' ' * 4, 'provider_consent': True}, {'question': 'x' * 601, 'provider_consent': True},
                   {'question': 'furtos', 'provider_consent': True, 'top_k': 9}]
        with patch('app.main.answer_question') as answer:
            for body in invalid:
                with self.subTest(body=body):
                    self.assertEqual(self.client.post('/api/v1/destination/poland/chat', json=body).status_code, 422)
            answer.assert_not_called()


if __name__ == '__main__':
    unittest.main()
