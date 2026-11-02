"""Identificação pública do contexto do chat, sem caminhos, chaves ou chamadas externas."""
import hashlib
import json
from .country_context import country_context
from .grounded_answers import PROMPT_VERSION


def chat_info(country):
    context = country_context(country, 'Diagnóstico do contexto')
    # Não inclui freshness calculado no momento, para comparar processos distintos.
    material = [{key: chunk.get(key) for key in (
        'chunk_id', 'text', 'source_origin', 'document_country', 'source_dates', 'collected_at')}
        for chunk in context['chunks']]
    return {'prompt_version': PROMPT_VERSION, 'method': context['method'],
            'country_slug': context['country_slug'], 'chunks': len(material),
            'source_fingerprint': hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]}
