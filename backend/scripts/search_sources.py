"""Teste local da recuperação documental por pergunta; não chama IA nem APIs externas."""
import argparse
from app.destinations import find_destination
from app.retrieval import retrieve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--top-k", type=int, default=4)
    args = parser.parse_args()
    country = find_destination(args.country)
    if not country:
        parser.error("País não disponível no recorte local.")
    try:
        result = retrieve(country, args.question, args.top_k)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"País: {result['country']} | Estado: {result['status']}")
    print(result['message'])
    if result.get('coverage_note'):
        print(result['coverage_note'])
    for index, chunk in enumerate(result['chunks'], 1):
        print(f"\n{index}. [{chunk['source_origin'].upper()}] {chunk['heading']}")
        if chunk.get('parent_heading'):
            print(f"Contexto: {chunk['parent_heading']}")
        print(chunk['text'])
        if chunk.get('section_context'):
            print(f"Introdução da seção: {chunk['section_context']}")
        print(f"Fonte: {chunk['source_url']}")
        print(f"Atualização na fonte: {(chunk.get('source_dates') or {}).get('updated_at') or 'não informada'} | Coleta: {chunk.get('collected_at') or 'não informada'}")
    print("\nNenhuma chamada de IA ou consulta externa. Trechos em inglês preservados para conferência.")


if __name__ == '__main__':
    main()
