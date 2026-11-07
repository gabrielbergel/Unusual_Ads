import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const source = (await readFile(new URL('../src/summaryRequests.js', import.meta.url), 'utf8'))
  .replace("import { API_BASE_URL } from './ui'", "const API_BASE_URL = 'https://backend.test'")
const { requestSummary } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
const invalid = { status: 'invalid_response', error_code: 'WARNING_COUNT' }
const valid = {
  status: 'ok',
  content: {
    overview: { text_pt: 'Resumo validado', evidence_quote: 'Evidence', source_url: 'https://www.gov.uk/', source_heading: 'Safety' },
    key_points: [],
    translated_warnings: [],
  },
}

function mockResponses(t, ...responses) {
  return t.mock.method(globalThis, 'fetch', async () => Response.json(responses.shift()))
}

test('recupera uma rejeição do resumo e compartilha a tentativa entre carregamentos', async t => {
  const fetch = mockResponses(t, invalid, valid)
  const first = requestSummary('recovery', 'poland')
  assert.equal(requestSummary('recovery', 'poland'), first)
  assert.equal((await first).result.status, 'ok')
  assert.equal(fetch.mock.callCount(), 2)
})

test('mantém o erro após duas rejeições e evita novas chamadas ao revisitar', async t => {
  const fetch = mockResponses(t, invalid, invalid)
  assert.equal((await requestSummary('rejected', 'poland')).result.error_code, 'WARNING_COUNT')
  await requestSummary('rejected', 'poland')
  assert.equal(fetch.mock.callCount(), 2)
})

test('mantém a espera informada pelo backend quando a cota acaba', async t => {
  const fetch = mockResponses(t, { status: 'provider_error', error_code: 'HTTP_429', retry_after_seconds: 60 })
  const reply = await requestSummary('quota', 'poland')
  assert.equal(reply.result.error_code, 'HTTP_429')
  assert.ok(reply.retryAt > Date.now())
  assert.equal(fetch.mock.callCount(), 1)
})

test('aguarda o prazo indicado antes de repetir uma falha temporária do provedor', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const fetch = mockResponses(t, {
    status: 'provider_error', error_code: 'PROVIDER_UNAVAILABLE',
    automatic_retry: true, retry_after_seconds: 15,
  }, valid)
  const pending = requestSummary('temporary', 'italy')
  await new Promise(resolve => setImmediate(resolve))
  t.mock.timers.tick(14999)
  assert.equal(fetch.mock.callCount(), 1)
  t.mock.timers.tick(1)
  assert.equal((await pending).result.status, 'ok')
  assert.equal(fetch.mock.callCount(), 2)
})
