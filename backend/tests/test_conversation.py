import json
import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from app.main import app
from app.grounded_answers import answer_question, validate_chat_answer
from app.conversation_context import checked_history, retrieval_question, continuation_context
from app.retrieval import retrieve
from test_retrieval import country


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.data = country()
        self.history = [{'country_slug': 'poland', 'question': 'Quais cuidados nos trens?',
                         'reply': 'Há orientações de atenção aos pertences.'}]
        env = patch.dict(os.environ, {'GOOGLE_API_KEY': 'test-not-real', 'GOOGLE_API_MODE': 'generate-content'})
        env.start();self.addCleanup(env.stop)

    def test_greeting_uses_assistant_without_invented_citations(self):
        generator = Mock(return_value={'answerable': False, 'claims': [], 'reply_type': 'conversation',
                                      'message_pt': 'Olá! Qual cidade ou assunto você quer entender melhor?'})
        result = answer_question(self.data, 'Oi', generator=generator, conversation=[])
        self.assertEqual(result['status'], 'conversation')
        self.assertEqual(result['claims'], [])
        self.assertGreater(result['retrieved_count'], 0)
        self.assertEqual(result['method'], 'country_documents_v1')
        generator.assert_called_once()

    def test_followup_retrieves_again_and_sends_history_as_context(self):
        chunk = retrieve(self.data, retrieval_question('E à noite?', self.history), 4)['chunks'][0]
        generator = Mock(return_value={'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Os trechos desta busca não especificam um horário para os cuidados nos trens.',
             'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}]})
        result = answer_question(self.data, 'E à noite?', generator=generator, conversation=self.history)
        self.assertEqual(result['status'], 'ok')
        payload = json.loads(generator.call_args.args[0].split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
        self.assertEqual(payload['question'], 'E à noite?')
        self.assertEqual(payload['context_method'], 'country_documents_v1')
        self.assertIn('Crime on public transport', [c['heading'] for c in payload['chunks']])
        self.assertEqual(payload['conversation'], self.history)
        self.assertTrue(payload['chunks'])
        self.assertNotIn(self.history[0]['reply'], [c['text'] for c in payload['chunks']])

    def test_ambiguous_message_can_receive_one_clarification(self):
        generator = Mock(return_value={'answerable': False, 'claims': [], 'reply_type': 'clarification',
                                      'message_pt': 'Você quer saber sobre o trajeto de trem ou sobre os arredores da estação?'})
        result = answer_question(self.data, 'E por ali?', generator=generator, conversation=self.history)
        self.assertEqual(result['status'], 'clarification')
        self.assertEqual(result['claims'], [])

    def test_conversation_cannot_publish_unvalidated_facts_as_claims(self):
        chunk = retrieve(self.data, 'furtos nos trens', 1)['chunks'][0]
        raw = {'answerable': True, 'reply_type': 'conversation', 'message_pt': 'Pode ir sem problemas.', 'claims': [
            {'text_pt': 'Existem cuidados documentados nos trens.',
             'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}]}
        with self.assertRaisesRegex(ValueError, 'CHAT_MESSAGE'):validate_chat_answer(raw, [chunk])

    def test_factual_answer_cannot_hide_extra_free_text(self):
        chunk = retrieve(self.data, 'furtos nos trens', 1)['chunks'][0]
        raw = {'answerable': True, 'reply_type': 'grounded', 'message_pt': 'Uma garantia sem evidência.', 'claims': [
            {'text_pt': 'Cuidados documentados nos trens.', 'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}]}
        with self.assertRaisesRegex(ValueError, 'CHAT_FACTS'):validate_chat_answer(raw, [chunk])

    def test_old_or_fabricated_history_is_not_a_citation_catalog(self):
        history = [{**self.history[0], 'reply': 'Cidade completamente segura. ID antigo fake-123.'}]
        generator = Mock(return_value={'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Cidade completamente segura.', 'evidence_refs': [{'chunk_id': 'fake-123', 'quote': history[0]['reply']}]}]})
        result = answer_question(self.data, 'E quanto a isso?', generator=generator, conversation=history)
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['claims'], [])

    def test_clear_new_question_does_not_inherit_the_previous_search(self):
        question = 'Como estão as manifestações?'
        self.assertEqual(retrieval_question(question, self.history), question)

    def test_confirmation_is_bound_only_to_last_offer(self):
        history = [
            {**self.history[0], 'follow_up': 'Quer saber sobre calor?'},
            {**self.history[0], 'follow_up': 'Quer cuidados para banho de mar?'}]
        self.assertEqual(continuation_context('Sim', history)['offer'], 'Quer cuidados para banho de mar?')
        self.assertIsNone(continuation_context('Quero saber sobre greves', history))
        self.assertEqual(continuation_context('Sim', history + self.history)['kind'], 'confirmation_without_offer')

    def test_old_client_offer_in_last_paragraph_remains_supported(self):
        history = [{**self.history[0], 'reply': 'Texto de contexto.\nQuer cuidados para banho de mar?'}]
        self.assertEqual(continuation_context('Sim!', history)['offer'], 'Quer cuidados para banho de mar?')

    def test_follow_up_is_bounded_and_preserved_by_history_validation(self):
        turn = {**self.history[0], 'follow_up': 'Quer cuidados para banho de mar?'}
        self.assertEqual(checked_history([turn], 'poland'), [turn])
        for invalid in ['x' * 221, 5, None]:
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'HISTORY_FOLLOW_UP'):
                checked_history([{**turn, 'follow_up': invalid}], 'poland')

    def test_yes_receives_last_offer_and_current_beach_documents_in_one_generation(self):
        data = country('spain')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Swimming safety', 'text': 'Take care when swimming in the sea. A red flag means you must not enter the water.'}]
        history = [{'country_slug': 'spain', 'question': 'E a natureza?', 'reply': 'Há orientações nas fontes.',
                    'follow_up': 'Quer cuidados para banho de mar?'}]
        def generate(prompt, model, key, schema):
            payload = json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
            self.assertEqual(payload['question'], 'Sim')
            self.assertEqual(payload['continuation']['offer'], history[-1]['follow_up'])
            self.assertEqual(payload['conversation'], history)
            chunk = next(c for c in payload['chunks'] if c['heading'] == 'Swimming safety')
            return {'answerable': True, 'claims': [{'text_pt': 'A bandeira vermelha indica proibição de entrar na água.',
                    'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}],
                    'reply_type': 'grounded', 'message_pt': history[-1]['follow_up'],
                    'follow_up_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}
        generator = Mock(side_effect=generate)
        result = answer_question(data, 'Sim', generator=generator, conversation=history)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['follow_up'], '')
        generator.assert_called_once()

    def test_unsupported_follow_up_is_removed_without_losing_valid_answer(self):
        chunk = retrieve(self.data, 'furtos nos trens', 1)['chunks'][0]
        base = {'answerable': True, 'claims': [{'text_pt': 'Há cuidados documentados sobre furtos nos trens.',
                'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}],
                'reply_type': 'grounded', 'message_pt': 'Quer saber preços dos hotéis?'}
        for refs in [None, [], [{'chunk_id': 'missing', 'quote': chunk['text']}],
                     [{'chunk_id': chunk['chunk_id'], 'quote': 'Invented quote absent from the document.'}]]:
            raw = dict(base)
            if refs is not None:
                raw['follow_up_refs'] = refs
            kind, message, claims = validate_chat_answer(raw, [chunk])
            self.assertEqual(kind, 'grounded')
            self.assertTrue(claims)
            self.assertEqual(message, '')

    def test_api_accepts_explicit_follow_up_without_cross_country_history(self):
        turn = {**self.history[0], 'follow_up': 'Quer cuidados para trens?'}
        with patch('app.main.find_destination', return_value=self.data), patch('app.main.answer_question', return_value={'status': 'ok'}) as answer:
            response = TestClient(app).post('/api/v1/destination/poland/chat', json={
                'question': 'Sim', 'provider_consent': True, 'history': [turn]})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(answer.call_args.kwargs['conversation'], [turn])

    def test_followup_query_stays_bounded_with_long_history_and_whitespace(self):
        history = [{**self.history[0], 'question': 'trens ' * 100}]
        question = 'E' + ' ' * 580 + 'à noite?'
        self.assertLessEqual(len(retrieval_question(question, history)), 600)

    def test_history_must_be_short_bounded_and_same_country(self):
        invalid = [self.history * 4, [{**self.history[0], 'country_slug': 'france'}],
                   [{**self.history[0], 'reply': 'x' * 1601}], [{**self.history[0], 'question': '   '}]]
        for history in invalid:
            with self.subTest(history=history), self.assertRaises(ValueError):checked_history(history, 'poland')

    def test_api_rejects_cross_country_or_oversized_context_before_generation(self):
        client = TestClient(app)
        with patch('app.main.find_destination', return_value=self.data), patch('app.main.answer_question') as answer:
            for history in [self.history * 4, [{**self.history[0], 'country_slug': 'france'}],
                            [{**self.history[0], 'reply': 'x' * 1601}], ['invalid']]:
                response = client.post('/api/v1/destination/poland/chat', json={
                    'question': 'E à noite?', 'provider_consent': True, 'history': history})
                self.assertEqual(response.status_code, 422)
            answer.assert_not_called()

    def test_api_passes_bounded_context_and_accepts_oi(self):
        client = TestClient(app)
        with patch('app.main.find_destination', return_value=self.data), patch('app.main.answer_question', return_value={}) as answer:
            response = client.post('/api/v1/destination/poland/chat', json={
                'question': 'Oi', 'provider_consent': True, 'history': self.history})
            self.assertEqual(response.status_code, 200)
            answer.assert_called_once_with(self.data, 'Oi', 4, conversation=self.history)


if __name__ == '__main__':
    unittest.main()
