# -*- coding: utf-8 -*-
"""Gráfico da série anual de um ponto ou de uma área, desenhado à mão com QPainter.

Desenhar com QPainter evita depender do matplotlib (que nem sempre vem no
QGIS do Mac) e deixa o gráfico leve e instantâneo.
"""
import numpy as np
from qgis.PyQt.QtCore import QPointF, QRect, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter, QPen
from qgis.PyQt.QtWidgets import QSizePolicy, QWidget

from ..nucleo import serie


def _enum(classe, escopo, nome):
    """Qt6 exige o nome com escopo (Qt.PenStyle.DashLine); Qt5 aceita o curto."""
    try:
        return getattr(getattr(classe, escopo), nome)
    except AttributeError:
        return getattr(classe, nome)


TRACEJADO = _enum(Qt, "PenStyle", "DashLine")
PONTILHADO = _enum(Qt, "PenStyle", "DotLine")
SEM_CANETA = _enum(Qt, "PenStyle", "NoPen")
SUAVE = _enum(QPainter, "RenderHint", "Antialiasing")
ESQ = _enum(Qt, "AlignmentFlag", "AlignLeft")
DIR = _enum(Qt, "AlignmentFlag", "AlignRight")
CENTRO = _enum(Qt, "AlignmentFlag", "AlignCenter")
TOPO = _enum(Qt, "AlignmentFlag", "AlignTop")
VCENTRO = _enum(Qt, "AlignmentFlag", "AlignVCenter")
QUEBRA = _enum(Qt, "TextFlag", "TextWordWrap")
EXPANDIR = _enum(QSizePolicy, "Policy", "Expanding")


class GraficoSerie(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(210)
        self.setSizePolicy(EXPANDIR, EXPANDIR)
        self.anos = None
        self.valores = None
        self.titulo = "Clique em 📍 e depois num ponto do mapa, ou escolha uma área, para ver a série."
        self.unidade = ""
        self.ano_atual = None
        self.cor = QColor("#01665e")

    def definir(self, anos, valores, titulo, unidade, cor="#01665e"):
        self.anos = np.asarray(anos)
        self.valores = np.asarray(valores, dtype=float)
        self.titulo = titulo
        self.unidade = unidade
        self.cor = QColor(cor)
        self.update()

    def marcar_ano(self, ano):
        self.ano_atual = ano
        self.update()

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(SUAVE)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("white"))
        fonte = QFont()
        fonte.setPointSizeF(8.5)
        p.setFont(fonte)
        p.setPen(QColor("#333"))
        # o título quebra linha sozinho quando o painel é estreito
        bloco = p.fontMetrics().boundingRect(QRect(6, 2, w - 12, h), ESQ | TOPO | QUEBRA, self.titulo)
        alt_titulo = bloco.height() + 4
        p.drawText(QRectF(6, 2, w - 12, alt_titulo), ESQ | TOPO | QUEBRA, self.titulo)
        if self.anos is None or not np.isfinite(self.valores).any():
            p.end()
            return

        m_esq, m_dir, m_top, m_base = 46, 10, alt_titulo + 6, 22
        area = QRectF(m_esq, m_top, w - m_esq - m_dir, h - m_top - m_base)
        ok = np.isfinite(self.valores)
        vmin, vmax = float(self.valores[ok].min()), float(self.valores[ok].max())
        folga = (vmax - vmin) * 0.08 or 1.0
        vmin, vmax = vmin - folga, vmax + folga
        a0, a1 = float(self.anos.min()), float(self.anos.max())

        def x(a):
            return area.left() + (a - a0) / max(a1 - a0, 1) * area.width()

        def y(v):
            return area.bottom() - (v - vmin) / (vmax - vmin) * area.height()

        # Eixos e grade
        p.setPen(QPen(QColor("#e0e0e0"), 1))
        for k in range(5):
            v = vmin + (vmax - vmin) * k / 4
            p.drawLine(QPointF(area.left(), y(v)), QPointF(area.right(), y(v)))
            p.setPen(QColor("#666"))
            casas = 0 if abs(vmax - vmin) > 50 else 1
            p.drawText(QRectF(0, y(v) - 8, m_esq - 4, 16), DIR | VCENTRO, serie.formatar(v, casas))
            p.setPen(QPen(QColor("#e0e0e0"), 1))
        p.setPen(QColor("#666"))
        passo = 10 if a1 - a0 > 30 else 5
        for a in range(int(np.ceil(a0 / passo) * passo), int(a1) + 1, passo):
            p.drawText(QRectF(x(a) - 20, area.bottom() + 3, 40, 16), CENTRO, str(a))

        # Normal 1991–2020
        nrm = serie.normal(self.anos, self.valores)
        if np.isfinite(nrm):
            p.setPen(QPen(QColor("#999"), 1, PONTILHADO))
            p.drawLine(QPointF(area.left(), y(nrm)), QPointF(area.right(), y(nrm)))

        # Linha da série
        p.setPen(QPen(self.cor, 1.6))
        pts = [QPointF(x(a), y(v)) for a, v in zip(self.anos, self.valores) if np.isfinite(v)]
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i + 1])

        # Tendência: reta de Sen (mediana das inclinações), par do Mann-Kendall
        inc, b = serie.sen_por_decada(self.anos, self.valores)
        if np.isfinite(inc):
            p.setPen(QPen(QColor("#d73027"), 1.4, TRACEJADO))
            p.drawLine(QPointF(x(a0), y(inc / 10 * a0 + b)), QPointF(x(a1), y(inc / 10 * a1 + b)))

        # Ano selecionado no slider
        if self.ano_atual is not None and self.ano_atual in set(self.anos.tolist()):
            i = int(np.nonzero(self.anos == self.ano_atual)[0][0])
            if np.isfinite(self.valores[i]):
                p.setPen(SEM_CANETA)
                p.setBrush(QColor("#d73027"))
                p.drawEllipse(QPointF(x(self.ano_atual), y(self.valores[i])), 4, 4)
        p.end()
