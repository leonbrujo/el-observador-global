"""Normaliza ediciones de cualquier versión de esquema a un modelo de presentación único."""
import re
import unicodedata
from typing import Dict, List

TITULOS_GRANDES = [("que_paso", "Qué pasó"), ("por_que", "Por qué pasó"), ("antecedentes", "Antecedentes"),
                   ("actores", "Los actores"), ("importancia", "Por qué importa"),
                   ("consecuencias", "Consecuencias posibles"), ("que_observar", "Qué observar")]


def term_id(t: str) -> str:
    s = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return "t-" + (s or "-".join(format(ord(c), "x") for c in t))


def _fuentes(item: dict) -> List[Dict]:
    if isinstance(item.get("fuentes"), list):
        return [f for f in item["fuentes"] if isinstance(f, dict) and f.get("url")]
    f = item.get("fuente")
    return [f] if isinstance(f, dict) and f.get("url") else []


def _glosario(ed: dict) -> List[Dict]:
    d = ed.get("diccionario_contextual") or []
    if isinstance(d, dict):
        d = [{"termino": k, **v} for k, v in d.items()]
    vistos, out = set(), []
    for x in sorted(d, key=lambda x: x.get("termino", "").casefold()):
        t = (x.get("termino") or "").strip()
        if t and term_id(t) not in vistos:
            vistos.add(term_id(t))
            out.append({"termino": t, "categoria": x.get("categoria", ""), "definicion": x.get("definicion", ""),
                        "id": term_id(t)})
    return out


def normalizar(ed: dict) -> dict:
    v = {"fecha": ed["fecha"], "fecha_legible": ed.get("fecha_legible", ed["fecha"]),
         "numero": ed.get("numero_edicion", ""), "publicado": ed.get("publicado") or ed.get("hora_publicacion", ""),
         "lectura_min": ed.get("tiempo_lectura_min", ""), "palabras": ed.get("palabras"),
         "version": ed.get("version_esquema", 1)}
    hoy = ed.get("el_mundo_hoy") or {}
    v["hoy"] = {"resumen": hoy.get("resumen_ejecutivo", ""), "puntos": hoy.get("puntos_clave", [])}
    grandes = []
    for n in ed.get("tres_grandes_noticias", []):
        if "cuerpo" in n:
            bloques = [(None, p) for p in n.get("cuerpo", []) if p]
        else:
            bloques = [(t, n.get(k, "")) for k, t in TITULOS_GRANDES if n.get(k)]
        s = n.get("seguimiento") or {}
        grandes.append({"categoria": n.get("antetitulo") or n.get("categoria", ""), "seccion": n.get("categoria", ""),
                        "titular": n.get("titular", ""), "bajada": n.get("bajada", ""), "bloques": bloques,
                        "seguimiento": s if any(s.get(k) for k in ("antes_sabiamos", "novedad", "que_cambio")) else None,
                        "imagen": n.get("imagen"), "fuentes": _fuentes(n)})
    v["grandes"] = grandes
    v["otras"] = [{"categoria": n.get("categoria", ""), "titular": n.get("titular", ""),
                   "texto": n.get("explicacion", ""), "fuentes": _fuentes(n)} for n in ed.get("otras_noticias", [])]
    c = ed.get("el_mundo_conectado") or {}
    analisis = c.get("analisis", [])
    v["conectado"] = {"titulo": c.get("titulo", ""), "hechos": c.get("hechos", []),
                      "analisis": [analisis] if isinstance(analisis, str) else analisis,
                      "escenarios": c.get("escenarios", [])}
    v["seguir"] = [{"fecha": s.get("fecha", ""), "evento": s.get("evento", ""), "texto": s.get("relevancia", ""),
                    "fuentes": _fuentes(s)} for s in ed.get("que_hay_que_seguir", [])]
    w = ed.get("washington_y_alrededores") or {}
    v["dmv"] = [{"categoria": n.get("tema", ""), "titular": n.get("titular", ""), "texto": n.get("resumen", ""),
                 "fuentes": _fuentes(n)} for n in w.get("noticias_dmv", [])]
    v["barrio"] = [{"zona": n.get("zona", ""), "texto": n.get("detalle", ""), "fuentes": _fuentes(n)}
                   for n in w.get("en_el_barrio", [])]
    r = ed.get("rincon_millonario") or {}
    v["river"] = {"resumen": r.get("resumen", ""),
                  "items": [{"protagonista": n.get("protagonista", ""), "estado": n.get("estado", ""),
                             "titular": n.get("titular", ""), "texto": n.get("detalle", ""), "fuentes": _fuentes(n)}
                            for n in r.get("items", [])]}
    v["glosario"] = _glosario(ed)
    qc = ed.get("control_calidad") or {}
    v["avisos"] = qc.get("avisos", [])
    v["retirados"] = qc.get("elementos_retirados", [])
    v["modelo"] = qc.get("modelo", "")
    v["correcciones"] = ed.get("correcciones", [])
    v["nota_sistema"] = (ed.get("estado_sistema") or {}).get("notas_incidencias", "")
    return v


def textos_obligatorios(v: dict) -> List[str]:
    """Todo texto de la edición que debe aparecer en cada versión publicada (se verifica al construir)."""
    t = [v["hoy"]["resumen"], *v["hoy"]["puntos"]]
    for g in v["grandes"]:
        t += [g["titular"], g["bajada"], *[b for _, b in g["bloques"]]]
        if g["seguimiento"]:
            t += [g["seguimiento"].get(k, "") for k in ("antes_sabiamos", "novedad", "que_cambio", "incierto", "proximo_hito")]
    for grupo in (v["otras"], v["dmv"]):
        for n in grupo:
            t += [n["titular"], n["texto"]]
    c = v["conectado"]
    t += [c["titulo"], *c["hechos"], *c["analisis"], *c["escenarios"]]
    for s in v["seguir"]:
        t += [s["evento"], s["texto"]]
    t += [b["texto"] for b in v["barrio"]]
    t += [v["river"]["resumen"]] + [x for i in v["river"]["items"] for x in (i["titular"], i["texto"])]
    return [x for x in t if x and x.strip()]
