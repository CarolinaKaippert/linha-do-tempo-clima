# Linha do Tempo do Clima 🇧🇷

**Plugin do QGIS com os mapas anuais do clima do Brasil de 1950 a 2025.** Arraste o slider e o mapa do ano aparece na hora, no estilo da linha do tempo do MapBiomas.

*English: a QGIS plugin with year-by-year climate maps of Brazil since 1950 (rainfall, max/min/mean temperature, climatic water deficit), with a time slider, anomaly mode against the 1991–2020 normal, point or polygon time series with Sen's slope and Mann-Kendall test, map clipping to an area of interest and a per-polygon trend table. Interface in Portuguese.*

| Chuva em 2015 | Anomalia de temperatura em 2016 |
|---|---|
| ![Chuva 2015](https://github.com/CarolinaKaippert/linha-do-tempo-clima/raw/main/docs/chuva_2015.png) | ![Anomalia 2016](https://github.com/CarolinaKaippert/linha-do-tempo-clima/raw/main/docs/tmed_anom_2016.png) |

![Série de um ponto com tendência](https://github.com/CarolinaKaippert/linha-do-tempo-clima/raw/main/docs/grafico.png)

## Como instalar
**Pelo QGIS (recomendado):** Complementos → Gerenciar e instalar complementos → procure **Linha do Tempo do Clima** → Instalar.

**Pelo ZIP:** baixe `linha_do_tempo_clima.zip` na página de [Releases](https://github.com/CarolinaKaippert/linha-do-tempo-clima/releases) → no QGIS, Complementos → Gerenciar e instalar → *Instalar a partir do ZIP*.

Os mapas (18 MB) já vêm dentro do plugin, então funciona sem internet logo depois de instalar.

## O que o painel faz
- **Variável**: chuva anual (mm), temperatura máxima, mínima e média (°C) e déficit hídrico (mm).
- **Slider + ▶ play**: troca o ano. Os anos ficam como bandas de um único GeoTIFF, então trocar de ano só troca a banda desenhada.
- **Modo anomalia**: diferença entre o ano e a **normal climatológica 1991–2020** (padrão da OMM). Azul = ano mais frio ou mais úmido que o normal; vermelho/marrom = mais quente ou mais seco.
- **📍 Série de um ponto**: clique no mapa para ver o gráfico 1950–2025 daquele lugar, com a normal e a **tendência por década**. O teste de **Mann-Kendall** diz *se* a tendência é significativa (p < 0,05) e a **inclinação de Sen** diz *de quanto* ela é. A reta de mínimos quadrados aparece ao lado, para comparar.
- **Área de interesse** (novo na 1.1): escolha qualquer camada de polígonos aberta no projeto (município, bacia, fazenda, ou os próprios estados) e, se quiser, só as feições selecionadas.
  - **📈 Série da área**: o gráfico mostra a média da área ano a ano, com Sen e Mann-Kendall.
  - **✂️ Recortar mapa**: o mapa (valor ou anomalia) aparece só dentro da área, e o **💾 Exportar** salva o recorte.
  - **📊 Tabela por polígono**: cria uma camada nova com, para cada polígono, o número de pixels, a normal 1991–2020, o valor e a anomalia do ano escolhido, a inclinação de Sen (`sen_dec`, por década), o p-valor de Mann-Kendall (`mk_p`), se é significativa (`signif`) e a inclinação de mínimos quadrados (`mq_dec`). A camada já vem colorida pela tendência.
- **💾 Exportar este mapa**: salva o ano, ou a anomalia, como GeoTIFF em unidades reais, já com o estilo de cores.
- **📄 Salvar a série (CSV)**: grava a série do gráfico (ponto ou área) com a anomalia de cada ano, pronta para abrir no Excel.

## A parte geográfica
- **Déficit hídrico** = evapotranspiração potencial − evapotranspiração real (balanço hídrico de Thornthwaite-Mather). Mostra onde falta água para a vegetação.
- **Temperatura média** = média de Tmax e Tmin, como nas normais do INMET.
- **Resolução ~4 km reamostrada para ~11 km** (0,1°): serve para padrões regionais e tendências, não substitui uma estação local em estudos de microclima.
- Uma anomalia de um único ano mostra **variabilidade** (por exemplo El Niño 2015/16). A tendência de 75 anos mostra **mudança**.
- **Por que Sen e Mann-Kendall?** São o par mais usado em séries climáticas: não exigem dados normais e um ano extremo quase não mexe no resultado. A inclinação de Sen é a mediana das inclinações entre todos os pares de anos. O Mann-Kendall corrige a variância para valores repetidos. Ele supõe anos independentes; séries com muita autocorrelação podem parecer mais significativas do que são.
- **Média da área**: entram os pixels cujo centro cai dentro do polígono, com peso pelo cosseno da latitude (um grau no Sul cobre menos km² que no Norte). Uma área menor que um pixel (~11 km), como uma fazenda pequena, usa os pixels que ela toca, e o gráfico avisa. Nesse caso a série representa a região em volta, não a fazenda em si.

## Dados e citação
- TerraClimate v1.1: Abatzoglou, J.T., Hegewisch, K.C., Yin, C. e Kalashnikov, D.A. (2026). *TerraClimate v1.1, an updated global climate and climatic water balance dataset with climate scenarios.* Scientific Data. Dados: [doi:10.5281/zenodo.23961197](https://doi.org/10.5281/zenodo.23961197), licença CC BY 4.0.
  A versão 1.1 cobre 1950 até hoje: combina as normais do CHELSA v2.1 e do CRU TS 4.09 com a reanálise ERA5 mês a mês. Os anos antes de 1979 dependem da extensão do ERA5 para trás, que tem menos observações assimiladas, então use 1950–1978 com mais cautela.
- Artigo original (versão 1.0, 1958–2015): Abatzoglou, J.T. et al. (2018). Scientific Data 5:170191.
- Limites estaduais: Natural Earth (domínio público).
- `ferramentas/preparar_dados.py` recria os mapas quando sair um ano novo; `ferramentas/empacotar.py` gera os ZIPs de publicação.

## Estrutura
```
linha_do_tempo_clima/     o plugin (é isso que vai para o QGIS)
  nucleo/                 as contas da série e da área, sem QGIS (testável com pytest)
  interface/              painel e gráfico
  dados/                  os mapas (um GeoTIFF por variável, uma banda por ano)
testes/                   testes das contas (pytest testes)
ferramentas/              scripts da autora: preparar os mapas e empacotar
```

## Problemas e sugestões
Abra uma [issue](https://github.com/CarolinaKaippert/linha-do-tempo-clima/issues).

## Licença
Código: GNU GPL v2 ou posterior (veja `LICENSE`). Dados: TerraClimate sob CC BY 4.0 (cite a fonte ao usar os mapas exportados); limites estaduais do Natural Earth, domínio público.
