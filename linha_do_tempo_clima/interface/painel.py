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
"""
import json
import os
import tempfile

import numpy as np
from osgeo import gdal

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCsException,
    QgsFillSymbol,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsRectangle,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.gui import QgsMapToolEmitPoint

from ..nucleo import serie
from .grafico import GraficoSerie, _enum

HORIZONTAL = _enum(Qt, "Orientation", "Horizontal")
CENTRO = _enum(Qt, "AlignmentFlag", "AlignCenter")
DIREITA = _enum(Qt, "DockWidgetArea", "RightDockWidgetArea")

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
        self._serie_ponto = None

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

        self.grafico = GraficoSerie()
        lay.addWidget(self.grafico, 1)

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
        if self._serie_ponto is not None:
            self._mostrar_serie(*self._serie_ponto)

    def _atualizar(self, *_):
        info = self.info
        ano = self.ano
        banda = self.slider.value() + 1
        var = self.variavel.currentData()
        casas = 0 if info["unidade"] == "mm" else 1
        caminho = os.path.join(self.pasta, info["arquivo"])
        if self.modo.currentData() == "anomalia":
            caminho = self._anomalia(info, banda)
            banda = 1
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

    def _anomalia(self, info, banda):
        """Ano − normal 1991–2020, gravado num GeoTIFF temporário pequeno."""
        ds = gdal.Open(os.path.join(self.pasta, info["arquivo"]))
        b = ds.GetRasterBand(banda)
        bruto = b.ReadAsArray().astype(np.float32)
        valor = np.where(bruto == b.GetNoDataValue(), np.nan, bruto / info["escala"])
        normal = gdal.Open(os.path.join(self.pasta, info["normal"])).ReadAsArray().astype(np.float32)
        normal[normal == -9999] = np.nan
        anom = valor - normal
        fd, caminho = tempfile.mkstemp(prefix="anomalia_", suffix=".tif")
        os.close(fd)
        out = gdal.GetDriverByName("GTiff").Create(caminho, ds.RasterXSize, ds.RasterYSize, 1,
                                                   gdal.GDT_Float32)
        out.SetGeoTransform(ds.GetGeoTransform())
        out.SetProjection(ds.GetProjection())
        ob = out.GetRasterBand(1)
        ob.SetNoDataValue(-9999)
        ob.WriteArray(np.where(np.isfinite(anom), anom, -9999).astype(np.float32))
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
        self._serie_ponto = (p.x(), p.y())
        self._mostrar_serie(p.x(), p.y())

    def _mostrar_serie(self, lon, lat):
        info = self.info
        ds = gdal.Open(os.path.join(self.pasta, info["arquivo"]))
        gt = ds.GetGeoTransform()
        col = int((lon - gt[0]) / gt[1])
        lin = int((lat - gt[3]) / gt[5])
        if not (0 <= col < ds.RasterXSize and 0 <= lin < ds.RasterYSize):
            self.grafico.definir([], [], "Ponto fora do Brasil.", "")
            return
        bruto = ds.ReadAsArray(col, lin, 1, 1).reshape(-1).astype(float)
        valores = np.where(bruto == -32768, np.nan, bruto / info["escala"])
        if not np.isfinite(valores).any():
            self.grafico.definir([], [], "Sem dados nesse ponto (fora do Brasil).", "")
            return
        anos = info["anos"]
        inc, _ = serie.tendencia_por_decada(anos, valores)
        pval = serie.mann_kendall_p(valores)
        casas = 0 if info["unidade"] == "mm" else 2
        sig = "significativa" if pval < 0.05 else "não significativa"
        ns = "S" if lat < 0 else "N"
        titulo = (f"{info['rotulo']} em {abs(lat):.2f}° {ns}, {abs(lon):.2f}° O\n"
                  f"Tendência: {'+' if inc > 0 else ''}{serie.formatar(inc, casas)} {info['unidade']}"
                  f"/década ({sig}, Mann-Kendall p = {serie.formatar(pval, 3)}) · ··· normal 1991–2020")
        cor = PALETAS[self.variavel.currentData()][-2]
        self.grafico.definir(anos, valores, titulo, info["unidade"], cor)
        self.grafico.marcar_ano(self.ano)

    # ------------------------------------------------------------------
    def _exportar(self):
        info = self.info
        modo = self.modo.currentData()
        sugestao = f"{self.variavel.currentData()}_{'anomalia_' if modo == 'anomalia' else ''}{self.ano}.tif"
        destino, _ = QFileDialog.getSaveFileName(self, "Exportar mapa", sugestao, "GeoTIFF (*.tif)")
        if not destino:
            return
        # outputSRS grava o CRS no arquivo: sem ele o mapa "some" em projetos em 3857
        if modo == "anomalia":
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
        tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                    self.canvas.mapSettings().destinationCrs(), QgsProject.instance())
        try:
            extensao = tr.transformBoundingBox(QgsRectangle(-75, -34.5, -33.5, 6))
        except QgsCsException:
            return  # CRS do projeto não cobre o Brasil: mantém a vista atual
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
