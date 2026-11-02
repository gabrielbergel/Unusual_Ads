import { useEffect, useState } from 'react'
import DataFreshness from './DataFreshness'
import { API_BASE_URL, formatDate } from './ui'

export default function NewsFeed() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetch(`${API_BASE_URL}/api/news`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('Falha ao consultar notícias')
        return response.json()
      })
      .then(setData)
      .catch(err => { if (err.name !== 'AbortError') setError(true) })
    return () => controller.abort()
  }, [])
  return <section className="news-panel" aria-labelledby="news-heading">
    <div className="editorial-heading"><div><p className="eyebrow">02 — ACONTECE NO MUNDO</p><h2 id="news-heading">Contexto em movimento</h2></div><p>Notícias internacionais<br /><span className="muted">Agência Brasil / EBC</span></p></div>
    {!data && !error && <p className="muted" role="status">Carregando notícias…</p>}
    {error && <p className="notice">Não foi possível consultar as notícias.</p>}
    {data?.status === 'unavailable' && <p className="muted">Nenhuma coleta de notícias disponível no momento.</p>}
    {data?.status === 'ok' && <>
      <DataFreshness freshness={data.freshness} lastUpdateFailed={data.last_update_failed} />
      <ul className="news-list">{data.items.map((item, index) => <li key={item.url} className={index === 0 ? 'lead-news' : ''}><span className="news-number">{String(index + 1).padStart(2, '0')}</span><div><time dateTime={item.published_at || undefined}>{formatDate(item.published_at)}</time><a href={item.url} target="_blank" rel="noopener noreferrer">{item.title}<span aria-hidden="true"> ↗</span></a><small>{item.source}</small></div></li>)}</ul>
      <div className="news-footnote"><p>Manchetes originais. Leia a matéria completa na fonte.</p><p>Coleta: {formatDate(data.collected_at, true)}</p></div>
    </>}
  </section>
}
