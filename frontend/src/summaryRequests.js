import { API_BASE_URL } from './ui'

// Promessas compartilhadas nesta aba: sair da tela não inicia outra geração em paralelo.
const requests = new Map()

export function summaryKey(country) {
  const reports = country.official_reports?.length ? country.official_reports : [country.official_report]
  return JSON.stringify([country.country_slug || country.country, reports])
}

function isFact(point) {
  return point && typeof point.text_pt === 'string' && typeof point.evidence_quote === 'string'
    && typeof point.source_url === 'string' && typeof point.source_heading === 'string'
}

function validContent(content) {
  return content && isFact(content.overview) && Array.isArray(content.key_points)
    && content.key_points.every(isFact) && Array.isArray(content.translated_warnings)
    && content.translated_warnings.every(warning => warning && Number.isInteger(warning.warning_index)
      && typeof warning.text_pt === 'string' && typeof warning.original_text === 'string' && typeof warning.source_url === 'string')
}

async function fetchSummary(country, mayRetry = true) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/destination/${encodeURIComponent(country)}/summary`, { method: 'POST' })
    const data = await response.json()
    if (response.ok && data?.status === 'ok' && validContent(data.content)) return data
    const rejected = data?.status === 'invalid_response'
      && !['API_MODEL_INVALID', 'GENERATION_INCOMPLETE'].includes(data.error_code)
      && !data.retry_after_seconds
    const delay = Number(data?.retry_after_seconds)
    const temporarilyUnavailable = data?.status === 'provider_error'
      && data.error_code === 'PROVIDER_UNAVAILABLE' && data.automatic_retry === true
      && delay >= 15 && delay <= 30
    // Compartilha uma única recuperação com quem já aguarda esta promessa.
    if (mayRetry && response.ok && (rejected || temporarilyUnavailable)) {
      if (temporarilyUnavailable) await new Promise(resolve => setTimeout(resolve, delay * 1000))
      return fetchSummary(country, false)
    }
    return {
      status: 'error',
      message: typeof data?.message === 'string' ? data.message : typeof data?.detail === 'string' ? data.detail : 'Não foi possível preparar o resumo. Os documentos originais continuam disponíveis abaixo.',
      error_code: typeof data?.error_code === 'string' ? data.error_code : 'RESPONSE_STRUCTURE',
      reference: typeof data?.reference === 'string' ? data.reference : undefined,
      retry_after_seconds: Math.max(0, Math.min(300, Number(data?.retry_after_seconds) || 0)),
    }
  } catch {
    return { status: 'error', error_code: 'NETWORK', retry_after_seconds: 10,
      message: 'Não foi possível receber o resumo. Consulte os documentos abaixo e tente novamente quando desejar.' }
  }
}

export function requestSummary(key, country, retry = false) {
  const existing = requests.get(key)
  if (existing?.pending) return existing.promise
  // Uma falha não dispara nova tentativa ao remontar a tela ou ao voltar ao mesmo país.
  if (existing && (!retry || Date.now() < existing.reply.retryAt)) return Promise.resolve(existing.reply)
  const entry = { pending: true }
  entry.promise = fetchSummary(country).then(result => {
    const reply = { result, retryAt: result.status === 'ok' ? 0 : Date.now() + (result.retry_after_seconds || 0) * 1000 }
    entry.pending = false
    entry.reply = reply
    // Resultados bem-sucedidos são consultados novamente no backend ao revisitar:
    // o cache do servidor considera fontes, modelo e versão do prompt atuais.
    if (result.status === 'ok') requests.delete(key)
    return reply
  })
  requests.set(key, entry)
  return entry.promise
}
