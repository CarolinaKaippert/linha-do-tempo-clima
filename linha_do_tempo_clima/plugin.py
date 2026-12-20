# -*- coding: utf-8 -*-
"""Classe do plugin: um botão que abre/fecha o painel da linha do tempo."""
import os

from qgis.PyQt.QtGui import QIcon

try:  # Qt6 (QGIS 4) moveu QAction para QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction


class LinhaDoTempoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.acao = None
        self.painel = None

    def initGui(self):
        icone = QIcon(os.path.join(os.path.dirname(__file__), "icone.svg"))
        self.acao = QAction(icone, "Linha do tempo do clima", self.iface.mainWindow())
        # não é um liga/desliga: minimizar a janela emite "painel invisível" e
        # isso fechava o painel de vez. O botão sempre abre e traz para frente;
        # para fechar, use o X do painel.
        self.acao.triggered.connect(self._mostrar)
        self.iface.addToolBarIcon(self.acao)
        self.iface.addPluginToMenu("Linha do Tempo do Clima", self.acao)

    def _mostrar(self, *_):
        if self.painel is None:
            pasta = os.path.join(os.path.dirname(__file__), "dados")
            from .interface.painel import PainelLinhaDoTempo, DIREITA
            self.painel = PainelLinhaDoTempo(self.iface, pasta)
            self.iface.addDockWidget(DIREITA, self.painel)
        self.painel.show()
        self.painel.raise_()

    def unload(self):
        if self.painel is not None:
            self.painel.limpar()
            self.iface.removeDockWidget(self.painel)
            self.painel.deleteLater()
            self.painel = None
        if self.acao is not None:
            self.iface.removePluginMenu("Linha do Tempo do Clima", self.acao)
            self.iface.removeToolBarIcon(self.acao)
            self.acao = None
