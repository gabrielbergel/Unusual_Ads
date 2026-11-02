"""Complemento GDACS local, somente quando as fontes de viagem não cobrem desastres."""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import json
import re
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from .config import DATA_DIR
from .weather import LOCATIONS

NS = {"g": "http://www.gdacs.org"}
FEED_URL = "https://www.gdacs.org/xml/rss.xml"
HAZARDS = re.compile(r"earthquake|natural disaster|extreme weather|wildfire|flood|tsunami|cyclone|hurricane|volcan|avalanche|landslide|tornado|drought", re.I)


def has_hazard_guidance(reports):
    return any(HAZARDS.search(" ".join(str(section.get(key) or "") for key in ("heading", "parent_heading", "text")))
               for report in reports for page in report.get("pages", {}).values()
               for section in page.get("sections", []) if section.get("text"))


def safe_url(value):
    url = urlsplit(value)
    return url.scheme == "https" and url.hostname in ("www.gdacs.org", "gdacs.org") and not url.username and not url.password and url.port in (None, 443)


def parse_feed(content, now=None):
    if len(content) > 4_000_000 or re.search(br"<!DOCTYPE|<!ENTITY", content, re.I):
        raise ValueError("Unsafe XML")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError("Invalid feed") from exc
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Invalid feed")
    now = now or datetime.now(timezone.utc)
    events = {}
    for item in root.findall("./channel/item"):
        def field(name):
            return (item.findtext(name, default="", namespaces=NS) or "").strip()
        iso3 = field("g:iso3")
        # Não infere países por proximidade, texto livre ou caixas geográficas.
        if not re.fullmatch(r"[A-Z]{3}", iso3) or field("g:iscurrent").lower() != "true":
            continue
        title, text, url = field("title"), field("description"), field("link")
        try:
            updated = parsedate_to_datetime(field("g:datemodified") or field("pubDate"))
            if updated.tzinfo is None or not now - timedelta(days=7) <= updated <= now + timedelta(minutes=10):
                continue
            if not safe_url(url):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        if not title or not text:
            continue
        key = (iso3, field("g:eventtype"), field("g:eventid"))
        if not key[1] or not key[2]:
            continue
        event = {"iso3": iso3, "title": title, "text": text, "url": url,
                 "updated_at": updated.isoformat(), "level": field("g:alertlevel"),
                 "country": field("g:country"), "from_date": field("g:fromdate"), "to_date": field("g:todate")}
        if key not in events or event["updated_at"] > events[key]["updated_at"]:
            events[key] = event
    return {"collected_at": now.isoformat(), "events": sorted(events.values(), key=lambda e: e["updated_at"], reverse=True)}


def disaster_complement(slug, reports, data_dir=DATA_DIR):
    if has_hazard_guidance(reports):
        return None, {"status": "covered", "message": "Orientações de desastres já presentes nas fontes de viagem."}
    try:
        data = json.loads((data_dir / "gdacs/events.json").read_text(encoding="utf-8"))
        collected = datetime.fromisoformat(data["collected_at"])
        now = datetime.now(timezone.utc)
        if collected.tzinfo is None or now - collected > timedelta(hours=24) or collected > now + timedelta(minutes=10):
            return None, {"status": "stale", "message": "A coleta complementar de desastres precisa ser atualizada. Isso não confirma ausência de risco."}
        location = LOCATIONS.get(slug)
        events = [e for e in data["events"] if location and e["iso3"] == location[3] and safe_url(e["url"])
                  and now - timedelta(days=7) <= datetime.fromisoformat(e["updated_at"]) <= now + timedelta(minutes=10)]
        if not events:
            return None, {"status": "no_events", "message": "Nenhum evento correspondente foi recuperado no feed GDACS consultado. Isso não confirma ausência de desastres ou riscos."}
        sections = [{"heading": e["title"], "parent_heading": "Natural disasters — GDACS",
                     "text": e["text"], "source_url": e["url"]} for e in events]
        report = {"source": "GDACS / ONU e Comissão Europeia", "source_origin": "gdacs", "url": "https://www.gdacs.org/",
                  "country_slug": slug, "collection_status": "ok", "collected_at": data["collected_at"],
                  "source_dates": {"updated_at": max(e["updated_at"] for e in events)},
                  "official_warnings": [{"text": e["title"], "source_url": e["url"], "source_origin": "gdacs",
                                         "updated_at": e["updated_at"]} for e in events],
                  "pages": {"natural-disasters": {"title": "Eventos de desastres naturais", "url": "https://www.gdacs.org/",
                            "source_dates": {"updated_at": max(e["updated_at"] for e in events)}, "sections": sections}}}
        return report, {"status": "ok"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, {"status": "unavailable", "message": "Sem coleta complementar de desastres disponível. Consulte as fontes oficiais; ausência de dados não indica ausência de risco."}
