"""Exporta apenas os documentos oficiais locais; não infere risco ou preços."""
from datetime import datetime, timezone
from pathlib import Path

from app.config import DATA_DIR
from app.destinations import load_destinations
from scripts.ingest_safety import save_snapshot


def export_dataset(data_dir=DATA_DIR):
    """Exporta somente os documentos completos publicados no catálogo atual."""
    root = Path(data_dir)
    records = load_destinations(root)
    countries = [{"country": item["country"], "display_name": item["display_name"],
                  "country_slug": item["country_slug"], "official_report": item["official_report"],
                  "official_reports": item.get("official_reports", [item["official_report"]]),
                  "us_source_status": item.get("us_source_status"),
                  "uk_source_status": item.get("uk_source_status"),
                  "coverage_status": item.get("coverage_status", "available"), "coverage_note": item.get("coverage_note")}
                 for item in records if item["data_kind"] == "official_snapshot"
                 and item["official_report"]["collection_status"] == "ok"]
    limited = sum(item.get("coverage_status") == "limited" for item in countries)
    destination = root / "countries_dataset.json"
    save_snapshot({"schema_version": 1, "exported_at": datetime.now(timezone.utc).isoformat(),
                   "source": "FCDO / GOV.UK + U.S. Department of State", "countries": countries,
                   "coverage_counts": {"available": len(countries) - limited, "limited": limited},
                   "excluded_records": len(records) - len(countries)}, destination)
    return {"file": str(destination.resolve()), "count": len(countries), "limited_count": limited,
            "excluded_records": len(records) - len(countries)}


def main():
    result = export_dataset()
    print(f"Destinos com fontes oficiais: {result['count']}")
    print(f"Entre eles, cobertura limitada: {result['limited_count']}")
    print(f"Amostras antigas/coletas incompletas excluídas: {result['excluded_records']}")
    print(f"Dataset: {result['file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
