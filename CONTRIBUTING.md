# Contribuir com o Unusual Ads

## Preparação

Siga a instalação descrita no [README](README.md). Antes de editar, sincronize sua cópia com `git pull --ff-only origin main`, preservando alterações locais pendentes. As atualizações automáticas também criam commits na branch principal.

Mantenha React/Vite e FastAPI como base e limite cada alteração a um objetivo verificável. Evite incluir dependências sem uma necessidade concreta.

## Organização do código

- Execute os comandos Python dentro de `backend/`, usando `python -m scripts.nome_do_script` para ferramentas de manutenção.
- Centralize caminhos de dados em `backend/app/config.py`.
- Coloque integrações e regras de domínio em módulos de `backend/app/`; as rotas ficam em `main.py`.
- Use componentes React para a interface e módulos JavaScript separados para requisições e validações reutilizáveis.
- Documente contratos públicos, regras de domínio, limites e decisões que não ficam claros pela leitura do código. Evite comentários que apenas repitam a instrução seguinte.
- Atualize os guias quando mudar instalação, variáveis de ambiente, rotas ou fluxo de dados.

## Dados e respostas

Não interprete ausência de documento como ausência de risco. Preserve autoria, datas, abrangência geográfica e texto dos alertas oficiais. Não invente URLs, notícias ou informações que não estejam nas fontes.

Uma coleta incompleta deve registrar a tentativa e preservar o último documento válido. Ao alterar o catálogo, revise também as exceções de cobertura, as coordenadas de previsão e os dados visuais. Veja [Fontes e atualização](docs/DADOS.md).

Os resumos e o chat precisam manter a validação das evidências antes da publicação. Dados do provedor não devem ser tratados como HTML confiável.

## Verificação antes de publicar

1. Execute a suíte Python e, no frontend, os testes, o lint e o build descritos no README.
2. Confira o diff, incluindo exclusões, novos arquivos e alterações no lockfile.
3. Verifique as telas afetadas quando houver mudanças de interface.
4. Informe no commit ou na descrição da alteração o comportamento modificado e como foi validado.

Testes locais rotineiros devem usar fixtures e simulações. Não execute coletas ou gerações de IA para validar uma alteração de documentação. As ferramentas de diagnóstico que acessam o provedor estão identificadas em [Implantação e operação](docs/IMPLANTACAO.md).

## Credenciais e arquivos gerados

Nunca publique chaves, arquivos `.env`, ambientes virtuais, `node_modules`, builds ou logs locais. Mantenha os arquivos `.env.example` sem credenciais e respeite o `.gitignore`.

Documentos coletados e a exportação consolidada são versionados para disponibilizar a base ao backend. Resumos de IA em `backend/data/ai_cache/` e relatórios locais em `backend/data/evaluation/` são gerados e não devem ser adicionados ao repositório.
