# Etapa 5 — outros países e revisão das evidências

Copie backend da atualização para TCC V2, aceitando substituir arquivos.
Não há .env, dados coletados ou cache no pacote. Não é necessário instalar dependências.

## Coletar
No terminal dentro de backend, execute:

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_countries
```

São coletados Líbano, Portugal, Japão, Brasil e Ucrânia, um por vez.
Você também pode escolher identificadores da URL oficial:

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_countries --countries japan portugal
```

Esse comando apenas coleta documentos públicos do FCDO; não chama IA nem consome sua quota.
Coletas completas entram automaticamente no catálogo local. Recarregue o site para
atualizar sugestões. Pesquise Japão, Brasil, Portugal ou Ucrânia; português sem acento
e nomes em inglês também funcionam.

## Quando a coleta falha
Uma tentativa parcial/indisponível é registrada em backend/data/fcdo_attempts.
O último arquivo publicado em data/fcdo não é substituído. A data antiga continua
visível no site; preservar o arquivo não significa que os avisos estejam atualizados.
Se ainda não havia arquivo daquele país, a tentativa falha não aparece no catálogo.
Os demais países continuam sendo coletados. O comando termina com código 1 se
algum país não foi atualizado. É possível tentar esse país novamente com --countries.

Essa proteção vale para o novo comando em lote. O comando anterior ingest_safety
continua sendo uma ferramenta de teste que grava inclusive coletas incompletas.

## Ajuste dos resumos
A saída de Líbano mostrou que um trecho pode existir na fonte e ainda ser insuficiente
para sustentar todos os detalhes da frase. O prompt agora pede que a IA escolha primeiro
a evidência e só depois escreva uma afirmação integralmente sustentada por ela. Inclui
os exemplos observados: introdução regional não comprova conflito; menção a ataques
não comprova sozinha recomendação de não viajar; algumas áreas não comprova direção leste.

A versão do prompt mudou. Ao clicar novamente em Gerar resumo em português, será
solicitada uma nova geração, sem precisar apagar arquivos manualmente. Essa geração
consome uma requisição; abrir os países e coletá-los não consome quota de IA.

Esse reforço de instruções não é uma verificação semântica automática e pode falhar.
Continuamos validando referências e trechos literais; traduções e síntese devem ser
comparadas com o original. Não foram criados índices de risco nem rótulos de país seguro.

## Validação
Testes verificam publicação de coletas completas, nomes em português, preservação
de arquivos em falhas, continuação do lote, deduplicação e validação de identificadores.
Os testes de coleta e IA anteriores continuam sendo usados.
