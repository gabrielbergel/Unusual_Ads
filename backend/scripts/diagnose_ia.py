"""Diagnóstico local; chamadas pequenas à IA somente com --probe."""
import argparse
import json
import os
from pathlib import Path
import re
import time

import requests

from app.destinations import find_destination
from app.report_summary import DEFAULT_MODEL, ENDPOINT, build_sources, build_evidence
from app.us_advisories import combined_report

SAFE_STATUSES = {'UNAVAILABLE', 'INTERNAL', 'RESOURCE_EXHAUSTED', 'INVALID_ARGUMENT',
                 'PERMISSION_DENIED', 'UNAUTHENTICATED', 'NOT_FOUND'}
SAFE_CODES = {'invalid_request', 'failed_precondition', 'authentication', 'payment_required',
              'permission_denied', 'not_found', 'model_not_found', 'rate_limit_exceeded',
              'quota_exceeded', 'too_many_requests', 'api_error', 'service_unavailable', 'deadline_exceeded'}


def probe(session, payload, api_key, api='interactions'):
    started = time.monotonic()
    endpoint = ENDPOINT
    request_payload = payload
    if api == 'generate-content':
        model = payload.get('model', '')
        if not re.fullmatch(r'[A-Za-z0-9._-]+', model):
            return {'status': 'INVALID_MODEL', 'ok': False}
        endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        request_payload = {'contents': [{'role': 'user', 'parts': [{'text': payload['input']}]}]}
        if 'response_format' in payload:
            request_payload['generationConfig'] = {'responseMimeType': 'application/json',
                'responseSchema': {'type': 'OBJECT', 'properties': {'ok': {'type': 'BOOLEAN'}}, 'required': ['ok']}}
    try:
        response = session.post(endpoint, headers={'x-goog-api-key': api_key},
                                json=request_payload, timeout=(10, 60))
        result = {'http': response.status_code, 'seconds': round(time.monotonic()-started, 1)}
        try:
            body = response.json()
        except ValueError:
            return {**result, 'status': 'NON_JSON_RESPONSE', 'ok': False}
        if not isinstance(body, dict):
            return {**result, 'status': 'INVALID_RESPONSE', 'ok': False}
        if not response.ok:
            error = body.get('error')
            error = error if isinstance(error, dict) else {}
            status = error.get('status')
            # Nunca devolve mensagem bruta, chave, cabeçalhos ou corpo do provedor.
            status = status if isinstance(status, str) and status in SAFE_STATUSES else 'HTTP_ERROR'
            # Interactions usa error.code, diferente do error.status de outras APIs Google.
            code = error.get('code')
            code = code if isinstance(code, str) and code in SAFE_CODES else None
            if code:
                status = code.upper()
            message = str(error.get('message', '')).lower()
            category = 'CAPACITY' if any(word in message for word in ('overload', 'high demand', 'capacity')) else 'UNSPECIFIED'
            if code == 'quota_exceeded':
                category = 'DAILY_QUOTA'
            elif code in ('rate_limit_exceeded', 'too_many_requests'):
                category = 'SHORT_TERM_RATE_LIMIT'
            diagnostic = {**result, 'status': status, 'category': category, 'ok': False}
            if code:
                diagnostic['provider_code'] = code
            limits = sorted({int(n) for n in re.findall(r'\blimit\s*(?:of|:|=)?\s*(\d+)\b', message) if len(n) <= 9})
            if limits:
                diagnostic['reported_limits'] = limits[:8]
            retry_after = response.headers.get('Retry-After')
            if isinstance(retry_after, str) and re.fullmatch(r'\d{1,6}(?:\.\d{1,6})?', retry_after):
                diagnostic['retry_seconds'] = float(retry_after)
            else:
                retry = re.search(r'\bretry(?:\s+again)?\s+(?:in|after)\s+(\d{1,6}(?:\.\d{1,6})?)\s*(?:s|seconds)\b', message)
                if retry:
                    diagnostic['retry_seconds'] = float(retry[1])
            return diagnostic
        if api == 'generate-content':
            candidates = body.get('candidates') or []
            candidate = candidates[0] if candidates and isinstance(candidates[0], dict) else {}
            if candidate.get('finishReason') != 'STOP':
                return {**result, 'status': 'GENERATION_INCOMPLETE', 'ok': False}
            texts = [p['text'] for p in candidate.get('content', {}).get('parts', [])
                     if isinstance(p, dict) and isinstance(p.get('text'), str) and not p.get('thought')]
        else:
            if body.get('status') != 'completed':
                return {**result, 'status': 'GENERATION_INCOMPLETE', 'ok': False}
            texts = [c.get('text', '') for step in body.get('steps', [])
                     if isinstance(step, dict) and step.get('type') == 'model_output'
                     for c in step.get('content', []) if isinstance(c, dict) and c.get('type') == 'text']
        text = ''.join(texts).strip()
        if 'response_format' in payload:
            try:
                value = json.loads(text)
                valid = isinstance(value, dict) and value.get('ok') is True
            except ValueError:
                valid = False
        else:
            valid = text == 'OK'
        return {**result, 'status': 'VALID_RESPONSE' if valid else 'UNEXPECTED_OUTPUT', 'ok': valid}
    except requests.Timeout:
        return {'status': 'TIMEOUT', 'ok': False, 'seconds': round(time.monotonic()-started, 1)}
    except requests.RequestException:
        return {'status': 'NETWORK', 'ok': False, 'seconds': round(time.monotonic()-started, 1)}


def main():
    parser = argparse.ArgumentParser(description='Diagnóstico sem exibir chaves ou documentos.')
    parser.add_argument('--country', default='Andorra')
    parser.add_argument('--probe', action='store_true', help='Autoriza até duas gerações pequenas, sem repetição automática.')
    parser.add_argument('--api', choices=['interactions', 'generate-content'], default='interactions',
                        help='Escolhe a rota oficial para os testes, sem alterar a aplicação.')
    args = parser.parse_args()
    from dotenv import load_dotenv
    env_path = Path(__file__).resolve().parents[1] / '.env'
    load_dotenv(env_path, override=False)
    model = os.getenv('GOOGLE_MODEL', '').strip() or DEFAULT_MODEL
    if not re.fullmatch(r'[A-Za-z0-9._-]+', model):
        print('GOOGLE_MODEL tem formato inválido.');return 2
    key = os.getenv('GOOGLE_API_KEY', '').strip() or os.getenv('GEMINI_API_KEY', '').strip()
    print(f'Modelo: {model}')
    print(f'API do teste: {args.api}')
    print('Chave: configurada' if key else 'Chave: não configurada')
    print(f'.env local: {"encontrado" if env_path.exists() else "não encontrado"}')
    country = find_destination(args.country)
    if country and country.get('official_report'):
        report = combined_report(country)
        sources = build_sources(report)
        encoded = json.dumps({'sources': sources, 'warnings': report['official_warnings'],
                              'evidence': build_evidence(sources)}, ensure_ascii=False)
        print(f'Documentos locais: {len(report["pages"])} páginas | {len(sources)} seções | {len(encoded)} caracteres de fontes, avisos e trechos')
        print('Esses documentos não serão enviados nos testes pequenos.')
    else:
        print('País não localizado na base oficial local.')
    if not args.probe:
        print('Nenhuma chamada realizada. Use --probe para os testes pequenos.');return 0
    if not key:
        return 2
    payload = {'model': model, 'input': 'Responda apenas OK, sem explicações.', 'store': False}
    if model == DEFAULT_MODEL:
        payload['generation_config'] = {'thinking_level': 'low'}
    with requests.Session() as session:
        first = probe(session, payload, key, args.api)
        print('Teste 1 — texto simples:', json.dumps(first, ensure_ascii=False))
        if not first['ok']:
            print('A chamada pequena falhou sem os documentos do país. O teste estruturado foi dispensado.');return 1
        structured = {**payload, 'input': 'Responda com o objeto JSON {"ok":true}.',
                      'response_format': {'type': 'text', 'mime_type': 'application/json',
                          'schema': {'type': 'object', 'properties': {'ok': {'type': 'boolean'}}, 'required': ['ok']}}}
        second = probe(session, structured, key, args.api)
        print('Teste 2 — JSON estruturado:', json.dumps(second, ensure_ascii=False))
    print('Nenhum modelo, configuração, documento ou cache foi alterado.')
    print('Uma resposta positiva não garante que o relatório completo terá sucesso; a falha pode ser intermitente.')
    return 0 if second['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
