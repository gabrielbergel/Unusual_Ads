import { useEffect, useState } from 'react'
import NewsFeed from './NewsFeed'
import { API_BASE_URL, normalize, countryHref, countryVisual, countryLabel } from './ui'

export default function HomePage({ focusNews = false }) {
  const [destinations, setDestinations] = useState([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const matches = query.trim() ? destinations.filter(item =>
    [...(item.search_names || [item.country]), countryLabel(item)].some(name => normalize(name).includes(normalize(query)))) : []
  useEffect(() => {
    const controller = new AbortController()
    fetch(`${API_BASE_URL}/api/destinations`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('Não foi possível carregar os destinos.')
        return response.json()
      })
      .then(data => { setDestinations(data); setLoading(false) })
      .catch(err => { if (err.name !== 'AbortError') { setError(err.message); setLoading(false) } })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    if (focusNews) document.getElementById('noticias')?.scrollIntoView({ block: 'start' })
  }, [focusNews])
  function search(event) {
    event.preventDefault()
    const exact = matches.find(item => [...(item.search_names || [item.country]), countryLabel(item)]
      .some(name => normalize(name) === normalize(query)))
    if (exact || matches.length === 1) window.location.assign(countryHref(exact || matches[0]))
    else setError(matches.length ? 'Escolha um país nas sugestões abaixo.' : 'País não encontrado entre os destinos disponíveis.')
  }
  const official = destinations.filter(item => item.data_kind === 'official_snapshot')
  const limited = official.filter(item => item.coverage_status === 'limited').length
  return <main id="main-content" tabIndex={-1} className="home-page">
    <section className="home-hero">
      <div className="hero-copy"><p className="eyebrow"><span className="tiny-cross">+</span> UM OLHAR INFORMADO SOBRE A EUROPA</p>
        <h1>Antes de partir,<br />entenda o <em>destino.</em></h1>
        <p className="hero-description">Contexto geopolítico, segurança e alertas oficiais.<br className="desktop-break" /> Informação para decidir com mais cuidado.</p>
        <form className="search-form" onSubmit={search}>
          <label htmlFor="country-search">Para onde você está olhando?</label>
          <div className="search-container"><div className="search-row"><span aria-hidden="true" className="search-symbol">⌕</span>
            <input id="country-search" type="search" placeholder="Busque um país europeu. Ex.: Portugal" autoComplete="off" value={query} disabled={loading} onChange={event => { setQuery(event.target.value); setError(null) }} />
            <button disabled={loading || !query.trim()} type="submit" aria-label="Pesquisar país">Explorar <span aria-hidden="true">↗</span></button></div>
            {matches.length > 0 && <ul className="search-dropdown">{matches.map(item => <li key={item.country}><a href={countryHref(item)}><span>{countryLabel(item)}</span><small>{item.coverage_status === 'limited' ? 'Cobertura limitada' : item.data_kind === 'official_snapshot' ? 'Relatório oficial' : 'Amostra antiga'} ↗</small></a></li>)}</ul>}
          </div>
        </form>
        {loading && <p className="muted" role="status">Carregando destinos…</p>}
        {error && <p className="notice error" role="alert">{error}</p>}
        <div className="hero-footnote"><span className="live-dot" /> Fontes identificadas. Contexto antes da decisão.</div>
      </div>
      <figure className="world-figure"><div className="atlas-grid"><img src="/atlas/world.svg" alt="Mapa do mundo com os contornos dos países" /><span className="map-cross cross-one">+</span><span className="map-cross cross-two">+</span></div>
        <figcaption><span>01 / RECORTE EUROPEU</span><span>Perspectiva, não previsão.</span></figcaption></figure>
    </section>
    <div className="context-strip"><span>UMA VIAGEM COMEÇA COM INFORMAÇÃO</span><p>Os avisos oficiais permanecem disponíveis, inclusive para destinos com restrições.</p><span className="strip-arrow" aria-hidden="true">↘</span></div>
    <section className="destination-section" id="destinos" aria-labelledby="destinations-heading">
      <div className="editorial-heading"><div><p className="eyebrow">01 — EXPLORE POR PAÍS</p><h2 id="destinations-heading">Europa em perspectiva</h2></div><p>{official.length - limited} panoramas oficiais disponíveis<br /><span className="muted">{limited > 0 && `${limited} destino com cobertura limitada. `}Escolha um país para abrir seu panorama.</span></p></div>
      <div className="destination-grid">{destinations.map((item, index) => {
        const visual = countryVisual(item)
        return <a className="destination-card" href={countryHref(item)} key={item.country}>
          <div className="card-top"><span className="index-number">{String(index + 1).padStart(2, '0')}</span>{visual && <img className="card-flag" src={`/atlas/${visual.slug}-flag.png`} alt={`Bandeira de ${countryLabel(item)}`} width="48" height="32" loading="lazy" />}</div>
          <div className="card-map">{visual ? <img src={`/atlas/${visual.slug}.svg`} alt="" loading="lazy" /> : <span aria-hidden="true">＋</span>}</div>
          <div className="card-bottom"><div><small>{item.coverage_status === 'limited' ? 'COBERTURA LIMITADA' : item.data_kind === 'official_snapshot' ? 'DOCUMENTOS OFICIAIS' : 'AMOSTRA ANTIGA'}</small><h3>{countryLabel(item)}</h3></div><span className="card-arrow" aria-hidden="true">↗</span></div>
          {item.freshness?.status === 'stale' && <span className="card-status">Coleta precisa de atualização</span>}
        </a>
      })}</div>
      {!loading && destinations.length === 0 && !error && <p className="notice">Nenhum destino disponível no momento.</p>}
    </section>
    <div id="noticias" className="news-section"><NewsFeed /></div>
    <section className="method-section" id="metodo"><div><p className="eyebrow">03 — COMO FUNCIONA</p><h2>Leia o contexto.<br /> Confira a fonte.</h2></div><div className="method-steps"><article><span>01</span><h3>Documentos oficiais</h3><p>Orientações por país, com a data da coleta e links para o órgão responsável.</p></article><article><span>02</span><h3>Uma leitura em português</h3><p>A IA organiza os documentos em um resumo. Cada ponto traz sua evidência para consulta.</p></article><article><span>03</span><h3>A decisão é informada</h3><p>Observe as regiões, exceções e datas. O resumo acompanha o relatório original.</p></article></div></section>
  </main>
}
