"""Recorte do catálogo definido por dados locais, sem apagar snapshots anteriores."""
import json
from .config import DATA_DIR


def load_scope(data_dir=DATA_DIR):
    path = data_dir / "dataset_scope.json"
    if not path.exists():
        return None
    scope = json.loads(path.read_text(encoding="utf-8"))
    countries = scope.get("countries")
    if scope.get("region") != "europe" or not isinstance(countries, list) or not countries:
        raise ValueError("Recorte de países inválido; confira data/dataset_scope.json.")
    slugs = [item.get("slug") for item in countries if isinstance(item, dict)]
    if len(slugs) != len(countries) or any(not isinstance(slug, str) or not slug for slug in slugs) or len(set(slugs)) != len(slugs):
        raise ValueError("Identificadores duplicados ou inválidos no recorte de países.")
    return scope


def scoped_collection_countries(data_dir=DATA_DIR):
    scope = load_scope(data_dir)
    return [item["fcdo_slug"] for item in scope["countries"] if item.get("fcdo_slug")] if scope else None
