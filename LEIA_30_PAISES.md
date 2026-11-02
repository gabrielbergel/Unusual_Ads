# Base ampliada para 30 países

Esta etapa acrescenta 20 países aos 10 existentes. Os novos documentos foram coletados em 11/10/2026 diretamente do FCDO / GOV.UK: 20 coletas completas, 49 páginas e 8 avisos explícitos. As datas da fonte e da coleta permanecem em cada snapshot. Ausência de aviso explícito não significa que um país seja seguro.

## Novos países

- Américas: Estados Unidos, Canadá, México, Argentina, Chile, Uruguai, Peru e Colômbia.
- Europa: França, Espanha, Itália e Alemanha.
- Europa/Ásia: Turquia.
- Ásia: China, Coreia do Sul, Índia e Tailândia.
- África: Egito e África do Sul.
- Oceania: Austrália.

Todos têm nome em português, bandeira local, contorno SVG e enquadramento para o mapa geográfico. A busca aceita acentos e os identificadores oficiais. Estados Unidos também aceita EUA, United States, United States of America e united-states; o identificador de coleta correto no GOV.UK é usa.

## Aplicar

1. Pare o backend com Ctrl+C.
2. Extraia o ZIP e copie as pastas backend e frontend para C:\Users\gabri\Desktop\TCC V2, aceitando substituir os arquivos correspondentes. Não apague as pastas existentes. O pacote acrescenta apenas os 20 novos snapshots e atualiza o catálogo e os dados visuais. Não contém .env, .venv, node_modules ou o serviço de IA; a correção do timeout continua intacta.
3. Dentro de backend, exporte a base local e reinicie o servidor:

```powershell
.\.venv\Scripts\python.exe -m scripts.export_dataset
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

4. Com o frontend rodando, recarregue a página com Ctrl+F5. A página inicial deve mostrar 30 relatórios oficiais, se os 10 anteriores estiverem instalados.
5. Pesquise por Canadá, Coreia do Sul ou EUA. Confira a página do país, bandeira, contorno e documentos originais. A geração do resumo é opcional e continua dependendo do botão.

O arquivo backend/data/countries_dataset.json será reconstruído com a sua base local, incluindo os documentos que você já coletou. Nenhuma chamada de IA ou nova coleta é necessária para instalar este pacote.

## Atualizações futuras

O comando abaixo passa a atualizar os 30 países. A coleta é sequencial; coletas incompletas continuam sem substituir documentos já publicados. Exporta o dataset ao terminar.

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_countries
```

Para atualizar somente alguns países:

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_countries --countries france canada usa
```

## Validação

- 55 testes locais do backend passaram, incluindo aliases dos 30 países e preservação de dados quando uma coleta falha.
- Integração local de 30 snapshots completos: exportação com 30 países, sem registros excluídos.
- Frontend: lint e build passaram.
- Navegador: 30 páginas, 30 cartões, busca EUA, bandeiras e contornos, sem transbordamento horizontal nas páginas de país em 390px e na página inicial em 390/768/1440px. APIs simuladas com os snapshots reais coletados. Nenhuma geração de IA foi realizada nessa verificação; o mapa externo do OpenStreetMap não foi verificado.

## Fontes

- Documentos e alertas: https://www.gov.uk/foreign-travel-advice — Open Government Licence v3.0, atribuída nos próprios snapshots.
- Bandeiras PNG: https://flagcdn.com/
- Contornos: Natural Earth 1:50m, domínio público. https://www.naturalearthdata.com/about/terms-of-use/
- Mapa geográfico: OpenStreetMap, com atribuição na interface.

Os mapas são referências de localização e não indicam o alcance de alertas. Para França, o contorno inclui a parte continental e a Córsega. Para Estados Unidos, o contorno mantém o enquadramento contíguo já utilizado. As notas correspondentes aparecem na interface. Preços de hospedagem continuam indisponíveis; esta ampliação não acrescenta estimativas ou classificações de risco.
