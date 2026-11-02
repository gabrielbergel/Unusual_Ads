"""Atualização manual do complemento GDACS; não realiza chamadas de IA."""
import json
import os
from pathlib import Path
import tempfile
import requests
from app.config import DATA_DIR
from app.natural_disasters import FEED_URL, parse_feed


def ingest(data_dir=DATA_DIR, fetcher=None):
    if fetcher:
        content = fetcher()
    else:
        response = requests.get(FEED_URL, timeout=(5, 20))
        response.raise_for_status()
        content = response.content
    data = parse_feed(content)
    folder = data_dir / "gdacs"
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(name, folder / "events.json")
    finally:
        Path(name).unlink(missing_ok=True)
    return data


if __name__ == "__main__":
    try:
        data = ingest()
        print(f"GDACS: coleta concluída | {len(data['events'])} eventos recuperados")
        print("Somente países sem orientações de desastres nas fontes de viagem recebem o complemento.")
        print("Nenhuma chamada de IA foi realizada. Recarregue a página do país.")
    except (requests.RequestException, ValueError, OSError):
        print("Coleta indisponível. O último arquivo válido foi preservado.")
        raise SystemExit(1)
