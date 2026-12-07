import BrandLogo from './BrandLogo'
import { useEffect, useRef, useState } from 'react'
import './UseNotice.css'

function OfficialSources() {
  return <p className="notice-sources">Consulte também os órgãos originais: <a href="https://www.gov.uk/foreign-travel-advice" target="_blank" rel="noopener noreferrer">FCDO · RU ↗</a><span aria-hidden="true"> / </span><a href="https://travel.state.gov/en/international-travel/travel-advisories.html" target="_blank" rel="noopener noreferrer">Departamento de Estado · EUA ↗</a></p>
}

export default function UseNotice({ onAccept }) {
  const [agreed, setAgreed] = useState(false)
  const [declined, setDeclined] = useState(false)
  const heading = useRef(null)
  useEffect(() => {
    window.scrollTo({ top: 0 })
    heading.current?.focus()
  }, [declined])
  function enter(event) {
    event.preventDefault()
    if (agreed) onAccept()
  }
  return <div className="entry-shell">
    <header className="entry-header"><span className="entry-brand"><BrandLogo /></span><span className="eyebrow">INFORMAÇÃO ANTES DA VIAGEM</span></header>
    <main className="entry-main" aria-labelledby="entry-heading">
      {declined ? <section className="entry-declined">
        <p className="eyebrow">VOCÊ ESCOLHE COMO CONTINUAR</p>
        <h1 id="entry-heading" ref={heading} tabIndex={-1}>A consulta pode<br />ficar para depois<span>.</span></h1>
        <p>Os destinos não foram abertos. Você pode consultar as fontes oficiais ou voltar para ler o aviso quando quiser.</p>
        <button className="entry-primary" type="button" onClick={() => { setAgreed(false); setDeclined(false) }}>Voltar ao aviso <span aria-hidden="true">↗</span></button>
        <OfficialSources />
      </section> : <>
        <div className="entry-intro"><p className="eyebrow">ANTES DE EXPLORAR / AVISO DE USO</p>
          <h1 id="entry-heading" ref={heading} tabIndex={-1}>Informação para<br />decidir com<br /><em>mais cuidado.</em></h1>
          <p>O Unusual Ads reúne orientações oficiais e usa inteligência artificial para ajudar na leitura dos documentos. Conheça os limites dessa consulta antes de continuar.</p>
          <div className="entry-note"><span aria-hidden="true">+</span><p>Uma plataforma de consulta a orientações oficiais de viagem. A presença de um destino no site não significa que viajar até ele seja seguro.</p></div>
        </div>
        <div className="entry-details">
          <ol className="entry-points">
            <li><span className="entry-number" aria-hidden="true">01</span><div><h2>Fontes oficiais também têm limites</h2><p>Os dados podem conter erros, omissões ou estar desatualizados. Confira a data, as regiões abrangidas e o público ao qual cada orientação se destina.</p></div></li>
            <li><span className="entry-number" aria-hidden="true">02</span><div><h2>A IA pode interpretar errado</h2><p>Resumos podem omitir detalhes ou apresentar interpretações incorretas. O sistema consulta as fontes; o modelo interpreta o conteúdo recebido, sem navegação livre na internet.</p></div></li>
            <li><span className="entry-number" aria-hidden="true">03</span><div><h2>Confira antes de tomar sua decisão</h2><p>Este site não garante segurança nem substitui os avisos originais e as orientações das autoridades locais. Previsões do tempo podem mudar e se referem à localidade e às datas exibidas.</p></div></li>
          </ol>
          <p className="entry-provider">Ao abrir um país, o resumo é solicitado automaticamente e o conteúdo dos documentos selecionados é enviado ao provedor de inteligência artificial. No assistente, sua mensagem só é enviada quando você clicar em enviar, junto com até três trocas recentes da conversa e as seções dos documentos locais do país. Esse contexto ajuda a entender perguntas de continuação e consultar as informações disponíveis. Não inclua dados pessoais. A conversa fica apenas na memória da página e é apagada ao sair do país ou recarregar. O provedor pode tratar os dados conforme suas próprias políticas.</p>
          <form className="entry-form" onSubmit={enter}>
            <label className="entry-agreement" htmlFor="understand-notice"><input id="understand-notice" type="checkbox" checked={agreed} onChange={event => setAgreed(event.target.checked)} required /><span>Li e compreendi as limitações das fontes e da inteligência artificial.</span></label>
            <div className="entry-actions"><button className="entry-primary" type="submit" disabled={!agreed}>Entendi, entrar no site <span aria-hidden="true">↗</span></button><button className="entry-secondary" type="button" onClick={() => setDeclined(true)}>Agora não</button></div>
          </form>
          <p className="entry-session">Esta escolha fica salva apenas nesta aba durante a sessão. Você pode reabrir o aviso pelo rodapé do site.</p>
        </div>
      </>}
    </main>
    <footer className="entry-footer"><OfficialSources /><span>LEIA O CONTEXTO. CONFIRA AS FONTES.</span></footer>
  </div>
}
