"""Control de calidad editorial previo a la publicación.

Errores CRÍTICOS (impiden aprobar el bloque): referencias inexistentes, texto que no coincide con
sus fuentes, cifras sin respaldo, contradicciones detectadas por el verificador, desarrollo
insuficiente de las grandes noticias.
Errores SECUNDARIOS (nunca bloquean la edición; quedan registrados): extensión total, tamaño del
diccionario, ausencia de fotografía. Los elementos secundarios con errores críticos se retiran.
"""
import re
import unicodedata
from datetime import date
from typing import Dict, List, Optional, Tuple

from .comun import contar_palabras

Ruta = Optional[Tuple[str, int]]

BARRIO_CLAVES = ["tenleytown", "friendship heights", "chevy chase", "northwest", "upper nw", "nw washington",
                 "nw d.c", "nw dc", "wisconsin avenue", "wisconsin ave", "american university park", "au park",
                 "van ness", "spring valley", "forest hills", "cleveland park", "ward 3"]
RIVER_CLAVES = ["river", "millonario", "julián álvarez", "julian alvarez", "enzo fernández", "enzo fernandez",
                "mastantuono", "gallardo", "monumental"]
CATEGORIAS_LOCALES = {"dmv", "barrio"}
SECCIONES = ["el_mundo_hoy", "tres_grandes_noticias", "otras_noticias", "el_mundo_conectado",
             "que_hay_que_seguir", "washington_y_alrededores", "rincon_millonario", "diccionario_contextual"]
CAMPOS_GRANDES = ["que_paso", "por_que", "antecedentes", "actores", "importancia", "consecuencias", "que_observar"]
STOP_MAYUS = {"este", "esta", "estos", "estas", "tras", "para", "como", "pero", "desde", "aunque", "según",
              "segun", "entre", "cuando", "donde", "mientras", "ante", "sobre", "durante", "también", "tambien",
              "además", "ademas", "with", "that", "this", "from", "after", "there", "their", "what", "when",
              "sin", "los", "las", "una", "unos", "unas", "el", "la", "del", "the", "and", "por", "hoy",
              "lunes", "martes", "miércoles", "miercoles", "jueves", "viernes", "sábado", "sabado", "domingo",
              "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
              "octubre", "noviembre", "diciembre", "qué", "que", "quién", "cuál"}
URL_RE = re.compile(r"https?://|www\.", re.I)
NUM_RE = re.compile(r"\d[\d.,]*\d|\d")


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def nombres_propios(texto: str) -> set:
    toks = re.findall(r"\b[A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü\-]{3,}", texto or "")
    return {norm(t) for t in toks if norm(t) not in STOP_MAYUS}


def numeros(texto: str) -> set:
    out = set()
    for m in NUM_RE.findall(texto or ""):
        d = re.sub(r"[.,]", "", m)
        if len(d) < 2:
            continue
        if len(d) == 4 and 1900 <= int(d) <= 2099:
            continue  # los años se controlan por otras vías
        out.add(d.lstrip("0") or "0")
    return out


def texto_fuentes(ids: List[str], lote: Dict[str, Dict]) -> str:
    return " ".join(f"{lote[i]['titulo']} {lote[i]['resumen']} {lote[i].get('texto_publico','')}"
                    for i in ids if i in lote)


def _textos(item: dict, campos: List[str]) -> str:
    return " ".join(str(item.get(c, "")) for c in campos)


def todo_el_texto(ed: dict) -> str:
    partes = []

    def rec(o, k=None):
        if k in ("fuentes", "fuente", "imagen", "diccionario_contextual", "imagen_wikipedia", "proceso_id"):
            return
        if isinstance(o, str):
            partes.append(o)
        elif isinstance(o, dict):
            for kk, v in o.items():
                rec(v, kk)
        elif isinstance(o, list):
            for v in o:
                rec(v, k)
    rec(ed)
    return "\n".join(partes)


def revisar(ed: dict, lote: Dict[str, Dict], fecha: str) -> Tuple[List[Tuple[Ruta, str]], List[str]]:
    errores: List[Tuple[Ruta, str]] = []
    avisos: List[str] = []
    E = lambda ruta, msg: errores.append((ruta, msg))

    for s in SECCIONES:
        if s not in ed:
            E(None, f"Falta la sección obligatoria '{s}'.")
    if errores:
        return errores, avisos

    def chequear_fuentes(ruta, item, campos_hecho, min_nombres=1, cats=None, claves=None):
        ids = item.get("fuentes") or []
        etiqueta = f"{ruta[0]}[{ruta[1]}] «{str(item.get('titular') or item.get('evento') or item.get('detalle',''))[:70]}»"
        if not ids:
            E(ruta, f"{etiqueta}: no cita ninguna fuente del lote.")
            return
        malos = [i for i in ids if i not in lote]
        if malos:
            E(ruta, f"{etiqueta}: identificadores de fuente inexistentes {malos}.")
            return
        fuente_txt = texto_fuentes(ids, lote)
        propio = _textos(item, campos_hecho)
        comunes = nombres_propios(propio) & nombres_propios(fuente_txt)
        if len(comunes) < min_nombres:
            E(ruta, f"{etiqueta}: el texto no coincide con las fuentes citadas {ids} "
                    f"(no comparten nombres propios suficientes). Cita las fuentes correctas o corrige el texto.")
        sin_respaldo = numeros(propio) - numeros(fuente_txt)
        if sin_respaldo:
            E(ruta, f"{etiqueta}: cifras no presentes en las fuentes citadas: {sorted(sin_respaldo)}. "
                    f"Elimínalas o cita la fuente que las contiene.")
        if cats and not any(lote[i]["categoria"] in cats for i in ids):
            E(ruta, f"{etiqueta}: debe citar una fuente local de Washington (categorías {sorted(cats)}).")
        if claves and not any(k in norm(f"{lote[i]['titulo']} {lote[i]['resumen']} {lote[i].get('texto_publico','')}")
                              for i in ids for k in map(norm, claves)):
            E(ruta, f"{etiqueta}: ninguna fuente citada menciona el tema de la sección; no puede publicarse.")
        if URL_RE.search(todo_el_texto(item)):
            E(ruta, f"{etiqueta}: contiene URLs en el texto; elimínalas.")

    # B
    grandes = ed.get("tres_grandes_noticias") or []
    minimo = 2 if len(lote) >= 60 else 1
    if len(grandes) < minimo:
        E(("tres_grandes_noticias", -1), f"Se requieren al menos {minimo} grandes noticias (objetivo 3) y hay {len(grandes)}.")
    elif len(grandes) < 3:
        avisos.append(f"Esta edición tiene {len(grandes)} grandes noticias verificadas en lugar de tres.")
    if len(grandes) > 3:
        E(("tres_grandes_noticias", -1), "Hay más de tres grandes noticias.")
    for i, n in enumerate(grandes):
        ruta = ("tres_grandes_noticias", i)
        vacios = [c for c in CAMPOS_GRANDES if len(str(n.get(c, "")).split()) < 12]
        if vacios:
            E(ruta, f"Gran noticia «{n.get('titular','')[:60]}»: desarrollo insuficiente en {vacios}.")
        palabras = contar_palabras({k: n.get(k) for k in CAMPOS_GRANDES + ["bajada"]})
        if palabras < 180:
            E(ruta, f"Gran noticia «{n.get('titular','')[:60]}»: sólo {palabras} palabras (mínimo 180).")
        chequear_fuentes(ruta, n, ["titular", "que_paso"], min_nombres=2)
        medios = {lote[f]["fuente"].split(" (")[0] for f in n.get("fuentes", []) if f in lote}
        if len(medios) < 2:
            avisos.append(f"«{n.get('titular','')[:70]}» se apoya en un solo medio ({', '.join(medios) or '—'}).")
    # C
    otras = ed.get("otras_noticias") or []
    if len(otras) > 7:
        E(("otras_noticias", -1), "Hay más de siete noticias en 'Otras noticias'.")
    for i, n in enumerate(otras):
        chequear_fuentes(("otras_noticias", i), n, ["titular", "explicacion"])
    # D
    con = ed.get("el_mundo_conectado") or {}
    if contar_palabras(con) < 150:
        E(("_conectado", -1), "«El mundo conectado» es demasiado breve (mínimo 150 palabras).")
    # E
    for i, s in enumerate(ed.get("que_hay_que_seguir") or []):
        ruta = ("que_hay_que_seguir", i)
        f = str(s.get("fecha", "")).strip()
        if f != "Sin fecha confirmada":
            try:
                if date.fromisoformat(f) < date.fromisoformat(fecha):
                    E(ruta, f"«{s.get('evento','')[:60]}»: la fecha {f} ya pasó.")
            except ValueError:
                E(ruta, f"«{s.get('evento','')[:60]}»: fecha '{f}' inválida; usa AAAA-MM-DD o 'Sin fecha confirmada'.")
        chequear_fuentes(ruta, s, ["evento"], min_nombres=0)
    # F
    dmv = ed.get("washington_y_alrededores") or {}
    for i, n in enumerate(dmv.get("noticias_dmv") or []):
        chequear_fuentes(("noticias_dmv", i), n, ["titular", "resumen"], cats=CATEGORIAS_LOCALES)
    for i, n in enumerate(dmv.get("en_el_barrio") or []):
        chequear_fuentes(("en_el_barrio", i), n, ["detalle"], min_nombres=0, claves=BARRIO_CLAVES)
    # G
    for i, n in enumerate((ed.get("rincon_millonario") or {}).get("items") or []):
        chequear_fuentes(("rincon_millonario", i), n, ["titular", "detalle"], min_nombres=0, claves=RIVER_CLAVES)

    # A y texto global
    hoy = ed.get("el_mundo_hoy") or {}
    if len(str(hoy.get("resumen_ejecutivo", "")).split()) < 50:
        E(("_hoy", -1), "«El mundo hoy»: el resumen ejecutivo es demasiado breve (mínimo 50 palabras).")
    texto = todo_el_texto({k: v for k, v in ed.items() if k in SECCIONES})
    if URL_RE.search(texto):
        E(("_global", -1), "Hay URLs escritas dentro del texto de la edición.")
    total = contar_palabras({k: ed[k] for k in SECCIONES})
    if total < 1000:
        E(("_blando", 0), f"La edición tiene {total} palabras; el mínimo es 1.000 (objetivo 1.100–1.400). Desarrolla más el análisis sin inventar hechos.")
    elif total > 2600:
        E(("_blando", 0), f"La edición tiene {total} palabras; el máximo es 2.600 (objetivo 1.200–1.500). Condensa.")
    elif total > 1700:
        E(("_blando", 0), f"Edición extensa: {total} palabras (objetivo 1.200–1.500). Condensa C, F y G y acorta frases sin perder hechos.")

    dicc = ed.get("diccionario_contextual") or []
    presentes = [d for d in dicc if d.get("termino") and norm(d["termino"]) in norm(texto) and len(str(d.get("definicion", "")).split()) >= 12]
    if len(presentes) < 4:
        E(("_diccionario", -1), f"El diccionario contextual sólo tiene {len(presentes)} términos válidos copiados literalmente del texto (mínimo 4; objetivo 12).")
    elif len(presentes) < 8:
        avisos.append(f"Diccionario reducido: {len(presentes)} términos.")
    return errores, avisos


def podar(ed: dict, errores: List[Tuple[Ruta, str]]) -> Tuple[dict, List[str]]:
    """Retira elementos no esenciales que no superaron el control (nunca las grandes noticias)."""
    retirados = []
    por_seccion: Dict[str, set] = {}
    for ruta, msg in errores:
        if ruta and ruta[0] != "tres_grandes_noticias":
            por_seccion.setdefault(ruta[0], set()).add(ruta[1])
            retirados.append(msg)
    contenedores = {
        "otras_noticias": ed, "que_hay_que_seguir": ed,
        "noticias_dmv": ed.get("washington_y_alrededores", {}),
        "en_el_barrio": ed.get("washington_y_alrededores", {}),
        "items": ed.get("rincon_millonario", {}),
    }
    for sec, idxs in por_seccion.items():
        clave = "items" if sec == "rincon_millonario" else sec
        cont = contenedores.get(clave)
        if cont is not None and isinstance(cont.get(clave), list):
            cont[clave] = [x for j, x in enumerate(cont[clave]) if j not in idxs]
    return ed, retirados


def depurar_diccionario(ed: dict) -> None:
    texto = norm(todo_el_texto({k: v for k, v in ed.items() if k in SECCIONES}))
    vistos, limpio = set(), []
    for d in ed.get("diccionario_contextual") or []:
        t = (d.get("termino") or "").strip()
        if t and norm(t) in texto and norm(t) not in vistos and len(str(d.get("definicion", "")).split()) >= 12:
            vistos.add(norm(t))
            limpio.append({"termino": t, "categoria": d.get("categoria", ""), "definicion": d["definicion"].strip()})
    ed["diccionario_contextual"] = limpio


SECUNDARIOS = {"_blando", "_diccionario"}
PROPIETARIOS = {
    "grandes": {"tres_grandes_noticias"},
    "otras": {"otras_noticias"},
    "local": {"noticias_dmv", "en_el_barrio", "rincon_millonario"},
    "sintesis": {"_hoy", "_conectado", "que_hay_que_seguir"},
}


def es_secundario(err) -> bool:
    return bool(err[0]) and err[0][0] in SECUNDARIOS


def errores_de(bloque: str, errores):
    """Errores críticos que pertenecen a un bloque."""
    return [e for e in errores if e[0] and e[0][0] in PROPIETARIOS[bloque]]
