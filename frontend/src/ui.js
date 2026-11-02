import visuals from './countryVisuals.json'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export function normalize(value) {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
}

export function formatDate(value, withTime = false) {
  if (!value) return 'Não informada'
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value.split('-').reverse().join('/')
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Não informada'
  return new Intl.DateTimeFormat('pt-BR', withTime
    ? { dateStyle: 'short', timeStyle: 'short' } : { dateStyle: 'short' }).format(date)
}

export function countryVisual(country) {
  const values = [country.country_slug, country.country, country.display_name].filter(Boolean).map(normalize)
  return Object.entries(visuals).map(([slug, item]) => ({ ...item, slug })).find(item =>
    [item.slug, item.name, item.english].some(name => values.includes(normalize(name))))
}

export function countryHref(country) {
  return `#/pais/${encodeURIComponent(countryVisual(country)?.slug || country.country)}`
}

export function countryLabel(country) {
  return countryVisual(country)?.name || country.display_name || country.country
}
