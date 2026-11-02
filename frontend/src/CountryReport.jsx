import { useEffect, useMemo, useRef, useState } from 'react'
import DataFreshness from './DataFreshness'
import CountryPlanning from './CountryPlanning'
import { formatDate } from './ui'
import { requestSummary, summaryKey } from './summaryRequests'

const PAGE_NAMES = {
  'warnings-and-insurance': 'Alertas e orientações gerais',
  'safety-and-security': 'Segurança e criminalidade',
  'regional-risks': 'Riscos regionais',
  'travel-advisory': 'Aviso de viagem',
  'natural-disasters': 'Eventos de desastres naturais',
}

function sourceOrigin(url) {
  if (typeof url !== 'string') return null
  if (/^https:\/\/(?:www\.)?gdacs\.org\/(?:report\.aspx(?:\?|$)|$)/.test(url)) return 'gdacs'
  if (url.startsWith('https://www.gov.uk/foreign-travel-advice/')) return 'uk'
  if (/^https:\/\/travel\.state\.gov\/(?:en\/international-travel\/travel-advisories\/|content\/(?:travel\/en\/traveladvisories\/|tsg_aem\/us\/en\/home\/international-travel\/travel-advisories\/))/.test(url)) return 'us'
  return null
}

function SourceLink({ url, children }) {
  const origin = sourceOrigin(url)
  if (!origin) return null
  return <a className={`source-${origin}`} href={url} target="_blank" rel="noopener noreferrer">{origin === 'us' ? 'EUA' : origin === 'gdacs' ? 'GDACS' : 'RU'} · {children} ↗</a>
}

function PortugueseSummary({ country }) {
  const key = useMemo(() => summaryKey(country), [country])
  const name = country.country_slug || country.country
  const [state, setState] = useState({ result: null, loading: true, retryAt: 0 })
  const [clock, setClock] = useState(Date.now)
  const mounted = useRef(false)
  const { result, loading, retryAt } = state
  const retrySeconds = Math.max(0, Math.ceil((retryAt - clock) / 1000))
  const waiting = retrySeconds > 0
  useEffect(() => {
    let active = true
    mounted.current = true
    requestSummary(key, name).then(reply => {
      if (active) {
        setState({ ...reply, loading: false })
        setClock(Date.now())
      }
    })
    return () => { active = false; mounted.current = false }
  }, [key, name])
  useEffect(() => {
    if (!waiting) return
    const timer = setInterval(() => setClock(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [waiting])
  async function generate() {
    if (loading || retrySeconds) return
    setState({ result: null, loading: true, retryAt: 0 })
    const reply = await requestSummary(key, name, true)
    if (mounted.current) {
      setState({ ...reply, loading: false })
      setClock(Date.now())
    }
  }
  return <section className="panel summary-panel">
    <h3>Resumo em português</h3>
    <p className="muted">Interpretação assistida por IA, baseada nos documentos coletados. Confira as evidências e os avisos originais abaixo.</p>
    {loading && <div role="status" aria-live="polite"><span className="loading-line" aria-hidden="true" /><p className="muted">Preparando o resumo em português… Os avisos e documentos já estão disponíveis abaixo.</p></div>}
    {result && result.status !== 'ok' && <button className="generate-btn" type="button" onClick={generate} disabled={loading || retrySeconds > 0}>{retrySeconds ? `Aguarde ${retrySeconds}s` : 'Tentar novamente'}</button>}
    {result && result.status !== 'ok' && <div className="notice" role="alert"><p>{result.message}</p>{result.error_code && <small>Código: {result.error_code}{result.reference ? ` · Referência: ${result.reference}` : ''}</small>}</div>}
    {result?.status === 'ok' && <>
      <p className="summary-overview">{result.content.overview.text_pt}</p>
      {[result.content.overview, ...result.content.key_points].map((point, index) => <div className="summary-point" key={index}>
        {index > 0 && <p>{point.text_pt}</p>}
        <details className="summary-evidence"><summary>Ver evidência na fonte</summary><blockquote lang="en">{point.evidence_quote}</blockquote><SourceLink url={point.source_url}>{point.source_heading}</SourceLink></details>
      </div>)}
      {result.content.translated_warnings.length > 0 && <><h4>Tradução dos avisos oficiais</h4>{result.content.translated_warnings.map(warning => <div className="official-warning" key={warning.warning_index}><div><p>{warning.text_pt}</p><small lang="en">{warning.original_text}</small><details className="summary-evidence"><summary>Ver fonte do aviso</summary><SourceLink url={warning.source_url}>Conferir aviso original</SourceLink></details></div></div>)}</>}
      <p className="muted">Gerado em {formatDate(result.generated_at, true)} · {result.cached ? 'Resumo já salvo' : 'Nova geração'}.</p>
      {result.cache_warning && <p className="notice">{result.cache_warning}</p>}
    </>}
  </section>
}

function OfficialReports({ reports, usStatus }) {
  const status = { ok: 'Coleta concluída', partial: 'Coleta parcial', unavailable: 'Coleta indisponível' }
  const collectionStatus = reports.every(report => report.collection_status === 'ok') ? 'ok'
    : reports.every(report => report.collection_status === 'unavailable') ? 'unavailable' : 'partial'
  const warnings = reports.flatMap(report => report.official_warnings || [])
  const hazardSections = reports.filter(report => report.source_origin !== 'gdacs').flatMap(report =>
    Object.values(report.pages || {}).flatMap(page => (page.sections || []).filter(section => section.text &&
      /natural disaster|extreme weather|earthquake|wildfire|flood|tsunami|cyclone|hurricane|volcan|avalanche|landslide|tornado|drought/i.test(`${section.heading || ''} ${section.parent_heading || ''}`))
      .map(section => ({ ...section, source_url: section.source_url || page.url }))))
  return <>
    <section className="panel">
      <div className="section-top"><h3>Alertas oficiais</h3><span className="badge">{status[collectionStatus]}</span></div>
      <p className="muted">Texto original em inglês. Observe as regiões, exceções e o público ao qual as orientações se destinam.</p>
      {warnings.map((warning, index) => <div className="official-warning" key={index}>
        <span aria-hidden="true">⚠</span><div><p lang="en">{warning.text}</p><details className="summary-evidence"><summary>Ver fonte do aviso</summary><SourceLink url={warning.source_url}>Conferir aviso oficial</SourceLink></details></div>
      </div>)}
      {!warnings.length && <p className="notice">Nenhum aviso de destaque foi recuperado. Isso não confirma ausência de risco; consulte o relatório oficial.</p>}
      {collectionStatus !== 'ok' && <p className="notice">Algumas informações não puderam ser coletadas. Consulte a fonte antes de tomar uma decisão.</p>}
      <details className="report-page source-dates"><summary>Ver fontes e datas</summary><div className="report-content">
        {reports.map(report => <div key={report.source_origin || 'uk'}>
          <SourceLink url={report.url}>{report.source}</SourceLink>
          {report.source_origin === 'us' && <DataFreshness freshness={usStatus?.freshness} lastUpdateFailed={usStatus?.last_update_failed} />}
          <dl className="metadata">
            <div><dt>Atualização do órgão</dt><dd>{formatDate(report.source_dates?.updated_at)}</dd></div>
            <div><dt>Coletado pelo sistema</dt><dd>{formatDate(report.collected_at, true)}</dd></div>
            <div><dt>Vigente na fonte em</dt><dd>{formatDate(report.source_dates?.still_current_at)}</dd></div>
          </dl>
          {report.source_origin === 'gdacs' && <p className="muted">Eventos recuperados do feed GDACS, com associação explícita ao país. A identificação amarela representa a fonte; o nível do evento permanece no texto original. Não é uma recomendação consular de viagem.</p>}
          {report.source_origin === 'us' && <p className="muted">Texto do aviso publicado no feed oficial americano. A data acima é a data informada nesse feed; outras páginas do órgão podem ter atualizações distintas.</p>}
        </div>)}
      </div></details>
    </section>
    <section className="panel">
      <h3>Detalhes do relatório</h3>
      <p className="muted">Abra uma seção para consultar o texto integral, incluindo orientações de segurança e alertas para regiões específicas.</p>
      {reports.flatMap(report => Object.entries(report.pages || {}).map(([key, page]) => <details className="report-page" key={`${report.source_origin || 'uk'}-${key}`}>
        <summary>{PAGE_NAMES[key] || page.title}<span>{page.sections?.length || 0} seções</span></summary>
        <div className="report-content"><SourceLink url={page.url}>Página original</SourceLink>
          <p className="muted">Atualização: {formatDate(page.source_dates?.updated_at)}</p>
          {page.sections?.map((section, index) => <section className="report-section" key={index}>
            {section.parent_heading && <p className="section-context" lang="en">{section.parent_heading}</p>}
            <h4 lang="en">{section.heading}</h4>
            {section.text && <p className="source-text" lang="en">{section.text}</p>}
            <SourceLink url={section.source_url}>Conferir na fonte</SourceLink>
          </section>)}
        </div>
      </details>))}
      {hazardSections.length > 0 && <details className="report-page disaster-guidance"><summary>Desastres naturais · {hazardSections.length} orientações</summary><div className="report-content">
        <p className="muted">Informações das mesmas fontes oficiais, em texto original. Orientações gerais não confirmam que um desastre esteja acontecendo agora.</p>
        {hazardSections.map((section, index) => <details className="report-page" key={index}>
          <summary lang="en">{section.heading}</summary><div className="report-content">
            {section.parent_heading && <p className="section-context" lang="en">{section.parent_heading}</p>}
            <p className="source-text" lang="en">{section.text}</p><SourceLink url={section.source_url}>Conferir orientação original</SourceLink>
          </div></details>)}
      </div></details>}
      {reports.flatMap(report => report.errors || []).length > 0 && <p className="notice">Páginas indisponíveis: {reports.flatMap(report => report.errors || []).map(error => PAGE_NAMES[error.page] || error.page).join(', ')}.</p>}
    </section>
  </>
}

export default function CountryReport({ country }) {
  return <>
    {country.coverage_note && <p className="notice">{country.coverage_note}</p>}
    {country.uk_source_status?.status === 'not_applicable' && <p className="muted">{country.uk_source_status.message}</p>}
    <DataFreshness freshness={country.freshness} lastUpdateFailed={country.last_update_failed} />
    {country.official_report ? <>
      <div id="resumo"><PortugueseSummary key={summaryKey(country)} country={country} /></div>
      <div id="fontes">
        <OfficialReports reports={country.official_reports?.length ? country.official_reports : [country.official_report]} usStatus={country.us_source_status} />
        {country.disaster_source_status && !['ok', 'covered'].includes(country.disaster_source_status.status) && <p className="notice">{country.disaster_source_status.message}</p>}
        {country.us_source_status && country.us_source_status.status !== 'ok' && <p className="notice">{country.us_source_status.message}{country.us_source_status.source_url && <> <SourceLink url={country.us_source_status.source_url}>Consultar cobertura do órgão</SourceLink></>}</p>}
      </div>
    </> : <section className="panel" id="fontes">
      <p className="eyebrow">AMOSTRA DO MVP</p><h2>Dados de demonstração</h2>
      <p className="notice">Este país ainda usa uma amostra antiga. As informações não devem ser tratadas como atuais.</p>
      <p>Coleta da amostra: {formatDate(country.collected_at)}</p>
      <h3>{country.ai_safety?.label || 'Interpretação indisponível'}</h3>
      <p>{country.ai_safety?.analysis}</p><SourceLink url={country.url}>Consultar a fonte oficial</SourceLink>
    </section>}
    <CountryPlanning key={country.country} country={country} />
  </>
}
