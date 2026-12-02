"""Fotografías pertinentes con licencia libre.

Estrategia: el editor indica el artículo de Wikipedia del protagonista, lugar o
institución central de la noticia. Se toma la imagen principal de ese artículo
(elegida por la comunidad de Wikipedia como representativa) y sólo se publica si
está alojada en Wikimedia Commons con licencia libre y autoría identificable.
Si no se cumple, la noticia se publica sin fotografía: mejor sin foto que con una
foto engañosa.
"""
import re
from typing import Dict, Optional

import requests

from .comun import log
from .rss import limpiar

UA = {"User-Agent": "ElObservadorGlobal/2.0 (periodico personal sin fines de lucro; https://github.com)"}
LICENCIAS_OK = ("CC BY", "CC0", "Public domain", "PD", "Dominio público")


def _api(url: str, params: dict) -> dict:
    r = requests.get(url, params={**params, "format": "json", "formatversion": 2}, headers=UA, timeout=12)
    r.raise_for_status()
    return r.json()


def imagen_para(articulo_wikipedia: str, idioma: str = "en") -> Optional[Dict]:
    titulo = (articulo_wikipedia or "").strip()
    if not titulo:
        return None
    try:
        q = _api(f"https://{idioma}.wikipedia.org/w/api.php",
                 {"action": "query", "prop": "pageimages", "piprop": "name", "titles": titulo, "redirects": 1})
        paginas = q.get("query", {}).get("pages", [])
        if not paginas or paginas[0].get("missing") or not paginas[0].get("pageimage"):
            if idioma == "en":
                return None
            return None
        archivo = paginas[0]["pageimage"]
        articulo = paginas[0].get("title", titulo)
        c = _api("https://commons.wikimedia.org/w/api.php",
                 {"action": "query", "titles": f"File:{archivo}", "prop": "imageinfo",
                  "iiprop": "url|extmetadata|size", "iiurlwidth": 1400})
        pag = (c.get("query", {}).get("pages") or [{}])[0]
        if pag.get("missing") or not pag.get("imageinfo"):
            log.info("Imagen de '%s' no está en Commons (posible uso no libre); se omite.", articulo)
            return None
        ii = pag["imageinfo"][0]
        meta = ii.get("extmetadata", {})
        val = lambda k: limpiar((meta.get(k) or {}).get("value", ""))
        licencia = val("LicenseShortName")
        autor = val("Artist") or val("Credit")
        if not licencia.startswith(LICENCIAS_OK) or not autor:
            log.info("Imagen de '%s' descartada: licencia '%s', autor '%s'.", articulo, licencia, autor)
            return None
        if ii.get("width", 0) < 500:
            return None
        descripcion = re.sub(r"\s+", " ", val("ImageDescription"))[:220]
        return {
            "url": ii.get("thumburl") or ii.get("url"),
            "ancho": ii.get("thumbwidth"), "alto": ii.get("thumbheight"),
            "descripcion": descripcion,
            "articulo_wikipedia": articulo,
            "autor": autor[:160],
            "licencia": licencia,
            "licencia_url": (meta.get("LicenseUrl") or {}).get("value", ""),
            "archivo_url": ii.get("descriptionurl", ""),
            "fecha_original": val("DateTimeOriginal")[:40],
            "es_archivo": True,
        }
    except Exception as exc:
        log.warning("No se pudo obtener imagen para '%s': %s", titulo, exc)
        return None
