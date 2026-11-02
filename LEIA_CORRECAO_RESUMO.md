# Correção da cobertura do resumo e prioridade visual

## Instalar
1. Pare o backend (Ctrl+C).
2. Mescle as pastas backend e frontend deste ZIP com as pastas de TCC V2, substituindo somente os arquivos incluídos.
3. Reinicie dentro de backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

4. Mantenha o frontend com npm.cmd run dev. Recarregue o navegador com Ctrl+F5.
5. Abra Chile e solicite novamente o resumo.

Não mude .env, modelo, chave ou base de países. Não há novas dependências.

## O erro
TOPIC_COVERAGE é uma rejeição local depois da resposta da IA. Não indica, por si só, indisponibilidade da API.
Antes, um resumo podia ser rejeitado pela falta de citação para qualquer um dos sete temas detectados por títulos,
inclusive seguro ou atividades. Sem a resposta gerada no seu ambiente, não é possível afirmar qual tema faltou no seu caso.
Agora, o bloqueio de cobertura se limita aos temas centrais presentes: geopolítica, criminalidade e desastres.
Além dos títulos das fontes, verificamos palavras do trecho original efetivamente citado para reconhecer o tema.
A IA continua recebendo a orientação de cobrir todos os assuntos úteis e de produzir um resumo detalhado.
Continuam obrigatórias a quantidade mínima de pontos, as evidências literais, as traduções de todos os avisos e a cobertura das fontes aplicáveis.
Não há nova tentativa automática de IA nem mudança de modelo.
A nova versão do prompt invalida o uso dos resumos do cache anterior para esta geração.

Se ainda faltar um tema central, o terminal informa Cobertura central ausente: seguido dos nomes dos temas.
Esses nomes não incluem chaves, documentos ou resposta da IA. Se acontecer, envie essa linha junto do erro.

## Prioridade visual
- Alertas oficiais continuam visíveis.
- Documentos de segurança permanecem primeiro.
- Orientações de desastres ficam em um único bloco expansível, fechado inicialmente, após os documentos oficiais.
- Não há mais uma lista grande de categorias de desastres antes dos documentos de segurança.
- Desastres continuam no mesmo panorama e no resumo. GDACS conserva fonte amarela.
- O prompt orienta começar o resumo por segurança/geopolítica/criminalidade e apresentar desastres depois.
- Clima e hospedagem permanecem nas abas finais separadas.

## Validação
104 testes do backend aprovados. Testes incluem omissão de tema secundário sem rejeição,
rejeição de ausência de tema central e reconhecimento de evidência sob título genérico.
Lint e build do frontend aprovados. Navegador verificado em 390, 768 e 1440 px:
bloco de desastres único, inicialmente fechado, depois de segurança; abas e alertas preservados.
Não foi feita chamada real à IA com sua chave. Valide a nova geração para Chile no seu ambiente.
