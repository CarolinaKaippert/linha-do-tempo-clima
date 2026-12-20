# -*- coding: utf-8 -*-
"""Contas simples sobre a série anual de um ponto (numpy puro, testável)."""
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


def mann_kendall_p(valores):
    """Teste de Mann-Kendall (sem empates): p-valor bicaudal da tendência.

    Muito usado em climatologia porque não exige que os dados sejam normais:
    só olha se os valores tendem a subir (ou descer) com o tempo.
    """
    v = np.asarray(valores, dtype=float)
    v = v[np.isfinite(v)]
    n = v.size
    if n < 4:
        return np.nan
    s = 0
    for i in range(n - 1):
        s += np.sign(v[i + 1:] - v[i]).sum()
    var = n * (n - 1) * (2 * n + 5) / 18.0
    z = (s - np.sign(s)) / np.sqrt(var) if s != 0 else 0.0
    from math import erfc, sqrt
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
