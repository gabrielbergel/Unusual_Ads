import json
import os
import unittest
from unittest.mock import Mock, patch

from app.country_context import country_context
from app.grounded_answers import answer_question, validate_chat_answer
from test_retrieval import country


class CountryDocumentTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'GOOGLE_API_KEY': 'test-not-real', 'GOOGLE_API_MODE': 'generate-content'})
        env.start();self.addCleanup(env.stop)

    def response(self, chunks, heading, text, follow_up=''):
        chunk = next(c for c in chunks if c['heading'] == heading)
        return {'answerable': True, 'reply_type': 'grounded', 'message_pt': follow_up,
                'follow_up_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}] if follow_up else [],
                'claims': [{'text_pt': text, 'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}]}

    def test_nature_question_sees_both_earthquakes_and_fires_without_keyword_match(self):
        data = country('cyprus')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Earthquakes', 'text': 'Cyprus experiences earthquakes and tremors. Follow the advice given by local authorities.'},
            {'heading': 'Wildfires', 'text': 'There is a high risk of wildfires during the summer season from April to October.'}]
        def generate(prompt, model, key, schema):
            payload = json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
            self.assertEqual({c['heading'] for c in payload['chunks']}, {'Earthquakes', 'Wildfires'})
            self.assertEqual(payload['context_method'], 'country_documents_v1')
            return {'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
                {'text_pt': 'Os documentos mencionam tremores e risco sazonal de incêndios.',
                 'evidence_refs': [{'chunk_id': c['chunk_id'], 'quote': c['text']} for c in payload['chunks']]}]}
        with patch('app.grounded_answers.retrieve', side_effect=AssertionError('Chat must not use lexical retrieval')):
            result = answer_question(data, 'Algo relacionado à natureza?', generator=generate, conversation=[])
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['cited_count'], 2)

    def test_street_alcohol_rule_is_present_for_direct_question(self):
        data = country('andorra')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Alcohol laws', 'text': 'It is illegal to drink alcohol in the street.'}]
        context = country_context(data, 'Posso beber na rua?')
        generator = Mock(return_value=self.response(context['chunks'], 'Alcohol laws', 'É proibido beber álcool na rua.'))
        result = answer_question(data, 'Posso beber na rua?', generator=generator, conversation=[])
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['country_slug'], 'andorra')

    def test_seasonal_snow_question_is_not_blocked_by_forecast_tool_gate(self):
        data = country('andorra')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Road travel', 'text': 'From 1 November to 15 May, you must use winter tyres or carry snow chains in Andorra.'}]
        context = country_context(data, 'E o clima, neva às vezes?')
        generator = Mock(return_value=self.response(context['chunks'], 'Road travel',
            'As orientações incluem cuidados de condução no inverno; isso não é uma previsão de neve.',
            'Você pretende dirigir durante a viagem?'))
        result = answer_question(data, 'E o clima, neva às vezes?', generator=generator, conversation=[])
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['follow_up'], 'Você pretende dirigir durante a viagem?')
        generator.assert_called_once()

    def test_selected_country_and_history_are_separate_from_documents(self):
        data = country('albania');data['display_name'] = 'Albânia'
        history = [{'country_slug': 'albania', 'question': 'E Andorra?', 'reply': 'Mencionei Andorra no contexto.'}]
        generator = Mock(return_value={'answerable': False, 'claims': [], 'reply_type': 'clarification',
                                      'message_pt': 'Esta conversa é sobre a Albânia. Deseja abrir outro destino na pesquisa?'})
        result = answer_question(data, 'Qual a capital?', generator=generator, conversation=history)
        payload = json.loads(generator.call_args.args[0].split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
        self.assertEqual(payload['destination'], 'Albânia')
        self.assertEqual(payload['country_slug'], 'albania')
        self.assertTrue(all(c['document_country'] == 'Albania' for c in payload['chunks']))
        self.assertEqual(result['country_slug'], 'albania')

    def test_overlarge_context_is_not_silently_truncated_or_sent(self):
        data = country()
        generator = Mock()
        with patch('app.grounded_answers.MAX_PROMPT_CHARS', 100):
            result = answer_question(data, 'Quais cuidados?', generator=generator, conversation=[])
        self.assertEqual(result['error_code'], 'CONTEXT_TOO_LARGE')
        generator.assert_not_called()

    def test_one_followup_question_is_allowed_but_not_a_free_factual_paragraph(self):
        data = country();context = country_context(data, 'Cuidados nos trens?')
        raw = self.response(context['chunks'], 'Crime on public transport', 'Há cuidados documentados para pertences nos trens.',
                            'Você pretende usar trem durante a viagem?')
        self.assertEqual(validate_chat_answer(raw, context['chunks'])[1], raw['message_pt'])
        for message in ['Pode ir sem problemas.', 'Onde vai ficar? Vai dirigir?', 'Veja https://example.org?']:
            raw['message_pt'] = message
            with self.subTest(message=message), self.assertRaises(ValueError):validate_chat_answer(raw, context['chunks'])

    def test_chat_shows_original_chunk_and_preserves_model_selection_without_mutating_sources(self):
        from copy import deepcopy
        chunk = {'chunk_id': 'local-1', 'text': 'Thieves operate on trains. Keep your passport and cards in separate bags.',
                 'source_url': 'https://www.gov.uk/original', 'source_origin': 'uk'}
        snapshot = deepcopy(chunk)
        raw = {'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Separe o passaporte dos cartões no transporte.',
             'evidence_refs': [{'chunk_id': 'local-1', 'quote': 'Thieves operate on trains.'}]}]}
        original_raw = deepcopy(raw)
        evidence = validate_chat_answer(raw, [chunk])[2][0]['evidence']
        self.assertEqual(evidence['quote'], chunk['text'])
        self.assertEqual(evidence['model_quotes'], ['Thieves operate on trains.'])
        self.assertEqual(evidence['quote_scope'], 'retrieved_chunk')
        self.assertEqual(evidence['source_url'], chunk['source_url'])
        self.assertEqual(chunk, snapshot)
        self.assertEqual(raw, original_raw)

    def test_expansion_does_not_accept_a_fabricated_model_quote(self):
        chunk = {'chunk_id': 'local-1', 'text': 'Thieves operate on trains. Keep your passport and cards in separate bags.'}
        raw = {'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Exemplo de resposta que não pode ser aceito.',
             'evidence_refs': [{'chunk_id': 'local-1', 'quote': 'Invented passage absent from the original source.'}]}]}
        with self.assertRaisesRegex(ValueError, 'QUOTE_MISMATCH'):
            validate_chat_answer(raw, [chunk])

    def test_two_model_passages_from_same_chunk_share_one_expanded_source(self):
        chunk = {'chunk_id': 'local-1', 'text': 'Thieves operate on trains. Keep your passport and cards in separate bags.'}
        passages = ['Thieves operate on trains.', 'Keep your passport and cards in separate bags.']
        raw = {'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Cuide dos pertences e separe os documentos dos cartões.',
             'evidence_refs': [{'chunk_id': 'local-1', 'quote': quote} for quote in passages]}]}
        claim = validate_chat_answer(raw, [chunk])[2][0]
        self.assertEqual(len(claim['evidences']), 1)
        self.assertEqual(claim['evidence']['model_quotes'], passages)

    def test_incompatible_oversized_chunk_is_not_silently_truncated(self):
        quote = 'Thieves operate on trains.'
        chunk = {'chunk_id': 'local-1', 'text': quote + ' x' * 800}
        raw = {'answerable': True, 'reply_type': 'grounded', 'message_pt': '', 'claims': [
            {'text_pt': 'Há registro de furtos nos trens.',
             'evidence_refs': [{'chunk_id': 'local-1', 'quote': quote}]}]}
        evidence = validate_chat_answer(raw, [chunk])[2][0]['evidence']
        self.assertEqual(evidence['quote'], quote)
        self.assertEqual(evidence['quote_scope'], 'model_passage')


if __name__ == '__main__':
    unittest.main()
