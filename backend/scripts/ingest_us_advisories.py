"""Atualiza avisos americanos dos destinos do recorte, sem usar IA."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

import requests

from app.config import DATA_DIR
from app.destinations import load_destinations
from app.dataset_scope import load_scope
from app.source_coverage import US_SHARED
from app.us_advisories import fetch_feed, parse_feed, normalized, make_report
from scripts.ingest_safety import save_snapshot
from scripts.export_dataset import export_dataset


def ingest_us_advisories(data_dir=DATA_DIR, fetcher=None):
    root = Path(data_dir)
    scope = load_scope(root)
    countries = ([{'country_slug': item['slug'], 'country': item['name_en']} for item in scope['countries']]
                 if scope else [c for c in load_destinations(root) if c['data_kind'] == 'official_snapshot'])
    error = None
    try:
        entries = parse_feed((fetcher or fetch_feed)())
    except (requests.RequestException, ValueError) as exc:
        entries = {}
        error = 'Falha de rede ou feed não reconhecido; documentos anteriores preservados.'
    results = []
    for country in countries:
        slug = country['country_slug']
        if slug == 'usa':
            results.append({'country_slug': slug, 'status': 'not_applicable'})
            continue
        entry = entries.get(normalized(country['country']))
        if entry is None and slug in US_SHARED:
            results.append({'country_slug': slug, 'status': 'covered_elsewhere'})
            continue
        if entry:
            report = make_report(entry, slug)
            save_snapshot(report, root / 'us_state' / f'{slug}.json')
            results.append({'country_slug': slug, 'status': 'ok'})
        else:
            save_snapshot({'country_slug': slug, 'collection_status': 'unavailable',
                           'collected_at': datetime.now(timezone.utc).isoformat(),
                           'message': error or 'Aviso não localizado de forma inequívoca no feed oficial.'},
                          root / 'us_state_attempts' / f'{slug}.json')
            results.append({'country_slug': slug, 'status': 'unavailable'})
    return results


def main():
    argparse.ArgumentParser(description='Atualiza avisos oficiais dos EUA, sem IA.').parse_args()
    results = ingest_us_advisories()
    for result in results:
        print(f"{result['country_slug']}: {result['status']}")
    count = sum(r['status'] == 'ok' for r in results)
    print(f'{count} avisos americanos coletados. Nenhuma chamada de IA realizada.')
    print(f"Dataset: {export_dataset()['file']}")
    return 1 if any(r['status'] == 'unavailable' for r in results) else 0


if __name__ == '__main__':
    raise SystemExit(main())
