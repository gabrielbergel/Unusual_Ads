# Atualizacoes automaticas e favicon — Unusual Ads

A rotina `.github/workflows/refresh-data.yml` executa os coletores existentes sem usar IA.

| Conteudo | Cron UTC | Horario de Brasilia (UTC-3) |
| --- | --- | --- |
| Documentos FCDO e Departamento de Estado dos EUA | `17 6,18 * * *` | 03h17 e 15h17 |
| Noticias | `43 7 * * *` | 04h43 |

Os horarios sao nominais; o GitHub pode atrasar ou descartar execucoes em periodos de alta demanda. A rotina precisa estar na branch padrao `main`, com Actions habilitado e minutos disponiveis no plano. Em repositorio privado, confira a franquia de minutos do GitHub Actions; esta configuracao nao contrata um plano pago.

## Funcionamento

1. Baixa a main atual e instala as dependencias do backend.
2. Coleta FCDO com `python -m scripts.ingest_countries` e EUA com `python -m scripts.ingest_us_advisories`, respeitando o recorte de paises existente.
3. Na rotina diaria de noticias, executa somente `python -m scripts.ingest_news`.
4. Os coletores publicam apenas documentos validos. Uma falha preserva a ultima coleta valida e registra a tentativa.
5. Salva snapshots e registros de tentativa no GitHub. Se uma coleta falhar, publica os resultados validos das demais e termina com falha visivel no Actions.
6. O Render deve estar configurado com Auto-Deploy para os commits da main. Assim, o backend recebe os novos dados do repositorio. Mudancas somente em backend nao precisam recompilar o frontend.

Nao existe garantia de atualizacao se a fonte, o GitHub ou o Render estiver indisponivel. Confira sempre as datas da fonte e da coleta exibidas no site. O GDACS nao teve sua frequencia alterada nesta entrega.

## Primeira execucao e execucao manual

A inclusao ou alteracao do proprio workflow na main dispara uma primeira coleta completa. Commits posteriores contendo apenas dados nao disparam novamente esse workflow.

Abra a aba Actions do repositorio, selecione **Atualizar documentos e noticias**, e consulte as execucoes. Em **Run workflow**, escolha `all`, `documents` ou `news` para executar manualmente. O resumo mostra o resultado de cada fonte e da publicacao no repositorio.

Se o GitHub bloquear escrita no repositorio, confira Settings > Actions > General > Workflow permissions. A rotina declara somente `contents: write`; nao usa um token pessoal nem uma chave de IA.

## Render

No servico `unusual-ads-api`, confira Settings > Build & Deploy > Auto-Deploy, habilitado para commits na main.

Se sua integracao nao implantar os commits do bot automaticamente, use o deploy hook do backend:

1. No Render, copie **Settings > Deploy Hook**. Esse endereco e secreto.
2. No GitHub, abra **Settings > Secrets and variables > Actions > New repository secret**.
3. Nome: `RENDER_DEPLOY_HOOK_URL`; valor: o deploy hook do backend. Nao coloque o endereco no codigo ou em mensagens.
4. Para evitar implantar o mesmo commit duas vezes, use apenas um mecanismo: Auto-Deploy ou deploy hook. Se escolher o hook, desabilite Auto-Deploy no backend.

O hook e opcional quando o Auto-Deploy ja funciona. A rotina nao precisa dele para coletar e salvar os dados. O frontend mantem seu proprio Auto-Deploy para receber alteracoes visuais.

## Atualizar sua copia local

As coletas automaticas geram commits na main. Antes de editar ou enviar novas alteracoes, com sua pasta de trabalho sem alteracoes pendentes, execute na raiz:

```powershell
git pull --ff-only origin main
```

Se houver alteracoes locais, preserve-as antes de sincronizar. Nao use reset --hard nem force push.

## Icone

`frontend/public/unusual-ads.ico` usa somente o simbolo do globo com aviao, sem texto. A extracao foi realizada com a ferramenta de imagens e convertida para ICO em 16, 32, 48, 64, 128 e 256 pixels. O index.html referencia o novo icone. A marca horizontal do cabecalho e rodape nao foi alterada.

Prompt de extracao: extrair somente o globo verde e aviao/trajetoria vermelhos da prancha original, sem texto, separador ou fundo, preservando as proporcoes; simbolo centralizado em fundo transparente para favicon.

Se o navegador continuar mostrando o icone anterior, recarregue com Ctrl+F5 ou abra uma aba anonima.
