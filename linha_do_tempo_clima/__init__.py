# -*- coding: utf-8 -*-
"""Ponto de entrada: o QGIS procura classFactory() ao carregar o plugin."""


def classFactory(iface):
    from .plugin import LinhaDoTempoPlugin
    return LinhaDoTempoPlugin(iface)
