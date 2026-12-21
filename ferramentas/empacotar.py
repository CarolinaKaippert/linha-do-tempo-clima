# -*- coding: utf-8 -*-
"""Gera os ZIPs para publicar (rodado pela autora, fora do QGIS).

Uso (na pasta do repositório):
    python3 ferramentas/empacotar.py --usuario SEU_USUARIO --nome "Seu Nome" --email voce@exemplo.com

O que faz:
1. Troca os marcadores (usuário do GitHub, nome, e-mail) no metadata.txt e no
   endereço de download dos mapas. Só precisa rodar com esses dados uma vez;
   depois os arquivos já ficam com os valores certos.
2. Confere se os mapas estão em linha_do_tempo_clima/dados e cria
   dist/linha_do_tempo_clima.zip (plugin + mapas), checando o limite de 25 MB
   do repositório oficial do QGIS.
"""
import argparse
import json
import os
import re
import sys
import zipfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = "linha_do_tempo_clima"
LIMITE_QGIS_MB = 25
IGNORAR = {"__pycache__", ".DS_Store", "__MACOSX", ".git", ".gitignore", ".pytest_cache"}


def substituir(caminho, trocas):
    with open(caminho, encoding="utf-8") as f:
        s = f.read()
    novo = s
    for velho, valor in trocas.items():
        novo = novo.replace(velho, valor)
    if novo != s:
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(novo)


def arquivos_plugin():
    base = os.path.join(RAIZ, PLUGIN)
    for raiz, dirs, arqs in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in IGNORAR)
        for a in sorted(arqs):
            if a in IGNORAR or a.endswith((".pyc", ".aux.xml")):
                continue
            completo = os.path.join(raiz, a)
            yield completo, os.path.join(PLUGIN, os.path.relpath(completo, base))


def zipar(destino, itens):
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for origem, nome in itens:
            z.write(origem, nome)
    return os.path.getsize(destino) / 1e6


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usuario", help="seu usuário do GitHub")
    ap.add_argument("--nome", help="nome que aparece como autora no QGIS")
    ap.add_argument("--email", help="e-mail de contato (fica público no site do QGIS)")
    a = ap.parse_args()

    meta = os.path.join(RAIZ, PLUGIN, "metadata.txt")
    trocas = {}
    if a.usuario:
        trocas["SEU_USUARIO_GITHUB"] = a.usuario
    if a.nome:
        trocas["AUTOR_NOME"] = a.nome
    if a.email:
        trocas["AUTOR_EMAIL"] = a.email
    for arq in (meta, os.path.join(RAIZ, "README.md"), os.path.join(RAIZ, PLUGIN, "README.md")):
        if os.path.exists(arq):
            substituir(arq, trocas)

    with open(meta, encoding="utf-8") as f:
        texto_meta = f.read()
    faltando = [m for m in ("SEU_USUARIO_GITHUB", "AUTOR_NOME", "AUTOR_EMAIL") if m in texto_meta]
    if faltando:
        sys.exit("Faltou informar: " + ", ".join(faltando) +
                 "\nRode de novo com --usuario, --nome e --email.")
    versao = re.search(r"^version=(.+)$", texto_meta, re.M).group(1).strip()

    pasta_dados = os.path.join(RAIZ, PLUGIN, "dados")
    with open(os.path.join(pasta_dados, "catalogo.json"), encoding="utf-8") as f:
        cat = json.load(f)
    nomes = ["catalogo.json", "estados_br.geojson"]
    for v in cat["variaveis"].values():
        nomes += [v["arquivo"], v["normal"]]
    faltam = [n for n in nomes if not os.path.isfile(os.path.join(pasta_dados, n))]
    if faltam:
        sys.exit("Faltam mapas em linha_do_tempo_clima/dados: " + ", ".join(faltam))

    dist = os.path.join(RAIZ, "dist")
    os.makedirs(dist, exist_ok=True)
    mb = zipar(os.path.join(dist, f"{PLUGIN}.zip"), list(arquivos_plugin()))
    print(f"Versão {versao}: dist/{PLUGIN}.zip com {mb:.1f} MB (limite do QGIS: {LIMITE_QGIS_MB} MB)")
    if mb > LIMITE_QGIS_MB:
        sys.exit("ATENÇÃO: passou do limite, o site do QGIS vai recusar.")
    print("Pronto para enviar em https://plugins.qgis.org")


if __name__ == "__main__":
    main()
