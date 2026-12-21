import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "linha_do_tempo_clima"))
from nucleo import serie


def test_tendencia():
    anos = np.arange(1960, 2021)
    inc, _ = serie.tendencia_por_decada(anos, 0.02 * anos)
    assert abs(inc - 0.2) < 1e-9


def test_mann_kendall():
    rng = np.random.default_rng(0)
    assert serie.mann_kendall_p(np.arange(30) + rng.normal(0, 1, 30)) < 0.01
    assert serie.mann_kendall_p(rng.normal(0, 1, 30)) > 0.05


def test_normal_e_formato():
    assert serie.normal([1990, 1991, 2020, 2021], [100, 1, 3, 100]) == 2
    assert serie.formatar(1234.56, 1) == "1.234,6"


def test_sen_resiste_a_ano_extremo():
    anos = np.arange(1960, 2021)
    v = 0.02 * anos
    v[55] += 50  # um ano absurdo perto do fim
    inc, b = serie.sen_por_decada(anos, v)
    assert abs(inc - 0.2) < 1e-9
    assert abs(b) < 1e-6
    mq, _ = serie.tendencia_por_decada(anos, v)
    assert abs(mq - 0.2) > 0.01  # mínimos quadrados se deixa puxar


def test_sen_ignora_anos_sem_dado():
    anos = np.arange(2000, 2010)
    v = 3.0 * anos
    v[[2, 5]] = np.nan
    assert abs(serie.sen_por_decada(anos, v)[0] - 30) < 1e-9


def test_mann_kendall_com_empates_e_constante():
    assert serie.mann_kendall_p(np.repeat(np.arange(10.0), 3)) < 0.001
    assert serie.mann_kendall_p(np.ones(20)) == 1.0


def test_mann_kendall_valor_de_referencia():
    # n = 10, S = 7, sem empates: var = 125, z = 6/√125 = 0,5367, p = 0,5915
    v = [5.0, 3.0, 8.0, 1.0, 9.0, 4.0, 6.0, 10.0, 2.0, 7.0]
    assert abs(serie.mann_kendall_p(v) - 0.5915) < 1e-3
