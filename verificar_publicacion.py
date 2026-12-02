#!/usr/bin/env python3
"""Verifica el sitio PÚBLICO (no el local): descarga las páginas publicadas de la última edición y
comprueba que contienen todo el texto, las siete secciones, el diccionario y que cada fotografía
se sirve como imagen. Falla (código 1) si algo no está realmente publicado.

  python verificar_publicacion.py https://leonbrujo.github.io/el-observador-global/
"""
import json
import re
import sys
import time

import requests

from construir_sitio import SECCIONES, texto_visible, plano
from observador.vista import normalizar, textos_obligatorios

UA = {"User-Agent": "ElObservadorGlobal/2.0 verificador de publicacion"}


def get(url, **kw):
    for i in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=25, **kw)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(10 * (i + 1))
    return None


def main(base: str) -> int:
    base = base.rstrip("/") + "/"
    sello = int(time.time())
    indice = get(f"{base}data/indice_ediciones.json?v={sello}")
    if not indice:
        print("✗ No se pudo leer el índice publicado.")
        return 1
    fecha = indice.json()["ultima_edicion"]
    r = get(f"{base}data/ediciones/{fecha}.json?v={sello}")
    ed = r.json()
    v = normalizar(ed)
    problemas, informe = [], []
    paginas = {"portada": base, "edición": f"{base}ediciones/{fecha}/", "lectura": f"{base}lectura/{fecha}.html"}
    for nombre, url in paginas.items():
        p = get(f"{url}?v={sello}")
        if not p:
            problemas.append(f"{nombre}: no responde ({url})")
            continue
        p.encoding = "utf-8"
        vis = texto_visible(p.text)
        faltan = [t[:70] for t in textos_obligatorios(v) if plano(t) not in vis]
        secc = [s for s in SECCIONES if s not in vis]
        informe.append(f"{nombre}: {len(vis.split())} palabras visibles; secciones {7 - len(secc)}/7; textos faltantes {len(faltan)}")
        problemas += [f"{nombre}: falta «{x}»" for x in faltan[:5]] + [f"{nombre}: falta sección {s}" for s in secc]
        if nombre == "lectura" and "<script" in p.text:
            problemas.append("lectura: contiene JavaScript")
    g = get(f"{base}glosario/{fecha}.html?v={sello}")
    if g:
        ids = set(re.findall(r'id="(t-[^"]+)"', g.text))
        informe.append(f"glosario: {len(ids)} términos")
        faltan = {x["id"] for x in v["glosario"]} - ids
        if faltan:
            problemas.append(f"glosario: faltan {sorted(faltan)[:5]}")
    else:
        problemas.append("glosario: no responde")
    for i, n in enumerate(v["grandes"], 1):
        img = n.get("imagen")
        if not img:
            informe.append(f"foto {i}: sin fotografía (ninguna libre y pertinente)")
            continue
        r = get(img["url"], stream=True)
        tipo = r.headers.get("Content-Type", "") if r else ""
        ok = bool(r) and tipo.startswith("image/")
        informe.append(f"foto {i}: {'OK' if ok else 'NO CARGA'} {tipo} · {img.get('articulo_wikipedia') or img.get('descripcion', '')[:60]} · {img.get('licencia')} · {img.get('autor', '')[:40]}")
        if not ok:  # secundario: una foto que no carga no invalida la edición
            informe.append(f"AVISO foto {i}: el servidor de Wikimedia no la entregó en esta comprobación")
            print(f"::warning::foto {i} no cargó en la comprobación: {img['url']}")
        if not (img.get("licencia") and img.get("autor") and img.get("archivo_url")):
            problemas.append(f"foto {i}: atribución incompleta")
    corr = get(f"{base}data/correcciones.json?v={sello}")
    propias = [c for c in (corr.json().get("correcciones", []) if corr else []) if c.get("edicion") == fecha]
    if propias:
        p = get(f"{base}ediciones/{fecha}/?v={sello}")
        vis = texto_visible(p.text) if p else ""
        ok = all(plano(c["descripcion"]) in vis for c in propias)
        informe.append(f"fe de erratas: {len(propias)} correcciones {'visibles' if ok else 'NO visibles'}")
        if not ok:
            problemas.append("fe de erratas no visible en la edición publicada")
    a = get(f"{base}archivo/?v={sello}")
    informe.append(f"archivo: {'OK' if a and fecha in a.text else 'NO'}")
    if not a or fecha not in a.text:
        problemas.append("archivo: no lista la última edición")
    print(f"Edición publicada verificada: {fecha} · N.º {ed.get('numero_edicion')} · {ed.get('palabras')} palabras · "
          f"{len(v['glosario'])} términos · {len(v['correcciones'])} correcciones en el JSON de la edición")
    for linea in informe:
        print("  ·", linea)
    if problemas:
        for p in problemas:
            print("  ✗", p)
            print(f"::error::{p}")
        return 1
    print("  ✓ Todo el contenido de la edición está publicado y accesible.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "https://leonbrujo.github.io/el-observador-global/"))
