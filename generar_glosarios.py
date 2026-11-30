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

if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "_site"))
