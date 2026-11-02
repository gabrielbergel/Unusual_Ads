"""Manchetes do RSS público; sem síntese, inferência de risco ou chamada de IA."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

from .config import DATA_DIR
from .freshness import freshness, failed_since
from scripts.ingest_safety import save_snapshot

FEED_URL = "https://agenciabrasil.ebc.com.br/rss/internacional/feed.xml"
SOURCE = "Agência Brasil / EBC — Internacional"
MAX_BYTES = 2_000_000


def valid_link(url):
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.netloc == "agenciabrasil.ebc.com.br"
            and parsed.path.startswith("/internacional/noticia/"))


def parse_feed(payload):
    if len(payload) > MAX_BYTES or b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        raise ValueError("Feed fora do formato previsto.")
    root = ET.fromstring(payload)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Documento não é RSS reconhecido.")
    items, seen = [], set()
    for node in root.findall("channel/item"):
        title = " ".join(BeautifulSoup(node.findtext("title", ""), "html.parser").get_text(" ").split())
        link = node.findtext("link", "").strip()
        if not title or not valid_link(link) or link in seen:
            continue
        date = None
        try:
            stamp = parsedate_to_datetime(node.findtext("pubDate", ""))
            if stamp.tzinfo is not None:
                date = stamp.astimezone(timezone.utc).isoformat()
        except (TypeError, ValueError, OverflowError):
            pass
        seen.add(link)
        items.append({"title": title, "url": link, "published_at": date, "source": SOURCE})
    items.sort(key=lambda item: item["published_at"] or "", reverse=True)
    if not items:
        raise ValueError("Nenhuma manchete válida foi recuperada.")
    return items[:8]


def fetch_feed():
    with requests.get(FEED_URL, timeout=(10, 25), stream=True,
                      headers={"User-Agent": "TravelSafetyAI-AcademicPrototype/0.3"}) as response:
        response.raise_for_status()
        if urlparse(response.url).netloc != "agenciabrasil.ebc.com.br":
            raise ValueError("Redirecionamento inesperado.")
        parts, size = [], 0
        for chunk in response.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("Feed excede o limite de tamanho.")
            parts.append(chunk)
        return b"".join(parts)


def update_news(data_dir=DATA_DIR, fetcher=None):
    root = Path(data_dir) / "news"
    attempted_at = datetime.now(timezone.utc).isoformat()
    try:
        items = parse_feed((fetcher or fetch_feed)())
        snapshot = {"source": SOURCE, "feed_url": FEED_URL, "collected_at": attempted_at, "items": items}
        save_snapshot(snapshot, root / "headlines.json")
    except (requests.RequestException, ValueError, ET.ParseError, OSError):
        # Registra falha sem substituir as manchetes publicadas anteriormente.
        try:
            save_snapshot({"status": "failed", "attempted_at": attempted_at}, root / "last_attempt.json")
        except OSError:
            pass
        return {"status": "failed", "message": "Não foi possível atualizar. A coleta anterior foi preservada."}
    try:
        save_snapshot({"status": "ok", "attempted_at": attempted_at}, root / "last_attempt.json")
    except OSError:
        pass
    return {"status": "ok", "count": len(items), "collected_at": attempted_at}


def load_news(data_dir=DATA_DIR):
    root = Path(data_dir) / "news"
    try:
        snapshot = json.loads((root / "headlines.json").read_text(encoding="utf-8"))
        items = snapshot["items"]
        if not isinstance(items, list) or not items or any(
            not isinstance(item, dict) or not isinstance(item.get("title"), str)
            or not isinstance(item.get("url"), str) or not valid_link(item["url"]) for item in items
        ):
            raise ValueError("Snapshot inválido.")
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "unavailable", "items": [], "message": "Nenhuma coleta de notícias disponível."}
    failed = False
    try:
        attempt = json.loads((root / "last_attempt.json").read_text(encoding="utf-8"))
        failed = attempt.get("status") == "failed" and failed_since(attempt, snapshot.get("collected_at"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return {"status": "ok", "items": items[:8], "source": SOURCE,
            "collected_at": snapshot.get("collected_at"), "last_update_failed": failed,
            "freshness": freshness(snapshot.get("collected_at"))}
