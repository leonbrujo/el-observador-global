#!/usr/bin/env python3
"""Construye el sitio estático completo a partir del archivo JSON (sin llamar a ningún modelo de IA).

  python construir_sitio.py _site

Genera, para cada edición: versión editorial permanente (ediciones/AAAA-MM-DD/), versión de
lectura completa de una columna (lectura/AAAA-MM-DD.html) y diccionario (glosario/AAAA-MM-DD.html);
además portada, archivo con búsqueda, página de estado e índice de búsqueda. Después verifica que
ningún texto de la edición falte en las páginas publicadas: si falta algo, la construcción falla.
"""
import html as htmlmod
import json
import re
import shutil
import sys
from pathlib import Path

from observador import paginas
from observador.comun import BASE_DIR, FECHA_RE, leer_json
from observador.vista import normalizar, textos_obligatorios

SECCIONES = ["El mundo hoy", "Las tres grandes noticias", "Otras noticias importantes", "El mundo conectado",
             "Qué hay que seguir", "Washington y alrededores", "Rincón Millonario"]
URL_SITIO = "https://leonbrujo.github.io/el-observador-global/"


def texto_visible(markup: str) -> str:
    markup = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    markup = re.sub(r"</?(?:a|span|strong|em|mark|abbr)\b[^>]*>", "", markup)  # etiquetas en línea
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", markup)))


def plano(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def verificar(v: dict, pagina: str, nombre: str) -> list:
    visible = texto_visible(pagina)
    faltan = [t[:80] for t in textos_obligatorios(v) if plano(t) not in visible]
    for seccion in SECCIONES:
        if seccion not in visible:
            faltan.append(f"sección «{seccion}»")
    glos = {g["id"] for g in v["glosario"]}
    for tid in set(re.findall(r'href="[^"]*glosario/[^"#]+\.html#(t-[^"]+)"', pagina)) - glos:
        faltan.append(f"definición {tid}")
    return [f"{nombre}: falta «{x}»" for x in faltan]


def construir(destino: Path) -> int:
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    shutil.copytree(BASE_DIR / "assets", destino / "assets")
    shutil.copytree(BASE_DIR / "data", destino / "data")

    indice = leer_json(BASE_DIR / "data" / "indice_ediciones.json", {"ediciones": []})
    archivos = sorted((p for p in (BASE_DIR / "data" / "ediciones").glob("*.json") if FECHA_RE.match(p.stem)), reverse=True)
    vistas = [normalizar(json.loads(p.read_text(encoding="utf-8"))) for p in archivos]
    registro = leer_json(BASE_DIR / "data" / "correcciones.json", {}).get("correcciones", [])
    for v in vistas:  # correcciones registradas aparte: la edición original nunca se reescribe
        v["correcciones"] = v["correcciones"] + [c for c in registro if c.get("edicion") == v["fecha"]]
    problemas = []

    def escribir(rel: str, contenido: str):
        p = destino / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contenido, encoding="utf-8")

    busqueda = []
    for i, v in enumerate(vistas):
        f = v["fecha"]
        anterior = vistas[i + 1]["fecha"] if i + 1 < len(vistas) else None
        siguiente = vistas[i - 1]["fecha"] if i > 0 else None

        def nav(base):
            partes = []
            if anterior:
                partes.append(f'<a rel="prev" href="{base}ediciones/{anterior}/">← Edición anterior ({anterior})</a>')
            partes.append(f'<a href="{base}archivo/">Todas las ediciones</a>')
            if siguiente:
                partes.append(f'<a rel="next" href="{base}ediciones/{siguiente}/">Edición siguiente ({siguiente}) →</a>')
            return "".join(partes)

        pag = paginas.editorial(v, "../../", nav("../../"), f"{URL_SITIO}ediciones/{f}/")
        escribir(f"ediciones/{f}/index.html", pag)
        problemas += verificar(v, pag, f"ediciones/{f}")
        links = "".join(f'<li><a href="{x["fecha"]}.html">{paginas.e(x["fecha_legible"])}</a></li>' for x in vistas[:60])
        lec = paginas.lectura(v, "../", links)
        escribir(f"lectura/{f}.html", lec)
        problemas += verificar(v, lec, f"lectura/{f}")
        escribir(f"glosario/{f}.html", paginas.glosario(v, "../"))
        # Compatibilidad con URLs publicadas por la versión anterior del sitio.
        escribir(f"data/lectura/{f}.html", paginas.redireccion(f"../../lectura/{f}.html"))
        escribir(f"data/glosarios/{f}.html", paginas.redireccion(f"../../glosario/{f}.html"))
        if i == 0:
            portada = paginas.editorial(v, "", nav(""), URL_SITIO)
            escribir("index.html", portada)
            problemas += verificar(v, portada, "index.html")
            escribir("lectura/index.html", paginas.redireccion(f"{f}.html"))
            escribir("glosario/index.html", paginas.redireccion(f"{f}.html"))
            escribir("data/lectura/index.html", paginas.redireccion(f"../../lectura/{f}.html"))
        busqueda.append({"f": f, "l": v["fecha_legible"], "n": v["numero"], "items": [
            {"t": g["titular"], "x": " ".join(b for _, b in g["bloques"])[:600], "a": f"grande-{k + 1}"}
            for k, g in enumerate(v["grandes"])] + [{"t": n["titular"], "x": n["texto"][:400], "a": "otras"} for n in v["otras"]]
            + [{"t": n["titular"], "x": n["texto"][:300], "a": "washington"} for n in v["dmv"]]
            + [{"t": n["titular"], "x": n["texto"][:300], "a": "river"} for n in v["river"]["items"]]})

    if not vistas:
        escribir("index.html", paginas.redireccion("estado/"))
    escribir("archivo/index.html", paginas.archivo(vistas, "../"))
    escribir("estado/index.html", paginas.estado(leer_json(BASE_DIR / "data" / "estado_sistema.json", {}), indice, "../"))
    escribir("data/busqueda.json", json.dumps(busqueda, ensure_ascii=False, separators=(",", ":")))
    escribir("404.html", paginas.redireccion("/el-observador-global/"))
    escribir(".nojekyll", "")

    if problemas:
        print("ERROR: contenido omitido en páginas publicadas:")
        for p in problemas[:50]:
            print("  -", p)
        return 1
    print(f"Sitio construido en {destino}: {len(vistas)} ediciones; todas las versiones contienen el texto completo.")
    return 0


if __name__ == "__main__":
    sys.exit(construir(Path(sys.argv[1] if len(sys.argv) > 1 else "_site")))
