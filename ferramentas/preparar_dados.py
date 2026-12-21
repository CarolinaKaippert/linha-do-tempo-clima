# -*- coding: utf-8 -*-
"""Prepara os mapas anuais que vão DENTRO do plugin (rodado uma vez, pelo autor).

Fonte: TerraClimate v1.1 (Abatzoglou et al., 2026), mensal, 1950–presente, CC BY 4.0,
lido pelo NetCDF Subset Service do THREDDS da Univ. de Idaho:
  https://tds-proxy.nkn.uidaho.edu/thredds/ncss/grid/agg_terraclimate_<var>_1950_CurrentYear_GLOBE.nc
recortado no retângulo do Brasil, a cada 3 pixels (horizStride=3 → 0,1°, ~11 km).

Uso:  python preparar_dados.py <pasta_com_os_nc> <estados_br.geojson> linha_do_tempo_clima/dados

Para cada variável grava um GeoTIFF com UMA BANDA POR ANO (int16 comprimido),
o mapa da normal 1991–2020 e um JSON com anos, escala, unidade e faixa da legenda.
"""
import glob
import json
import os
import sys

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
NODATA = -32768

# var: (arquivos TerraClimate, agregação anual, fator de escala no int16, unidade, rótulo)
VARIAVEIS = {
    "chuva": (["ppt"], "soma", 1, "mm", "Precipitação anual"),
    "tmax": (["tmax"], "media", 10, "°C", "Temperatura máxima média"),
    "tmin": (["tmin"], "media", 10, "°C", "Temperatura mínima média"),
    "tmed": (["tmax", "tmin"], "media", 10, "°C", "Temperatura média"),
    "deficit": (["def"], "soma", 1, "mm", "Déficit hídrico anual"),
}


def ler_mensal(pasta, v):
    """Junta os NetCDF por década → (meses, linhas, colunas) float32, + geotransform e anos."""
    blocos, anos_meses, gt, wkt = [], [], None, None
    for arq in sorted(glob.glob(os.path.join(pasta, f"{v}_*.nc"))):
        ds = gdal.Open(arq)
        md = ds.GetMetadata()
        dias = [int(x) for x in md["NETCDF_DIM_time_VALUES"].strip("{}").split(",")]
        base = np.datetime64("1900-01-01")
        datas = [base + np.timedelta64(d, "D") for d in dias]
        arr = ds.ReadAsArray().astype(np.float32)
        b1 = ds.GetRasterBand(1)
        nd, esc, off = b1.GetNoDataValue(), b1.GetScale() or 1.0, b1.GetOffset() or 0.0
        arr = np.where(arr == nd, np.nan, arr * esc + off)
        if arr.ndim == 2:
            arr = arr[None]
        gt, wkt = ds.GetGeoTransform(), ds.GetProjection()
        if not wkt:  # o NetCDF do TerraClimate não grava o CRS: é WGS84 (EPSG:4326)
            s4326 = osr.SpatialReference()
            s4326.ImportFromEPSG(4326)
            wkt = s4326.ExportToWkt()
        blocos.append(arr)
        anos_meses += [(int(str(d)[:4]), int(str(d)[5:7])) for d in datas]
    return np.concatenate(blocos), anos_meses, gt, wkt


def mascara_brasil(geojson, gt, ncol, nlin):
    src = ogr.Open(geojson)
    cam = src.GetLayer()
    mem = gdal.GetDriverByName("MEM").Create("", ncol, nlin, 1, gdal.GDT_Byte)
    mem.SetGeoTransform(gt)
    s = osr.SpatialReference()
    s.ImportFromEPSG(4326)
    mem.SetProjection(s.ExportToWkt())
    gdal.RasterizeLayer(mem, [1], cam, burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    return mem.GetRasterBand(1).ReadAsArray().astype(bool)


def main(pasta_nc, geojson, saida):
    os.makedirs(saida, exist_ok=True)
    cache = {}
    info = {}
    for var, (fontes, agg, escala, unidade, rotulo) in VARIAVEIS.items():
        series = []
        for f in fontes:
            if f not in cache:
                cache[f] = ler_mensal(pasta_nc, f)
            series.append(cache[f])
        mensal = np.mean([s[0] for s in series], axis=0)
        anos_meses, gt, wkt = series[0][1], series[0][2], series[0][3]
        nlin, ncol = mensal.shape[1:]
        masc = mascara_brasil(geojson, gt, ncol, nlin)
        anos = sorted({a for a, _ in anos_meses})
        anuais, anos_ok = [], []
        for a in anos:
            idx = [i for i, (aa, _) in enumerate(anos_meses) if aa == a]
            if len(idx) != 12:
                continue  # ano incompleto (o mais recente ainda não fechou)
            bloco = mensal[idx]
            v = bloco.sum(axis=0) if agg == "soma" else bloco.mean(axis=0)
            v[~masc] = np.nan
            anuais.append(v)
            anos_ok.append(a)
        pilha = np.stack(anuais)
        normal_idx = [i for i, a in enumerate(anos_ok) if 1991 <= a <= 2020]
        normal = np.nanmean(pilha[normal_idx], axis=0)
        anom = pilha - normal
        p2, p98 = np.nanpercentile(pilha, [2, 98])
        a98 = float(np.nanpercentile(np.abs(anom), 98))

        drv = gdal.GetDriverByName("GTiff")
        arq = os.path.join(saida, f"{var}.tif")
        ds = drv.Create(arq, ncol, nlin, len(anos_ok), gdal.GDT_Int16,
                        options=["COMPRESS=DEFLATE", "PREDICTOR=2", "ZLEVEL=9", "INTERLEAVE=BAND",
                                 # em blocos (tiles): 40% menor que em faixas, sem perder nada
                                 "TILED=YES", "BLOCKXSIZE=400", "BLOCKYSIZE=400"])
        ds.SetGeoTransform(gt)
        ds.SetProjection(wkt)
        for i, a in enumerate(anos_ok):
            b = ds.GetRasterBand(i + 1)
            b.SetNoDataValue(NODATA)
            b.SetScale(1.0 / escala)
            b.SetDescription(str(a))
            b.WriteArray(np.where(np.isfinite(pilha[i]), np.round(pilha[i] * escala), NODATA).astype(np.int16))
        ds = None
        arq_n = os.path.join(saida, f"{var}_normal_1991_2020.tif")
        ds = drv.Create(arq_n, ncol, nlin, 1, gdal.GDT_Float32, options=["COMPRESS=DEFLATE", "PREDICTOR=3", "ZLEVEL=9",
                                                                 "TILED=YES", "BLOCKXSIZE=400", "BLOCKYSIZE=400"])
        ds.SetGeoTransform(gt)
        ds.SetProjection(wkt)
        ds.GetRasterBand(1).SetNoDataValue(-9999)
        ds.GetRasterBand(1).WriteArray(np.where(np.isfinite(normal), normal, -9999).astype(np.float32))
        ds = None
        info[var] = {"rotulo": rotulo, "unidade": unidade, "escala": escala,
                     "anos": anos_ok, "vmin": float(p2), "vmax": float(p98),
                     "anom_max": a98, "arquivo": f"{var}.tif",
                     "normal": f"{var}_normal_1991_2020.tif"}
        print(var, anos_ok[0], anos_ok[-1], os.path.getsize(arq) // 1024, "KB", f"{p2:.1f}-{p98:.1f}")
    with open(os.path.join(saida, "catalogo.json"), "w", encoding="utf-8") as f:
        json.dump({"fonte": "TerraClimate v1.1 (Abatzoglou et al., 2026), CC BY 4.0",
                   "resolucao_graus": 0.1, "variaveis": info}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
