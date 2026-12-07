import BrandLogo from './BrandLogo'
import { useEffect, useState } from 'react'
import HomePage from './HomePage'
import CountryPage from './CountryPage'
import UseNotice from './UseNotice'
import { hasAcceptedNotice, rememberNotice, forgetNotice } from './noticeStorage'
import './App.css'

// Rotas no fragmento permitem abrir destinos em uma hospedagem de arquivos estáticos.
function readRoute() {
  const value = window.location.hash.slice(1)
  if (value.startsWith('/pais/')) {
    try { return { country: decodeURIComponent(value.slice(6)) } } catch { return { country: '' } }
  }
  return { country: null, section: value.startsWith('/noticias') ? 'noticias' : value.startsWith('/metodo') ? 'metodo' : null }
}

function Site({ onReviewNotice }) {
  const [route, setRoute] = useState(readRoute)
  useEffect(() => {
    const change = () => { setRoute(readRoute()); window.scrollTo({ top: 0 }) }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    if (route.section === 'metodo') document.getElementById('metodo')?.scrollIntoView({ block: 'start' })
  }, [route.section])
  useEffect(() => { document.getElementById('main-content')?.focus({ preventScroll: true }) }, [])
  const isCountry = route.country !== null
  return <div className="site-shell">
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus() }}>Pular para o conteúdo</a>
    <header className="site-header"><a className="brand" href="#/" aria-label="Unusual Ads — início"><BrandLogo /></a>
      <nav className="site-nav" aria-label="Navegação principal"><a href="#/" aria-current={!isCountry && !route.section ? 'page' : undefined}>Destinos</a><a href="#/noticias" aria-current={route.section === 'noticias' ? 'page' : undefined}>Notícias</a><a href="#/metodo" aria-current={route.section === 'metodo' ? 'page' : undefined}>Como funciona</a></nav><span className="header-note">INFORMAÇÃO ANTES DA VIAGEM</span></header>
    {isCountry ? <CountryPage key={route.country} route={route.country} /> : <HomePage focusNews={route.section === 'noticias'} />}
    <footer className="site-footer"><a className="footer-brand" href="#/" aria-label="Unusual Ads — início"><BrandLogo /><span>Um olhar informado sobre o mundo.</span></a><p>Fontes oficiais, datas visíveis e contexto.<br />Confira os avisos originais antes de viajar.</p><button className="notice-reopen" type="button" onClick={onReviewNotice}>Aviso de uso</button><a href="#/metodo">Entenda o projeto ↗</a></footer>
  </div>
}


export default function App() {
  const [accepted, setAccepted] = useState(hasAcceptedNotice)
  function accept() {
    rememberNotice()
    setAccepted(true)
  }
  function review() {
    forgetNotice()
    setAccepted(false)
  }
  return accepted ? <Site onReviewNotice={review} /> : <UseNotice onAccept={accept} />
}
