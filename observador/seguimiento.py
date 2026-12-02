"""Memoria editorial: procesos internacionales en seguimiento y su evolución."""
import re
from datetime import date, timedelta
from typing import Dict, List

from .comun import SEGUIMIENTO_PATH, escribir_json, leer_json


def cargar() -> Dict:
    return leer_json(SEGUIMIENTO_PATH, {"procesos": {}})


def slug(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60] or "proceso"


def para_prompt(mem: Dict, fecha: str, dias: int = 21) -> List[Dict]:
    limite = (date.fromisoformat(fecha) - timedelta(days=dias)).isoformat()
    salida = []
    for pid, p in mem.get("procesos", {}).items():
        if p.get("ultima_fecha", "") >= limite and p.get("estado") != "cerrado":
            salida.append({"proceso_id": pid, "titulo": p.get("titulo"), "desde": p.get("primera_fecha"),
                           "ultima_cobertura": p.get("ultima_fecha"), "proximo_hito": p.get("proximo_hito", ""),
                           "historial_reciente": [{"fecha": h["fecha"], "resumen": h["resumen"]}
                                                  for h in p.get("historial", [])[-4:]]})
    return sorted(salida, key=lambda x: x["ultima_cobertura"], reverse=True)[:40]


def actualizar(mem: Dict, ed: Dict) -> Dict:
    fecha = ed["fecha"]
    procs = mem.setdefault("procesos", {})

    def registrar(pid, titulo, resumen, fuentes, proximo=""):
        pid = slug(pid or titulo)
        p = procs.setdefault(pid, {"titulo": titulo, "primera_fecha": fecha, "estado": "activo", "historial": []})
        p["titulo"] = titulo if not p.get("titulo") else p["titulo"]
        p["ultima_fecha"] = fecha
        if proximo:
            p["proximo_hito"] = proximo
        p["historial"] = [h for h in p["historial"] if h["fecha"] != fecha] + [{
            "fecha": fecha, "edicion": ed.get("numero_edicion"), "titular": titulo, "resumen": resumen[:400],
            "fuentes": [f.get("url") for f in fuentes if f.get("url")]}]
        return pid

    for n in ed.get("tres_grandes_noticias", []):
        s = n.get("seguimiento") or {}
        s["proceso_id"] = registrar(s.get("proceso_id"), n["titular"], s.get("novedad") or n.get("que_paso", ""),
                                    n.get("fuentes", []), s.get("proximo_hito", ""))
        n["seguimiento"] = s
    for n in ed.get("otras_noticias", []):
        if n.get("proceso_id"):
            n["proceso_id"] = registrar(n["proceso_id"], n["titular"], n.get("explicacion", ""), n.get("fuentes", []))
    # Procesos sin cobertura en 45 días se cierran (siguen en el archivo).
    limite = (date.fromisoformat(fecha) - timedelta(days=45)).isoformat()
    for p in procs.values():
        if p.get("ultima_fecha", "") < limite:
            p["estado"] = "cerrado"
    mem["ultima_actualizacion"] = fecha
    escribir_json(SEGUIMIENTO_PATH, mem)
    return mem
