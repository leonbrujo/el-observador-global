"""Recopilación de noticias RSS tolerante a fallos, con texto público del artículo."""
import re
from calendar import timegm
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from .comun import CONFIG_RSS_PATH, leer_json, log

UA = {"User-Agent": "Mozilla/5.0 (compatible; ElObservadorGlobal/2.0; lectura editorial de RSS)"}


def limpiar(texto: str) -> str:
    if not texto:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(texto, "html.parser").get_text(" ", strip=True)).strip()


def _texto_articulo(url: str) -> str:
    """Primeros párrafos públicos del artículo (sin eludir muros de pago)."""
    try:
        with requests.get(url, headers=UA, timeout=10, stream=True) as r:
            r.raise_for_status()
            raw = b""
            for chunk in r.iter_content(65536):
                raw += chunk
                if len(raw) > 400_000:
                    break
        soup = BeautifulSoup(raw, "html.parser")
        parrafos = soup.select("article p") or soup.select("main p")
        texto = " ".join(p.get_text(" ", strip=True) for p in parrafos)
        return re.sub(r"\s+", " ", texto)[:1600]
    except Exception:
        return ""


def _leer_fuente(fuente: dict, corte: datetime, ventana: timedelta, max_items: int, timeout: int):
    nombre, url = fuente["nombre"], fuente["url"]
    filtro = [f.lower() for f in fuente.get("filtro", [])]
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    parsed = feedparser.parse(r.content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"RSS ilegible: {parsed.bozo_exception}")
    salida = []
    for e in parsed.entries:
        stamp = getattr(e, "published_parsed", None) or getattr(e, "updated_parsed", None)
        if not stamp:
            continue
        fecha = datetime.fromtimestamp(timegm(stamp), timezone.utc)
        if not (corte - ventana <= fecha <= corte + timedelta(minutes=30)):
            continue
        titulo = limpiar(getattr(e, "title", ""))
        resumen = limpiar(getattr(e, "summary", "") or getattr(e, "description", ""))[:900]
        enlace = (getattr(e, "link", "") or "").strip()
        if not titulo or urlparse(enlace).scheme != "https":
            continue
        if filtro and not any(k in f"{titulo} {resumen}".lower() for k in filtro):
            continue
        salida.append({"fuente": nombre, "categoria": fuente.get("categoria", "general"),
                       "idioma": fuente.get("idioma", ""), "publicado": fecha.isoformat(),
                       "titulo": titulo, "resumen": resumen, "url": enlace, "texto_publico": ""})
        if len(salida) >= max_items:
            break
    return salida


def recopilar(corte: datetime) -> Tuple[List[Dict], Dict]:
    config = leer_json(CONFIG_RSS_PATH, {})
    ventana = timedelta(hours=int(config.get("ventana_horas", 30)))
    max_items = int(config.get("max_items_por_fuente", 15))
    timeout = int(config.get("timeout_segundos", 15))
    corte = corte.astimezone(timezone.utc)
    informe = {"ok": [], "fallidas": [], "vacias": []}
    noticias: List[Dict] = []

    def tarea(f):
        try:
            return f, _leer_fuente(f, corte, ventana, max_items, timeout), None
        except Exception as exc:  # una fuente caída no detiene la edición
            return f, [], str(exc)[:200]

    with ThreadPoolExecutor(max_workers=10) as ex:
        for f, items, err in ex.map(tarea, config.get("fuentes", [])):
            if err:
                informe["fallidas"].append({"fuente": f["nombre"], "error": err})
                log.warning("Fuente RSS no disponible: %s → %s", f["nombre"], err)
            elif not items:
                informe["vacias"].append(f["nombre"])
            else:
                informe["ok"].append(f["nombre"])
            noticias.extend(items)

    vistos, unicas = set(), []
    for n in sorted(noticias, key=lambda n: n["publicado"], reverse=True):
        clave = n["url"].split("?")[0]
        if clave not in vistos:
            vistos.add(clave)
            unicas.append(n)
    # Equilibrio: limitar el total sin dejar fuera categorías pequeñas (DMV, River, barrio).
    tope = int(config.get("max_items_total", 230))
    if len(unicas) > tope:
        por_cat: Dict[str, List[Dict]] = {}
        for n in unicas:
            por_cat.setdefault(n["categoria"], []).append(n)
        elegidas, i = [], 0
        while len(elegidas) < tope:
            avance = False
            for lista in por_cat.values():
                if i < len(lista) and len(elegidas) < tope:
                    elegidas.append(lista[i])
                    avance = True
            if not avance:
                break
            i += 1
        unicas = sorted(elegidas, key=lambda n: n["publicado"], reverse=True)

    with ThreadPoolExecutor(max_workers=12) as ex:
        for n, texto in zip(unicas, ex.map(lambda n: _texto_articulo(n["url"]), unicas)):
            n["texto_publico"] = texto

    for i, n in enumerate(unicas, 1):
        n["id"] = f"F{i:03d}"
    informe["total_noticias"] = len(unicas)
    log.info("RSS: %d fuentes con noticias, %d vacías, %d caídas; %d noticias en el lote.",
             len(informe["ok"]), len(informe["vacias"]), len(informe["fallidas"]), len(unicas))
    return unicas, informe
