# -*- coding: utf-8 -*-
"""Série e estatística de uma área (polígono) sobre a grade dos mapas.

Só usa numpy e GDAL/OGR (que já vêm com o QGIS), então dá para testar sem
abrir o QGIS. A interface converte as feições da camada para WKT em
EPSG:4326 e chama estas funções.

COMO A MÉDIA DA ÁREA É FEITA
----------------------------
1. Só a janela de pixels que cobre o retângulo do polígono é lida.
2. O polígono é "carimbado" na janela (rasterização): entram os pixels cujo
   centro cai dentro dele. Uma fazenda menor que um pixel (~11 km) pode não
   conter nenhum centro; aí entram os pixels que o polígono toca.
3. A média é ponderada pelo cosseno da latitude: em graus, um pixel no RS
   cobre menos km² que um pixel em Roraima.
"""
import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()

SEM_DADO_MAPA = -32768


class Mascara:
    """Pixels da grade que pertencem a um polígono, dentro de uma janela."""

    def __init__(self, lin0, col0, matriz, todos_tocados):
        self.lin0 = lin0
        self.col0 = col0
        self.matriz = matriz  # bool, (linhas, colunas) da janela
        self.todos_tocados = todos_tocados

    @property
    def janela(self):
        h, w = self.matriz.shape
        return self.col0, self.lin0, w, h

    @property
    def n_pixels(self):
        return int(self.matriz.sum())


def mascara_poligono(wkt, geotransform, largura, altura):
    """Rasteriza o polígono (WKT em EPSG:4326) na grade. None se não cobre nada."""
    geom = ogr.CreateGeometryFromWkt(wkt)
    if geom is None or geom.IsEmpty():
        return None
    x0, dx, _, y0, _, dy = geotransform
    xmin, xmax, ymin, ymax = geom.GetEnvelope()
    col0 = max(int(np.floor((xmin - x0) / dx)), 0)
    col1 = min(int(np.ceil((xmax - x0) / dx)), largura)
    lin0 = max(int(np.floor((ymax - y0) / dy)), 0)
    lin1 = min(int(np.ceil((ymin - y0) / dy)), altura)
    if col1 <= col0 or lin1 <= lin0:
        return None

    w, h = col1 - col0, lin1 - lin0
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    vet = ogr.GetDriverByName("Memory").CreateDataSource("")
    camada = vet.CreateLayer("area", srs, ogr.wkbUnknown)
    feicao = ogr.Feature(camada.GetLayerDefn())
    feicao.SetGeometry(geom)
    camada.CreateFeature(feicao)

    for todos in (False, True):
        ras = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Byte)
        ras.SetGeoTransform((x0 + col0 * dx, dx, 0.0, y0 + lin0 * dy, 0.0, dy))
        ras.SetProjection(srs.ExportToWkt())
        opcoes = ["ALL_TOUCHED=TRUE"] if todos else []
        gdal.RasterizeLayer(ras, [1], camada, burn_values=[1], options=opcoes)
        matriz = ras.ReadAsArray().astype(bool)
        if matriz.any():
            return Mascara(lin0, col0, matriz, todos)
    return None


def pesos_latitude(geotransform, lin0, altura):
    """cos(latitude) do centro de cada linha: área relativa do pixel."""
    _, _, _, y0, _, dy = geotransform
    lat = y0 + (lin0 + np.arange(altura) + 0.5) * dy
    return np.cos(np.radians(lat))


def media_ponderada(cubo, mascara, pesos_linhas):
    """Média de cada banda dentro da máscara, ponderada e ignorando NaN.

    cubo: (bandas, linhas, colunas) já recortado na janela da máscara.
    """
    pesos = np.where(mascara, pesos_linhas[:, None], 0.0)
    ok = np.isfinite(cubo) & (pesos[None] > 0)
    soma_p = np.where(ok, pesos[None], 0.0).sum(axis=(1, 2))
    soma = np.where(ok, cubo * pesos[None], 0.0).sum(axis=(1, 2))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(soma_p > 0, soma / soma_p, np.nan)


def em_unidades(bruto, escala, sem_dado=SEM_DADO_MAPA):
    """Inteiros do GeoTIFF → valores reais (mm, °C), com NaN no sem-dado."""
    bruto = np.asarray(bruto)
    return np.where(bruto == sem_dado, np.nan, bruto / float(escala)).astype(np.float32)


def serie_area(caminho, escala, mascara):
    """Série anual média da área, lendo do GeoTIFF só a janela necessária."""
    ds = gdal.Open(caminho)
    col0, lin0, w, h = mascara.janela
    bruto = ds.ReadAsArray(col0, lin0, w, h)
    if bruto.ndim == 2:
        bruto = bruto[None]
    cubo = em_unidades(bruto, escala)
    pesos = pesos_latitude(ds.GetGeoTransform(), lin0, h)
    return media_ponderada(cubo, mascara.matriz, pesos)


def serie_de_cubo(cubo, geotransform, mascara):
    """Mesma conta de serie_area, mas com o cubo inteiro já na memória.

    Usado na estatística por polígono, em que milhares de feições (municípios)
    leem a mesma grade: ler o arquivo uma vez só é muito mais rápido.
    """
    col0, lin0, w, h = mascara.janela
    pedaco = cubo[:, lin0:lin0 + h, col0:col0 + w]
    return media_ponderada(pedaco, mascara.matriz, pesos_latitude(geotransform, lin0, h))
