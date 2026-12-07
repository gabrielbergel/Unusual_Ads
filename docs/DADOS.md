# Fontes e atualização dos dados

## Fontes

| Fonte | Uso |
| --- | --- |
| FCDO / GOV.UK | Orientações oficiais britânicas de viagem e alertas por país ou região |
| Departamento de Estado dos EUA | Orientações consulares americanas, preservadas como fonte distinta |
| GDACS | Complemento de eventos de desastre quando aplicável aos documentos disponíveis |
| Open-Meteo | Previsão de sete dias para a capital ou sede administrativa configurada |
| Agência Brasil / EBC (feed internacional configurado em `backend/app/news.py`) | Manchetes com links para os veículos de origem |

O catálogo é definido em `backend/data/dataset_scope.json`. Uma entrada só é disponibilizada quando há cobertura documental utilizável. Países sem página FCDO própria não recebem uma URL inventada: o Reino Unido utiliza a fonte americana, e o Vaticano recebe somente menções explícitas pertinentes nos documentos italianos, com cobertura indicada como limitada.

## Arquivos versionados

| Caminho em `backend/data/` | Conteúdo |
| --- | --- |
| `dataset_scope.json` | Catálogo, nomes e identificadores das fontes |
| `fcdo/`, `us_state/` | Últimos documentos válidos publicados |
| `fcdo_attempts/`, `us_state_attempts/` | Tentativas de coleta que não substituíram os documentos válidos, quando existentes |
| `news/` | Manchetes e estado da última tentativa de atualização |
| `gdacs/` | Eventos coletados para o complemento de desastres |
| `countries_dataset.json` | Exportação consolidada dos documentos publicados |

A API reúne os snapshots locais ao consultar destinos. `countries_dataset.json` é uma exportação para consulta e reutilização, não uma substituição dos arquivos de origem. Cache de IA e relatórios locais de diagnóstico ficam fora do controle de versão.

## Atualização automática

O workflow [refresh-data.yml](../.github/workflows/refresh-data.yml) mantém duas rotinas:

| Conteúdo | Cron em UTC | Horário de Brasília (UTC−3) |
| --- | --- | --- |
| Documentos FCDO e EUA | `17 6,18 * * *` | 03h17 e 15h17, a cada 12 horas |
| Notícias | `43 7 * * *` | 04h43, a cada 24 horas |

Os horários são os agendados; confira a execução no Actions e as datas efetivas de coleta no site. A rotina requer Actions habilitado e permissão de escrita em conteúdo. Não usa a chave de IA.

Uma alteração no próprio workflow na `main` dispara uma coleta completa. Commits somente de dados não voltam a disparar essa coleta por `push`. Também é possível executar manualmente o workflow **Atualizar documentos e noticias**, escolhendo `all`, `documents` ou `news`.

Os coletores publicam documentos completos e preservam a última versão válida quando uma tentativa falha. O workflow salva os resultados válidos e os registros de falha, sinaliza fontes com erro e exporta a base consolidada. Uma execução com falha pode ter atualizado outras fontes com sucesso.

A atualização do site depende da implantação desses commits no backend. GDACS não integra os agendamentos acima. A previsão é consultada sob demanda, com cache de uma hora.

## Atualização manual

Os comandos abaixo acessam fontes externas e alteram a base. Execute dentro de `backend/`, com o ambiente Python preparado:

```bash
python -m scripts.ingest_countries
python -m scripts.ingest_us_advisories
python -m scripts.export_dataset
python -m scripts.ingest_news
```

Para atualizar FCDO e EUA e consolidar a exportação em uma única execução:

```bash
python -m scripts.ingest_europe
```

Para coletar o complemento GDACS, separadamente:

```bash
python -m scripts.ingest_disasters
```

`ingest_countries --countries portugal spain` restringe uma coleta a destinos compatíveis com o catálogo. `scripts.refresh_data` atualiza FCDO e notícias; não inclui a coleta americana. Para reproduzir a atualização completa dos documentos, use `ingest_europe` ou os comandos individuais acima.

Consulte cobertura local sem rede e sem alterar arquivos:

```bash
python -m scripts.scope_status
```

## Alterar o catálogo

Edite `dataset_scope.json`, confira os identificadores reais das fontes e atualize os dados visuais em `frontend/src/countryVisuals.json`. As coordenadas e localidades da previsão ficam em `backend/app/planning_locations.json`.

Colete as fontes pertinentes, exporte o dataset e confira as datas, nomes, alertas e limites geográficos. A inclusão de um país no catálogo não deve transformar uma coleta incompleta em conteúdo publicado.

## Interpretação das datas

Data de publicação, atualização na fonte, vigência e coleta representam eventos diferentes. Uma coleta recente não significa que o órgão tenha revisado o documento naquele dia. Falhas de atualização devem permanecer visíveis mesmo quando existe um documento anterior utilizável.
