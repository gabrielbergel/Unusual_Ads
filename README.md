# Unusual Ads

Plataforma de consulta a orientações oficiais de viagem para destinos europeus. Reúne documentos de segurança, resumos em português com referências às fontes, um assistente de perguntas por país, notícias e previsão do tempo para a capital ou sede administrativa.

[Consultar o site](https://unusual-ads.onrender.com/) · [Documentação da API](https://unusual-ads-api.onrender.com/docs)

## Funcionalidades

- Pesquisa de destinos por início do nome, com tratamento de acentos.
- Panorama de cada país com documentos do FCDO e do Departamento de Estado dos EUA, fontes e datas de coleta.
- Resumo em português com citações verificadas contra os documentos locais.
- Assistente com contexto do país e até três trocas recentes da conversa.
- Mapa, contorno e bandeira dos destinos; previsão de sete dias para a localidade indicada.
- Notícias coletadas de um feed externo e atualização automática dos documentos.

A presença de um destino no catálogo não indica que seja seguro viajar. Resumos e respostas podem conter erros e devem ser conferidos nos avisos originais. O sistema não navega na internet durante a geração de respostas.

## Tecnologias e organização

| Local | Responsabilidade |
| --- | --- |
| `frontend/` | Interface React 19, Vite e estilos CSS |
| `backend/app/` | API FastAPI, leitura dos documentos, validação e integração com Gemini |
| `backend/scripts/` | Coleta, exportação e ferramentas de diagnóstico |
| `backend/data/` | Catálogo, documentos coletados, notícias e exportação consolidada |
| `backend/tests/` e `frontend/tests/` | Testes automatizados |
| `.github/workflows/refresh-data.yml` | Atualização periódica dos documentos e notícias |
| `docs/` | Arquitetura, dados e implantação |

O backend usa a API REST do provedor de IA. A chave permanece no servidor. A consulta aos documentos e a lista de destinos funcionam sem essa chave; resumos e respostas geradas dependem dela.

## Executar localmente

Requisitos: Git, Python 3.11 e Node.js 22.12 ou superior. Execute os dois serviços em terminais separados.

```bash
git clone https://github.com/gabrielbergel/Unusual_Ads.git
cd Unusual_Ads
```

### Backend

No PowerShell:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

No Linux ou macOS:

```bash
cd backend
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --reload --env-file .env
```

Configure `GOOGLE_API_KEY` no arquivo `backend/.env` para habilitar a IA. `GOOGLE_MODEL` seleciona o modelo; sua disponibilidade e limites dependem da conta do provedor. O arquivo de exemplo mostra a configuração inicial, sem credenciais. Não adicione o `.env` ao Git.

API local: <http://127.0.0.1:8000/api/destinations>. Documentação interativa: <http://127.0.0.1:8000/docs>.

### Frontend

No segundo terminal, partindo da raiz do repositório:

```bash
cd frontend
npm ci
```

Copie `.env.example` para `.env` (`Copy-Item` no PowerShell ou `cp` no Linux/macOS) e execute:

```bash
npm run dev
```

Abra o endereço informado pelo Vite, normalmente <http://localhost:5173>. `VITE_API_BASE_URL` deve apontar para a API. Se a porta do frontend mudar, ajuste `CORS_ORIGINS` no backend e reinicie o serviço.

Os documentos versionados permitem iniciar o site sem executar uma nova coleta. Confira suas datas; iniciar o servidor não atualiza os dados automaticamente.

## Configuração

| Variável | Serviço | Uso |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Frontend | Endereço público da API; incorporado durante o build |
| `CORS_ORIGINS` | Backend | Origens permitidas, separadas por vírgula |
| `GOOGLE_API_KEY` | Backend | Credencial privada para geração de resumos e respostas |
| `GOOGLE_MODEL` | Backend | Identificador do modelo usado pela integração |
| `GOOGLE_API_MODE` | Backend | `interactions` (padrão) ou `generate-content` |
| `GOOGLE_TIMEOUT_SECONDS` | Backend | Prazo de resposta do provedor; padrão de 120 segundos |
| `RENDER_DEPLOY_HOOK_URL` | Secret do Actions | Hook opcional de implantação do backend |

## Verificações

Com o ambiente Python preparado, dentro de `backend/`:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
```

Use o executável Python da `.venv` nos comandos acima se ela não estiver ativada. Os testes usam dados temporários e respostas simuladas; não exigem chave de IA nem uma nova coleta externa.

Dentro de `frontend/`:

```bash
npm test
npm run lint
npm run build
```

## Documentação

- [Arquitetura e API](docs/ARQUITETURA.md): fluxo das consultas, módulos e contratos.
- [Fontes e atualização dos dados](docs/DADOS.md): catálogo, periodicidade e preservação de documentos válidos.
- [Implantação e operação](docs/IMPLANTACAO.md): configuração dos serviços e diagnóstico de falhas.
- [Guia de contribuição](CONTRIBUTING.md): convenções e verificações antes de publicar alterações.

## Fontes e limites

Os avisos britânicos e americanos têm públicos e abrangências próprios. Não representam uma classificação universal de risco. A validação das citações verifica a presença literal das evidências, mas não comprova que toda interpretação do modelo seja correta.

GDACS complementa os documentos quando há eventos aplicáveis e não equivale a uma recomendação consular. A previsão do tempo descreve somente a localidade indicada, não todo o país. Notícias mantêm links para seus veículos de origem.

Documentos, notícias, mapas, fontes tipográficas e demais materiais de terceiros mantêm os direitos e condições de suas respectivas origens. As licenças das fontes tipográficas distribuídas estão em `frontend/public/fonts/`.
