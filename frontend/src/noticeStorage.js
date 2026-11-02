// Guarda somente a versão lida nesta aba; não envia o aceite ao servidor.
const NOTICE_KEY = 'travel-safety:use-notice'
const NOTICE_VERSION = '2026-10-28.5'

export function hasAcceptedNotice() {
  try { return window.sessionStorage.getItem(NOTICE_KEY) === NOTICE_VERSION }
  catch { return false }
}

export function rememberNotice() {
  try { window.sessionStorage.setItem(NOTICE_KEY, NOTICE_VERSION) }
  catch { /* A navegação continua em memória quando o armazenamento estiver bloqueado. */ }
}

export function forgetNotice() {
  try { window.sessionStorage.removeItem(NOTICE_KEY) }
  catch { /* Não é necessário armazenamento para voltar a mostrar o aviso. */ }
}
