import { useEffect, useState } from 'react'
import CountryMap from './CountryMap'
import CountryReport from './CountryReport'
import CountryWeather from './CountryWeather'
import CountryChat from './CountryChat'
import { API_BASE_URL, countryLabel, countryVisual, formatDate } from './ui'

export default function CountryPage({ route }) {
  const [country, setCountry] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    fetch(`${API_BASE_URL}/api/v1/destination/${encodeURIComponent(route)}`, { signal: controller.signal })
      .then(async response => {
        const data = await response.json()
        if (!response.ok) throw new Error(response.status === 404 ? 'Este país não está disponível na base atual.' : 'Não foi possível abrir o relatório.')
        return data
      })
      .then(setCountry)
      .catch(err => { if (err.name !== 'AbortError') setError(err.message) })
    return () => controller.abort()
  }, [route])
  const name = country ? countryLabel(country) : route
  const visual = country ? countryVisual(country) : null
  useEffect(() => {
    document.title = `${name} — Unusual Ads`
    return () => { document.title = 'Unusual Ads' }
  }, [name])
  return <main id="main-content" tabIndex={-1} className="country-page">
    <a href="#/" className="back-link">← Todos os destinos</a>
    {!country && !error && <div className="page-loading" role="status"><span className="loading-line" /><h1>Abrindo o panorama.</h1><p>Consultando os documentos do país…</p></div>}
    {error && <section className="page-error" role="alert"><p className="eyebrow">DESTINO INDISPONÍVEL</p><h1>Vamos voltar ao mapa.</h1><p>{error}</p><a className="primary-link" href="#/">Escolher outro país ↗</a></section>}
    {country && <>
      <header className="country-heading"><div><p className="eyebrow">PANORAMA DO DESTINO <span className="heading-separator">/</span> {country.official_report ? 'DOCUMENTOS OFICIAIS' : 'AMOSTRA ANTIGA'}</p>
        <h1>{name}<span className="title-period">.</span></h1><p className="country-subtitle">Contexto para olhar além do roteiro.</p></div>
        {visual && <figure className="country-flag"><img src={`/atlas/${visual.slug}-flag.png`} alt={`Bandeira de ${name}`} /><figcaption>{visual.code.toUpperCase()} / {name}</figcaption></figure>}
      </header>
      <CountryWeather key={route} country={country} />
      <div className="country-meta-strip"><div><span>FONTE PRINCIPAL</span><strong>{country.official_report?.source || 'Amostra do MVP'}</strong></div><div><span>ÚLTIMA COLETA</span><strong>{formatDate(country.official_report?.collected_at || country.collected_at, true)}</strong></div><a href="#fontes" onClick={event => { event.preventDefault(); document.getElementById('fontes')?.scrollIntoView({ behavior: 'smooth' }) }}>Consultar os documentos ↓</a></div>
      <div className="country-layout"><div className="country-main"><CountryReport country={country} /></div>
        <aside className="country-sidebar"><CountryMap key={route} visual={visual} name={name} /><nav className="report-navigation" aria-label="Nesta página"><p className="eyebrow">NESTE PANORAMA</p>{[...(country.official_report ? [['resumo', 'Resumo em português']] : []), ['fontes', 'Alertas e documentos'], ['clima', 'Clima local'], ['planejamento', 'Hospedagem']].map(([id, label], index) => <a key={id} href={`#${id}`} onClick={event => { event.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }) }}><span>0{index + 1}</span>{label}<span aria-hidden="true">↓</span></a>)}</nav><p className="sidebar-note">Informação muda. Confira as datas e os avisos do órgão antes de tomar sua decisão.</p></aside>
      </div>
      {country.country_slug && country.official_report && <CountryChat key={country.country_slug} country={country} />}
    </>}
  </main>
}
