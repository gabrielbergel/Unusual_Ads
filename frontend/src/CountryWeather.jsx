import { useEffect, useState } from 'react'
import { API_BASE_URL, formatDate } from './ui'
import './CountryWeather.css'

function weatherLabel(code) {
  if (code === 0) return 'Céu limpo'
  if ([1, 2, 3].includes(code)) return 'Nuvens'
  if ([45, 48].includes(code)) return 'Neblina'
  if ([51, 53, 55, 56, 57].includes(code)) return 'Garoa'
  if ([61, 63, 65, 66, 67, 80, 81, 82].includes(code)) return 'Chuva'
  if ([71, 73, 75, 77, 85, 86].includes(code)) return 'Neve'
  if ([95, 96, 99].includes(code)) return 'Trovoadas'
  return 'Condição não informada'
}
function metric(value, unit) {
  return typeof value === 'number' && Number.isFinite(value) ? `${Math.round(value * 10) / 10}${unit}` : '—'
}
function forecastAvailable(data) {
  return data?.status === 'ok' && typeof data.timezone === 'string' && Array.isArray(data.days) && data.days.length === 7
    && data.days.every(day => day && typeof day.date === 'string')
}

export default function CountryWeather({ country }) {
  const [result, setResult] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const name = country.country_slug || country.country
  useEffect(() => {
    const controller = new AbortController()
    let active = true
    fetch(`${API_BASE_URL}/api/v1/destination/${encodeURIComponent(name)}/weather`, { signal: controller.signal })
      .then(async response => { if (!response.ok) throw new Error(); return response.json() })
      .then(data => {
        if (!active) return
        setResult(forecastAvailable(data) ? data : { status: 'unavailable', city: typeof data?.city === 'string' ? data.city : null,
          message: typeof data?.message === 'string' ? data.message : 'Previsão temporariamente indisponível.' })
      })
      .catch(error => { if (active && error.name !== 'AbortError') setResult({ status: 'unavailable', message: 'Não foi possível consultar a previsão agora.' }) })
    return () => { active = false; controller.abort() }
  }, [name, attempt])
  const city = result?.city || country.planning_city
  const firstDay = result?.status === 'ok' ? result.days[0] : null
  return <section className="country-weather" id="clima" aria-labelledby="weather-heading">
    <div className="weather-strip">
      <div className="weather-place"><p className="eyebrow">PREVISÃO LOCAL / CLIMA</p><h2 id="weather-heading">{city ? `Clima em ${city}` : 'Clima local'}</h2></div>
      {firstDay && <div className="weather-today"><div className="weather-range"><strong>{metric(firstDay.temperature_2m_max, '°')}</strong><span> / {metric(firstDay.temperature_2m_min, '°')}</span></div><p>Máx. / mín. em °C · {formatDate(firstDay.date)}</p></div>}
      {firstDay && <div className="weather-condition"><strong>{weatherLabel(firstDay.weather_code)}</strong><p>Precipitação: {metric(firstDay.precipitation_probability_max, '%')} · {metric(firstDay.precipitation_sum, ' mm')}</p></div>}
    </div>
    <p className="weather-local-note">Referência: capital ou sede administrativa. A previsão não representa todo o país.</p>
    {!result && <p className="weather-status" role="status">Consultando a previsão…</p>}
    {result?.status === 'unavailable' && <div className="weather-unavailable" role="status"><p>{result.message}</p><button type="button" onClick={() => { setResult(null); setAttempt(value => value + 1) }}>Consultar novamente ↗</button></div>}
    {firstDay && <details className="weather-details">
      <summary>Ver previsão de 7 dias <span aria-hidden="true">↓</span></summary>
      <div className="forecast-grid">{result.days.map(day => <article className="forecast-day" key={day.date}>
        <p className="eyebrow">{formatDate(day.date)}</p><p className="forecast-condition">{weatherLabel(day.weather_code)}</p>
        <strong>{metric(day.temperature_2m_max, '°')}<span> / {metric(day.temperature_2m_min, '°')}</span></strong>
        <p className="muted">Precipitação<br />{metric(day.precipitation_probability_max, '%')} · {metric(day.precipitation_sum, ' mm')}</p>
      </article>)}</div>
      <p className="weather-collected">Máxima / mínima em °C · Datas no fuso {result.timezone || 'informado pela fonte'}. Consultado em {formatDate(result.collected_at, true)}{result.cached ? ' · Previsão salva por até uma hora.' : '.'}</p>
    </details>}
    <p className="weather-source">Previsão: <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo ↗</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></p>
  </section>
}
