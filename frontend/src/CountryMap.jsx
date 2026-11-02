import { useState } from 'react'

export default function CountryMap({ visual, name }) {
  const [mode, setMode] = useState('outline')
  if (!visual) return <section className="map-panel"><p>Mapa ainda não disponível para este país.</p></section>
  const url = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(visual.bbox.join(','))}&layer=mapnik`
  return <section className="map-panel" aria-labelledby="map-heading">
    <div className="map-heading"><div><span className="eyebrow">REFERÊNCIA GEOGRÁFICA</span><h2 id="map-heading">No mapa</h2></div>
      <div className="map-switch" aria-label="Visualização do mapa">
        <button type="button" aria-pressed={mode === 'outline'} onClick={() => setMode('outline')}>Contorno</button>
        <button type="button" aria-pressed={mode === 'map'} onClick={() => setMode('map')}>Geográfico</button>
      </div>
    </div>
    {mode === 'map' ? <iframe className="country-map" title={`Mapa geográfico de ${name}`} src={url} loading="lazy" referrerPolicy="no-referrer" />
      : <div className="outline-map"><img src={`/atlas/${visual.slug}.svg`} alt={`Contorno geográfico de ${name}`} /><span>{name}</span></div>}
    <div className="map-caption"><span>{mode === 'map' ? '© OpenStreetMap contributors' : 'Cartografia: Natural Earth'}</span>
      <a href={`https://www.openstreetmap.org/#map=5/${visual.center.join('/')}`} target="_blank" rel="noopener noreferrer">Abrir mapa ↗</a></div>
    <p className="map-note">Mapa de localização. Consulte o relatório oficial para o alcance dos alertas regionais.{mode === 'outline' && visual.contour_note ? ` ${visual.contour_note}` : ''}</p>
  </section>
}
