import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from app.context_evaluation import compare_case, neutral_prompt, evidence_coverage, generate_trial, response_diagnostics, markdown_report
from app.country_context import country_context, assistant_prompt
from test_retrieval import country


class ContextEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.country = country('andorra')
        self.country['official_report']['pages']['safety-and-security']['sections'] = [
            {'heading': 'Alcohol laws', 'text': 'It is illegal to drink alcohol in the street.'},
            {'heading': 'Road travel', 'text': 'Use winter tyres or carry snow chains in the winter season.'}]
        self.case = {'id': 'test_alcohol', 'country': 'andorra', 'question': 'Posso beber na rua?',
                     'expected_evidence': [{'id': 'alcohol', 'any_text': ['illegal to drink alcohol in the street']}],
                     'review': ['Conferir se a frase inteira tem apoio na citação.']}

    def test_coverage_does_not_score_an_annotation_missing_from_corpus(self):
        context = country_context(self.country, self.case['question'])
        case = {**self.case, 'expected_evidence': [{'id': 'missing', 'any_text': ['never in the source']}]}
        result = evidence_coverage(case, context['chunks'], context['chunks'])
        self.assertFalse(result['annotation_matches_corpus'])
        self.assertIsNone(result['coverage'])

    def test_prompt_is_identical_except_selected_evidence_and_does_not_change_production(self):
        full = country_context(self.country, self.case['question'])
        short = {**full, 'chunks': full['chunks'][:1], 'method': 'bm25-test'}
        before = assistant_prompt(self.country, self.case['question'], full, [])
        left = neutral_prompt(self.country, self.case['question'], full)
        right = neutral_prompt(self.country, self.case['question'], short)
        delim = 'DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n'
        self.assertEqual(left.split(delim)[0], right.split(delim)[0])
        left_data, right_data = (json.loads(p.split(delim)[1]) for p in (left, right))
        left_data.pop('chunks');right_data.pop('chunks')
        self.assertEqual(left_data, right_data)
        self.assertEqual(before, assistant_prompt(self.country, self.case['question'], full, []))
        self.assertIn('todas as seções locais elegíveis', before)
        self.assertNotIn('todas as seções locais elegíveis', left)

    def test_offline_comparison_never_calls_provider_or_other_network(self):
        generator = Mock()
        with patch('requests.get') as get, patch('requests.Session.post') as post:
            result = compare_case(self.country, self.case, generate=False, generator=generator)
        generator.assert_not_called();get.assert_not_called();post.assert_not_called()
        self.assertEqual(result['trials'][0]['generation']['status'], 'not_requested')
        full = next(t for t in result['trials'] if t['method'] == 'full')
        self.assertEqual(full['evidence_selection']['coverage'], 1)
        self.assertIsNone(full['human_review']['all_facts_supported_by_cited_quotes'])

    def test_invalid_quote_is_not_mislabelled_as_faithful(self):
        context = country_context(self.country, self.case['question'])
        chunk = context['chunks'][0]
        generator = Mock(return_value={'reply_type': 'grounded', 'answerable': True, 'message_pt': '', 'claims': [
            {'text_pt': 'Há uma regra para consumo de álcool.', 'evidence_refs': [{'chunk_id': chunk['chunk_id'], 'quote': 'Invented quote not present in the source.'}]}]})
        result = generate_trial(context, 'test prompt', 'model', 'test-secret', generator)
        self.assertEqual(result['error_code'], 'INVALID_RESPONSE')
        self.assertEqual(result['validation_code'], 'QUOTE_MISMATCH')
        self.assertFalse(result['diagnostics']['references'][0]['quote_literal'])
        self.assertNotIn('literal_references_valid', result)

    def test_single_method_rerun_does_not_generate_full_condition(self):
        generator = Mock(return_value={'reply_type': 'unavailable', 'answerable': False, 'claims': [], 'message_pt': 'Sem resposta fundamentada nesta seleção.'})
        result = compare_case(self.country, self.case, index=1, generate=True, model='model', key='test-secret',
                              generator=generator, methods=['lexical'])
        generator.assert_called_once()
        self.assertEqual(result['order'], ['lexical'])
        self.assertEqual([t['method'] for t in result['trials']], ['lexical'])

    def test_unknown_id_is_identified_without_saving_key(self):
        context = country_context(self.country, self.case['question'])
        generator = Mock(return_value={'reply_type': 'grounded', 'answerable': True, 'message_pt': '', 'claims': [
            {'text_pt': 'A regra inclui test-secret no texto gerado.', 'evidence_refs': [{'chunk_id': 'invented-id', 'quote': 'Invented quote with more than twenty characters.'}]}]})
        result = generate_trial(context, 'prompt', 'model', 'test-secret', generator)
        self.assertEqual(result['validation_code'], 'CHUNK_REFERENCE')
        self.assertFalse(result['diagnostics']['references'][0]['chunk_known'])
        self.assertNotIn('test-secret', json.dumps(result))

    def test_invalid_json_is_distinct_from_citation_failure(self):
        generator = Mock(side_effect=json.JSONDecodeError('invalid', '{', 1))
        result = generate_trial(country_context(self.country, self.case['question']), 'prompt', 'model', 'test-secret', generator)
        self.assertEqual(result['validation_code'], 'JSON_INVALID')
        self.assertEqual(result['diagnostics']['output_type'], 'NoneType')

    def test_diagnostic_samples_are_bounded(self):
        raw = {'reply_type': 'x' * 10000, 'message_pt': 'y' * 10000, 'claims': [
            {'text_pt': 'z' * 10000, 'evidence_refs': [{'chunk_id': 'i' * 10000, 'quote': 'q' * 10000}] * 20}] * 20}
        result = response_diagnostics(raw, [])
        self.assertEqual(result['claims_count'], 20)
        self.assertEqual(len(result['model_output_sample']['claims']), 8)
        self.assertLess(len(json.dumps(result)), 70000)

    def test_markdown_includes_failure_rule_and_diagnostics(self):
        generator = Mock(return_value={'reply_type': 'grounded', 'answerable': True, 'claims': [], 'message_pt': ''})
        case = compare_case(self.country, self.case, generate=True, model='model', key='test-secret',
                            generator=generator, methods=['lexical'])
        text = markdown_report({'cases': [case]})
        self.assertIn('ANSWER_SHAPE', text)
        self.assertIn('model_output_sample', text)

    def test_provider_error_stops_second_generation(self):
        response = requests.Response();response.status_code = 429
        generator = Mock(side_effect=requests.HTTPError(response=response))
        result = compare_case(self.country, self.case, generate=True, model='model', key='test-secret', generator=generator)
        generator.assert_called_once()
        self.assertEqual(result['trials'][0]['generation']['http'], 429)
        self.assertEqual(result['trials'][1]['generation']['status'], 'not_run_after_provider_error')

    def test_both_methods_use_same_schema_model_and_validation_with_no_history(self):
        seen = []
        def generator(prompt, model, key, schema):
            seen.append((model, schema, json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n')[1])))
            return {'reply_type': 'unavailable', 'answerable': False, 'claims': [], 'message_pt': 'Não consegui responder com estas fontes.'}
        result = compare_case(self.country, self.case, generate=True, model='same-model', key='test-secret', generator=generator)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0][0:2], seen[1][0:2])
        self.assertTrue(all(row[2]['conversation'] == [] for row in seen))
        self.assertTrue(all(t['generation']['semantic_fidelity'] == 'not_automatically_evaluated' for t in result['trials']))

    def test_generation_requires_explicit_single_case_in_cli(self):
        from scripts.compare_contexts import main
        with patch.object(sys, 'argv', ['compare_contexts', '--generate']), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:main()
        self.assertEqual(exc.exception.code, 2)

    def test_offline_cli_writes_new_reports_without_model_calls(self):
        from scripts.compare_contexts import main
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, 'argv', ['compare_contexts', '--output-dir', tmp]), \
             patch('scripts.compare_contexts.load_cases', return_value={'version': 'test', 'selection': 'test pilot', 'cases': [self.case]}), \
             patch('scripts.compare_contexts.find_destination', return_value=self.country), \
             patch('app.context_evaluation.generate_with_gemini') as generator, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(), 0)
            files = list(Path(tmp).iterdir())
            self.assertEqual({p.suffix for p in files}, {'.json', '.md'})
            report = json.loads(next(p for p in files if p.suffix == '.json').read_text())
            self.assertFalse(report['generate'])
            self.assertEqual(len(report['cases']), 1)
            generator.assert_not_called()

    def test_generation_output_masks_key_and_order_is_counterbalanced(self):
        generator = Mock(return_value={'reply_type': 'conversation', 'answerable': False, 'claims': [], 'message_pt': 'test-secret is an accidental echo.'})
        result = compare_case(self.country, self.case, index=1, generate=True, model='model', key='test-secret', generator=generator)
        self.assertEqual(result['order'], ['full', 'lexical'])
        self.assertNotIn('test-secret', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
