"""Recuperação lexical BM25 por país; sem rede, LLM ou previsão própria de risco."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import time
import unicodedata
from .freshness import freshness

LEXICON = json.loads(Path(__file__).with_name("retrieval_lexicon.json").read_text(encoding="utf-8"))
STOP = set("a o as os e ou de do da dos das em no na nos nas um uma uns umas para por com sem ao aos que qual quais como onde quando quanto quantos tem ha existe existem posso pode podem preciso quero saber sobre algum alguma esse essa este esta pais paises cidade visitar viajar viagem me se sao ser e isso the a an and or in on at to for of is are be can could should i my about what which how there it this that do does with from your you".split())


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in value if not unicodedata.combining(c))))


def tokens(value):
    result = []
    for word in normalize(value).split():
        if len(word) < 2 or word in STOP or word.isdigit():
            continue
        if len(word) >= 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        result.append(word)
    return result


def question_focus(question):
    """Heurística de intenção da consulta, não classificação do risco do destino."""
    text = normalize(question)
    if re.search(r"\b(horarios?|que horas|melhor epoca|quando visitar)\b", text):
        return "timing"
    if re.search(r"\b(onde|locais|lugares|regioes|bairros|areas)\b", text) and re.search(r"\b(evitar|perigos\w*|riscos?|crim\w*|segur\w*|furt\w*|roub\w*|assalt\w*)\b", text):
        return "locations"
    if re.search(r"\b(recomenda\w*|posso|devo|vale a pena|e seguro)\b", text) and re.search(r"\b(visitar|viajar|viagem|ir|viaje)\b", text):
        return "travel_advice"
    return "general"


def query_terms(question, country):
    normalized = normalize(question)
    ignored = set()
    for name in [country.get("country", ""), country.get("display_name", ""), country.get("country_slug", "")]:
        ignored.update(tokens(name))
    terms = {term: 1.0 for term in tokens(question) if term not in ignored}
    concepts = []
    for concept, values in LEXICON.items():
        if any(re.search(r"\b" + re.escape(normalize(phrase)) + r"\b", normalized) for phrase in [*values["pt"], *values["en"]]):
            concepts.append(concept)
    # Busca de segurança genérica é fallback: não dilui perguntas específicas de
    # furtos, conflitos etc. com todo o vocabulário dos avisos.
    if question_focus(question) == "travel_advice" or (not concepts and re.search(r"\b(evitar|perigos\w*|riscos?|cuidados?|advertencias?)\b", normalized)):
        if "general_safety" not in concepts:
            concepts.append("general_safety")
    for concept in concepts:
        for phrase in LEXICON[concept]["en"]:
            for term in tokens(phrase):
                if term not in ignored:
                    terms.setdefault(term, .65)
    if "general_safety" in concepts:
        for word in ("avoid", "risk", "dangerous"):
            terms.setdefault(word, .65)
    return terms, concepts


def focus_weight(chunk, focus):
    """Ordenação por tema de título; não remove documentos ou mede sua gravidade."""
    if focus not in ("locations", "travel_advice"):
        return 1.0
    heading = normalize(str(chunk.get("heading") or "") + " " + str(chunk.get("parent_heading") or ""))
    if chunk.get("kind") == "official_warning" and focus == "locations":
        return .6
    if chunk.get("kind") == "official_warning" or re.search(r"\b(travel advisory|warnings and insurance)\b", heading):
        return 1.3
    if re.search(r"\b(crime|assaults?|belongings|terrorism|demonstrations?|political|regional risks|landmines)\b", heading):
        return 2.5
    if heading == "before you travel":
        return .1
    if re.search(r"\b(pollution sticker|driving|road travel|entry requirements|insurance|healthcare)\b", heading):
        return .25
    return 1.0


def tool_requirement(question):
    text = normalize(question)
    if not re.search(r"\bclima (?:geo)?politico\b", text) and re.search(r"\b(clima|temperatura|previsao do tempo|como esta o tempo|como vai estar o tempo|tempo em|vai chover)\b", text):
        return "weather", "Previsão por cidade ou período precisa da consulta meteorológica; a busca documental não substitui essa fonte."
    if re.search(r"\b(preco|precos|diaria|diarias|quanto custa|disponibilidade|reservar)\b", text) and re.search(r"\b(hotel|hoteis|hostel|hospedagem|acomodacao|pousada)\b", text):
        return "housing", "Preços e disponibilidade de hospedagem precisam de uma base ou API própria; não são inferidos dos relatórios de segurança."
    return None, None


def spans(text, maximum=1400, overlap=180):
    start = 0
    while start < len(text):
        while start < len(text) and text[start].isspace():
            start += 1
        if start >= len(text):
            break
        end = min(len(text), start + maximum)
        if end < len(text):
            minimum = start + maximum // 2
            breaks = [text.rfind("\n", minimum, end), *[m.end() + minimum for m in re.finditer(r"[.!?]\s", text[minimum:end])]]
            boundary = max(breaks)
            if boundary > minimum:
                end = boundary
            else:
                boundary = text.rfind(" ", minimum, end)
                if boundary > minimum:
                    end = boundary
        while end > start and text[end - 1].isspace():
            end -= 1
        yield start, end
        if end >= len(text):
            break
        next_start = max(start + 1, end - overlap)
        # O novo trecho começa no limite de uma palavra, sem perder a sobreposição.
        while next_start < end and not text[next_start - 1].isspace():
            next_start += 1
        start = next_start


def make_chunks(country):
    target = country.get("country_slug") or normalize(country["country"]).replace(" ", "-")
    reports = country.get("official_reports") or [country.get("official_report")]
    chunks = []
    for report in reports:
        if not report or report.get("collection_status") != "ok":
            continue
        if report.get("country_slug") != target and report.get("coverage_for") != target:
            continue
        origin = report.get("source_origin", "uk")
        base = {"country_slug": target, "document_country": report.get("country"),
                "source_origin": origin, "source": report.get("source"),
                "collected_at": report.get("collected_at"), "coverage_note": report.get("coverage_note"),
                "freshness": freshness(report.get("collected_at"))}
        records = []
        for page_key, page in report.get("pages", {}).items():
            for index, section in enumerate(page.get("sections", [])):
                heading = str(section.get("heading") or "")
                text = section.get("text")
                if not isinstance(text, str) or not text.strip():
                    continue
                if heading.casefold() in ("about fcdo travel advice", "get travel advice updates"):
                    continue
                if heading.casefold() == "terrorism" and "globally" in text.casefold():
                    continue
                records.append((f"{origin}:{page_key}:{index}", "section", heading,
                                section.get("parent_heading"), text,
                                section.get("source_url") or page.get("url") or report.get("url"),
                                page.get("source_dates") or report.get("source_dates")))
        for index, warning in enumerate(report.get("official_warnings", [])):
            records.append((f"{origin}:warning:{index}", "official_warning", "Official travel warning",
                            None, warning.get("text", ""), warning.get("source_url") or report.get("url"), report.get("source_dates")))
        for source_id, kind, heading, parent, text, url, dates in records:
            if not text.strip():
                continue
            intro = text.split("\n", 1)[0]
            if len(intro) > 600:
                parts = re.split(r"(?<=[.!?])\s", intro, maxsplit=1)
                intro = parts[0] if len(parts[0]) <= 600 else ""
            for start, end in spans(text):
                quote = text[start:end]
                if len(quote) < 20:
                    continue
                identity = json.dumps([target, origin, url, heading, parent, text, start, end], ensure_ascii=False)
                chunks.append({**base, "chunk_id": hashlib.sha256(identity.encode()).hexdigest()[:20],
                               "source_id": source_id, "kind": kind, "heading": heading, "parent_heading": parent,
                               "text": quote, "source_url": url, "source_dates": dates,
                               "source_start": start, "source_end": end,
                               "section_context": intro if start > 0 and intro not in quote else None})
    return chunks


def retrieve(country, question, top_k=4):
    """Seleciona evidências por busca lexical para a rota de consulta e ferramentas CLI."""
    started = time.perf_counter()
    if not isinstance(question, str) or not 2 <= len(question.strip()) <= 600:
        raise ValueError("A pergunta deve ter entre 2 e 600 caracteres.")
    if type(top_k) is not int or not 1 <= top_k <= 8:
        raise ValueError("top_k deve estar entre 1 e 8.")
    question = question.strip()
    base = {"country": country.get("display_name", country["country"]),
            "country_slug": country.get("country_slug"), "method": "bm25_bilingual_v2_focus",
            "answer_focus": question_focus(question),
            "coverage_status": country.get("coverage_status", "available"), "coverage_note": country.get("coverage_note")}
    tool, message = tool_requirement(question)
    if tool:
        return {**base, "status": "needs_tool", "tool": tool, "message": message, "chunks": []}
    chunks = make_chunks(country)
    terms, concepts = query_terms(question, country)
    bodies = [Counter(tokens(chunk["text"])) for chunk in chunks]
    headings = [set(tokens(" ".join(str(chunk.get(k) or "") for k in ("heading", "parent_heading")))) for chunk in chunks]
    df = Counter()
    for body, heading in zip(bodies, headings):
        df.update(set(body) | heading)
    # Nomes/lugares literais presentes no corpus têm prioridade sobre sinônimos
    # genéricos. Não identifica entidades nem presume a qual país pertence uma cidade.
    literal = set(tokens(question))
    for name in (country.get('country', ''), country.get('display_name', ''), country.get('country_slug', '')):
        literal.difference_update(tokens(name))
    for concept in concepts:
        for phrase in LEXICON[concept]['en']:
            literal.difference_update(tokens(phrase))
    anchors = {term for term in literal if df[term]}
    ranking_focus = base['answer_focus'] if concepts == ['crime'] else 'general'
    if 'general_safety' in concepts and base['answer_focus'] != 'timing':
        ranking_focus = base['answer_focus'] if base['answer_focus'] == 'locations' else 'travel_advice'
    average = sum(sum(body.values()) for body in bodies) / max(1, len(bodies)) or 1
    ranked = []
    for index, (chunk, body, heading) in enumerate(zip(chunks, bodies, headings)):
        length = sum(body.values())
        score, matched = 0.0, []
        for term, weight in terms.items():
            # Repetição em títulos ajuda a ordenar, mas a frequência do corpo permanece explícita.
            frequency = body[term] + (1.5 if term in heading else 0)
            if not frequency:
                continue
            inverse = math.log(1 + (len(chunks) - df[term] + .5) / (df[term] + .5))
            score += weight * inverse * (frequency * 2.5) / (frequency + 1.5 * (.25 + .75 * length / average))
            matched.append(term)
        score *= focus_weight(chunk, ranking_focus)
        if anchors and 'general_safety' in concepts:
            score *= 3 if anchors.intersection(set(body) | heading) else .45
        if score > 0:
            ranked.append((score, index, {**chunk, "score": round(score, 5), "matched_terms": sorted(matched)}))
    ranked.sort(key=lambda value: (-value[0], value[1]))
    selected, counts, seen = [], Counter(), set()
    for _, _, chunk in ranked:
        duplicate = (chunk["source_origin"], chunk["source_url"], chunk["text"])
        if duplicate in seen or counts[chunk["source_id"]] >= 2:
            continue
        selected.append(chunk);seen.add(duplicate);counts[chunk["source_id"]] += 1
        if len(selected) == top_k:
            break
    return {**base, "status": "ok" if selected else "no_results", "chunks": selected,
            "message": "Trechos recuperados; ainda não é uma resposta gerada pela IA." if selected else "Não encontramos trechos correspondentes nesta base. Isso não confirma ausência de risco.",
            "query_concepts": concepts, "indexed_chunks": len(chunks), "retrieval_ms": round((time.perf_counter() - started) * 1000, 2),
            "score_note": "Score é relevância lexical para esta pergunta, não risco, probabilidade ou garantia de resposta correta."}
