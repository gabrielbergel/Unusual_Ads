# Projeto Travel Safety AI

## Objetivo
Consulta de países com resumo de segurança geopolítica, criminalidade e hospedagem.
Página inicial com pesquisa e notícias. Sem login. Alertas oficiais permanecem visíveis.

## Forma de trabalho
- Fazer entregas pequenas e explicar como validar cada etapa.
- Preservar React + Vite e FastAPI como base.
- Não implementar novas funcionalidades além da etapa combinada.
- Não criar ambientes virtuais ou instalar ferramentas sem chegar à etapa de ambiente.
- Usar recursos sem cobrança; verificar limites antes de integrar um serviço.

## Dados e alertas
- Não interpretar ausência de relatório como segurança.
- Preservar o alcance do aviso: país inteiro ou regiões específicas.
- Mostrar fonte e data quando disponíveis; não inventar notícias ou preços.
- Os dados atuais são amostras antigas; não apresentá-los como informação atualizada.
- Não treinar classificador próprio. IA deve interpretar informações recuperadas.

## Configuração
- Nunca escrever chaves no código ou adicioná-las ao Git.
- Backend: app/main.py. Executar comandos do backend dentro de backend/.
- Frontend: src/App.jsx. Executar comandos do frontend dentro de frontend/.
- Caminhos de dados centralizados em backend/app/config.py.

## Validação
Separar verificações estáticas de testes de execução. Informar o que não foi testado.
Não consultar APIs externas ou reprocessar a base como parte de uma verificação local rotineira.
