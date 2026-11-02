import { countryLabel } from './ui'

function Housing({ country }) {
  const city = country.planning_city
  const query = encodeURIComponent(`hotel ${city || countryLabel(country)}`)
  return <>
    <h3>Uma base para a sua estadia</h3>
    <p>Compare hotéis, hostels, pousadas e apartamentos conforme seu orçamento, localização e duração da viagem.</p>
    <div className="housing-notes">
      <article><span className="eyebrow">01 / LOCALIZAÇÃO</span><h4>Olhe o endereço</h4><p>Confira a distância até os locais que pretende visitar e as opções de transporte.</p></article>
      <article><span className="eyebrow">02 / RESERVA</span><h4>Leia as condições</h4><p>Verifique o valor total, taxas, horários de entrada e saída e política de cancelamento antes de reservar.</p></article>
      <article><span className="eyebrow">03 / ESTRUTURA</span><h4>Confira a acomodação</h4><p>Observe avaliações recentes, acessibilidade e informações sobre saídas de emergência, janelas e varandas.</p></article>
    </div>
    <a className="planning-link" href={`https://www.openstreetmap.org/search?query=${query}`} target="_blank" rel="noopener noreferrer">Procurar hospedagem no mapa{city ? ` · ${city}` : ''} ↗</a>
    <p className="muted">A busca abre o OpenStreetMap. O mapa pode ter registros incompletos; confirme os detalhes com o estabelecimento. Esta seção não oferece preços ou disponibilidade de reservas.</p>
    <p className="muted">Orientações gerais de preparação e cuidados com a acomodação: <a className="source-uk" href="https://www.gov.uk/guidance/foreign-travel-checklist" target="_blank" rel="noopener noreferrer">RU · Checklist de viagem ↗</a></p>
  </>
}
export default function CountryPlanning({ country }) {
  return <section className="panel planning-panel" id="planejamento" aria-labelledby="planning-heading">
    <p className="eyebrow">PARA ORGANIZAR A ESTADIA</p><h2 id="planning-heading">Hospedagem</h2>
    <Housing country={country} />
  </section>
}
