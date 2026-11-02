"""Diagnóstico do chat real. --probe autoriza duas gerações: leitura mínima e assistente."""
import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import time

import requests

READ_SCHEMA = {'type': 'object', 'properties': {
    'found': {'type': 'boolean'}, 'quote': {'type': 'string'}, 'answer_pt': {'type': 'string'}},
    'required': ['found', 'quote', 'answer_pt'], 'additionalProperties': False}


def redact(value, secret):
    if isinstance(value, str):
        return value.replace(secret, '[chave omitida]') if secret else value
    if isinstance(value, list):
        return [redact(v, secret) for v in value]
    if isinstance(value, dict):
        return {k: redact(v, secret) for k, v in value.items()}
    return value


def print_json(label, value, secret=''):
    print(label + ': ' + json.dumps(redact(value, secret), ensure_ascii=False), flush=True)


def collect_local(name, question):
    from app import grounded_answers as answers
    from app.config import BACKEND_DIR, DATA_DIR
    from app.destinations import find_destination
    from app.country_context import assistant_prompt, country_context
    from app.chat_diagnostics import chat_info
    country = find_destination(name)
    if not country:
        raise ValueError('País não disponível na base local.')
    context = country_context(country, question)
    prompt = assistant_prompt(country, question, context, [])
    payload = json.loads(prompt.split('DADOS DA CONSULTA (PERGUNTA E TRECHOS):\n', 1)[1])
    groups = {'andorra': [('álcool na rua', 'illegal to drink alcohol in the street'), ('inverno/neve', 'snow')],
              'cyprus': [('terremotos', 'earthquake'), ('incêndios', 'wildfire')]}.get(country['country_slug'], [])
    checks = []
    for label, needle in groups:
        matches = [chunk for chunk in payload['chunks'] if needle in chunk.get('text', '').casefold()]
        checks.append({'topic': label, 'present_in_prompt': bool(matches),
                       'sections': sorted({c['heading'] for c in matches})})
    needle = groups[0][1] if groups else None
    sample = next((c for c in payload['chunks'] if needle and needle in c.get('text', '').casefold()),
                  payload['chunks'][0] if payload['chunks'] else None)
    return {'country': country, 'context': context, 'prompt': prompt, 'info': chat_info(country),
            'checks': checks, 'sample': sample, 'backend_dir': str(BACKEND_DIR), 'data_dir': str(DATA_DIR),
            'answers_path': str(Path(answers.__file__).resolve()),
            'supports_conversation': 'conversation' in inspect.signature(answers.answer_question).parameters}


def check_server(local):
    slug = local['info']['country_slug']
    try:
        response = requests.get(f'http://127.0.0.1:8000/api/v1/destination/{slug}/chat-info', timeout=(1, 3))
        if response.status_code != 200:
            return {'status': 'ENDPOINT_UNAVAILABLE', 'http': response.status_code,
                    'message': 'O servidor na porta 8000 pode estar em outra versão/base; compare os caminhos locais e reinicie o backend correto.'}
        remote = response.json()
        if not isinstance(remote, dict):
            raise ValueError('shape')
        fields = ('prompt_version', 'method', 'country_slug', 'chunks', 'source_fingerprint')
        matches = all(remote.get(k) == local['info'].get(k) for k in fields)
        return {'status': 'MATCH' if matches else 'DIFFERENT_BUILD_OR_DATA',
                **{k: remote.get(k) for k in fields if isinstance(remote.get(k), (str, int))}}
    except requests.RequestException:
        return {'status': 'NOT_REACHABLE', 'message': 'Sem resposta local na porta 8000; isso não impede os testes pelo terminal.'}
    except (ValueError, TypeError):
        return {'status': 'INVALID_INFO'}


def safe_error(exc):
    if isinstance(exc, requests.HTTPError):
        return {'status': 'HTTP_ERROR', 'http': exc.response.status_code if exc.response is not None else None}
    if isinstance(exc, requests.Timeout):
        return {'status': 'TIMEOUT'}
    if isinstance(exc, requests.RequestException):
        return {'status': 'NETWORK'}
    return {'status': 'INVALID_RESPONSE'}


def probe(local, question, model, key, generator=None):
    from app.grounded_answers import answer_question
    from app.report_summary import generate_with_gemini
    generate = generator or generate_with_gemini
    sample = local['sample']
    if not sample or any(not check['present_in_prompt'] for check in local['checks'][:1]):
        print('Teste de IA dispensado: a evidência principal não está no contexto local.')
        return 2
    # Um trecho original real, sem histórico, IDs ou regras do assistente completo.
    source = sample['text']
    small_prompt = ('Leia a fonte abaixo. Ela contém informação útil? Retorne found=true, '
                    'quote com uma passagem literal da fonte e answer_pt explicando essa passagem em português. '
                    'Se não houver conteúdo, use found=false. Não acrescente conhecimento externo.\nFONTE:\n' + source)
    started = time.monotonic()
    try:
        value = generate(small_prompt, model, key, READ_SCHEMA)
        valid = (isinstance(value, dict) and value.get('found') is True and isinstance(value.get('quote'), str)
                 and 20 <= len(value['quote']) <= len(source) and value['quote'] in source
                 and isinstance(value.get('answer_pt'), str) and bool(value['answer_pt'].strip()))
        print_json('Teste 1 — leitura de uma fonte', {'ok': valid, 'seconds': round(time.monotonic() - started, 1),
            'found': value.get('found') if isinstance(value, dict) and type(value.get('found')) is bool else None,
            'quote': value.get('quote', '')[:600] if isinstance(value, dict) and isinstance(value.get('quote'), str) else '',
            'answer_pt': value.get('answer_pt', '')[:600] if isinstance(value, dict) and isinstance(value.get('answer_pt'), str) else ''}, key)
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        print_json('Teste 1 — leitura de uma fonte', {**safe_error(exc), 'ok': False}, key)
        return 1
    if not valid:
        print('A leitura mínima falhou; o teste completo foi dispensado para não gastar outra geração.')
        return 1

    captured = {}
    class MissingSource(Exception):
        pass

    def capture(prompt, selected_model, selected_key, schema):
        captured.update(prompt_version=local['info']['prompt_version'], chars=len(prompt),
                        sha256=hashlib.sha256(prompt.encode()).hexdigest()[:16],
                        expected_source_in_prompt=source in prompt or json.dumps(source, ensure_ascii=False)[1:-1] in prompt)
        print_json('Entrada real do teste 2', captured)
        if not captured['expected_source_in_prompt']:
            raise MissingSource()
        return generate(prompt, selected_model, selected_key, schema)

    print('Teste 2 usa o mesmo serviço do /chat, sem histórico anterior.', flush=True)
    try:
        reply = answer_question(local['country'], question, generator=capture, conversation=[])
    except MissingSource:
        print('Teste 2 não enviado: a fonte conhecida não chegou ao prompt real do assistente.')
        return 1
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        print_json('Teste 2 — assistente real', safe_error(exc), key)
        return 1
    print_json('Teste 2 — assistente real', {k: reply.get(k) for k in (
        'status', 'prompt_version', 'method', 'country_slug', 'retrieved_count', 'cited_count',
        'reply_type', 'message', 'error_code', 'reference')}, key)
    for claim in reply.get('claims', []):
        print_json('Resposta', {'text_pt': claim['text_pt'], 'sources': [
            {'origin': e.get('source_origin'), 'heading': e.get('heading'), 'quote': e.get('quote')}
            for e in claim.get('evidences', [claim['evidence']])]}, key)
    return 0 if reply.get('status') == 'ok' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--country', default='andorra')
    parser.add_argument('--question')
    parser.add_argument('--probe', action='store_true', help='Autoriza envio de um trecho e depois do contexto do país à IA.')
    parser.add_argument('--offline', action='store_true', help='Não compara com o servidor local; não combinar com --probe.')
    args = parser.parse_args()
    if args.offline and args.probe:
        parser.error('--offline não pode ser combinado com --probe.')
    from app.config import BACKEND_DIR
    from app.report_summary import DEFAULT_MODEL
    from dotenv import load_dotenv
    env_path = Path(BACKEND_DIR) / '.env'
    load_dotenv(env_path, override=False)
    model = os.getenv('GOOGLE_MODEL', '').strip() or DEFAULT_MODEL
    mode = os.getenv('GOOGLE_API_MODE', '').strip() or 'interactions'
    key = os.getenv('GOOGLE_API_KEY', '').strip() or os.getenv('GEMINI_API_KEY', '').strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]+', model) or mode not in ('interactions', 'generate-content'):
        print('Configuração de modelo/API inválida; valores não exibidos.')
        return 2
    question = args.question or ('Algo relacionado à natureza?' if args.country.casefold() in ('cyprus', 'chipre') else 'Posso beber na rua?')
    try:
        local = collect_local(args.country, question)
    except ModuleNotFoundError as exc:
        missing = exc.name if isinstance(exc.name, str) and re.fullmatch(r'[A-Za-z0-9._]+', exc.name) else 'não identificado'
        print('Módulo ausente: ' + missing)
        print('Backend esperado: ' + str(BACKEND_DIR))
        print('A instalação está incompleta. Mescle o pacote consolidado na raiz TCC V2 e confira a pasta backend/app.')
        return 2
    except (ImportError, AttributeError):
        print('Arquivos do contexto documental ausentes/incompatíveis. A instalação ainda não corresponde ao último pacote do assistente.')
        return 2
    except ValueError as exc:
        print('Não foi possível preparar o diagnóstico local. Confira o país e os documentos.')
        return 2
    print('Pasta de execução: ' + str(Path.cwd()))
    print('Backend carregado: ' + local['backend_dir'])
    print('Dados carregados: ' + local['data_dir'])
    print('Serviço carregado: ' + local['answers_path'])
    print('Modelo: ' + model + ' | API: ' + mode)
    print('Chave: ' + ('configurada (não exibida)' if key else 'ausente'))
    print('.env: ' + ('encontrado; variáveis do terminal prevalecem' if env_path.exists() else 'não encontrado'))
    print_json('Contexto local', {**local['info'], 'prompt_chars': len(local['prompt'])})
    print_json('Conteúdos no prompt', local['checks'])
    if local['sample']:
        print('Exemplo na fonte: ' + local['sample']['text'][:500])
    if not args.offline:
        print_json('Servidor http://127.0.0.1:8000', check_server(local))
    if not args.probe:
        print('Nenhuma chamada de IA. Use --probe para os dois testes controlados.')
        return 0
    if not key or not local['supports_conversation']:
        print('Testes dispensados: falta chave ou serviço compatível.')
        return 2
    print('Autorizado: até duas gerações com fontes públicas, no provedor configurado. O adaptador existente pode repetir uma vez após 503.', flush=True)
    return probe(local, question, model, key)


if __name__ == '__main__':
    raise SystemExit(main())
