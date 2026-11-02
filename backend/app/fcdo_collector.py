"""Coleta de documentos oficiais. Não calcula risco nem usa IA."""
from datetime import datetime, timezone
import hashlib
import json
import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.gov.uk/foreign-travel-advice"
MONTHS = {name: index for index, name in enumerate((
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december"
), 1)}


class CollectionError(ValueError):
    """Página não contém um documento oficial reconhecível."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize(text):
    return " ".join(text.split())


def date_from_label(text):
    match = re.fullmatch(r"(\d{1,2}) ([A-Za-z]+) (\d{4})", normalize(text))
    if not match or match[2].lower() not in MONTHS:
        return None
    try:
        return datetime(int(match[3]), MONTHS[match[2].lower()], int(match[1])).date().isoformat()
    except ValueError:
        return None


def official_url(url, slug):
    parsed = urlparse(url)
    root = f"/foreign-travel-advice/{slug}"
    return (parsed.scheme == "https" and parsed.netloc == "www.gov.uk"
            and (parsed.path.rstrip("/") == root or parsed.path.startswith(root + "/")))


def parse_page(html, url):
    """Extrai todos os blocos editoriais, mantendo títulos, listas e metadados."""
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main")
    if main is None:
        raise CollectionError("Não foi encontrado o conteúdo principal da página.")
    headings = main.find_all("h1")
    if not headings:
        raise CollectionError("Página sem identificação de país.")
    country = normalize(headings[0].get_text(" ", strip=True))
    title = normalize(headings[-1].get_text(" ", strip=True))
    dates = {"published_at": None, "updated_at": None, "still_current_at": None}
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            continue
        values = value if isinstance(value, list) else [value]
        for item in values:
            if isinstance(item, dict) and item.get("@type") == "Article":
                dates["published_at"] = item.get("datePublished") or None
                dates["updated_at"] = item.get("dateModified") or None
    latest_update = None
    for term in main.select(".gem-c-metadata dt"):
        definition = term.find_next_sibling("dd")
        if definition is None:
            continue
        label = normalize(term.get_text(" ", strip=True)).lower().rstrip(":")
        text = normalize(definition.get_text(" ", strip=True))
        if label == "still current at":
            dates["still_current_at"] = date_from_label(text)
        elif label == "updated" and dates["updated_at"] is None:
            dates["updated_at"] = date_from_label(text)
        elif label == "latest update":
            latest_update = text or None
    for node in main.select(".govuk-visually-hidden, script, style"):
        node.decompose()
    warnings = []
    for node in main.select(".gem-c-warning-text .govuk-warning-text__text"):
        text = normalize(node.get_text(" ", strip=True))
        if text and text not in [item["text"] for item in warnings]:
            warnings.append({"text": text, "source_url": url})
    lines, sections = [], []
    current = None
    parent_heading = None
    for container in main.select(".gem-c-govspeak"):
        if container.find_parent(class_="gem-c-govspeak") is not None:
            continue
        for block in container.find_all(["h2", "h3", "h4", "h5", "p", "li", "tr"]):
            if block.find_parent(class_="gem-c-warning-text") is not None:
                continue
            if block.name == "p" and block.find_parent(["li", "td", "th"]):
                continue
            if block.name == "li" and block.find_parent("li"):
                continue
            if block.name == "tr" and block.find_parent("tr"):
                continue
            text = normalize(block.get_text(" ", strip=True))
            if not text:
                continue
            if block.name.startswith("h"):
                level = int(block.name[1])
                if level == 2:
                    parent_heading = text
                anchor = block.get("id")
                current = {"heading": text, "level": level,
                    "parent_heading": parent_heading if level > 2 else None,
                    "source_url": url + ("#" + anchor if anchor else ""), "text": ""}
                sections.append(current)
                lines.append(text)
            else:
                line = ("- " if block.name == "li" else "") + text
                lines.append(line)
                if current is None:
                    current = {"heading": title, "level": 1, "parent_heading": None,
                               "source_url": url, "text": ""}
                    sections.append(current)
                current["text"] += ("\n" if current["text"] else "") + line
    body = "\n".join(lines)
    if not body or not any(item["text"] for item in sections):
        raise CollectionError("Corpo do relatório ausente ou layout não reconhecido.")
    links = {}
    for slug in ("safety-and-security", "regional-risks"):
        for link in main.find_all("a", href=True):
            candidate = urljoin(url, link["href"])
            if urlparse(candidate).path.rstrip("/").endswith("/" + slug):
                links[slug] = candidate
                break
    return {"status": "ok", "country": country, "title": title, "url": url,
        "language": "en", "source_dates": dates, "latest_update": latest_update,
        "warnings": warnings, "sections": sections, "text": body,
        "text_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "linked_pages": links}


def fetch_html(session, url):
    response = session.get(url, timeout=(10, 30))
    response.raise_for_status()
    if urlparse(response.url).netloc != "www.gov.uk":
        raise CollectionError("A resposta redirecionou para fora da fonte oficial.")
    if "text/html" not in response.headers.get("Content-Type", "").lower():
        raise CollectionError("A resposta não é uma página HTML.")
    return response.content


def collect_country(slug, fetcher=None):
    """Retorna um snapshot; falhas permanecem explícitas, sem afirmar segurança."""
    if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", slug):
        raise ValueError("Use o identificador do país na URL oficial, por exemplo: lebanon.")
    session = requests.Session()
    session.headers.update({"User-Agent": "TravelSafetyAI-AcademicPrototype/0.2"})
    fetcher = fetcher or (lambda url: fetch_html(session, url))
    root_url = f"{BASE_URL}/{slug}"
    pages, errors = {}, []

    def collect_page(key, url):
        if not official_url(url, slug):
            errors.append({"page": key, "url": url, "type": "invalid_source_url",
                           "message": "Link não pertence ao país na fonte oficial."})
            return None
        try:
            document = parse_page(fetcher(url), url)
            document["collected_at"] = utc_now()
            if pages and document["country"] != pages["warnings-and-insurance"]["country"]:
                raise CollectionError("A página recebida pertence a outro país.")
            pages[key] = document
            return document
        except (requests.RequestException, CollectionError) as exc:
            errors.append({"page": key, "url": url, "type": type(exc).__name__,
                           "message": "Falha de rede/HTTP ou documento não reconhecido."})
            return None
    try:
        first = collect_page("warnings-and-insurance", root_url)
        if first:
            links = first["linked_pages"]
            collect_page("safety-and-security", links.get(
                "safety-and-security", root_url + "/safety-and-security"))
            if "regional-risks" in links:
                collect_page("regional-risks", links["regional-risks"])
        status = "unavailable" if not first else ("partial" if errors else "ok")
        warnings = first["warnings"] if first else []
        return {"schema_version": 1, "country_slug": slug,
            "country": first["country"] if first else None,
            "source": "FCDO / GOV.UK", "url": root_url,
            "collected_at": utc_now(), "collection_status": status,
            "source_dates": first["source_dates"] if first else {
                "published_at": None, "updated_at": None, "still_current_at": None},
            "official_warnings": warnings,
            "regional_page_status": ("collected" if "regional-risks" in pages else
                                     "unavailable" if any(e["page"] == "regional-risks" for e in errors)
                                     else "not_listed" if first else "unknown"),
            "pages": pages, "errors": errors,
            "attribution": "Contains public sector information licensed under the Open Government Licence v3.0.",
            "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"}
    finally:
        session.close()
