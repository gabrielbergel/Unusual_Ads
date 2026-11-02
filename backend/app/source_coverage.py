"""Coberturas compartilhadas declaradas pelas fontes, sem propagar riscos de outro país."""
from copy import deepcopy
import re
import hashlib

US_SHARED = {
    "vatican-city": ("Italy", "https://travel.state.gov/en/international-travel/travel-advisories/italy.html"),
    "san-marino": ("Italy", "https://travel.state.gov/en/international-travel/travel-advisories/italy.html"),
    "monaco": ("France", "https://travel.state.gov/en/international-travel/travel-advisories/france.html"),
}


def explicit_vatican_report(italy):
    """Extrai somente menções explícitas; autoria, datas e URLs continuam italianas."""
    if italy.get("collection_status") != "ok" or italy.get("country_slug") != "italy":
        return None
    pages = {}
    for key, original in italy.get("pages", {}).items():
        sections = []
        for section in original.get("sections", []):
            lines = [line for line in section.get("text", "").splitlines() if re.search(r"\bVatican\b", line, re.I)]
            if lines:
                sections.append({**deepcopy(section), "text": "\n".join(lines)})
        if sections:
            text = "\n".join(s["text"] for s in sections)
            pages[key] = {**deepcopy(original), "sections": sections, "text": text,
                          "source_text_sha256": original.get("text_sha256"),
                          "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    if not pages:
        return None
    result = {**deepcopy(italy), "pages": pages, "source_origin": "uk",
              "official_warnings": [w for w in italy.get("official_warnings", []) if re.search(r"\bVatican\b", w.get("text", ""), re.I)],
              "document_scope": "explicit_vatican_mentions_in_italy_guidance",
              "coverage_note": "Fonte original: orientações do FCDO sobre a Itália, que declaram cobertura do Vaticano. Somente menções explícitas ao Vaticano foram extraídas; esta cobertura é limitada e não confirma ausência de risco.",
              "coverage_for": "vatican-city", "derived": True,
              "extraction_policy": "lines_explicitly_mentioning_vatican"}
    return result
