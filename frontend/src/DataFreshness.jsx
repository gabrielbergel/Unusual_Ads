export default function DataFreshness({ freshness, lastUpdateFailed = false }) {
  return <>
    {lastUpdateFailed && <p className="notice" role="status">A última atualização falhou. Os dados exibidos são da coleta anterior.</p>}
    {freshness?.status === 'stale' && <p className="notice" role="status">Esta coleta tem 24 horas ou mais. As informações podem ter mudado; consulte a fonte e atualize a coleta.</p>}
    {freshness?.status === 'unknown' && <p className="notice" role="status">Não foi possível confirmar a data da coleta. Consulte a fonte original.</p>}
  </>
}
