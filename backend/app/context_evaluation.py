"""Comparação auxiliar, isolada do chat: BM25 versus documentos do país.

Cobertura de evidência anotada é medida de seleção, não fidelidade semântica.
"""
import hashlib
import json
from pathlib import Path
import time

import requests

from .chat_diagnostics import chat_info
from .country_context import assistant_prompt, country_context, MAX_PROMPT_CHARS
from .grounded_answers import CHAT_SCHEMA, validate_chat_answer, PROMPT_VERSION
from .report_summary import generate_with_gemini
from .retrieval import retrieve, normalize

EVAL_VERSION = 'context-comparison-2-diagnostics'
VALIDATION_CODES = {
    'ANSWER_SHAPE', 'CLAIM_SHAPE', 'CLAIM_TEXT', 'EVIDENCE_COUNT', 'EVIDENCE_SHAPE',
    'CHUNK_REFERENCE', 'QUOTE_MISMATCH', 'CHAT_SHAPE', 'CHAT_FACTS', 'CHAT_MESSAGE',
    'GENERATION_INCOMPLETE', 'RESPONSE_STRUCTURE', 'API_MODEL_INVALID', 'API_MODE_INVALID'}
FULL_SCOPE = ('FONTES: você recebe todas as seções locais elegíveis do país, não uma seleção por\n'
              'palavras da pergunta. Leia os títulos E o conteúdo antes de declarar falta de informação.')
NEUTRAL_SCOPE = ('FONTES: use as seções fornecidas nesta consulta. Elas podem representar somente\n'
                 'parte dos documentos locais. Leia os títulos E o conteúdo antes de declarar falta de informação.\n'
                 'Não conclua que uma informação não existe na base inteira só porque não está nesta seleção.')


def load_cases():
    return json.loads(Path(__file__).with_name('context_evaluation_cases.json').read_text(encoding='utf-8'))


def matches(group, chunks):
    needles = [normalize(text) for text in group['any_text']]
    return [c['chunk_id'] for c in chunks if any(needle in normalize(c['text']) for needle in needles)]


def evidence_coverage(case, full_chunks, selected):
    groups = [{'id': group['id'], 'present_in_corpus': bool(matches(group, full_chunks)),
               'selected_ids': matches(group, selected)} for group in case['expected_evidence']]
    valid = all(group['present_in_corpus'] for group in groups)
    count = sum(bool(group['selected_ids']) for group in groups)
    return {'groups': groups, 'expected_groups': len(groups), 'selected_groups': count,
            'annotation_matches_corpus': valid,
            'coverage': count / len(groups) if groups and valid else None,
            'note': 'Presença de trechos anotados; não verifica a resposta ou sua correção. Sem anotação ou com anotação ausente na base, coverage=null.'}


def neutral_prompt(country, question, context):
    # Mantém o mesmo prompt e esquema nas duas condições; só os chunks mudam.
    # A versão do chat em produção permanece intacta.
    neutral = {**context, 'method': 'evaluation_context'}
    prompt = assistant_prompt(country, question, neutral, [])
    if prompt.count(FULL_SCOPE) != 1:
        raise ValueError('EVALUATION_PROMPT_INCOMPATIBLE')
    return prompt.replace(FULL_SCOPE, NEUTRAL_SCOPE)


def redact(value, secret):
    if isinstance(value, str):
        return value.replace(secret, '[chave omitida]') if secret else value
    if isinstance(value, list):
        return [redact(v, secret) for v in value]
    if isinstance(value, dict):
        return {k: redact(v, secret) for k, v in value.items()}
    return value


def build_trial(country, case, method, top_k, full):
    context = retrieve(country, case['question'], top_k) if method == 'lexical' else full
    prompt = neutral_prompt(country, case['question'], context)
    record = {'method': method, 'selection_method': context['method'],
              'selected_chunks': context['chunks'], 'prompt_chars': len(prompt),
              'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
              'evidence_selection': evidence_coverage(case, full['chunks'], context['chunks']),
              'generation': {'status': 'not_requested'},
              'human_review': {'relevance_0_to_2': None, 'coverage_0_to_2': None,
                              'all_facts_supported_by_cited_quotes': None, 'unnecessary_repetition': None,
                              'unjustified_refusal': None, 'scope_audience_dates_preserved': None, 'notes': ''}}
    return context, prompt, record


def response_diagnostics(raw, chunks):
    """Somente saída estruturada do modelo, limitada; sem corpo HTTP ou cabeçalhos."""
    details = {'output_type': type(raw).__name__, 'references': []}
    if not isinstance(raw, dict):
        return details
    details['output_fields'] = [str(key)[:60] for key in list(raw)[:12]]
    claims = raw.get('claims')
    details['claims_type'] = type(claims).__name__
    details['claims_count'] = len(claims) if isinstance(claims, list) else None
    details['model_output_sample'] = {'reply_type': raw.get('reply_type')[:60] if isinstance(raw.get('reply_type'), str) else None,
                                     'answerable': raw.get('answerable') if type(raw.get('answerable')) is bool else None,
                                     'message_pt': raw.get('message_pt', '')[:600] if isinstance(raw.get('message_pt'), str) else None,
                                     'claims': []}
    indexed = {chunk['chunk_id']: chunk for chunk in chunks}
    for index, claim in enumerate(claims[:8] if isinstance(claims, list) else []):
        if not isinstance(claim, dict):
            details['references'].append({'claim_index': index, 'claim_type': type(claim).__name__})
            continue
        refs = claim.get('evidence_refs')
        sample = {'text_pt': claim.get('text_pt', '')[:1200] if isinstance(claim.get('text_pt'), str) else None,
                  'evidence_refs': []}
        details['model_output_sample']['claims'].append(sample)
        for ref_index, ref in enumerate(refs[:4] if isinstance(refs, list) else []):
            if not isinstance(ref, dict):
                details['references'].append({'claim_index': index, 'ref_index': ref_index, 'reference_type': type(ref).__name__})
                continue
            identity, quote = ref.get('chunk_id'), ref.get('quote')
            chunk = indexed.get(identity) if isinstance(identity, str) else None
            sample['evidence_refs'].append({'chunk_id': identity[:60] if isinstance(identity, str) else None,
                                           'quote': quote[:1400] if isinstance(quote, str) else None})
            details['references'].append({'claim_index': index, 'ref_index': ref_index,
                'chunk_known': chunk is not None, 'quote_chars': len(quote) if isinstance(quote, str) else None,
                'quote_literal': isinstance(quote, str) and chunk is not None and quote in chunk['text'],
                'literal_after_whitespace_normalization': isinstance(quote, str) and chunk is not None
                    and ' '.join(quote.split()) in ' '.join(chunk['text'].split())})
    return details


def generate_trial(context, prompt, model, key, generator=None):
    if len(prompt) > MAX_PROMPT_CHARS:
        return {'status': 'error', 'error_code': 'CONTEXT_TOO_LARGE', 'provider_error': False}
    started = time.perf_counter()
    raw = None
    try:
        raw = (generator or generate_with_gemini)(prompt, model, key, CHAT_SCHEMA)
        kind, message, claims = validate_chat_answer(raw, context['chunks'])
        result = {'status': 'ok' if claims else kind, 'reply_type': kind, 'claims': claims,
                  'message': message, 'literal_references_valid': True, 'semantic_fidelity': 'not_automatically_evaluated'}
    except requests.HTTPError as exc:
        result = {'status': 'error', 'error_code': 'HTTP_ERROR',
                  'http': exc.response.status_code if exc.response is not None else None, 'provider_error': True}
    except requests.Timeout:
        result = {'status': 'error', 'error_code': 'TIMEOUT', 'provider_error': True}
    except requests.RequestException:
        result = {'status': 'error', 'error_code': 'NETWORK', 'provider_error': True}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code = 'JSON_INVALID' if isinstance(exc, json.JSONDecodeError) else str(exc) if isinstance(exc, ValueError) and str(exc) in VALIDATION_CODES else 'RESPONSE_STRUCTURE'
        result = {'status': 'error', 'error_code': 'INVALID_RESPONSE', 'validation_code': code,
                  'exception_type': type(exc).__name__, 'provider_error': False,
                  'diagnostics': response_diagnostics(raw, context['chunks'])}
    result['seconds'] = round(time.perf_counter() - started, 3)
    return redact(result, key)


def compare_case(country, case, index=0, top_k=6, generate=False, model=None, key=None, generator=None, methods=None):
    full = country_context(country, case['question'])
    # Ordem alternada entre casos. Um piloto não elimina variação temporal do provedor.
    order = ['lexical', 'full'] if index % 2 == 0 else ['full', 'lexical']
    if methods is not None:
        if not methods or any(method not in ('lexical', 'full') for method in methods):
            raise ValueError('EVALUATION_METHOD')
        order = [method for method in order if method in methods]
    result = {'id': case['id'], 'country_slug': country['country_slug'], 'question': case['question'],
              'source_snapshot': chat_info(country), 'manual_checks': case['review'], 'order': order, 'trials': []}
    stopped = False
    for method in order:
        context, prompt, record = build_trial(country, case, method, top_k, full)
        if generate and stopped:
            record['generation'] = {'status': 'not_run_after_provider_error'}
        elif generate:
            record['generation'] = generate_trial(context, prompt, model, key, generator)
            stopped = record['generation'].get('provider_error', False)
        result['trials'].append(record)
    return redact(result, key)


def markdown_report(report):
    lines = ['# Comparação de contexto — piloto', '',
             'Cobertura automática abaixo mede presença de evidências anotadas, não correção semântica.',
             'Os campos de revisão humana no JSON devem ser preenchidos antes de concluir qual método é melhor.', '']
    for case in report['cases']:
        lines += [f"## {case['id']} / {case['country_slug']}", '', case['question'], '']
        for trial in case['trials']:
            coverage = trial['evidence_selection']
            generation = trial['generation']
            lines += [f"### {trial['method']}", '',
                      f"Chunks: {len(trial['selected_chunks'])}; caracteres do prompt: {trial['prompt_chars']}; grupos anotados: {coverage['selected_groups']}/{coverage['expected_groups']}.",
                      f"Anotações presentes na base: {coverage['annotation_matches_corpus']}. Geração: {generation['status']}.", '']
            if generation.get('error_code'):
                lines += [f"Erro: {generation['error_code']}; regra: {generation.get('validation_code', 'não aplicável')}; HTTP: {generation.get('http', 'não registrado')}.", '']
            if generation.get('diagnostics'):
                lines += ['Diagnóstico limitado da saída estruturada do modelo:', '',
                          '````json', json.dumps(generation['diagnostics'], ensure_ascii=False, indent=2), '````', '']
            for claim in generation.get('claims', []):
                lines += [claim['text_pt'], '']
                for evidence in claim['evidences']:
                    lines += ['> ' + evidence['quote'].replace('\n', '\n> '), '',
                              f"Fonte: {evidence['source_origin']} / {evidence['heading']} / {evidence['source_url']}", '']
            if generation.get('message'):
                lines += [generation['message'], '']
            if generation['status'] == 'not_requested':
                for chunk in trial['selected_chunks']:
                    lines += [f"- {chunk['source_origin']} / {chunk['heading']} / {chunk['chunk_id']}"]
                lines += ['']
        lines += ['Conferir manualmente:', ''] + ['- [ ] ' + check for check in case['manual_checks']] + ['']
    return '\n'.join(lines)
