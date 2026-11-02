import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// Substitui somente a configuracao de build do Vite; o modulo testado permanece real.
const source = (await readFile(new URL('../src/weatherForecast.js', import.meta.url), 'utf8'))
  .replace("import { API_BASE_URL } from './ui'", "const API_BASE_URL = 'https://backend.test'")
const { loadWeather, parsePublicForecast } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
const originalFetch = globalThis.fetch
const url = 'https://api.open-meteo.com/v1/forecast?latitude=48.857&longitude=2.352'
const raw = () => ({ timezone: 'Europe/Paris', daily_units: { temperature_2m_min: '°C', temperature_2m_max: '°C', precipitation_probability_max: '%', precipitation_sum: 'mm' },
  daily: { time: Array.from({ length: 7 }, (_, i) => `2026-11-0${i + 2}`), weather_code: Array(7).fill(0), temperature_2m_min: Array(7).fill(5), temperature_2m_max: Array(7).fill(15), precipitation_probability_max: Array(7).fill(20), precipitation_sum: Array(7).fill(1) } })
const ok = data => new Response(JSON.stringify(data), { status: 200 })

await test('backend valido evita consulta direta e fica em cache', async () => {
  let calls = 0
  globalThis.fetch = async () => { calls++; return ok(parsePublicForecast(raw(), 'Paris')) }
  const country = { country_slug: 'cached-country' }
  assert.equal((await loadWeather(country)).status, 'ok')
  assert.equal((await loadWeather(country)).cached, true)
  assert.equal(calls, 1)
})
await test('falha do backend usa a mesma API publica com dados validados', async () => {
  const calls = []
  globalThis.fetch = async target => {
    calls.push(target)
    return ok(calls.length === 1 ? { status: 'unavailable', city: 'Paris', forecast_url: url } : raw())
  }
  const result = await loadWeather({ country_slug: 'fallback-country' })
  assert.equal(result.days.length, 7)
  assert.equal(result.city, 'Paris')
  assert.equal(new URL(calls[1]).origin, 'https://api.open-meteo.com')
})
await test('falha de rede no backend ainda permite fallback dos metadados do pais', async () => {
  let calls = 0
  globalThis.fetch = async () => { if (++calls === 1) throw new TypeError('network'); return ok(raw()) }
  assert.equal((await loadWeather({ country_slug: 'offline-backend', planning_city: 'Paris', weather_forecast_url: url })).status, 'ok')
  assert.equal(calls, 2)
})
await test('origem externa nao autorizada nao e consultada', async () => {
  let calls = 0
  globalThis.fetch = async () => { calls++; return ok({ status: 'unavailable', forecast_url: 'https://example.org/forecast' }) }
  assert.equal((await loadWeather({ country_slug: 'bad-origin' })).status, 'unavailable')
  assert.equal(calls, 1)
})
await test('unidades e series incompletas sao rejeitadas', () => {
  const invalid = raw(); invalid.daily_units.temperature_2m_max = '°F'
  assert.throws(() => parsePublicForecast(invalid, 'Paris'), /INVALID_FORECAST/)
  const short = raw(); short.daily.temperature_2m_min.pop()
  assert.throws(() => parsePublicForecast(short, 'Paris'), /INVALID_FORECAST/)
})
await test('cancelamento ao sair do pais impede consulta adicional', async () => {
  const controller = new AbortController()
  let calls = 0
  globalThis.fetch = async () => { calls++; controller.abort(); return ok({ status: 'unavailable', forecast_url: url }) }
  await assert.rejects(loadWeather({ country_slug: 'aborted-country' }, controller.signal), { name: 'AbortError' })
  assert.equal(calls, 1)
})
globalThis.fetch = originalFetch
