import { API_BASE_URL } from './ui'

const cache = new Map()
const DAILY = ['weather_code', 'temperature_2m_min', 'temperature_2m_max', 'precipitation_probability_max', 'precipitation_sum']
const UNITS = { temperature_2m_min: '°C', temperature_2m_max: '°C', precipitation_probability_max: '%', precipitation_sum: 'mm' }

export function forecastAvailable(data) {
  return data?.status === 'ok' && typeof data.timezone === 'string' && data.timezone.length > 0
    && Array.isArray(data.days) && data.days.length === 7
    && data.days.every((day, i) => day && /^\d{4}-\d{2}-\d{2}$/.test(day.date)
      && !Number.isNaN(Date.parse(day.date)) && (!i || day.date > data.days[i - 1].date)
      && DAILY.every(key => day[key] === null || (typeof day[key] === 'number' && Number.isFinite(day[key])))
      && (day.precipitation_probability_max === null || (day.precipitation_probability_max >= 0 && day.precipitation_probability_max <= 100)))
}

export function parsePublicForecast(data, city) {
  if (!Object.entries(UNITS).every(([key, unit]) => data?.daily_units?.[key] === unit)
    || !Array.isArray(data?.daily?.time) || !DAILY.every(key => Array.isArray(data.daily[key]) && data.daily[key].length === 7)) {
    throw new Error('INVALID_FORECAST')
  }
  const result = { status: 'ok', city, timezone: data.timezone,
    days: data.daily.time.map((date, index) => ({ date, ...Object.fromEntries(DAILY.map(key => [key, data.daily[key][index]])) })),
    collected_at: new Date().toISOString(), cached: false, source_url: 'https://open-meteo.com/' }
  if (!forecastAvailable(result)) throw new Error('INVALID_FORECAST')
  return result
}

function publicForecastUrl(value) {
  try {
    const url = new URL(value)
    return url.origin === 'https://api.open-meteo.com' && url.pathname === '/v1/forecast'
      && !url.username && !url.password ? url.href : null
  } catch { return null }
}

async function fetchJson(url, signal) {
  const controller = new AbortController()
  const abort = () => controller.abort()
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
  signal?.addEventListener('abort', abort, { once: true })
  const timer = setTimeout(abort, 22000)
  try {
    const response = await fetch(url, { signal: controller.signal, credentials: 'omit' })
    if (!response.ok) throw new Error(`HTTP_${response.status}`)
    return await response.json()
  } catch (error) {
    if (controller.signal.aborted && !signal?.aborted) throw new Error('WEATHER_TIMEOUT')
    throw error
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', abort)
  }
}

export async function loadWeather(country, signal) {
  const name = country.country_slug || country.country
  const saved = cache.get(name)
  if (saved && Date.now() - saved.at < 3600000) return { ...saved.data, cached: true }
  let reply
  try {
    reply = await fetchJson(`${API_BASE_URL}/api/v1/destination/${encodeURIComponent(name)}/weather`, signal)
  } catch (error) {
    if (signal?.aborted) throw error
  }
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
  if (forecastAvailable(reply)) {
    cache.set(name, { at: Date.now(), data: reply })
    return reply
  }
  // Se a API do site falhar, consulta o mesmo endpoint público, com origem validada.
  const url = publicForecastUrl(reply?.forecast_url || country.weather_forecast_url)
  if (url) {
    try {
      const result = parsePublicForecast(await fetchJson(url, signal), reply?.city || country.planning_city)
      cache.set(name, { at: Date.now(), data: result })
      return result
    } catch (error) {
      if (signal?.aborted) throw error
    }
  }
  return { status: 'unavailable', city: reply?.city || country.planning_city,
    message: 'Não foi possível consultar a previsão agora. Tente novamente em instantes.' }
}
