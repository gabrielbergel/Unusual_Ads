# Travel Safety AI — Etapa 1: estrutura

Esta entrega organiza o MVP recebido. Ainda não é uma versão de dados atuais nem validação de execução completa.
Nenhuma venv foi criada e nenhuma dependência foi instalada para esta entrega.

## Primeiro passo no seu computador
1. Extraia o ZIP em uma pasta nova, ao lado da versão antiga.
2. Abra a pasta TCC_Etapa1 no VS Code.
3. Confira backend, frontend, docs, README.md e AGENTS.md.
4. Valide a organização antes de configurar o ambiente na etapa 2.

## Organização
- backend/app: servidor, integração de IA e configurações.
- backend/scripts: tarefas executadas manualmente para coleta e preparação de dados.
- backend/data: amostras preservadas do MVP original, coletadas em 16/12/2025.
- frontend: interface React/Vite original, com endereço da API configurável.
- docs: diagnóstico e registro das alterações.
- AGENTS.md: contexto e regras do projeto para o assistente no editor.
- .gitignore: evita incluir dependências, ambientes virtuais e credenciais no Git.

## Configuração prevista para a etapa 2
Os comandos abaixo são a referência de configuração; ainda não foram validados em execução completa.
O Windows recebido tem Python 3.13.7, Node 24.11.1, npm 11.6.2 e Git 2.51.0.
O Node atende ao requisito registrado no lockfile do Vite. As dependências Python ainda precisam ser verificadas.

### Backend (PowerShell, dentro de backend)
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```
O uso direto do Python da .venv dispensa ativação pelo PowerShell.
API: http://127.0.0.1:8000/api/destinations
Documentação: http://127.0.0.1:8000/docs
Com IA não configurada, o país continua sendo retornado, acompanhado de um aviso neutro.

### Frontend (outro terminal, dentro de frontend)
```powershell
Copy-Item .env.example .env
npm ci
npm run dev
```
Abra o endereço mostrado pelo Vite. O backend aceita as origens locais da porta 5173 por padrão.
Se o Vite usar outra porta, altere CORS_ORIGINS no .env do backend e reinicie o servidor.

### Coleta manual (etapa posterior, dentro de backend)
```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_safety
.\.venv\Scripts\python.exe -m scripts.create_cost_db
.\.venv\Scripts\python.exe -m scripts.process_data
```
Esses comandos reescrevem dados e o primeiro acessa o governo britânico. Não executar ainda:
a coleta herdada precisa ser corrigida antes de atualizar a amostra.

## Limitações preservadas
- Notícias são exemplos fixos no frontend, não um feed real.
- Apenas cinco países na amostra; dois sem relatório válido.
- Valores são custos diários manuais, não cotações de hospedagem.
- Pesquisa usa nomes em inglês; sem tratamento regional ou criminalidade específica.
- Coletor busca um bloco de texto e limita a mil caracteres.
- Não há atualização automática ou validação completa das respostas da IA.
- SDK Gemini herdado: modelo, disponibilidade e limites gratuitos ainda não verificados.
- As dependências têm intervalos de versão, não um lockfile Python validado.

## Próximas entregas
2. Preparar ambiente e testar backend e frontend localmente.
3. Corrigir coleta e apresentar fontes, datas e indisponibilidade de forma clara.
4. Integrar interpretação com provedor verificado, dentro do orçamento gratuito.
5. Acrescentar notícias reais, criminalidade e dados de hospedagem em entregas separadas.
