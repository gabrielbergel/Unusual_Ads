# Etapa 4 — interpretação em português

## Aplicar
Copie as pastas backend e frontend da atualização para a pasta principal TCC V2,
aceitando substituir os arquivos. Copie também o .gitignore atualizado para a raiz.
Não há .env, .venv, node_modules ou dados do usuário no ZIP. Não recrie seu ambiente.
Não é necessário instalar dependências novas: a integração usa requests, já instalado.

## Configurar a chave localmente
1. Abra https://aistudio.google.com/api-keys e entre com sua conta Google.
2. Crie uma chave para um projeto da faixa gratuita (Free Tier), sem faturamento ativado.
3. Não ative faturamento nem faça upgrade para o plano pago: o projeto deve funcionar sem cobrança.
4. Abra backend/.env no VS Code e configure estas linhas, mantendo CORS_ORIGINS:
```dotenv
GOOGLE_API_KEY=SUA_CHAVE_AQUI
GOOGLE_MODEL=gemini-3.8-flash
```
A chave fica somente no seu computador. Não a envie em mensagem ou captura de tela.
O Google publica uma faixa gratuita para esse modelo, sujeita a quota e disponibilidade
da conta. A aplicação não tem acesso ao estado de faturamento do seu projeto;
usar um projeto sem faturamento é o que evita cobranças.

## Executar
Reinicie o backend dentro de backend:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```
Inicie/reinicie o frontend dentro de frontend:
```powershell
npm.cmd run dev
```
Abra o site, pesquise Líbano e clique em Gerar resumo em português.
O resumo deve trazer uma visão geral, pontos com evidências e traduções dos avisos,
mantendo o original em inglês e links para o órgão.

## Comportamento
- Uma consulta normal não chama o provedor; apenas o botão solicita a geração.
- Usa somente o snapshot oficial completo. Não gera resumos das amostras antigas.
- Envia trechos com identificadores e pede citações literais como evidências.
- Valida formato, identificação das fontes, presença literal de evidências e cobertura dos avisos.
- Não calcula notas de risco. As traduções e a síntese são assistidas por IA.
- Validar trechos e referências NÃO comprova automaticamente fidelidade semântica da síntese
  ou das traduções. A comparação manual com o órgão continua necessária.
- Mantém os textos originais acessíveis em caso de falha, quota esgotada ou chave ausente.
- Um resultado válido fica em backend/data/ai_cache. Não grava a chave junto ao resumo.
- Mudança no texto, nas datas da fonte, no modelo ou no prompt invalida o cache.
- Não faz retries automáticos nem troca de modelo/serviço pago ao falhar.
- Não utiliza Google Search, Maps ou outras ferramentas de cobrança adicional.
- Nos limites gratuitos, os dados enviados podem ser usados pelo Google para melhorar produtos.
  Nesta etapa são enviados exclusivamente documentos oficiais públicos.

## Verificação e limites
Testes locais usam respostas simuladas para validar formato, referências, erros, quota,
cache e transporte. Nenhuma chave real foi usada e nenhuma geração ao vivo foi realizada.
A validação da disponibilidade/qualidade real da IA será o teste no seu computador.
O build e o lint do frontend foram verificados. A inspeção visual continua no seu navegador.

Se aparecer Limite gratuito atingido, não ative faturamento: envie somente o aviso,
sem chave. Se aparecer Modelo indisponível, verificaremos o acesso do seu projeto.

## Fontes oficiais consultadas em 11/10/2026
- https://ai.google.dev/gemini-api/docs/get-started
- https://ai.google.dev/gemini-api/docs/structured-output
- https://ai.google.dev/gemini-api/docs/pricing
- https://ai.google.dev/gemini-api/docs/api-key
