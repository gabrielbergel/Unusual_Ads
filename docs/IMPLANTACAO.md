# Implantação e operação

O projeto possui dois serviços independentes: uma API Python e um frontend estático. A configuração abaixo corresponde à estrutura usada no Render.

## Backend

| Configuração | Valor |
| --- | --- |
| Branch | `main` |
| Diretório raiz | `backend` |
| Instalação | `pip install -r requirements.txt` |
| Inicialização | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Ambiente | Python 3.11 |
| Documentação HTTP | `/docs` |

Defina `CORS_ORIGINS` com a URL completa do frontend, incluindo `https://` e sem caminho final. Configure `GOOGLE_API_KEY` como segredo do serviço e selecione `GOOGLE_MODEL`. `GOOGLE_API_MODE` aceita `interactions` ou `generate-content`; `GOOGLE_TIMEOUT_SECONDS` ajusta o prazo de resposta.

Não configure credenciais de IA no frontend. O endereço `0.0.0.0` serve para o processo escutar conexões; a aplicação deve ser acessada pela URL pública atribuída ao serviço.

## Frontend

| Configuração | Valor |
| --- | --- |
| Branch | `main` |
| Diretório raiz | `frontend` |
| Build | `npm ci && npm run build` |
| Diretório publicado | `dist` |
| Ambiente | Node.js 22.12 ou superior |

Configure `VITE_API_BASE_URL` com a URL pública da API. Essa variável é incorporada no build; sua alteração requer recompilar o frontend. As rotas usam fragmentos (`#/pais/...`), sem depender de reescrita de caminhos no servidor estático.

## Publicação dos dados coletados

O workflow de atualização grava documentos no GitHub. Habilite a implantação automática dos commits da `main` no serviço de backend para que os novos dados sejam usados pela API.

Como alternativa, o workflow aceita um secret chamado `RENDER_DEPLOY_HOOK_URL`, contendo o hook privado do backend. Configure apenas um mecanismo de implantação para evitar duplicidade: implantação automática ou hook. O hook não é necessário para coletar e salvar os dados.

O frontend precisa de um novo build quando seu código ou configuração muda. Uma alteração apenas nos documentos do backend não exige recompilar a interface.

O cache de resumo fica no sistema de arquivos do backend e pode ser perdido ao reiniciar ou reimplantar o serviço, conforme a persistência disponível. Nesse caso, uma próxima consulta pode gerar outro resumo. O cache não substitui os documentos versionados.

## Diagnóstico

| Sintoma | Verificação |
| --- | --- |
| Interface não lista destinos | URL da API, resposta de `/api/destinations` e `CORS_ORIGINS` |
| Resumo ou chat sem configuração | Credencial privada, modelo e modo da API no backend |
| Falha intermitente no resumo | Código de erro, referência e logs do provedor; documentos originais continuam disponíveis |
| HTTP 429 do provedor | Limites da conta e intervalo indicado; evite repetir chamadas em sequência |
| Documentos não atualizam | Execuções do Actions, logs por fonte, commit dos dados e implantação do backend |
| Previsão indisponível | Conectividade com Open-Meteo e localidade configurada; a interface informa quando não há previsão utilizável |

Uma resposta HTTP 200 da aplicação pode conter um estado de indisponibilidade no JSON. Consulte também o campo `status`.

Dentro de `backend/`, estas ferramentas inspecionam a base local sem coletar novos documentos:

```bash
python -m scripts.scope_status
python -m scripts.compare_contexts
python -m scripts.diagnose_chat --help
python -m scripts.diagnose_ia --help
```

`compare_contexts` sem `--generate` compara a seleção de evidências sem chamar IA. Seus relatórios são gravados em `backend/data/evaluation/` e ficam fora do Git. Métricas de presença literal não substituem uma revisão da qualidade das respostas.

Antes de executar diagnósticos com acesso ao provedor, consulte `--help`. A opção `--probe` de `diagnose_ia` e de `diagnose_chat` e `compare_contexts --generate --case ...` podem gerar chamadas sujeitas aos limites da conta. `testar_modelos` consulta a lista de modelos disponíveis, sem gerar texto. Não publique logs com credenciais.

## Manutenção

Preserve alterações locais antes de executar `git pull --ff-only origin main`. Coletores automáticos também atualizam a branch principal. Revise conflitos; não sobrescreva commits de dados com envio forçado.

Para validar uma alteração, siga as verificações do README. Separe testes locais de operações que coletam documentos, enviam mensagens ao provedor ou alteram a base publicada.
