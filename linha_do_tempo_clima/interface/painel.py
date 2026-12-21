# -*- coding: utf-8 -*-
"""Painel "Linha do tempo do clima": arraste o slider e veja o ano.

COMO O SLIDER É INSTANTÂNEO
---------------------------
Cada variável é UM arquivo GeoTIFF com uma banda por ano (1950, 1951, ...).
A camada no mapa é sempre a mesma; mudar de ano é só dizer ao desenhista
(renderer) qual banda pintar. Nada é lido da internet nem recalculado.

No modo ANOMALIA ("quanto o ano fugiu do normal"), subtraímos a normal
climatológica 1991–2020 (período de referência atual da OMM) da banda do ano.
São ~150 mil pixels: numpy faz isso em milissegundos.

ÁREA DE INTERESSE (desde a 1.1)
-------------------------------
Qualquer camada de polígonos aberta no projeto (município, bacia, fazenda)
serve de área: dá para ver a série média da área no gráfico, recortar o mapa
nela e gerar uma tabela com a tendência de cada polígono. As contas ficam em
nucleo/zonal.py; aqui só convertemos as feições para WKT em EPSG:4326.
"""
import csv
import json
import os
import tempfile

import numpy as np
from osgeo import gdal

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressDialog,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    Qgis,
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCsException,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsFillSymbol,
    QgsGeometry,
    QgsGraduatedSymbolRenderer,
    QgsMapLayerProxyModel,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsRectangle,
    QgsRendererRange,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.gui import QgsMapLayerComboBox, QgsMapToolEmitPoint

from ..nucleo import serie, zonal
from .grafico import GraficoSerie, _enum

try:  # QGIS 3 (Qt5): tipos de campo via QVariant
    from qgis.PyQt.QtCore import QVariant
    TIPO_REAL, TIPO_INT, TIPO_TEXTO = QVariant.Double, QVariant.Int, QVariant.String
except AttributeError:  # QGIS 4 (Qt6): QVariant.Double não existe mais
    from qgis.PyQt.QtCore import QMetaType
    TIPO_REAL, TIPO_INT, TIPO_TEXTO = QMetaType.Type.Double, QMetaType.Type.Int, QMetaType.Type.QString

HORIZONTAL = _enum(Qt, "Orientation", "Horizontal")
CENTRO = _enum(Qt, "AlignmentFlag", "AlignCenter")
DIREITA = _enum(Qt, "DockWidgetArea", "RightDockWidgetArea")
JANELA_MODAL = _enum(Qt, "WindowModality", "WindowModal")
try:
    SO_POLIGONOS = Qgis.LayerFilter.PolygonLayer
except AttributeError:  # QGIS < 3.34
    SO_POLIGONOS = QgsMapLayerProxyModel.PolygonLayer
WGS84 = "EPSG:4326"


PALETAS = {
    "chuva": ["#8c510a", "#d8b365", "#f6e8c3", "#c7eae5", "#5ab4ac", "#01665e", "#003c30"],
    "tmax": ["#313695", "#4575b4", "#abd9e9", "#ffffbf", "#fdae61", "#d73027", "#a50026"],
    "tmin": ["#313695", "#4575b4", "#abd9e9", "#ffffbf", "#fdae61", "#d73027", "#a50026"],
    "tmed": ["#313695", "#4575b4", "#abd9e9", "#ffffbf", "#fdae61", "#d73027", "#a50026"],
    "deficit": ["#ffffcc", "#fed976", "#feb24c", "#fd8d3c", "#f03b20", "#bd0026", "#67000d"],
}
# Anomalias: azul = mais frio/mais úmido; vermelho/marrom = mais quente/mais seco
ANOM_TEMP = ["#2166ac", "#67a9cf", "#d1e5f0", "#f7f7f7", "#fddbc7", "#ef8a62", "#b2182b"]
ANOM_CHUVA = ["#8c510a", "#d8b365", "#f6e8c3", "#f5f5f5", "#c7eae5", "#5ab4ac", "#01665e"]
ANOM_DEFICIT = list(reversed(ANOM_CHUVA))


def carregar_catalogo(pasta):
    with open(os.path.join(pasta, "catalogo.json"), encoding="utf-8") as f:
        return json.load(f)


def renderer_rampa(provedor, banda, vmin, vmax, cores, unidade, casas):
    itens = []
    n = len(cores)
    for i, c in enumerate(cores):
        v = vmin + (vmax - vmin) * i / (n - 1)
        itens.append(QgsColorRampShader.ColorRampItem(
            v, QColor(c), f"{serie.formatar(v, casas)} {unidade}"))
    fn = QgsColorRampShader(vmin, vmax)
    fn.setColorRampItemList(itens)
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(fn)
    r = QgsSingleBandPseudoColorRenderer(provedor, banda, shader)
    r.setClassificationMin(vmin)
    r.setClassificationMax(vmax)
    return r


class PainelLinhaDoTempo(QDockWidget):

    def __init__(self, iface, pasta_dados):
        super().__init__("Linha do tempo do clima")
        self.pasta = pasta_dados
        self.setObjectName("PainelLinhaDoTempoClima")
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.cat = carregar_catalogo(self.pasta)
        self.camada = None
        self.estados = None
        self._temps = []
        self._alvo = None       # ("ponto", lon, lat) ou ("area", mascara, nome)
        self._recorte = None    # zonal.Mascara quando o mapa está recortado
        self._serie_atual = None
        self._estilo = None

        corpo = QWidget()
        lay = QVBoxLayout(corpo)

        self.variavel = QComboBox()
        for chave, v in self.cat["variaveis"].items():
            self.variavel.addItem(f"{v['rotulo']} ({v['unidade']})", chave)
        lay.addWidget(self.variavel)

        self.modo = QComboBox()
        self.modo.addItem("Valor do ano", "valor")
        self.modo.addItem("Anomalia: diferença para a normal 1991–2020", "anomalia")
        lay.addWidget(self.modo)

        self.rotulo_ano = QLabel()
        fonte = QFont()
        fonte.setPointSize(26)
        fonte.setBold(True)
        self.rotulo_ano.setFont(fonte)
        self.rotulo_ano.setAlignment(CENTRO)
        lay.addWidget(self.rotulo_ano)

        linha = QHBoxLayout()
        self.botao_play = QPushButton("▶")
        self.botao_play.setFixedWidth(40)
        self.botao_play.setCheckable(True)
        self.slider = QSlider(HORIZONTAL)
        linha.addWidget(self.botao_play)
        linha.addWidget(self.slider, 1)
        lay.addLayout(linha)

        self.limites = QLabel()
        lay.addWidget(self.limites)

        linha2 = QHBoxLayout()
        self.botao_ponto = QPushButton("📍 Série de um ponto")
        self.botao_ponto.setCheckable(True)
        self.botao_exportar = QPushButton("💾 Exportar este mapa")
        linha2.addWidget(self.botao_ponto)
        linha2.addWidget(self.botao_exportar)
        lay.addLayout(linha2)

        self.mostrar_estados = QCheckBox("Mostrar limites dos estados")
        self.mostrar_estados.setChecked(True)
        lay.addWidget(self.mostrar_estados)

        grupo = QGroupBox("Área de interesse (camada de polígonos)")
        lay_area = QVBoxLayout(grupo)
        self.camada_area = QgsMapLayerComboBox()
        self.camada_area.setFilters(SO_POLIGONOS)
        self.camada_area.setAllowEmptyLayer(True)
        self.camada_area.setToolTip("Município, bacia, fazenda... qualquer camada de polígonos aberta.")
        lay_area.addWidget(self.camada_area)
        self.so_selecionadas = QCheckBox("Usar só as feições selecionadas")
        lay_area.addWidget(self.so_selecionadas)
        linha3 = QHBoxLayout()
        self.botao_serie_area = QPushButton("📈 Série da área")
        self.botao_serie_area.setToolTip("Média da área ano a ano no gráfico, com Sen e Mann-Kendall.")
        self.botao_recorte = QPushButton("✂️ Recortar mapa")
        self.botao_recorte.setCheckable(True)
        self.botao_recorte.setToolTip("Mostra e exporta o mapa só dentro da área.")
        linha3.addWidget(self.botao_serie_area)
        linha3.addWidget(self.botao_recorte)
        lay_area.addLayout(linha3)
        self.botao_zonal = QPushButton("📊 Tabela por polígono")
        self.botao_zonal.setToolTip("Cria uma camada com a média, a anomalia do ano e a tendência "
                                    "(Sen + Mann-Kendall) de cada polígono.")
        lay_area.addWidget(self.botao_zonal)
        lay.addWidget(grupo)

        self.grafico = GraficoSerie()
        lay.addWidget(self.grafico, 1)
        self.botao_csv = QPushButton("📄 Salvar a série do gráfico (CSV)")
        self.botao_csv.setEnabled(False)
        lay.addWidget(self.botao_csv)

        fonte_txt = QLabel(f"<small>Fonte: {self.cat['fonte']}. Pixel de "
                           f"{self.cat['resolucao_graus']}° (~11 km).</small>")
        fonte_txt.setWordWrap(True)
        lay.addWidget(fonte_txt)
        self.setWidget(corpo)

        self.timer = QTimer(self)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self._proximo_ano)
        self.ferramenta = QgsMapToolEmitPoint(self.canvas)
        self.ferramenta.canvasClicked.connect(self._clique)
        self.ferramenta.deactivated.connect(lambda: self.botao_ponto.setChecked(False))

        self.variavel.currentIndexChanged.connect(self._trocar_variavel)
        self.modo.currentIndexChanged.connect(self._atualizar)
        self.slider.valueChanged.connect(self._atualizar)
        self.botao_play.toggled.connect(self._play)
        self.botao_ponto.toggled.connect(self._ferramenta_ponto)
        self.botao_exportar.clicked.connect(self._exportar)
        self.mostrar_estados.toggled.connect(self._estados_visiveis)
        self.botao_serie_area.clicked.connect(self._serie_da_area)
        self.botao_recorte.toggled.connect(self._alternar_recorte)
        self.botao_zonal.clicked.connect(self._tabela_zonal)
        self.botao_csv.clicked.connect(self._salvar_csv)

        self._trocar_variavel()
        self._carregar_estados()
        self._enquadrar_brasil()

    # ------------------------------------------------------------------
    @property
    def info(self):
        return self.cat["variaveis"][self.variavel.currentData()]

    @property
    def ano(self):
        return self.info["anos"][self.slider.value()]

    def _trocar_variavel(self, *_):
        info = self.info
        ano_antes = self.ano if self.camada is not None and self.slider.maximum() > 0 else None
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(info["anos"]) - 1)
        if ano_antes in info["anos"]:
            self.slider.setValue(info["anos"].index(ano_antes))
        else:
            self.slider.setValue(len(info["anos"]) - 1)
        self.slider.blockSignals(False)
        self.limites.setText(f"<small>{info['anos'][0]}</small>" + "&nbsp;" * 4 +
                             "<small>arraste para escolher o ano</small>" + "&nbsp;" * 4 +
                             f"<small>{info['anos'][-1]}</small>")
        self._atualizar()
        self._redesenhar_serie()

    def _atualizar(self, *_):
        info = self.info
        ano = self.ano
        banda = self.slider.value() + 1
        var = self.variavel.currentData()
        casas = 0 if info["unidade"] == "mm" else 1
        caminho = os.path.join(self.pasta, info["arquivo"])
        anomalia = self.modo.currentData() == "anomalia"
        if anomalia or self._recorte is not None:
            caminho = self._mapa_temporario(info, banda, anomalia, self._recorte)
            banda = 1
        if anomalia:
            lim = info["anom_max"]
            cores = ANOM_CHUVA if var == "chuva" else ANOM_DEFICIT if var == "deficit" else ANOM_TEMP
            vmin, vmax, nome = -lim, lim, f"{info['rotulo']}: anomalia {ano}"
        else:
            vmin, vmax, cores = info["vmin"], info["vmax"], PALETAS[var]
            nome = f"{info['rotulo']} · {ano}"

        if self.camada is None or self.camada.id() not in QgsProject.instance().mapLayers():
            self.camada = QgsRasterLayer(caminho, nome)
            QgsProject.instance().addMapLayer(self.camada)
        elif self.camada.source() != caminho:
            antigo = self.camada.source()
            # banda 1 existe nos dois arquivos: evita o QGIS procurar a banda 66
            # num arquivo de banda única durante a troca
            r = self.camada.renderer()
            if hasattr(r, "setBand"):
                r.setBand(1)
            self.camada.setDataSource(caminho, nome, "gdal")
            self._limpar_temp(manter=caminho, antigo=antigo)
        # sem CRS, o QGIS usaria o CRS do projeto (ex.: 3857) e o mapa sumiria
        self.camada.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        self.camada.setName(nome)
        self._estilo = (vmin, vmax, cores, info["unidade"], casas)
        self.camada.setRenderer(renderer_rampa(self.camada.dataProvider(), banda, vmin, vmax,
                                               cores, info["unidade"], casas))
        self.camada.triggerRepaint()
        self.iface.layerTreeView().refreshLayerSymbology(self.camada.id())
        self.rotulo_ano.setText(str(ano))
        self.grafico.marcar_ano(ano)

    def _mapa_temporario(self, info, banda, anomalia, mascara):
        """Ano (ou ano − normal 1991–2020), recortado ou não, num GeoTIFF temporário.

        Com recorte, só a janela da área é gravada e os pixels de fora viram
        sem-dado: o arquivo fica minúsculo e o mapa mostra só a área.
        """
        ds = gdal.Open(os.path.join(self.pasta, info["arquivo"]))
        if mascara is not None:
            col0, lin0, w, h = mascara.janela
        else:
            col0, lin0, w, h = 0, 0, ds.RasterXSize, ds.RasterYSize
        b = ds.GetRasterBand(banda)
        bruto = b.ReadAsArray(col0, lin0, w, h).astype(np.float32)
        valor = np.where(bruto == b.GetNoDataValue(), np.nan, bruto / info["escala"])
        if anomalia:
            normal = gdal.Open(os.path.join(self.pasta, info["normal"])).ReadAsArray(
                col0, lin0, w, h).astype(np.float32)
            normal[normal == -9999] = np.nan
            valor = valor - normal
        if mascara is not None:
            valor = np.where(mascara.matriz, valor, np.nan)
        x0, dx, rx, y0, ry, dy = ds.GetGeoTransform()
        prefixo = ("anomalia_" if anomalia else "ano_") + ("recorte_" if mascara is not None else "")
        fd, caminho = tempfile.mkstemp(prefix=prefixo, suffix=".tif")
        os.close(fd)
        out = gdal.GetDriverByName("GTiff").Create(caminho, w, h, 1, gdal.GDT_Float32)
        out.SetGeoTransform((x0 + col0 * dx, dx, rx, y0 + lin0 * dy, ry, dy))
        out.SetProjection(ds.GetProjection())
        ob = out.GetRasterBand(1)
        ob.SetNoDataValue(-9999)
        ob.WriteArray(np.where(np.isfinite(valor), valor, -9999).astype(np.float32))
        out = None
        self._temps.append(caminho)
        return caminho

    def _limpar_temp(self, manter=None, antigo=None):
        resto = []
        for t in self._temps:
            if t == manter:
                resto.append(t)
                continue
            try:
                os.remove(t)
            except OSError:
                resto.append(t)
        self._temps = resto

    # ------------------------------------------------------------------
    def _play(self, ligado):
        self.botao_play.setText("⏸" if ligado else "▶")
        if ligado:
            if self.slider.value() == self.slider.maximum():
                self.slider.setValue(0)
            self.timer.start()
        else:
            self.timer.stop()

    def _proximo_ano(self):
        if self.slider.value() >= self.slider.maximum():
            self.botao_play.setChecked(False)
            return
        self.slider.setValue(self.slider.value() + 1)

    # ------------------------------------------------------------------
    def _ferramenta_ponto(self, ligado):
        if ligado:
            self.canvas.setMapTool(self.ferramenta)
        elif self.canvas.mapTool() == self.ferramenta:
            self.canvas.unsetMapTool(self.ferramenta)

    def _clique(self, ponto, botao=None):
        tr = QgsCoordinateTransform(self.canvas.mapSettings().destinationCrs(),
                                    QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        p = tr.transform(ponto)
        self._alvo = ("ponto", p.x(), p.y())
        self._mostrar_serie(p.x(), p.y())

    def _redesenhar_serie(self):
        """Refaz o gráfico do ponto ou da área ao trocar de variável."""
        if self._alvo is None:
            return
        if self._alvo[0] == "ponto":
            self._mostrar_serie(self._alvo[1], self._alvo[2])
        else:
            self._mostrar_serie_area(self._alvo[1], self._alvo[2])

    def _mostrar_serie(self, lon, lat):
        info = self.info
        ds = gdal.Open(os.path.join(self.pasta, info["arquivo"]))
        gt = ds.GetGeoTransform()
        col = int((lon - gt[0]) / gt[1])
        lin = int((lat - gt[3]) / gt[5])
        if not (0 <= col < ds.RasterXSize and 0 <= lin < ds.RasterYSize):
            self._sem_serie("Ponto fora do Brasil.")
            return
        bruto = ds.ReadAsArray(col, lin, 1, 1).reshape(-1).astype(float)
        valores = np.where(bruto == -32768, np.nan, bruto / info["escala"])
        if not np.isfinite(valores).any():
            self._sem_serie("Sem dados nesse ponto (fora do Brasil).")
            return
        ns = "S" if lat < 0 else "N"
        ew = "O" if lon < 0 else "L"
        self._desenhar(valores, f"{abs(lat):.2f}° {ns}, {abs(lon):.2f}° {ew}")

    def _sem_serie(self, texto):
        self._serie_atual = None
        self.botao_csv.setEnabled(False)
        self.grafico.definir([], [], texto, "")

    def _desenhar(self, valores, lugar):
        """Gráfico + título com Sen, Mann-Kendall e mínimos quadrados."""
        info = self.info
        anos = info["anos"]
        r = serie.resumo(anos, valores)
        casas = 0 if info["unidade"] == "mm" else 2
        un = info["unidade"]
        sig = "significativa" if r["p"] < 0.05 else "não significativa"
        p_txt = "p\u00a0<\u00a00,001" if r["p"] < 0.001 else f"p\u00a0=\u00a0{serie.formatar(r['p'], 3)}"

        def sinal(v):
            return ("+" if v > 0 else "") + serie.formatar(v, casas)

        titulo = (f"{info['rotulo']} · {lugar}\n"
                  f"Tendência de Sen: {sinal(r['sen'])} {un}/década ({sig}, Mann-Kendall {p_txt})\n"
                  f"Mínimos quadrados: {sinal(r['mq'])} {un}/década · ··· normal 1991–2020: "
                  f"{serie.formatar(r['normal'], 0 if un == 'mm' else 1)} {un}")
        cor = PALETAS[self.variavel.currentData()][-2]
        self.grafico.definir(anos, valores, titulo, un, cor)
        self.grafico.marcar_ano(self.ano)
        self._serie_atual = (lugar, list(anos), np.asarray(valores, dtype=float))
        self.botao_csv.setEnabled(True)

    def _salvar_csv(self):
        if self._serie_atual is None:
            return
        lugar, anos, valores = self._serie_atual
        info = self.info
        destino, _ = QFileDialog.getSaveFileName(
            self, "Salvar série", f"serie_{self.variavel.currentData()}.csv", "CSV (*.csv)")
        if not destino:
            return
        nrm = serie.normal(anos, valores)
        with open(destino, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow([f"# {info['rotulo']} ({info['unidade']}) · {lugar} · {self.cat['fonte']}"])
            w.writerow(["ano", "valor", "anomalia_1991_2020"])
            for a, v in zip(anos, valores):
                w.writerow([a, serie.formatar(v, 2).replace(".", ""),
                            serie.formatar(v - nrm, 2).replace(".", "")])
        self.iface.messageBar().pushSuccess("Linha do tempo do clima", f"Série salva em {destino}")

    # ------------------------------------------------------------------
    # Área de interesse
    def _avisar(self, texto):
        self.iface.messageBar().pushWarning("Linha do tempo do clima", texto)

    def _grade(self):
        ds = gdal.Open(os.path.join(self.pasta, self.info["arquivo"]))
        return ds.GetGeoTransform(), ds.RasterXSize, ds.RasterYSize

    def _feicoes_da_area(self):
        """(camada, lista de feições) da área escolhida, ou (None, []) com aviso."""
        camada = self.camada_area.currentLayer()
        if camada is None:
            self._avisar("Escolha uma camada de polígonos em \"Área de interesse\".")
            return None, []
        if self.so_selecionadas.isChecked():
            feicoes = list(camada.getSelectedFeatures())
            if not feicoes:
                self._avisar(f"Nenhuma feição selecionada em \"{camada.name()}\".")
                return None, []
        else:
            feicoes = list(camada.getFeatures())
        feicoes = [f for f in feicoes if f.hasGeometry()]
        if not feicoes:
            self._avisar(f"A camada \"{camada.name()}\" não tem polígonos.")
            return None, []
        return camada, feicoes

    @staticmethod
    def _para_wgs84(camada, geometria):
        g = QgsGeometry(geometria)
        if camada.crs().authid() != WGS84:
            tr = QgsCoordinateTransform(camada.crs(), QgsCoordinateReferenceSystem(WGS84),
                                        QgsProject.instance())
            g.transform(tr)
        return g

    def _nome_feicao(self, camada, feicao):
        """Nome que o QGIS mostra para a feição (expressão de exibição da camada)."""
        expr = QgsExpression(camada.displayExpression())
        ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(camada))
        ctx.setFeature(feicao)
        valor = expr.evaluate(ctx)
        return str(valor) if valor not in (None, "") and not expr.hasEvalError() else f"feição {feicao.id()}"

    def _mascara_da_area(self):
        """Une as feições escolhidas e rasteriza na grade. (mascara, descrição) ou (None, None)."""
        camada, feicoes = self._feicoes_da_area()
        if camada is None:
            return None, None
        try:
            geoms = [self._para_wgs84(camada, f.geometry()) for f in feicoes]
        except QgsCsException:
            self._avisar("Não consegui converter a área para latitude/longitude.")
            return None, None
        uniao = QgsGeometry.unaryUnion(geoms) if len(geoms) > 1 else geoms[0]
        gt, nx, ny = self._grade()
        mascara = zonal.mascara_poligono(uniao.asWkt(), gt, nx, ny)
        if mascara is None:
            self._avisar("A área está fora do Brasil (fora da grade dos mapas).")
            return None, None
        if len(feicoes) == 1:
            nome = self._nome_feicao(camada, feicoes[0])
        else:
            nome = f"{camada.name()} ({len(feicoes)} feições)"
        return mascara, nome

    def _serie_da_area(self):
        mascara, nome = self._mascara_da_area()
        if mascara is None:
            return
        self._alvo = ("area", mascara, nome)
        self._mostrar_serie_area(mascara, nome)

    def _mostrar_serie_area(self, mascara, nome):
        info = self.info
        valores = zonal.serie_area(os.path.join(self.pasta, info["arquivo"]), info["escala"], mascara)
        if not np.isfinite(valores).any():
            self._sem_serie(f"Sem dados em {nome}.")
            return
        px = f"{mascara.n_pixels} pixel" + ("s" if mascara.n_pixels != 1 else "")
        if mascara.todos_tocados:
            px += ", área menor que o pixel"
        self._desenhar(valores, f"média de {nome} ({px})")

    def _alternar_recorte(self, ligado):
        if ligado:
            mascara, nome = self._mascara_da_area()
            if mascara is None:
                self.botao_recorte.blockSignals(True)
                self.botao_recorte.setChecked(False)
                self.botao_recorte.blockSignals(False)
                return
            self._recorte = mascara
            self.botao_recorte.setToolTip(f"Mapa recortado em: {nome}. "
                                          "Clique de novo para ver o Brasil todo.")
        else:
            self._recorte = None
            self.botao_recorte.setToolTip("Mostra e exporta o mapa só dentro da área.")
        self._atualizar()
        if ligado:
            self._enquadrar(self.camada.extent())
        else:
            self._enquadrar_brasil()

    def _tabela_zonal(self):
        """Uma camada nova: cada polígono com média, anomalia do ano e tendência."""
        camada, feicoes = self._feicoes_da_area()
        if camada is None:
            return
        info = self.info
        anos = info["anos"]
        ano = self.ano
        i_ano = anos.index(ano)
        casas = 0 if info["unidade"] == "mm" else 2
        ds = gdal.Open(os.path.join(self.pasta, info["arquivo"]))
        gt, nx, ny = ds.GetGeoTransform(), ds.RasterXSize, ds.RasterYSize
        cubo = zonal.em_unidades(ds.ReadAsArray(), info["escala"])
        ds = None

        var = self.variavel.currentData()
        novos = [("pixels", TIPO_INT), ("normal", TIPO_REAL), (f"valor_{ano}", TIPO_REAL),
                 (f"anom_{ano}", TIPO_REAL), ("sen_dec", TIPO_REAL), ("mk_p", TIPO_REAL),
                 ("signif", TIPO_TEXTO), ("mq_dec", TIPO_REAL)]
        existentes = {c.name().lower() for c in camada.fields()}
        campos = QgsFields(camada.fields())
        nomes = []
        for nome, tipo in novos:
            n = nome if nome.lower() not in existentes else f"{nome}_c"
            campos.append(QgsField(n, tipo))
            nomes.append(n)

        saida = QgsVectorLayer("MultiPolygon", f"{info['rotulo']} por polígono · {camada.name()} ({ano})",
                               "memory")
        saida.setCrs(camada.crs())
        prov = saida.dataProvider()
        prov.addAttributes(campos.toList())
        saida.updateFields()

        progresso = QProgressDialog("Calculando a série de cada polígono…", "Cancelar", 0,
                                    len(feicoes), self)
        progresso.setWindowModality(JANELA_MODAL)
        progresso.setMinimumDuration(400)
        sem_area = 0
        lote = []
        for k, f in enumerate(feicoes):
            if k % 20 == 0:
                progresso.setValue(k)
                QApplication.processEvents()
                if progresso.wasCanceled():
                    return
            nova = QgsFeature(saida.fields())
            g = QgsGeometry(f.geometry())
            g.convertToMultiType()
            nova.setGeometry(g)
            attrs = list(f.attributes())
            try:
                wkt = self._para_wgs84(camada, f.geometry()).asWkt()
                mascara = zonal.mascara_poligono(wkt, gt, nx, ny)
            except QgsCsException:
                mascara = None
            valores = zonal.serie_de_cubo(cubo, gt, mascara) if mascara is not None else None
            if valores is None or not np.isfinite(valores).any():
                sem_area += 1
                attrs += [0 if mascara is None else mascara.n_pixels] + [None] * 7
            else:
                r = serie.resumo(anos, valores)

                def arred(v, c=casas):
                    return None if not np.isfinite(v) else round(float(v), c)
                attrs += [mascara.n_pixels, arred(r["normal"]), arred(valores[i_ano]),
                          arred(valores[i_ano] - r["normal"]), arred(r["sen"], casas + 1),
                          float(f"{r['p']:.3g}"), "sim" if r["p"] < 0.05 else "não",
                          arred(r["mq"], casas + 1)]
            nova.setAttributes(attrs)
            lote.append(nova)
        progresso.setValue(len(feicoes))
        prov.addFeatures(lote)
        saida.updateExtents()
        self._estilo_tendencia(saida, nomes[4], var, info["unidade"], casas + 1)
        QgsProject.instance().addMapLayer(saida)
        msg = (f"{len(lote)} polígonos com a média de {ano}, a anomalia e a tendência de Sen "
               f"(campo {nomes[4]}, {info['unidade']}/década).")
        if sem_area:
            msg += f" {sem_area} ficaram sem dados (fora do Brasil)."
        self.iface.messageBar().pushSuccess("Linha do tempo do clima", msg)

    @staticmethod
    def _estilo_tendencia(camada, campo, var, unidade, casas):
        """Cores divergentes e simétricas para a tendência por década."""
        idx = camada.fields().indexOf(campo)
        vals = [f[idx] for f in camada.getFeatures() if f[idx] is not None]
        if not vals:
            return
        lim = max(abs(min(vals)), abs(max(vals))) or 1.0
        cores = ANOM_CHUVA if var == "chuva" else ANOM_DEFICIT if var == "deficit" else ANOM_TEMP
        n = len(cores)
        faixas = []
        for i, c in enumerate(cores):
            a = -lim + 2 * lim * i / n
            b = -lim + 2 * lim * (i + 1) / n
            sim = QgsFillSymbol.createSimple({"color": c, "outline_color": "#666666",
                                              "outline_width": "0.15"})
            rotulo = f"{serie.formatar(a, casas)} a {serie.formatar(b, casas)} {unidade}/década"
            faixas.append(QgsRendererRange(a - (1e-9 if i == 0 else 0), b + (1e-9 if i == n - 1 else 0),
                                           sim, rotulo))
        camada.setRenderer(QgsGraduatedSymbolRenderer(campo, faixas))

    # ------------------------------------------------------------------
    def _exportar(self):
        info = self.info
        modo = self.modo.currentData()
        sufixo = "_recorte" if self._recorte is not None else ""
        sugestao = (f"{self.variavel.currentData()}_{'anomalia_' if modo == 'anomalia' else ''}"
                    f"{self.ano}{sufixo}.tif")
        destino, _ = QFileDialog.getSaveFileName(self, "Exportar mapa", sugestao, "GeoTIFF (*.tif)")
        if not destino:
            return
        # outputSRS grava o CRS no arquivo: sem ele o mapa "some" em projetos em 3857
        if self.camada.source() in self._temps:  # anomalia e/ou recorte
            gdal.Translate(destino, self.camada.source(), outputSRS="EPSG:4326")
        else:
            gdal.Translate(destino, os.path.join(self.pasta, info["arquivo"]),
                           bandList=[self.slider.value() + 1], outputType=gdal.GDT_Float32,
                           unscale=True, noData=-9999, outputSRS="EPSG:4326")
        # abre o mapa exportado já colorido e grava o estilo (.qml) ao lado do .tif,
        # assim ele abre com as mesmas cores em qualquer projeto
        nome = os.path.splitext(os.path.basename(destino))[0]
        exportada = QgsRasterLayer(destino, nome)
        if exportada.isValid():
            vmin, vmax, cores, unidade, casas = self._estilo
            exportada.setRenderer(renderer_rampa(exportada.dataProvider(), 1, vmin, vmax,
                                                 cores, unidade, casas))
            exportada.saveDefaultStyle()
            QgsProject.instance().addMapLayer(exportada)
        self.iface.messageBar().pushSuccess("Linha do tempo do clima", f"Mapa salvo em {destino}")

    # ------------------------------------------------------------------
    def _carregar_estados(self):
        caminho = os.path.join(self.pasta, "estados_br.geojson")
        self.estados = QgsVectorLayer(caminho, "Estados do Brasil", "ogr")
        if self.estados.isValid():
            sim = QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "#555555",
                                              "outline_width": "0.3"})
            self.estados.renderer().setSymbol(sim)
            QgsProject.instance().addMapLayer(self.estados)

    def _estados_visiveis(self, ligado):
        if self.estados is not None and self.estados.id() in QgsProject.instance().mapLayers():
            no = QgsProject.instance().layerTreeRoot().findLayer(self.estados.id())
            if no is not None:
                no.setItemVisibilityChecked(ligado)

    def _enquadrar_brasil(self):
        self._enquadrar(QgsRectangle(-75, -34.5, -33.5, 6))

    def _enquadrar(self, retangulo_wgs84):
        tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem(WGS84),
                                    self.canvas.mapSettings().destinationCrs(), QgsProject.instance())
        try:
            extensao = tr.transformBoundingBox(retangulo_wgs84)
        except QgsCsException:
            return  # CRS do projeto não cobre o Brasil: mantém a vista atual
        extensao.scale(1.1)
        self.canvas.setExtent(extensao)
        self.canvas.refresh()

    def closeEvent(self, evento):
        self.botao_play.setChecked(False)
        self.botao_ponto.setChecked(False)
        super().closeEvent(evento)

    def limpar(self):
        self.timer.stop()
        # solta a ferramenta de clique antes de o painel ser apagado: senão o
        # QGIS avisa "deactivated" para um botão que já não existe
        self.ferramenta.deactivated.disconnect()
        if self.canvas.mapTool() == self.ferramenta:
            self.canvas.unsetMapTool(self.ferramenta)
        self._limpar_temp()
