# -*- coding: utf-8 -*-
"""Contas simples sobre a série anual de um ponto ou de uma área (numpy puro, testável)."""
from math import erfc, sqrt

import numpy as np


def tendencia_por_decada(anos, valores):
    """Inclinação da reta de mínimos quadrados × 10 (unidade por década)."""
    anos = np.asarray(anos, dtype=float)
    v = np.asarray(valores, dtype=float)
    ok = np.isfinite(v)
    if ok.sum() < 3:
        return np.nan, np.nan
    a, b = np.polyfit(anos[ok], v[ok], 1)
    return a * 10.0, b


def sen_por_decada(anos, valores):
    """Inclinação de Sen × 10 (unidade por década) e o intercepto da reta.

    É a mediana das inclinações entre todos os pares de anos. Por usar a
    mediana, um ano extremo (um El Niño forte, por exemplo) quase não mexe no
    resultado, ao contrário da reta de mínimos quadrados. É o par natural do
    teste de Mann-Kendall: o teste diz SE há tendência, Sen diz DE QUANTO.
    O intercepto segue Conover (o mesmo do scipy): mediana(valor) − inclinação × mediana(ano).
    """
    anos = np.asarray(anos, dtype=float)
    v = np.asarray(valores, dtype=float)
    ok = np.isfinite(v)
    if ok.sum() < 3:
        return np.nan, np.nan
    x, y = anos[ok], v[ok]
    i, j = np.triu_indices(x.size, k=1)
    dx = x[j] - x[i]
    validos = dx != 0
    inc = float(np.median((y[j] - y[i])[validos] / dx[validos]))
    b = float(np.median(y) - inc * np.median(x))
    return inc * 10.0, b


def mann_kendall_p(valores):
    """Teste de Mann-Kendall: p-valor bicaudal da tendência.

    Muito usado em climatologia porque não exige que os dados sejam normais:
    só olha se os valores tendem a subir (ou descer) com o tempo. A variância
    é corrigida para valores repetidos (empates), comuns em chuva arredondada.
    """
    v = np.asarray(valores, dtype=float)
    v = v[np.isfinite(v)]
    n = v.size
    if n < 4:
        return np.nan
    i, j = np.triu_indices(n, k=1)
    s = float(np.sign(v[j] - v[i]).sum())
    _, contagem = np.unique(v, return_counts=True)
    t = contagem[contagem > 1].astype(float)
    var = (n * (n - 1) * (2 * n + 5) - (t * (t - 1) * (2 * t + 5)).sum()) / 18.0
    if var <= 0:
        return 1.0
    z = (s - np.sign(s)) / sqrt(var) if s != 0 else 0.0
    return erfc(abs(z) / sqrt(2))


def normal(anos, valores, ini=1991, fim=2020):
    anos = np.asarray(anos)
    v = np.asarray(valores, dtype=float)
    sel = (anos >= ini) & (anos <= fim) & np.isfinite(v)
    return float(v[sel].mean()) if sel.any() else np.nan


def formatar(valor, casas=1):
    if valor is None or not np.isfinite(valor):
        return "—"
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def resumo(anos, valores):
    """Tudo que o gráfico e a tabela zonal mostram sobre uma série."""
    sen, b_sen = sen_por_decada(anos, valores)
    mq, _ = tendencia_por_decada(anos, valores)
    return {
        "sen": sen,
        "sen_intercepto": b_sen,
        "mq": mq,
        "p": mann_kendall_p(valores),
        "normal": normal(anos, valores),
    }
