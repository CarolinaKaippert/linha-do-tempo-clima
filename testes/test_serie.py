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
