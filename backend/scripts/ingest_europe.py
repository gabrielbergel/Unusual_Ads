"""Coleta manual do recorte europeu com uma consulta ao feed dos EUA; sem IA."""
from app.dataset_scope import load_scope, scoped_collection_countries
from app.fcdo_collector import collect_country
from app.destinations import load_destinations
from scripts.ingest_countries import ingest_countries
from scripts.ingest_us_advisories import ingest_us_advisories
from scripts.export_dataset import export_dataset


def main():
    scope = load_scope()
    if not scope:
        print("Configure o recorte europeu antes da coleta.")
        return 1
    def collector(slug):
        print(f"FCDO: {slug}…", flush=True)
        report = collect_country(slug)
        print(f"  {report['collection_status']} | {len(report['pages'])} páginas", flush=True)
        return report
    uk = ingest_countries(scoped_collection_countries(), collector=collector)
    us = ingest_us_advisories()
    for result in us:
        print(f"EUA: {result['country_slug']} | {result['status']}")
    result = export_dataset()
    countries = load_destinations()
    limited = sum(item.get('coverage_status') == 'limited' for item in countries)
    print(f"Publicados: {result['count']}/{len(scope['countries'])}; cobertura limitada: {limited}.")
    print("Vaticano: somente menções explícitas nas orientações italianas; fonte e abrangência preservadas.")
    print("Nenhuma chamada de IA realizada. Recarregue o site com Ctrl+F5.")
    return 1 if any(not item['published'] for item in uk) or any(item['status'] == 'unavailable' for item in us) else 0


if __name__ == '__main__':
    raise SystemExit(main())
