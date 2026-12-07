"""Coleta sequencial de países, preservando o snapshot publicado em caso de falha."""
import argparse
from pathlib import Path
import re

from app.config import DATA_DIR
from app.dataset_scope import scoped_collection_countries
from app.fcdo_collector import collect_country
from scripts.ingest_safety import save_snapshot
from scripts.export_dataset import export_dataset

DEFAULT_COUNTRIES = ("lebanon", "portugal", "japan", "brazil", "ukraine",
                     "afghanistan", "albania", "algeria", "andorra", "angola",
                     "france", "spain", "italy", "germany", "turkey", "usa",
                     "canada", "mexico", "argentina", "chile", "uruguay", "peru",
                     "colombia", "china", "south-korea", "india", "thailand",
                     "australia", "egypt", "south-africa")


def ingest_countries(countries, data_dir=DATA_DIR, collector=None):
    """Publica coletas completas; registra falhas sem substituir o documento anterior."""
    countries = list(dict.fromkeys(countries))
    if not countries or any(not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", slug) for slug in countries):
        raise ValueError("Use identificadores da URL GOV.UK, como lebanon, japan ou brazil.")
    collector = collector or collect_country
    root = Path(data_dir)
    results = []
    for slug in countries:
        snapshot = collector(slug)
        complete = snapshot["collection_status"] == "ok"
        # Tentativas incompletas não entram no catálogo nem substituem alertas existentes.
        destination = root / ("fcdo" if complete else "fcdo_attempts") / f"{slug}.json"
        try:
            save_snapshot(snapshot, destination)
        except OSError:
            results.append({"country_slug": slug, "status": "write_error", "published": False,
                            "message": "Falha ao salvar; confira acesso e espaço na pasta data."})
            continue
        results.append({"country_slug": slug, "status": snapshot["collection_status"],
                        "published": complete, "file": str(destination.resolve()),
                        "pages": len(snapshot["pages"]),
                        "warnings": len(snapshot["official_warnings"])})
    return results


def main():
    parser = argparse.ArgumentParser(description="Atualiza países com documentos oficiais, sem chamar IA.")
    parser.add_argument("--countries", nargs="+", default=None,
                        help="Identificadores GOV.UK. Por padrão respeita o recorte em data/dataset_scope.json.")
    args = parser.parse_args()
    selected = scoped_collection_countries()
    requested = args.countries if args.countries is not None else selected or list(DEFAULT_COUNTRIES)
    if selected is not None and any(slug not in selected for slug in requested):
        parser.error("Há país fora do recorte ou sem página FCDO própria; confira dataset_scope.json.")
    try:
        results = ingest_countries(requested)
    except ValueError as exc:
        parser.error(str(exc))
    for result in results:
        label = "OK — disponível no site" if result["published"] else "FALHA — base anterior preservada"
        print(f"{result['country_slug']}: {label}")
        if "file" in result:
            print(f"  Páginas: {result['pages']} | Avisos: {result['warnings']}")
            print(f"  Arquivo: {result['file']}")
        else:
            print(f"  {result['message']}")
    published = sum(result["published"] for result in results)
    print(f"Atualizados: {published}/{len(results)}. Nenhuma chamada de IA foi realizada.")
    dataset = export_dataset()
    print(f"Dataset oficial: {dataset['count']} países | {dataset['file']}")
    print("Recarregue a página do site para atualizar as sugestões de países.")
    return 0 if published == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
