"""Contexto curto, enviado pelo cliente, nunca tratado como evidência oficial."""
import re
from .retrieval import normalize


def checked_history(history, country_slug):
    if not isinstance(history, list) or len(history) > 3:
        raise ValueError("HISTORY_SIZE")
    clean = []
    for turn in history:
        if not isinstance(turn, dict) or turn.get('country_slug') != country_slug:
            raise ValueError("HISTORY_COUNTRY")
        question, reply = turn.get('question'), turn.get('reply')
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 600:
            raise ValueError("HISTORY_QUESTION")
        if not isinstance(reply, str) or not 1 <= len(reply.strip()) <= 1600:
            raise ValueError("HISTORY_REPLY")
        follow_up = turn.get('follow_up', '')
        if not isinstance(follow_up, str) or len(follow_up.strip()) > 220:
            raise ValueError('HISTORY_FOLLOW_UP')
        item = {'country_slug': country_slug, 'question': question.strip(), 'reply': reply.strip()}
        if follow_up.strip():
            item['follow_up'] = follow_up.strip()
        clean.append(item)
    return clean


def continuation_context(question, history):
    """Associa uma confirmação à última oferta, sem converter histórico em fatos."""
    if normalize(question) not in {'sim', 'sim por favor', 'sim quero', 'quero', 'quero sim',
                                   'claro', 'pode', 'pode sim', 'isso', 'por favor', 'ok'}:
        return None
    if not history:
        return {'kind': 'confirmation_without_offer'}
    last = history[-1]
    offer = last.get('follow_up', '')
    # Compatibilidade com o cliente anterior, que incluía a oferta no último parágrafo.
    if not offer:
        tail = last['reply'].rsplit('\n', 1)[-1].strip()
        if len(tail) <= 220 and tail.endswith('?') and tail.count('?') == 1:
            offer = tail
    if not offer:
        return {'kind': 'confirmation_without_offer'}
    return {'kind': 'accept_previous_offer', 'offer': offer, 'previous_question': last['question']}


def is_followup(question):
    text = normalize(question)
    return len(text) <= 180 and bool(re.search(
        r"^(e\b|mais detalhes\b|explique melhor\b|como assim\b)|\b(disso|desses|dessas|nesses|nessas|nesse|nessa|la|ali|isso|esses|essas|eles|elas)\b", text))


def retrieval_question(question, history):
    if not history or not is_followup(question):
        return question
    # Uma referência curta reaproveita perguntas recentes; não injeta respostas
    # antigas no catálogo de fontes e não usa uma segunda chamada ao LLM.
    context = ' '.join(turn['question'] for turn in history[-2:])
    current = ' '.join(question.split())
    budget = 600 - len(current) - 1
    return current + ' ' + context[-budget:] if budget > 0 else current
