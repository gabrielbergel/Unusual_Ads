"""Comparação isolada do chat. Sem --generate, somente inspeção local de evidências."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import uuid

from app.config import BACKEND_DIR, DATA_DIR
from app.context_evaluation import EVAL_VERSION, PROMPT_VERSION, load_cases, compare_case, markdown_report, redact
from app.destinations import find_destination
from app.report_summary import DEFAULT_MODEL


def main():
    dataset = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=[case['id'] for case in dataset['cases']])
    parser.add_argument('--top-k', type=int, default=6, choices=range(1, 9))
    parser.add_argument('--method', choices=['both', 'lexical', 'full'], default='both', help='Executar ambos ou somente um método, sem sobrescrever relatórios anteriores.')
    parser.add_argument('--generate', action='store_true', help='Autoriza até duas gerações para UM caso selecionado; --method limita a uma.')
    parser.add_argument('--output-dir', type=Path, default=DATA_DIR / 'evaluation')
    args = parser.parse_args()
    if args.generate and not args.case:
        parser.error('Selecione --case para limitar esta etapa a duas gerações.')
    model, mode, key = None, None, None
    if args.generate:
        from dotenv import load_dotenv
        load_dotenv(Path(BACKEND_DIR) / '.env', override=False)
        model = os.getenv('GOOGLE_MODEL', '').strip() or DEFAULT_MODEL
        mode = os.getenv('GOOGLE_API_MODE', '').strip() or 'interactions'
        key = os.getenv('GOOGLE_API_KEY', '').strip() or os.getenv('GEMINI_API_KEY', '').strip()
        if not key or not re.fullmatch(r'[A-Za-z0-9._-]+', model) or mode not in ('interactions', 'generate-content'):
            parser.error('Confira chave/modelo/API no .env; valores privados não serão exibidos.')
        count = 2 if args.method == 'both' else 1
        permission = 'Autorizada uma geração.' if count == 1 else 'Autorizadas até duas gerações.'
        print(permission + ' O adaptador existente pode repetir uma vez após HTTP 503.', flush=True)
    report = {'evaluation_version': EVAL_VERSION, 'source_prompt_version': PROMPT_VERSION,
              'dataset_version': dataset['version'], 'selection': dataset['selection'],
              'generated_at': datetime.now(timezone.utc).isoformat(), 'generate': args.generate,
              'model': model, 'api_mode': mode, 'top_k': args.top_k, 'selected_method': args.method,
              'tokens_and_cost': 'not_measured; prompt_chars is not a token/cost estimate', 'cases': []}
    countries = {}
    for index, case in enumerate(dataset['cases']):
        if args.case and case['id'] != args.case:
            continue
        if case['country'] not in countries:
            countries[case['country']] = find_destination(case['country'])
        country = countries[case['country']]
        if not country:
            parser.error('Um país do piloto não está disponível na base local. Nenhuma coleta será feita.')
        result = compare_case(country, case, index, args.top_k, args.generate, model, key,
                              methods=None if args.method == 'both' else [args.method])
        report['cases'].append(result)
        for trial in result['trials']:
            coverage = trial['evidence_selection']
            print(f"{case['id']} | {trial['method']} | trechos={len(trial['selected_chunks'])} | grupos={coverage['selected_groups']}/{coverage['expected_groups']} | geração={trial['generation']['status']}", flush=True)
            if trial['generation'].get('error_code'):
                print('  Erro: ' + trial['generation']['error_code'] + ' | regra: ' + trial['generation'].get('validation_code', 'não aplicável'), flush=True)
            if not coverage['annotation_matches_corpus']:
                print('  Anotação não localizada nesta versão da base: revisar antes de pontuar.', flush=True)
    report = redact(report, key)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stem = 'context_comparison_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    json_path, md_path = args.output_dir / (stem + '.json'), args.output_dir / (stem + '.md')
    with json_path.open('x', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    with md_path.open('x', encoding='utf-8') as handle:
        handle.write(markdown_report(report))
    print('JSON: ' + str(json_path.resolve()))
    print('Leitura: ' + str(md_path.resolve()))
    print('Revisão de fidelidade e pertinência: manual. Nenhuma nota semântica automática foi atribuída.')
    incomplete = any(trial['generation']['status'] in ('error', 'not_run_after_provider_error')
                     for case in report['cases'] for trial in case['trials'])
    if incomplete:
        print('Comparação de geração incompleta; falhas preservadas no relatório, sem notas inventadas.')
    return 1 if incomplete else 0


if __name__ == '__main__':
    raise SystemExit(main())
