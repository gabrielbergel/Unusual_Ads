"""Atualiza países e notícias sob solicitação, sem gerar resumos de IA."""
import argparse

from app.config import DATA_DIR
from app.dataset_scope import scoped_collection_countries
from app.news import update_news
from scripts.ingest_countries import DEFAULT_COUNTRIES, ingest_countries
from scripts.export_dataset import export_dataset


def refresh_data(countries=None, data_dir=DATA_DIR, collector=None, news_fetcher=None):
    selected = scoped_collection_countries(data_dir)
    countries = list(countries) if countries is not None else selected or list(DEFAULT_COUNTRIES)
    if selected is not None and any(slug not in selected for slug in countries):
        raise ValueError("Há país fora do recorte ou sem página FCDO própria.")
    results = ingest_countries(countries, data_dir, collector)
    news = update_news(data_dir, news_fetcher)
    dataset = export_dataset(data_dir)
    return {"countries": results, "news": news, "dataset": dataset,
            "ok": all(item["published"] for item in results) and news["status"] == "ok"}


def main():
    parser = argparse.ArgumentParser(description="Atualiza documentos oficiais e notícias, sem chamada de IA.")
    parser.add_argument("--countries", nargs="+", default=None)
    args = parser.parse_args()
    try:
        result = refresh_data(args.countries)
    except ValueError as exc:
        parser.error(str(exc))
    for item in result["countries"]:
        print(f"{item['country_slug']}: " + ("OK" if item["published"] else "FALHA — base anterior preservada"))
    news = result["news"]
    print(f"Notícias: {news['count']} manchetes" if news["status"] == "ok" else f"Notícias: {news['message']}")
    print("Atualização concluída." if result["ok"] else "Atualização com falhas. Confira os itens acima.")
    print("Nenhuma chamada de IA foi realizada. Recarregue o site com Ctrl + F5.")
    print(f"Dataset oficial: {result['dataset']['count']} países | {result['dataset']['file']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
