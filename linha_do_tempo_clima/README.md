# Linha do Tempo do Clima 🇧🇷

**Plugin do QGIS com os mapas anuais do clima do Brasil de 1950 a 2025.** Arraste o slider e o mapa do ano aparece na hora, no estilo da linha do tempo do MapBiomas.

*English: a QGIS plugin with year-by-year climate maps of Brazil since 1950 (rainfall, max/min/mean temperature, climatic water deficit), with a time slider, anomaly mode against the 1991–2020 normal, and point time series with decadal trend and Mann-Kendall test. Interface in Portuguese.*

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
- **📍 Série de um ponto**: clique no mapa para ver o gráfico 1950–2025 daquele lugar, com a normal e a **tendência por década**. O teste de **Mann-Kendall** diz se a tendência é significativa (p < 0,05).
- **💾 Exportar este mapa**: salva o ano, ou a anomalia, como GeoTIFF em unidades reais, já com o estilo de cores.

## A parte geográfica
- **Déficit hídrico** = evapotranspiração potencial − evapotranspiração real (balanço hídrico de Thornthwaite-Mather). Mostra onde falta água para a vegetação.
- **Temperatura média** = média de Tmax e Tmin, como nas normais do INMET.
- **Resolução ~4 km reamostrada para ~11 km** (0,1°): serve para padrões regionais e tendências, não substitui uma estação local em estudos de microclima.
- Uma anomalia de um único ano mostra **variabilidade** (por exemplo El Niño 2015/16). A tendência de 75 anos mostra **mudança**.

## Dados e citação
- TerraClimate: Abatzoglou, J.T. et al. (2018). *TerraClimate, a high-resolution global dataset of monthly climate and climatic water balance from 1958–2015.* Scientific Data 5:170191. Licença CC0 (domínio público).
- Limites estaduais: Natural Earth (domínio público).
- `ferramentas/preparar_dados.py` recria os mapas quando sair um ano novo; `ferramentas/empacotar.py` gera os ZIPs de publicação.

## Estrutura
```
linha_do_tempo_clima/     o plugin (é isso que vai para o QGIS)
  nucleo/                 as contas da série, sem QGIS (testável com pytest)
  interface/              painel e gráfico
  dados/                  os mapas (um GeoTIFF por variável, uma banda por ano)
testes/                   testes das contas (pytest testes)
ferramentas/              scripts da autora: preparar os mapas e empacotar
```

## Problemas e sugestões
Abra uma [issue](https://github.com/CarolinaKaippert/linha-do-tempo-clima/issues).

## Licença
Código: GNU GPL v2 ou posterior (veja `LICENSE`). Dados: CC0 / domínio público.
