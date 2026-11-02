"""Avisos oficiais do Departamento de Estado, publicados no feed público."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup, NavigableString
import requests

from .config import DATA_DIR
from .freshness import freshness, failed_since
from .source_coverage import US_SHARED

FEED_URL = 'https://travel.state.gov/_res/rss/TAsTWs.xml'
SOURCE = 'U.S. Department of State / Travel.State.gov'


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value)
                   if not unicodedata.combining(c)).strip().casefold()


def official_url(url):
    parsed = urlparse(url)
    return (parsed.scheme == 'https' and parsed.netloc == 'travel.state.gov'
            and any(parsed.path.startswith(prefix) for prefix in (
                '/en/international-travel/travel-advisories/',
                '/content/travel/en/traveladvisories/',
                '/content/tsg_aem/us/en/home/international-travel/travel-advisories/')))


def description_sections(html, url):
    soup = BeautifulSoup(html, 'html.parser')
    for node in soup.select('script, style, iframe'):
        node.decompose()
    sections = []
    current = {'heading': 'Travel Advisory', 'level': 2, 'parent_heading': None,
               'source_url': url, 'text': ''}
    sections.append(current)
    # O feed inicia alguns avisos com texto solto, completado pelo primeiro parágrafo.
    prefix = ' '.join(str(node).strip() for node in soup.contents
                      if isinstance(node, NavigableString) and str(node).strip())
    for block in soup.find_all(['h2', 'h3', 'h4', 'p', 'li']):
        if block.find_parent(['li', 'p']):
            continue
        text = ' '.join(block.get_text(' ', strip=True).split())
        if not text:
            continue
        bold = block.find(['b', 'strong'])
        is_heading = block.name.startswith('h') or (
            block.name == 'p' and bold is not None
            and text == ' '.join(bold.get_text(' ', strip=True).split()))
        if is_heading:
            current = {'heading': text, 'level': 3, 'parent_heading': None,
                       'source_url': url, 'text': ''}
            sections.append(current)
        else:
            if prefix:
                text = prefix + ' ' + text
                prefix = ''
            line = ('- ' if block.name == 'li' else '') + text
            current['text'] += ('\n' if current['text'] else '') + line
    if prefix:
        sections[0]['text'] = prefix + ('\n' if sections[0]['text'] else '') + sections[0]['text']
    if not any(section['text'] for section in sections):
        raise ValueError('Aviso americano sem conteúdo reconhecível.')
    return sections


def parse_feed(content):
    if len(content) > 4_000_000 or re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b', content, re.I):
        raise ValueError('Feed fora dos limites permitidos.')
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError('Feed XML inválido.') from exc
    entries = {}
    ambiguous = {}
    for item in root.findall('./channel/item'):
        title = item.findtext('title', '').strip()
        match = re.fullmatch(r'(.+) - Level ([1-4]): (.+)', title)
        if not match:
            continue
        url = item.findtext('link', '').strip()
        if not official_url(url):
            continue
        level = next((c.text for c in item.findall('category')
                      if c.get('domain') == 'Threat-Level'), None)
        if level != f'Level {match[2]}: {match[3]}':
            continue
        try:
            raw_date = item.findtext('pubDate', '').strip()
            # O feed também publica datas RSS sem hora. Mantemos somente a data.
            if re.fullmatch(r'[A-Za-z]{3}, \d{1,2} [A-Za-z]{3} \d{4}', raw_date):
                raw_date += ' 00:00:00 GMT'
            date = parsedate_to_datetime(raw_date).date().isoformat()
        except (TypeError, ValueError, OverflowError):
            continue
        name = re.sub(r' Travel Advisory$', '', match[1])
        sections = description_sections(item.findtext('description', ''), url)
        key = normalized(name)
        candidate = {'country': name, 'url': url, 'title': title,
                     'official_level': int(match[2]), 'updated_at': date, 'sections': sections}
        if key in ambiguous:
            if date <= ambiguous[key]:
                continue
            ambiguous.pop(key)
        previous = entries.get(key)
        if previous:
            if date < previous['updated_at'] or candidate == previous:
                continue
            if date == previous['updated_at']:
                # Avisos distintos na mesma data não são combinados nem escolhidos arbitrariamente.
                ambiguous[key] = date
                entries.pop(key)
                continue
        entries[key] = candidate
    if not entries:
        raise ValueError('Nenhum aviso oficial reconhecido no feed.')
    return entries


def fetch_feed():
    with requests.Session() as session:
        response = session.get(FEED_URL, timeout=(10, 30))
        response.raise_for_status()
        if urlparse(response.url).netloc != 'travel.state.gov':
            raise ValueError('Feed redirecionado para fora da fonte oficial.')
        return response.content


def make_report(entry, slug):
    now = datetime.now(timezone.utc).isoformat()
    dates = {'updated_at': entry['updated_at'], 'published_at': None, 'still_current_at': None}
    page = {'title': entry['title'], 'url': entry['url'], 'language': 'en',
            'source_origin': 'us', 'source_dates': dates, 'sections': entry['sections'],
            'text': '\n'.join(s['heading'] + '\n' + s['text'] for s in entry['sections'])}
    return {'schema_version': 1, 'country': entry['country'], 'country_slug': slug,
            'source': SOURCE, 'source_origin': 'us', 'url': entry['url'],
            'feed_url': FEED_URL, 'document_scope': 'official_advisory_feed',
            'collection_status': 'ok', 'collected_at': now, 'source_dates': dates,
            'official_level': entry['official_level'],
            'official_warnings': [{'text': entry['title'], 'source_url': entry['url'], 'source_origin': 'us'}],
            'pages': {'travel-advisory': page}, 'errors': []}


def load_us_report(slug, data_dir=DATA_DIR):
    if slug == 'usa':
        return None, {'status': 'not_applicable', 'message': 'O órgão americano publica avisos para destinos no exterior.'}
    root = Path(data_dir)
    try:
        report = json.loads((root / 'us_state' / f'{slug}.json').read_text(encoding='utf-8'))
        if not isinstance(report, dict) or report.get('collection_status') != 'ok' or report.get('country_slug') != slug or not official_url(report.get('url', '')):
            raise ValueError('Snapshot inválido.')
    except (OSError, ValueError, TypeError):
        if slug in US_SHARED:
            name, url = US_SHARED[slug]
            return None, {'status': 'covered_elsewhere', 'source_url': url,
                          'message': f'A fonte americana direciona este destino às orientações de {name}. O feed consultado não trouxe aviso separado; riscos de outro país não foram importados automaticamente.'}
        return None, {'status': 'not_collected', 'message': 'Aviso americano ainda não disponível na base local.'}
    failed = False
    try:
        attempt = json.loads((root / 'us_state_attempts' / f'{slug}.json').read_text(encoding='utf-8'))
        failed = failed_since(attempt, report.get('collected_at'))
    except (OSError, ValueError, TypeError):
        pass
    return report, {'status': 'ok', 'freshness': freshness(report.get('collected_at')), 'last_update_failed': failed}


def combined_report(country):
    """Mescla documentos para a IA, preservando autoria, datas e cada aviso original."""
    reports = country.get('official_reports') or [country['official_report']]
    complete = [r for r in reports if r and r.get('collection_status') == 'ok']
    pages, warnings, dates = {}, [], {}
    for report in complete:
        origin = report.get('source_origin', 'uk')
        dates[origin] = report.get('source_dates')
        for key, page in report.get('pages', {}).items():
            pages[f'{origin}-{key}'] = {**page, 'source_origin': origin, 'document_country': report.get('country'), 'coverage_note': report.get('coverage_note')}
        warnings.extend({**warning, 'source_origin': origin} for warning in report.get('official_warnings', []))
    return {'country': country['country'], 'country_slug': country.get('country_slug'),
            'collection_status': 'ok' if complete else 'unavailable', 'pages': pages,
            'official_warnings': warnings, 'source_dates': dates}
