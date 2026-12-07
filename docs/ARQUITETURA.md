# Arquitetura e API

## Visão geral

O frontend é uma aplicação React com rotas no fragmento da URL (`#/pais/portugal`, por exemplo). A API FastAPI lê os documentos armazenados em `backend/data/`. Os coletores são processos separados: abrir uma página de país não inicia uma nova coleta oficial.

Ao abrir um país, a interface consulta seus dados, solicita o resumo e busca a previsão do tempo. O chat é aberto pelo usuário; sua pergunta só é enviada ao clicar em enviar.

## Módulos do backend

| Módulo | Responsabilidade |
| --- | --- |
| `main.py` | Rotas, modelos de entrada, CORS e validação do contexto recebido |
| `config.py`, `dataset_scope.py` | Caminhos, configuração e catálogo de países |
| `destinations.py` | Associação entre destinos, fontes locais, datas e informações complementares |
| `fcdo_collector.py`, `us_advisories.py` | Coleta/interpretação dos documentos e combinação das fontes |
| `source_coverage.py` | Tratamento de coberturas específicas, como menções ao Vaticano |
| `report_summary.py` | Integração REST com Gemini, validação dos resumos e cache em disco |
| `country_context.py`, `conversation_context.py` | Contexto documental do chat e limite de histórico por país |
| `grounded_answers.py` | Geração e validação das respostas e referências do assistente |
| `retrieval.py` | Segmentação de documentos e recuperação lexical para consultas específicas |
| `context_evaluation.py` | Comparação de estratégias de seleção de contexto, separada do fluxo do site |
| `news.py`, `weather.py`, `natural_disasters.py` | Notícias, previsão e complemento de eventos GDACS |
| `freshness.py`, `chat_diagnostics.py` | Estado de atualização e informações de diagnóstico |

`ai_service.py` mantém uma resposta neutra de compatibilidade para dados antigos sem relatório oficial. O catálogo europeu utiliza documentos oficiais; essa compatibilidade não autoriza tratar amostras antigas como informação atual.

## Resumo e assistente

O resumo combina os documentos locais completos do país. A resposta deve seguir um esquema e vincular suas afirmações a trechos literais existentes. Alertas oficiais têm requisitos próprios de cobertura. Respostas inválidas não são publicadas.

O cache de resumo considera conteúdo das fontes, avisos, datas relevantes, modelo, modo da API e versão do prompt. A data de vigência que muda sem alteração do documento não provoca, sozinha, uma nova geração. O cache é revalidado na leitura e armazenado em `backend/data/ai_cache/`.

No navegador, `summaryRequests.js` compartilha requisições em andamento e limita a recuperação automática de determinadas falhas transitórias. Erros de quota não recebem uma repetição indiscriminada.

O chat da interface utiliza **todas as seções locais elegíveis do país**, segmentadas em trechos com identificadores, e até três trocas recentes. O histórico é validado contra o país selecionado. A busca lexical existe na rota `/retrieve` e nas ferramentas CLI; não é o método de seleção de documentos do chat da interface.

O contexto não é truncado silenciosamente quando ultrapassa o limite de processamento. A validação verifica formato, identificadores e citações literais. A correspondência literal não garante fidelidade semântica nem que o documento seja atual.

## Rotas HTTP

| Método e caminho | Comportamento |
| --- | --- |
| `GET /api/destinations` | Lista resumida dos destinos publicados |
| `GET /api/news` | Notícias e estado da coleta local |
| `GET /api/v1/destination/{country}` | Documentos, fontes, datas e metadados de um destino |
| `POST /api/v1/destination/{country}/summary` | Resumo validado ou estado de indisponibilidade |
| `GET /api/v1/destination/{country}/weather` | Previsão para a localidade de referência |
| `POST /api/v1/destination/{country}/chat` | Resposta fundamentada com contexto do país |
| `POST /api/v1/destination/{country}/retrieve` | Busca lexical de trechos, sem geração |
| `GET /api/v1/destination/{country}/chat-info` | Informações do contexto disponível para o assistente |

`{country}` aceita slug, nome ou alias reconhecido pelo backend. A pesquisa exibida ao usuário usa o início do nome apresentado na interface.

Exemplo de corpo para o chat:

```json
{
  "question": "Que cuidados devo tomar no transporte público?",
  "provider_consent": true,
  "history": []
}
```

`provider_consent` declara ciência do envio ao provedor; não constitui autenticação nem registro de aceite no servidor. Consulte `/docs` para os esquemas completos e limites de tamanho.

Estados como `not_configured`, `unavailable` e falhas do provedor podem aparecer no corpo de uma resposta HTTP bem-sucedida. Consumidores devem conferir o campo `status`, além do código HTTP. Destinos inexistentes retornam 404; entradas inválidas, 422.

## Interface e privacidade

`App.jsx` controla navegação e aviso de uso. `HomePage` apresenta destinos e notícias; `CountryPage` reúne documentos, resumo, clima e chat. Os módulos de requisição tratam validação, deduplicação e recuperação de falhas.

A conversa fica na memória da página e é descartada ao sair do país ou recarregar. O aceite do aviso fica em `sessionStorage`. O backend não mantém um histórico persistente de conversa. Resumos, mensagens e trechos necessários à geração são enviados ao provedor externo, sujeito às políticas dele.

A previsão possui cache de uma hora. Se o backend não conseguir consultar o serviço, o navegador pode tentar o mesmo endpoint público do Open-Meteo, após validar o endereço. Dados vencidos não são apresentados como uma nova previsão.
