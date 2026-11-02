import json
import unittest
from unittest.mock import Mock, patch

from app.grounded_answers import answer_question, validate_answer
from app.retrieval import retrieve
from test_retrieval import country


class ChatRelevanceTests(unittest.TestCase):
    def paris(self):
        data = country('france')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Air pollution sticker', 'text': 'All vehicles driving in central Paris must display a pollution sticker from 8am to 8pm, Monday to Friday.'},
            {'heading': 'Assaults', 'text': 'There have been several cases of serious assault on the RER line B, which serves Paris Charles de Gaulle airport.'},
            {'heading': 'Protecting your belongings', 'text': 'Thieves and pickpockets operate on the Paris Metro, on RER train lines and at mainline stations.'},
            {'heading': 'Swimming safety', 'text': 'Local sea conditions can be dangerous even for strong swimmers. Follow safety warnings and avoid risk.'},
            {'heading': 'Terrorism', 'text': 'Exercise caution due to terrorism. Follow the advice of local authorities.'}]
        return data

    def test_generic_places_to_avoid_reaches_english_guidance(self):
        data = country('albania')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Landmines', 'text': 'There are unexploded landmines near the northern border with Kosovo. Follow warning signs and avoid unmarked paths.'}]
        result = retrieve(data, 'Locais que o turista deve evitar no país')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['answer_focus'], 'locations')
        self.assertEqual(result['chunks'][0]['heading'], 'Landmines')

    def test_visit_recommendation_prioritizes_city_security_over_vehicle_rules(self):
        result = retrieve(self.paris(), 'Recomenda-se visitar Paris?', 3)
        self.assertEqual(result['answer_focus'], 'travel_advice')
        self.assertEqual({c['heading'] for c in result['chunks'][:2]}, {'Assaults', 'Protecting your belongings'})
        self.assertNotIn('Air pollution sticker', [c['heading'] for c in result['chunks']])

    def test_explicit_vehicle_question_keeps_its_logistical_evidence(self):
        result = retrieve(self.paris(), 'Paris pollution sticker', 1)
        self.assertEqual(result['chunks'][0]['heading'], 'Air pollution sticker')

    def test_safety_of_specific_city_does_not_get_replaced_by_generic_other_areas(self):
        data = country('albania')
        data['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Before you travel', 'text': 'No travel can be guaranteed safe. Read all the advice and safety warnings.'},
            {'heading': 'Political situation', 'text': 'Political demonstrations in central Tirana have caused traffic diversions and incidents of violence.'},
            {'heading': 'Demonstrations', 'text': 'Demonstrations in central Tirana have caused property damage. Follow local advice.'},
            {'heading': 'Being arrested', 'text': 'The British Embassy in Tirana can provide consular help if you are arrested.'}]
        result = retrieve(data, 'Alguma advertência referente à capital Tirana?', 2)
        self.assertEqual({c['heading'] for c in result['chunks']}, {'Political situation', 'Demonstrations'})

    def test_synthesis_supports_two_agencies_without_model_written_metadata(self):
        chunk = retrieve(country(), 'furtos nos trens', 1)['chunks'][0]
        us = {**chunk, 'chunk_id': 'us-test', 'source_origin': 'us', 'source_url': 'https://travel.state.gov/advisory',
              'text': 'Theft occurs on train services. Keep your valuables out of sight.', 'collected_at': '2026-10-26T12:00:00Z'}
        raw = {'answerable': True, 'claims': [{'text_pt': 'Há orientações sobre furtos nos trens e cuidados com pertences.',
                'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}, {'chunk_id': us['chunk_id'], 'quote': us['text']}]}]}
        result = validate_answer(raw, [chunk, us])
        self.assertEqual(len(result), 1)
        self.assertEqual([e['source_origin'] for e in result[0]['evidences']], ['uk', 'us'])
        self.assertEqual(result[0]['evidences'][1]['collected_at'], us['collected_at'])
        raw['claims'][0]['evidence_refs'][1]['quote'] = 'This invented quote must never be accepted.'
        with self.assertRaisesRegex(ValueError, 'QUOTE_MISMATCH'):validate_answer(raw, [chunk, us])

    def test_repeated_paragraph_is_combined_and_identical_quote_not_duplicated(self):
        chunk = retrieve(country(), 'furtos nos trens', 1)['chunks'][0]
        claim = {'text_pt': 'Há orientações de cuidado com furtos nos trens.', 'evidence_refs': [
            {'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}, {'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}]}
        result = validate_answer({'answerable': True, 'claims': [claim, claim]}, [chunk])
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]['evidences']), 1)

    def test_missing_or_excess_evidences_cannot_publish_a_paragraph(self):
        chunk = retrieve(country(), 'furtos nos trens', 1)['chunks'][0]
        for refs in [[], [{'chunk_id': chunk['chunk_id'], 'quote': chunk['text']}] * 4]:
            with self.subTest(refs=refs), self.assertRaisesRegex(ValueError, 'EVIDENCE_COUNT'):
                validate_answer({'answerable': True, 'claims': [{'text_pt': 'Cuidados com furtos nos trens.', 'evidence_refs': refs}]}, [chunk])

    def test_abstention_for_visit_times_is_specific_and_does_not_expose_raw_model(self):
        generator = Mock(return_value={'answerable': False, 'claims': []})
        with patch.dict('os.environ', {'GOOGLE_API_KEY': 'test-not-a-real-key', 'GOOGLE_API_MODE': 'generate-content'}):
            result = answer_question(self.paris(), 'Horários para visitar Paris', generator=generator)
        self.assertEqual(result['status'], 'insufficient_evidence')
        self.assertIn('horários de visita', result['message'])
        self.assertEqual(result['claims'], [])
        prompt = generator.call_args.args[0]
        data = json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])
        self.assertEqual(data['answer_focus'], 'timing')
        self.assertEqual(data['question'], 'Horários para visitar Paris')


if __name__ == '__main__':
    unittest.main()
