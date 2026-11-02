"""Validação manual da resposta RAG; envia pergunta e trechos ao provedor somente com --generate."""
import argparse
from pathlib import Path

from app.config import BACKEND_DIR
from app.destinations import find_destination
from app.grounded_answers import answer_question


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--generate", action="store_true", help="Autoriza enviar a pergunta e os trechos ao provedor configurado.")
    args = parser.parse_args()
    if not args.generate:
        parser.error("Use --generate para enviar pergunta e trechos ao provedor. Para busca sem IA, use scripts.search_sources.")
    country = find_destination(args.country)
    if not country:
        parser.error("País não disponível no recorte local.")
    from dotenv import load_dotenv
    load_dotenv(Path(BACKEND_DIR) / ".env", override=False)
    print("Consulta à IA autorizada: pergunta e trechos recuperados serão enviados ao provedor configurado. Não inclua dados pessoais.", flush=True)
    try:
        result = answer_question(country, args.question, args.top_k)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"País: {result['country']} | Estado: {result['status']}")
    print(result['message'])
    if result.get('coverage_note'):
        print(result['coverage_note'])
    for index, claim in enumerate(result['claims'], 1):
        print(f"\n{index}. {claim['text_pt']}")
        for evidence in claim.get('evidences', [claim['evidence']]):
            print(f"[{evidence['source_origin'].upper()}] {evidence['heading']}")
            print(f"Evidência: {evidence['quote']}")
            print(f"Fonte: {evidence['source_url']}")
            print(f"Atualização na fonte: {(evidence.get('source_dates') or {}).get('updated_at') or 'não informada'} | Coleta: {evidence.get('collected_at') or 'não informada'}")
    if result.get('error_code'):
        print(f"Código: {result['error_code']} | Referência: {result['reference']}")
    print(f"\n{result['limitation']}")


if __name__ == '__main__':
    main()
