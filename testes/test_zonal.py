import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "linha_do_tempo_clima"))
gdal = pytest.importorskip("osgeo.gdal")
from nucleo import zonal  # noqa: E402

GT = (-50.0, 0.1, 0.0, -10.0, 0.0, -0.1)  # grade 0,1° com canto em 50° O, 10° S


def quadrado(x0, y0, x1, y1):
    return f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"


def test_mascara_quadrado_alinhado():
    m = zonal.mascara_poligono(quadrado(-49.5, -10.5, -49.0, -10.0), GT, 100, 100)
    assert m.n_pixels == 25
    assert m.janela == (5, 0, 5, 5)
    assert not m.todos_tocados


def test_fazenda_menor_que_um_pixel_usa_pixel_tocado():
    m = zonal.mascara_poligono(quadrado(-49.48, -10.02, -49.46, -10.01), GT, 100, 100)
    assert m is not None and m.todos_tocados and m.n_pixels == 1


def test_fora_da_grade():
    assert zonal.mascara_poligono(quadrado(10, 10, 11, 11), GT, 100, 100) is None


def test_media_ponderada_ignora_nan_e_pondera():
    cubo = np.array([[[1.0, 3.0], [np.nan, 5.0]]])
    m = np.ones((2, 2), bool)
    assert zonal.media_ponderada(cubo, m, np.array([1.0, 1.0]))[0] == pytest.approx(3.0)
    # linha de cima pesa 3x mais
    assert zonal.media_ponderada(cubo, m, np.array([3.0, 1.0]))[0] == pytest.approx((3 * 4 + 5) / 7)


def test_serie_area_com_geotiff(tmp_path):
    caminho = str(tmp_path / "t.tif")
    ds = gdal.GetDriverByName("GTiff").Create(caminho, 20, 20, 3, gdal.GDT_Int16)
    ds.SetGeoTransform(GT)
    for b in range(3):
        banda = ds.GetRasterBand(b + 1)
        banda.SetNoDataValue(-32768)
        a = np.full((20, 20), (b + 1) * 100, np.int16)
        a[0, 0] = -32768
        banda.WriteArray(a)
    ds = None
    m = zonal.mascara_poligono(quadrado(-50, -10.3, -49.7, -10.0), GT, 20, 20)
    s = zonal.serie_area(caminho, 10, m)
    assert np.allclose(s, [10, 20, 30])
    cubo = zonal.em_unidades(gdal.Open(caminho).ReadAsArray(), 10)
    assert np.allclose(zonal.serie_de_cubo(cubo, GT, m), s)
