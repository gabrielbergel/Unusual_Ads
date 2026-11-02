# Alterações e verificação

## Alterações realizadas
- Removida a camada de diretório v1 na nova cópia.
- server.py passou a app/main.py; ai_service.py fica em app/.
- Coleta e preparo de dados separados em scripts/.
- Caminhos de dados calculados a partir do backend, sem depender de caminhos relativos do terminal.
- Credenciais removidas do código; configuração usa variáveis de ambiente.
- IA inicializada apenas quando necessária. Ausência de configuração gera aviso neutro.
- Relatório ausente ou com erro conhecido não gera mais aviso de segurança normal.
- CORS limitado às origens locais configuradas.
- Endereço da API configurável no frontend.
- Incluídos requisitos, exemplos de ambiente, README, AGENTS.md e .gitignore.

## Verificação realizada
Verificação de sintaxe Python, integridade dos JSONs e checagem de caminhos e estados neutros sem IA.
Não houve instalação de dependências, execução do FastAPI, build do React ou chamadas externas.
Layout e demais comportamentos do MVP não foram redesenhados nesta etapa.

## Credencial recebida
Havia uma chave diretamente no código original. Ela não foi copiada para esta entrega.
Se for válida, revogue-a no provedor antes de continuar usando o projeto.
