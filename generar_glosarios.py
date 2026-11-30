#!/usr/bin/env python3
"""Build static edition-specific glossaries from archived JSON, without AI."""
import html
import json
import re
import sys
from pathlib import Path

def esc(value):
    return html.escape(str(value or ""), quote=True)

def term_id(term):
    return "t-" + "-".join(format(ord(ch), "x") for ch in term)

def build(site):
    output = site / "data" / "glosarios"
    output.mkdir(parents=True, exist_ok=True)
    count = 0
    for source in sorted((site / "data" / "ediciones").glob("*.json")):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", source.stem):
            continue
        edition = json.loads(source.read_text(encoding="utf-8"))
        date = source.stem
        glossary = edition.get("diccionario_contextual") or {}
        if not isinstance(glossary, dict):
            raise ValueError(f"Invalid glossary in {source}")
        entries = []
        for term, info in sorted(glossary.items(), key=lambda pair: pair[0].casefold()):
            entries.append(
                f'<section id="{term_id(term)}"><h2>{esc(term)}</h2>'
                f'<p class="category">{esc(info.get("categoria"))}</p>'
                f'<p>{esc(info.get("definicion"))}</p></section>'
            )
        body = "\n".join(entries) or "<p>No hay términos para esta edición.</p>"
        page = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Glosario | El Observador Global | {date}</title>
<style>
:root{{color-scheme:light dark}} body{{font:1.1rem/1.65 Georgia,serif;max-width:44rem;margin:2rem auto;padding:0 1rem}}
header{{border-top:5px solid #e3120b;border-bottom:1px solid #888;padding:1rem 0}}
h1,h2{{line-height:1.2}} h2{{margin-bottom:.25rem}} .category{{font: .85rem system-ui;margin:.25rem 0;color:inherit;opacity:.75}}
section{{border-bottom:1px solid #aaa;padding:.65rem 0;scroll-margin-top:1rem}}
section:target{{outline:2px solid #e3120b;outline-offset:6px}}
a{{color:inherit;text-decoration:underline}} .brand{{font:bold .9rem system-ui;letter-spacing:.06em}}
</style></head><body><header><div class="brand">EL OBSERVADOR GLOBAL</div>
<h1>Diccionario contextual</h1><p>{esc(edition.get("fecha_legible") or date)}</p>
<p><a href="../../index.html?edicion={date}">Volver a la edición</a></p></header>
<main><article>{body}</article></main></body></html>"""
        (output / f"{date}.html").write_text(page, encoding="utf-8")
        count += 1
    print(f"Glosarios estáticos generados: {count}")


def safe_url(value):
    from urllib.parse import urlsplit
    try:
        url = str(value or "")
        parts = urlsplit(url)
        return esc(url) if parts.scheme == "https" and parts.hostname else ""
    except ValueError:
        return ""

def build_reading(site):
    output = site / "data" / "lectura"
    output.mkdir(parents=True, exist_ok=True)
    editions = []
    for source in sorted((site / "data" / "ediciones").glob("*.json"), reverse=True):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", source.stem):
            editions.append((source.stem, json.loads(source.read_text(encoding="utf-8"))))
    archive = "".join(f'<li><a href="{date}.html">{esc(e.get("fecha_legible") or date)}</a></li>' for date, e in editions)
    for date, e in editions:
        glossary = e.get("diccionario_contextual") or {}
        terms = sorted((t for t in glossary if t), key=len, reverse=True)
        pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I) if terms else None
        lookup = {t.casefold(): t for t in terms}
        def linked(value):
            value = str(value or "")
            if not pattern:
                return esc(value)
            parts = []
            pos = 0
            for m in pattern.finditer(value):
                term = lookup.get(m.group().casefold())
                if term is None:
                    continue
                parts.append(esc(value[pos:m.start()]))
                parts.append(f'<a class="term" href="../glosarios/{date}.html#{term_id(term)}">{esc(m.group())}</a>')
                pos = m.end()
            parts.append(esc(value[pos:]))
            return "".join(parts)
        def p(value):
            return f"<p>{linked(value)}</p>" if value else ""
        def h(value):
            return f"<h3>{esc(value)}</h3>" if value else ""
        def source_link(n):
            f = n.get("fuente") or {}
            url = safe_url(f.get("url"))
            return f'<p class="source"><a href="{url}">Fuente: {esc(f.get("nombre") or "Artículo original")}</a></p>' if url else ""
        def photo(n):
            im = n.get("imagen") or {}
            url = safe_url(im.get("url"))
            if not url:
                return ""
            return f'<figure><img src="{url}" alt="{esc(n.get("titular"))}"><figcaption>{esc(im.get("pie"))}</figcaption></figure>'
        def section(title, content):
            return f"<h2>{esc(title)}</h2>" + (content or "<p>No hay novedades incluidas en esta edición.</p>")
        world = e.get("el_mundo_hoy") or {}
        content = section("A. El mundo hoy", p(world.get("resumen_ejecutivo")) + "".join(p(x) for x in world.get("puntos_clave", [])))
        content += section("B. Las tres grandes noticias", "".join(h(n.get("titular")) + p(n.get("bajada")) + photo(n) + "".join(p(x) for x in n.get("cuerpo", [])) + source_link(n) for n in e.get("tres_grandes_noticias", [])))
        content += section("C. Otras noticias importantes", "".join(h(n.get("titular")) + p(n.get("explicacion")) + source_link(n) for n in e.get("otras_noticias", [])))
        connected = e.get("el_mundo_conectado") or {}
        content += section("D. El mundo conectado", h(connected.get("titulo")) + p(connected.get("analisis")))
        content += section("E. Qué hay que seguir", "".join(h(n.get("evento")) + p(n.get("fecha")) + p(n.get("relevancia")) + source_link(n) for n in e.get("que_hay_que_seguir", [])))
        dmv = e.get("washington_y_alrededores") or {}
        local = "".join(h(n.get("titular")) + p(n.get("resumen")) + source_link(n) for n in dmv.get("noticias_dmv", []))
        if dmv.get("en_el_barrio"):
            local += "<h3>En el barrio</h3>" + "".join(p(n.get("zona")) + p(n.get("detalle")) + source_link(n) for n in dmv["en_el_barrio"])
        content += section("F. Washington y alrededores", local)
        river = e.get("rincon_millonario") or {}
        content += section("G. Rincón Millonario", p(river.get("resumen")) + "".join(h(n.get("titular")) + p(" · ".join(str(n.get(k) or "") for k in ("protagonista", "estado"))) + p(n.get("detalle")) + source_link(n) for n in river.get("items", [])))
        content += f'<h2>Diccionario contextual</h2><p><a href="../glosarios/{date}.html">Consultar el glosario de esta edición</a></p>'
        page = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>El Observador Global | {date} | Lectura completa</title>
<style>
:root{{color-scheme:light dark}} body{{font:1.15rem/1.75 Georgia,serif;max-width:46rem;margin:2rem auto;padding:0 1.2rem}}
h1,h2,h3{{line-height:1.25}} h1{{border-top:6px solid #e3120b;padding-top:1rem}} h2{{margin-top:2.2rem;border-top:1px solid #999;padding-top:.8rem}} h3{{margin-top:1.4rem}}
img{{max-width:100%;height:auto}} figure{{margin:1rem 0}} figcaption,.source,nav,.meta{{font:.85rem/1.5 system-ui;overflow-wrap:anywhere}}
a{{color:inherit;text-decoration:underline}} .term{{text-decoration-style:dotted;text-underline-offset:3px}}
</style></head><body><nav><a href="../../index.html?edicion={date}">Volver al periódico</a> · <a href="index.html">Última edición</a></nav>
<main><article><h1>El Observador Global</h1><p class="meta">{esc(e.get("fecha_legible") or date)} · Edición {esc(e.get("numero_edicion"))} · Lectura completa</p>
{content}</article></main><footer><h2>Archivo de lectura</h2><ul>{archive}</ul></footer></body></html>"""
        (output / f"{date}.html").write_text(page, encoding="utf-8")
        if date == editions[0][0]:
            (output / "index.html").write_text(page, encoding="utf-8")
    if not editions:
        (output / "index.html").write_text('<!doctype html><html lang="es"><meta charset="utf-8"><title>Lectura completa</title><p>Aún no hay ediciones.</p><a href="../../index.html">Volver al periódico</a></html>', encoding="utf-8")
    index = site / "index.html"
    if index.exists():
        markup = index.read_text(encoding="utf-8")
        marker = '<nav class="section-nav sans" aria-label="Secciones del periódico">'
        link = '<a id="lectura-completa" href="data/lectura/index.html" style="font-weight:700">Lectura completa · una columna</a>'
        if marker in markup and 'id="lectura-completa"' not in markup:
            index.write_text(markup.replace(marker, marker + "\n    " + link, 1), encoding="utf-8")
    print(f"Versiones de lectura estáticas generadas: {len(editions)}")

if __name__ == "__main__":
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "_site")
    build(site)
    build_reading(site)
