import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL, countryLabel, formatDate } from './ui'
import './CountryChat.css'

function sourceLink(value) {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && ['www.gov.uk', 'travel.state.gov', 'www.gdacs.org', 'gdacs.org'].includes(url.hostname) ? url.href : null
  } catch { return null }
}

function claimEvidence(claim) {
  return Array.isArray(claim?.evidences) ? claim.evidences : claim?.evidence ? [claim.evidence] : []
}

function validEvidence(evidence) {
  return evidence && typeof evidence.quote === 'string' && typeof evidence.heading === 'string'
    && typeof evidence.source_origin === 'string' && sourceLink(evidence.source_url)
    && (!evidence.section_context || typeof evidence.section_context === 'string')
    && (!evidence.coverage_note || typeof evidence.coverage_note === 'string')
    && (!evidence.collected_at || typeof evidence.collected_at === 'string')
    && (!evidence.source_dates?.updated_at || typeof evidence.source_dates.updated_at === 'string')
}

function validReply(data, slug) {
  return data && data.country_slug === slug && ['ok', 'conversation', 'clarification', 'error', 'no_results', 'needs_tool', 'insufficient_evidence', 'not_configured'].includes(data.status)
    && typeof data.message === 'string' && Array.isArray(data.claims)
    && (!data.follow_up || typeof data.follow_up === 'string' && data.follow_up.length <= 220)
    && data.claims.length <= 6 && data.claims.every(claim => claim && typeof claim.text_pt === 'string'
      && claimEvidence(claim).length > 0 && claimEvidence(claim).length <= 12 && claimEvidence(claim).every(validEvidence))
    && (data.status !== 'ok' || data.claims.length > 0)
    && (data.status === 'ok' || data.claims.length === 0)
}

function Answer({ reply }) {
  const sources = []
  const paragraphs = reply.claims.map(claim => ({ text: claim.text_pt, references: claimEvidence(claim).map(evidence => {
    let index = sources.findIndex(source => source.source_url === evidence.source_url && source.quote === evidence.quote && source.source_origin === evidence.source_origin)
    if (index < 0) { index = sources.length; sources.push(evidence) }
    return index + 1
  }) }))
  return <div className="chat-answer">
    {reply.status !== 'ok' && <p>{reply.message}</p>}
    {paragraphs.map((paragraph, index) => <p className="chat-claim" key={index}>{paragraph.text}<span className="chat-citation-marker" aria-label={`Fontes ${paragraph.references.join(' e ')}`}> [{paragraph.references.join(', ')}]</span></p>)}
    {reply.follow_up && <p className="chat-follow-up">{reply.follow_up}</p>}
    {sources.length > 0 && <details className="chat-evidence"><summary>Fontes e evidências ({sources.length})</summary>
      {sources.map((evidence, index) => {
      const origin = ['uk', 'us', 'gdacs'].includes(evidence.source_origin) ? evidence.source_origin : 'other'
      const source = { uk: 'FCDO · RU', us: 'Departamento de Estado · EUA', gdacs: 'GDACS' }[origin] || 'Fonte original'
      return <div className="chat-source-card" key={index}>
          <p className="chat-source-number">FONTE {index + 1}</p>
          {evidence.quote_scope === 'retrieved_chunk' && <p className="chat-source-date">Trecho original com contexto.</p>}
          <blockquote>{evidence.quote}</blockquote>
          {evidence.section_context && <p>Contexto da seção: {evidence.section_context}</p>}
          <a className={`chat-source chat-source-${origin}`} href={sourceLink(evidence.source_url)} target="_blank" rel="noopener noreferrer">{source} / {evidence.heading} ↗</a>
          <p className="chat-source-date">Atualização na fonte: {formatDate(evidence.source_dates?.updated_at)}<br />Coleta: {formatDate(evidence.collected_at, true)}</p>
          {evidence.coverage_note && <p>{evidence.coverage_note}</p>}
      </div>
      })}
    </details>}
    {reply.reference && <p className="chat-reference">Referência: {reply.reference}</p>}
  </div>
}

export default function CountryChat({ country }) {
  const [open, setOpen] = useState(false)
  const [showChatHint, setShowChatHint] = useState(true)
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState([])
  const [pending, setPending] = useState(false)
  const [retryAt, setRetryAt] = useState(0)
  const [now, setNow] = useState(Date.now)
  const input = useRef(null)
  const launcher = useRef(null)
  const restoreLauncherFocus = useRef(false)
  const messages = useRef(null)
  const inFlight = useRef(false)
  const controller = useRef(null)
  const name = countryLabel(country)
  const slug = country.country_slug
  const remaining = Math.max(0, Math.ceil((retryAt - now) / 1000))

  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => {
    if (open) {
      input.current?.focus()
    } else if (restoreLauncherFocus.current) {
      launcher.current?.focus()
      restoreLauncherFocus.current = false
    }
  }, [open])
  useEffect(() => {
    if (messages.current) messages.current.scrollTop = messages.current.scrollHeight
  }, [turns, pending, open])
  useEffect(() => {
    if (!retryAt) return
    const timer = window.setInterval(() => setNow(Date.now()), 500)
    return () => window.clearInterval(timer)
  }, [retryAt])

  const exampleQuestion = 'Que cuidados devo tomar ao usar transporte público?'

  function openChat(suggestion = '') {
    if (suggestion) setQuestion(suggestion)
    setShowChatHint(false)
    setOpen(true)
  }

  function dismissChatHint() {
    setShowChatHint(false)
    launcher.current?.focus()
  }

  function close() {
    restoreLauncherFocus.current = true
    setOpen(false)
  }
  async function send(event) {
    event.preventDefault()
    const text = question.trim()
    if (inFlight.current || Date.now() < retryAt || text.length < 2 || text.length > 600) return
    inFlight.current = true
    const history = turns.filter(turn => turn.reply && ['ok', 'conversation', 'clarification', 'insufficient_evidence', 'needs_tool', 'error', 'not_configured'].includes(turn.reply.status))
      .slice(-3).map(turn => {
        const body = turn.reply.status === 'ok' ? turn.reply.claims.map(claim => claim.text_pt).join('\n') : turn.reply.message
        const followUp = turn.reply.status === 'ok' ? turn.reply.follow_up || '' : ''
        return { country_slug: slug, question: turn.question,
          reply: followUp ? `${body.slice(0, 1599 - followUp.length)}\n${followUp}` : body.slice(0, 1600),
          ...(followUp ? { follow_up: followUp } : {}) }
      })
    setPending(true)
    setQuestion('')
    setTurns(previous => [...previous.slice(-11), { question: text, reply: null }])
    const request = new AbortController()
    controller.current = request
    let reply
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/destination/${encodeURIComponent(slug)}/chat`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: request.signal,
        body: JSON.stringify({ question: text, top_k: 6, provider_consent: true, history }),
      })
      const data = await response.json()
      if (!response.ok || !validReply(data, slug)) throw new Error('INVALID_REPLY')
      reply = data
    } catch (error) {
      if (error.name === 'AbortError') return
      reply = { status: 'error', claims: [], retry_after_seconds: 10,
        message: 'Não foi possível receber a resposta. Os documentos do país continuam disponíveis. Você pode enviar a pergunta novamente após a espera.' }
    } finally {
      inFlight.current = false
      if (!request.signal.aborted) setPending(false)
    }
    if (request.signal.aborted) return
    const seconds = Math.max(0, Math.min(300, Number(reply.retry_after_seconds) || 0))
    setNow(Date.now())
    setRetryAt(seconds ? Date.now() + seconds * 1000 : 0)
    setTurns(previous => previous.map((turn, index) => index === previous.length - 1 ? { ...turn, reply } : turn))
    input.current?.focus()
  }

  return <aside className="country-chat" aria-label={`Assistente de ${name}`}>
    {open && <section id="country-chat-panel" className="chat-panel" aria-labelledby="chat-heading" onKeyDown={event => { if (event.key === 'Escape') close() }}>
      <header className="chat-header"><div><p className="eyebrow">LEITURA ASSISTIDA / FONTES OFICIAIS</p><h2 id="chat-heading">Sobre {name}<span>.</span></h2></div><button type="button" onClick={close} aria-label="Fechar assistente">×</button></header>
      <p className="chat-scope"><strong>Destino da conversa: {name}.</strong> Conte o que pretende fazer; posso ajudar a entender as orientações disponíveis.</p>
      <div className="chat-messages" ref={messages} role="log" aria-label="Perguntas e respostas" aria-relevant="additions text">
        {!turns.length && <div className="chat-welcome"><span aria-hidden="true">↗</span><p>Vamos olhar seu destino?</p><span>Conte qual cidade pretende visitar ou o que está preocupando você. Podemos começar por aí.</span><small>A previsão do tempo está no painel de clima desta página; ainda não está conectada à conversa.</small></div>}
        {turns.map((turn, index) => <article className="chat-turn" key={index}><p className="chat-question"><span className="chat-author">SUA PERGUNTA</span>{turn.question}</p>{turn.reply && <Answer reply={turn.reply} />}</article>)}
        {pending && <p className="chat-pending" role="status">Preparando a resposta…</p>}
      </div>
      <form className="chat-form" onSubmit={send}><label htmlFor="chat-question">Sua pergunta sobre {name}</label><div className="chat-compose"><textarea id="chat-question" ref={input} value={question} onChange={event => setQuestion(event.target.value)} maxLength={600} rows={2} placeholder="Conte o que você quer entender…" aria-describedby="chat-privacy" /><button type="submit" disabled={pending || remaining > 0 || question.trim().length < 2} aria-label="Enviar pergunta">↗</button></div>
        <div className="chat-form-meta"><span>{question.length}/600</span><span role="status">{remaining > 0 ? `Aguarde ${remaining}s para enviar.` : pending ? 'Uma consulta por vez.' : 'Envio somente ao clicar na seta.'}</span></div>
      </form>
      <p className="chat-privacy" id="chat-privacy">A mensagem, até 3 trocas recentes e os documentos locais do país são enviados à IA. Não inclua dados pessoais. Confira evidências e datas. A conversa é apagada ao sair do país ou recarregar.</p>
    </section>}
    {!open && showChatHint && (
      <section className="chat-hint" aria-labelledby="country-chat-hint-title"
        onKeyDown={event => { if (event.key === 'Escape') dismissChatHint() }}>
        <button className="chat-hint-close" type="button" aria-label="Fechar aviso do chat"
          onClick={dismissChatHint}>×</button>
        <div className="chat-hint-kicker">
          <span className="chat-hint-icon" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9l-5 4v-4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />
              <path d="M7 9h10M7 13h6" />
            </svg>
          </span>
          Assistente de viagem
        </div>
        <h3 id="country-chat-hint-title">Tire dúvidas antes de viajar</h3>
        <p id="country-chat-hint-description">Pergunte sobre segurança e cuidados no destino. As respostas trazem trechos de fontes oficiais.</p>
        <div className="chat-hint-example">
          <span>EXPERIMENTE PERGUNTAR</span>
          <p>{exampleQuestion}</p>
        </div>
        <button className="chat-hint-action" type="button" onClick={() => openChat(exampleQuestion)}>
          Experimentar esta pergunta <span aria-hidden="true">↗</span>
        </button>
      </section>
    )}
    {!open && (
      <button className="chat-launcher" ref={launcher} type="button" aria-expanded={open}
        aria-describedby={showChatHint ? 'country-chat-hint-description' : undefined}
        onClick={() => openChat()}>
        <span aria-hidden="true">↗</span>Pergunte sobre o país
      </button>
    )}
  </aside>
}
