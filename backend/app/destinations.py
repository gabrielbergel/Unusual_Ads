"""Consulta local que reúne snapshots oficiais e amostras legadas."""
import json
import unicodedata

from .config import DATA_DIR
from .freshness import freshness, failed_since
from .us_advisories import load_us_report
from .natural_disasters import disaster_complement
from .weather import LOCATIONS, forecast_url
from .dataset_scope import load_scope
from .source_coverage import explicit_vatican_report

DISPLAY_NAMES = {
    "lebanon": "Líbano", "portugal": "Portugal", "japan": "Japão",
    "brazil": "Brasil", "ukraine": "Ucrânia", "united-states": "Estados Unidos",
    "albania": "Albânia", "france": "França", "spain": "Espanha",
    "afghanistan": "Afeganistão", "algeria": "Argélia", "andorra": "Andorra", "angola": "Angola",
    "usa": "Estados Unidos", "canada": "Canadá", "mexico": "México",
    "argentina": "Argentina", "chile": "Chile", "uruguay": "Uruguai",
    "peru": "Peru", "colombia": "Colômbia", "italy": "Itália",
    "germany": "Alemanha", "turkey": "Turquia", "china": "China",
    "south-korea": "Coreia do Sul", "india": "Índia", "thailand": "Tailândia",
    "australia": "Austrália", "egypt": "Egito", "south-africa": "África do Sul",
}
SEARCH_ALIASES = {
    "usa": ["EUA", "United States", "United States of America", "united-states"],
    "netherlands": ["Holanda", "The Netherlands"],
    "czechia": ["República Tcheca", "República Checa", "Czech Republic"],
    "turkey": ["Türkiye", "Turkiye"],
}


def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value)
                   if not unicodedata.combining(c)).strip().casefold()


def load_destinations(data_dir=DATA_DIR):
    """Reúne as fontes locais e limita os destinos ao catálogo configurado."""
    scope = load_scope(data_dir)
    catalog = {item["slug"]: item for item in scope["countries"]} if scope else None
    records = {}
    legacy = data_dir / "final_dataset.json"
    if legacy.exists() and scope is None:
        for item in json.loads(legacy.read_text(encoding="utf-8")):
            country = item["country"]
            records[normalized(country)] = {
                **item, "display_name": country, "search_names": [country],
                "data_kind": "legacy_sample", "official_report": None,
                "housing": {"status": "unavailable", "price": None},
            }
    for path in sorted((data_dir / "fcdo").glob("*.json")):
        if catalog is not None and path.stem not in catalog:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        slug = report["country_slug"]
        if catalog is not None and (slug not in catalog or report.get("collection_status") != "ok"):
            continue
        country = report.get("country") or slug.replace("-", " ").title()
        entry = catalog.get(slug, {}) if catalog is not None else {}
        display = entry.get("name_pt") or DISPLAY_NAMES.get(slug, country)
        old_key = next((key for key, item in records.items()
                        if normalized(item["country"]) == normalized(country)), None)
        previous = records.pop(old_key, {}) if old_key is not None else {}
        failed = False
        try:
            attempt = json.loads((data_dir / "fcdo_attempts" / f"{slug}.json").read_text(encoding="utf-8"))
            failed = attempt.get("collection_status") != "ok" and failed_since(attempt, report.get("collected_at"))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        records[normalized(country)] = {
            **previous, "country": country, "display_name": display,
            "country_slug": slug, "search_names": list(dict.fromkeys(
                [country, display, slug, *([entry["name_en"]] if entry.get("name_en") else []), *SEARCH_ALIASES.get(slug, [])])),
            "daily_cost_usd": previous.get("daily_cost_usd"), "tier": previous.get("tier"),
            "data_kind": "official_snapshot", "official_report": report,
            "freshness": freshness(report.get("collected_at")), "last_update_failed": failed,
            "housing": {"status": "unavailable", "price": None},
        }
    # Países sem página FCDO própria não recebem uma URL fictícia.
    if catalog is not None:
        for slug in ("united-kingdom", "vatican-city"):
            if slug not in catalog:
                continue
            entry = catalog[slug]
            if slug == "united-kingdom":
                primary, _ = load_us_report(slug, data_dir)
            else:
                try:
                    italy = json.loads((data_dir / "fcdo/italy.json").read_text(encoding="utf-8"))
                    primary = explicit_vatican_report(italy)
                except (OSError, ValueError, TypeError):
                    primary = None
            if not primary:
                continue
            records[normalized(entry["name_en"])] = {
                "country": entry["name_en"], "country_slug": slug, "display_name": entry["name_pt"],
                "search_names": [slug, entry["name_en"], entry["name_pt"], *({
                    "united-kingdom": ["UK", "Grã-Bretanha", "Great Britain"],
                    "vatican-city": ["Santa Sé", "Holy See", "Vatican City (Holy See)"]
                }[slug])],
                "data_kind": "official_snapshot", "official_report": primary,
                "freshness": freshness(primary.get("collected_at")), "last_update_failed": False,
                "housing": {"status": "unavailable", "price": None},
                "coverage_note": primary.get("coverage_note"),
                "coverage_status": "limited" if slug == "vatican-city" else "available",
            }
    for item in records.values():
        if item.get('official_report'):
            primary = item['official_report']
            us_report, us_status = load_us_report(item['country_slug'], data_dir)
            is_us_primary = primary.get('source_origin') == 'us'
            item['official_reports'] = [primary] + ([us_report] if us_report and not is_us_primary else [])
            item['us_source_status'] = us_status
            item['uk_source_status'] = ({'status': 'not_applicable',
                'message': 'O FCDO publica orientações de viagens ao exterior; o panorama do Reino Unido utiliza a fonte americana.'}
                if item['country_slug'] == 'united-kingdom' else {'status': 'limited' if item.get('coverage_status') == 'limited' else 'ok'})
            if is_us_primary:
                item['last_update_failed'] = us_status.get('last_update_failed', False)
            disaster, disaster_status = disaster_complement(item['country_slug'], item['official_reports'], data_dir)
            if disaster:
                item['official_reports'].append(disaster)
            item['disaster_source_status'] = disaster_status
            location = LOCATIONS.get(item['country_slug'])
            item['planning_city'] = location[0] if location else None
            item['weather_forecast_url'] = forecast_url(item['country_slug'])
    return sorted(records.values(), key=lambda item: (
        item["data_kind"] != "official_snapshot", item["display_name"]))


def find_destination(country_name, data_dir=DATA_DIR):
    """Localiza um destino por slug, nome traduzido ou alias, ignorando acentos."""
    query = normalized(country_name)
    return next((item for item in load_destinations(data_dir)
                 if query in [normalized(name) for name in item["search_names"]]), None)
