"""Generación de HTML estático: contenido completo sin depender de JavaScript."""
import html
import json
import re
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from .vista import term_id

SITIO = "El Observador Global"
LEMA = "Comprender el mundo cada mañana"
AVISO_BARRIO = ("Sin noticias verificadas hoy sobre Friendship Heights, Tenleytown, Chevy Chase o el noroeste de "
                "Washington en las fuentes consultadas. Esto no significa que no haya ocurrido nada.")


def e(x) -> str:
    return html.escape(str(x or ""), quote=True)


def url_segura(u) -> str:
    try:
        p = urlsplit(str(u or ""))
        return e(u) if p.scheme == "https" and p.hostname else ""
    except ValueError:
        return ""


class Enlazador:
    """Convierte términos del glosario en enlaces reales (primera aparición por sección)."""

    def __init__(self, glosario: List[Dict], href_glosario: str):
        self.terms = {g["termino"].casefold(): g for g in glosario}
        orden = sorted(self.terms, key=len, reverse=True)
        self.re = re.compile(r"(?<!\w)(" + "|".join(re.escape(t) for t in orden) + r")(?!\w)", re.I) if orden else None
        self.href = href_glosario
        self.usados: set = set()

    def nueva_seccion(self):
        self.usados = set()

    def __call__(self, texto) -> str:
        texto = str(texto or "")
        if not self.re:
            return e(texto)
        out, pos = [], 0
        for m in self.re.finditer(texto):
            g = self.terms.get(m.group(1).casefold())
            if not g or g["id"] in self.usados:
                continue
            self.usados.add(g["id"])
            out.append(e(texto[pos:m.start()]))
            out.append(f'<a class="term" href="{self.href}#{g["id"]}" data-term="{g["id"]}">{e(m.group(1))}</a>')
            pos = m.end()
        out.append(e(texto[pos:]))
        return "".join(out)


def fuentes_html(fuentes: List[Dict], clase="fuentes") -> str:
    if not fuentes:
        return ""
    items = []
    for f in fuentes:
        u = url_segura(f.get("url"))
        if not u:
            continue
        tit = f.get("titulo")
        fecha = (f.get("publicado") or "")[:10]
        items.append(f'<li><a href="{u}" rel="noopener">{e(f.get("nombre"))}{": " + e(tit) if tit else ""}</a>'
                     f'{f" <span class=\"fecha-fuente\">({fecha})</span>" if fecha else ""}</li>')
    etiqueta = "Fuente" if len(items) == 1 else "Fuentes"
    return f'<div class="{clase}"><span class="etq">{etiqueta}:</span><ul>{"".join(items)}</ul></div>' if items else ""


def figura(img: Optional[Dict]) -> str:
    if not img or not url_segura(img.get("url")):
        return ""
    desc = img.get("descripcion") or img.get("articulo_wikipedia") or ""
    if not desc and img.get("archivo_url"):
        desc = re.sub(r"^File:|\.\w+$", "", img["archivo_url"].rsplit("/", 1)[-1]).replace("_", " ")
    lic = e(img.get("licencia"))
    lic_html = f'<a href="{url_segura(img.get("licencia_url"))}" rel="license noopener">{lic}</a>' if url_segura(img.get("licencia_url")) else lic
    orig = url_segura(img.get("archivo_url"))
    dims = f' width="{int(img["ancho"])}" height="{int(img["alto"])}"' if img.get("ancho") and img.get("alto") else ""
    clase = "foto foto-ilustracion" if re.search(r"\.svg", img.get("url", ""), re.I) else "foto"
    return (f'<figure class="{clase}"><img src="{url_segura(img["url"])}" alt="{e(desc)}" loading="lazy" decoding="async"{dims}>'
            f'<figcaption><span class="archivo">Imagen de archivo</span> {e(desc)} '
            f'<span class="credito">Autoría: {e(img.get("autor"))} · Licencia: {lic_html}'
            f'{f" · <a href=\"{orig}\" rel=\"noopener\">Original en Wikimedia Commons</a>" if orig else ""}</span></figcaption></figure>')


def cabeza(titulo: str, base: str, descripcion: str = "", canonical: str = "", extra_head: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title>
<meta name="description" content="{e(descripcion)}">
<meta name="color-scheme" content="light dark">
{f'<link rel="canonical" href="{e(canonical)}">' if canonical else ''}
<link rel="stylesheet" href="{base}assets/css/estilos.css">
<link rel="icon" href="{base}assets/img/icono.svg" type="image/svg+xml">
<script>try{{var t=localStorage.getItem('og_theme');if(t)document.documentElement.dataset.theme=t}}catch(_){{}}</script>
{extra_head}
</head>"""


def barra_superior(base: str, v: Optional[dict], extra: str = "") -> str:
    meta = ""
    if v:
        meta = f'<span>{e(v["fecha_legible"])}</span><span>Edición N.º {e(v["numero"])}</span>'
        if v.get("lectura_min"):
            meta += f'<span>{e(v["lectura_min"])} min de lectura</span>'
    return f"""<div class="barra">
  <div class="barra-in">
    <div class="barra-meta">{meta}</div>
    <nav class="barra-enlaces" aria-label="Herramientas">{extra}<a href="{base}archivo/">Archivo</a><a href="{base}estado/">Estado del sistema</a><button type="button" class="btn-tema" data-accion="tema" aria-label="Cambiar entre modo claro y oscuro">Claro / oscuro</button></nav>
  </div>
</div>"""


def cabecera(base: str) -> str:
    return f"""<header class="cabecera">
  <a class="marca" href="{base}index.html"><span class="sello" aria-hidden="true">OG</span><span class="nombre">{SITIO}</span></a>
  <p class="lema">{LEMA} · Geopolítica, economía, instituciones, Washington y River Plate</p>
</header>"""


NAV_SECCIONES = [("mundo-hoy", "El mundo hoy"), ("grandes", "Las tres grandes"), ("otras", "Otras noticias"),
                 ("conectado", "El mundo conectado"), ("seguir", "Qué hay que seguir"),
                 ("washington", "Washington"), ("river", "Rincón Millonario")]


def _seguimiento(s: dict, L) -> str:
    filas = [("Lo que sabíamos", s.get("antes_sabiamos")), ("Qué ocurrió desde la última edición", s.get("novedad")),
             ("Qué cambió", s.get("que_cambio")), ("Qué sigue siendo incierto", s.get("incierto")),
             ("Próximo hito", s.get("proximo_hito"))]
    cuerpo = "".join(f"<dt>{t}</dt><dd>{L(x)}</dd>" for t, x in filas if x)
    etiqueta = "Seguimiento · continúa de ediciones anteriores" if s.get("es_continuacion") else "Seguimiento · tema nuevo en nuestra cobertura"
    return f'<aside class="seguimiento" aria-label="Seguimiento editorial"><p class="etq">{etiqueta}</p><dl>{cuerpo}</dl></aside>'


def editorial(v: dict, base: str, nav_ediciones: str, canonical: str = "") -> str:
    f = v["fecha"]
    L = Enlazador(v["glosario"], f"{base}glosario/{f}.html")
    gl_json = json.dumps({g["id"]: {"t": g["termino"], "c": g["categoria"], "d": g["definicion"]} for g in v["glosario"]},
                         ensure_ascii=False).replace("</", "<\\/")
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t in NAV_SECCIONES)
    h = [cabeza(f"{SITIO} — {v['fecha_legible']}", base,
                v["hoy"]["resumen"][:200], canonical),
         "<body class=\"pagina-editorial\">",
         barra_superior(base, v, f'<a href="{base}lectura/{f}.html" class="destacado">Lectura completa (una columna)</a><a href="{base}glosario/{f}.html">Diccionario</a>'),
         cabecera(base), f'<nav class="secciones" aria-label="Secciones">{nav}</nav>',
         f'<main id="contenido"><article class="edicion" aria-label="Edición del {e(v["fecha_legible"])}">',
         f'<h1 class="sr-solo">{SITIO}: edición del {e(v["fecha_legible"])}</h1>', aviso_correcciones(v)]
    # A
    L.nueva_seccion()
    puntos = "".join(f"<li>{L(p)}</li>" for p in v["hoy"]["puntos"])
    h.append(f'<section id="mundo-hoy" class="sec sec-hoy"><h2 class="rotulo"><span>A</span> El mundo hoy</h2>'
             f'<div class="hoy-caja"><p class="hoy-resumen">{L(v["hoy"]["resumen"])}</p><ul class="hoy-puntos">{puntos}</ul></div></section>')
    # B
    h.append('<section id="grandes" class="sec"><h2 class="rotulo"><span>B</span> Las tres grandes noticias</h2>')
    for i, g in enumerate(v["grandes"]):
        L.nueva_seccion()
        bloques = "".join((f"<h4>{e(t)}</h4>" if t else "") + f"<p>{L(x)}</p>" for t, x in g["bloques"])
        seg = _seguimiento(g["seguimiento"], L) if g["seguimiento"] else ""
        clase = "nota-principal" if i == 0 else "nota-grande"
        h.append(f'<div class="{clase}" id="grande-{i + 1}"><p class="antetitulo">{e(g["categoria"])}</p>'
                 f'<h3 class="titular">{e(g["titular"])}</h3><p class="bajada">{L(g["bajada"])}</p>'
                 f'<div class="np-texto">{figura(g["imagen"])}<div class="cuerpo">{bloques}</div></div>'
                 f'<div class="np-lado">{seg}{fuentes_html(g["fuentes"])}</div></div>')
    if not v["grandes"]:
        h.append('<p class="vacio">Sin grandes noticias verificadas en esta edición.</p>')
    h.append("</section>")
    # C
    L.nueva_seccion()
    h.append('<section id="otras" class="sec"><h2 class="rotulo"><span>C</span> Otras noticias importantes</h2><div class="rejilla">')
    for n in v["otras"]:
        h.append(f'<div class="breve"><p class="antetitulo">{e(n["categoria"])}</p><h3>{e(n["titular"])}</h3>'
                 f'<p>{L(n["texto"])}</p>{fuentes_html(n["fuentes"])}</div>')
    h.append("</div>" + ("" if v["otras"] else '<p class="vacio">No hubo otras noticias que superaran el control editorial.</p>') + "</section>")
    # D
    L.nueva_seccion()
    c = v["conectado"]
    hechos = "".join(f"<li>{L(x)}</li>" for x in c["hechos"])
    esc = "".join(f"<li>{L(x)}</li>" for x in c["escenarios"])
    h.append(f'<section id="conectado" class="sec sec-conectado"><h2 class="rotulo"><span>D</span> El mundo conectado</h2>'
             f'<div class="ensayo"><h3>{e(c["titulo"])}</h3>'
             + (f'<div class="hechos"><p class="etq">Hechos comprobados</p><ul>{hechos}</ul></div>' if hechos else "")
             + (f'<p class="etq">Análisis</p>' if hechos else "") + "".join(f"<p>{L(x)}</p>" for x in c["analisis"])
             + (f'<div class="escenarios"><p class="etq">Escenarios posibles (no son pronósticos)</p><ul>{esc}</ul></div>' if esc else "")
             + "</div></section>")
    # E
    L.nueva_seccion()
    h.append('<section id="seguir" class="sec"><h2 class="rotulo"><span>E</span> Qué hay que seguir</h2><ol class="agenda">')
    for s in v["seguir"]:
        h.append(f'<li><p class="agenda-fecha">{e(s["fecha"] or "Sin fecha confirmada")}</p><div><h3>{e(s["evento"])}</h3>'
                 f'<p>{L(s["texto"])}</p>{fuentes_html(s["fuentes"])}</div></li>')
    h.append("</ol>" + ("" if v["seguir"] else '<p class="vacio">Sin acontecimientos confirmados para seguir.</p>') + "</section>")
    # F y G
    L.nueva_seccion()
    h.append('<div class="dos-columnas"><section id="washington" class="sec"><h2 class="rotulo"><span>F</span> Washington y alrededores</h2>')
    for n in v["dmv"]:
        h.append(f'<div class="local"><p class="antetitulo">{e(n["categoria"])}</p><h3>{e(n["titular"])}</h3><p>{L(n["texto"])}</p>{fuentes_html(n["fuentes"])}</div>')
    if not v["dmv"]:
        h.append('<p class="vacio">Sin noticias locales verificadas en las fuentes consultadas hoy.</p>')
    h.append('<div class="barrio"><h3>En el barrio · Friendship Heights, Tenleytown, Chevy Chase y NW</h3>')
    h.append("".join(f'<p><strong>{e(b["zona"])}:</strong> {L(b["texto"])}</p>{fuentes_html(b["fuentes"])}' for b in v["barrio"])
             or f'<p class="vacio">{AVISO_BARRIO}</p>')
    h.append("</div></section>")
    L.nueva_seccion()
    r = v["river"]
    h.append(f'<section id="river" class="sec sec-river"><h2 class="rotulo"><span>G</span> Rincón Millonario</h2><p class="river-resumen">{L(r["resumen"])}</p>')
    for n in r["items"]:
        estado = (n["estado"] or "").strip()
        h.append(f'<div class="local"><p class="antetitulo">{e(n["protagonista"])} <span class="estado estado-{e(estado.lower()[:5])}">{e(estado)}</span></p>'
                 f'<h3>{e(n["titular"])}</h3><p>{L(n["texto"])}</p>{fuentes_html(n["fuentes"])}</div>')
    if not r["items"]:
        h.append('<p class="vacio">Sin novedades verificadas sobre River Plate en las fuentes consultadas hoy.</p>')
    h.append("</section></div>")
    h.append(pie_edicion(v, base))
    h.append("</article></main>")
    h.append(f'<nav class="ediciones-nav" aria-label="Otras ediciones">{nav_ediciones}</nav>')
    h.append(pie(base))
    h.append(f'<aside id="definicion" class="definicion" role="dialog" aria-modal="false" aria-labelledby="def-titulo" hidden>'
             f'<button type="button" class="def-cerrar" aria-label="Cerrar definición">×</button><p class="def-cat"></p>'
             f'<h2 id="def-titulo"></h2><p class="def-texto"></p><a class="def-mas" href="{base}glosario/{f}.html">Ver el diccionario completo de esta edición</a></aside>')
    h.append(f'<script type="application/json" id="glosario-datos">{gl_json}</script>')
    h.append(f'<script src="{base}assets/js/app.js" defer></script></body></html>')
    return "\n".join(h)


def aviso_correcciones(v: dict) -> str:
    if not v["correcciones"]:
        return ""
    items = "".join(f"<li><strong>{e(c.get('elemento', ''))}</strong> ({e(c.get('fecha'))}): {e(c.get('descripcion'))}</li>"
                    for c in v["correcciones"])
    n = len(v["correcciones"])
    return (f'<aside class="fe-erratas" id="correcciones" role="note"><p class="etq">Fe de erratas · {n} '
            f'{"corrección" if n == 1 else "correcciones"} posteriores a la publicación</p><ul>{items}</ul>'
            f'<p class="nota">El texto original se conserva sin alterar; las correcciones prevalecen sobre él.</p></aside>')


def pie_edicion(v: dict, base: str) -> str:
    partes = [f'<a href="{base}glosario/{v["fecha"]}.html">Diccionario contextual de esta edición</a>',
              f'<a href="{base}lectura/{v["fecha"]}.html">Versión de lectura completa</a>',
              f'<a href="{base}data/ediciones/{v["fecha"]}.json">Datos de la edición (JSON)</a>']
    nota = []
    if v.get("publicado"):
        nota.append(f"Publicado: {e(v['publicado'])}.")
    if v.get("palabras"):
        nota.append(f"{e(v['palabras'])} palabras.")
    nota.append("Redacción automatizada a partir de fuentes periodísticas citadas, con control de calidad automático y sin revisión humana previa.")
    corr = ""
    avisos = "".join(f"<li>{e(a)}</li>" for a in v["avisos"])
    return (f'<footer class="pie-edicion"><p>{" · ".join(partes)}</p><p class="nota">{" ".join(nota)}</p>'
            + (f'<details open><summary>Correcciones</summary><ul>{corr}</ul></details>' if corr else "")
            + (f'<details><summary>Notas del control de calidad</summary><ul>{avisos}</ul></details>' if avisos else "")
            + (f'<p class="nota">{e(v["nota_sistema"])}</p>' if v.get("nota_sistema") else "")
            + "</footer>")


def pie(base: str) -> str:
    return (f'<footer class="pie"><p><strong>{SITIO}</strong> · Periódico digital personal, publicado cada día a las 08:00 '
            f'(hora de Washington). Textos generados automáticamente a partir de las fuentes enlazadas; las fotografías '
            f'son imágenes de archivo con licencia libre.</p><p><a href="{base}archivo/">Archivo de ediciones</a> · '
            f'<a href="{base}estado/">Estado del sistema</a> · <a href="https://github.com/leonbrujo/el-observador-global">Código fuente</a></p></footer>')


def lectura(v: dict, base: str, archivo_links: str) -> str:
    """Versión de una sola columna, HTML semántico, sin JavaScript (Immersive Reader / Read Aloud)."""
    f = v["fecha"]
    L = Enlazador(v["glosario"], f"{base}glosario/{f}.html")
    S = lambda letra, titulo: f"<h2>{letra}. {titulo}</h2>"
    h = [f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{SITIO} — {e(v['fecha_legible'])} — Lectura completa</title>
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="{base}assets/css/lectura.css">
</head>
<body>
<nav class="nav-lectura" aria-label="Navegación"><a href="{base}ediciones/{f}/">Versión editorial</a> · <a href="{base}glosario/{f}.html">Diccionario</a> · <a href="{base}archivo/">Archivo</a></nav>
<main>
<article>
<header><p class="marca">{SITIO}</p><h1>Edición del {e(v['fecha_legible'])}</h1>
<p class="meta">Edición N.º {e(v['numero'])}{f" · {e(v['lectura_min'])} minutos de lectura" if v.get('lectura_min') else ""}{f" · Publicada: {e(v['publicado'])}" if v.get('publicado') else ""}</p></header>"""]
    if v["correcciones"]:
        h.append(aviso_correcciones(v))
    L.nueva_seccion()
    h.append("<section>" + S("A", "El mundo hoy") + f"<p>{L(v['hoy']['resumen'])}</p>"
             + ("<ul>" + "".join(f"<li>{L(p)}</li>" for p in v["hoy"]["puntos"]) + "</ul>" if v["hoy"]["puntos"] else "") + "</section>")
    h.append("<section>" + S("B", "Las tres grandes noticias"))
    for i, g in enumerate(v["grandes"], 1):
        L.nueva_seccion()
        h.append(f'<section><h3>{i}. {e(g["titular"])}</h3><p><em>{e(g["categoria"])}</em></p><p><strong>{L(g["bajada"])}</strong></p>{figura(g["imagen"])}')
        for t, x in g["bloques"]:
            h.append((f"<h4>{e(t)}</h4>" if t else "") + f"<p>{L(x)}</p>")
        if g["seguimiento"]:
            s = g["seguimiento"]
            h.append("<h4>Seguimiento</h4>" + "".join(f"<p><strong>{t}:</strong> {L(s.get(k))}</p>" for k, t in [
                ("antes_sabiamos", "Lo que sabíamos"), ("novedad", "Qué ocurrió desde la última edición"),
                ("que_cambio", "Qué cambió"), ("incierto", "Qué sigue siendo incierto"), ("proximo_hito", "Próximo hito")] if s.get(k)))
        h.append(fuentes_html(g["fuentes"]) + "</section>")
    h.append("</section>")
    L.nueva_seccion()
    h.append("<section>" + S("C", "Otras noticias importantes") + "".join(
        f"<h3>{e(n['titular'])}</h3><p><em>{e(n['categoria'])}</em></p><p>{L(n['texto'])}</p>{fuentes_html(n['fuentes'])}" for n in v["otras"])
        + ("" if v["otras"] else "<p>No hubo otras noticias que superaran el control editorial.</p>") + "</section>")
    L.nueva_seccion()
    c = v["conectado"]
    h.append("<section>" + S("D", "El mundo conectado") + f"<h3>{e(c['titulo'])}</h3>"
             + (("<h4>Hechos comprobados</h4><ul>" + "".join(f"<li>{L(x)}</li>" for x in c["hechos"]) + "</ul><h4>Análisis</h4>") if c["hechos"] else "")
             + "".join(f"<p>{L(x)}</p>" for x in c["analisis"])
             + (("<h4>Escenarios posibles</h4><ul>" + "".join(f"<li>{L(x)}</li>" for x in c["escenarios"]) + "</ul>") if c["escenarios"] else "")
             + "</section>")
    L.nueva_seccion()
    h.append("<section>" + S("E", "Qué hay que seguir") + "".join(
        f"<h3>{e(s['evento'])}</h3><p><strong>Fecha:</strong> {e(s['fecha'] or 'Sin fecha confirmada')}</p><p>{L(s['texto'])}</p>{fuentes_html(s['fuentes'])}"
        for s in v["seguir"]) + ("" if v["seguir"] else "<p>Sin acontecimientos confirmados para seguir.</p>") + "</section>")
    L.nueva_seccion()
    h.append("<section>" + S("F", "Washington y alrededores") + "".join(
        f"<h3>{e(n['titular'])}</h3><p><em>{e(n['categoria'])}</em></p><p>{L(n['texto'])}</p>{fuentes_html(n['fuentes'])}" for n in v["dmv"])
        + ("" if v["dmv"] else "<p>Sin noticias locales verificadas en las fuentes consultadas hoy.</p>")
        + "<h3>En el barrio</h3>" + ("".join(f"<p><strong>{e(b['zona'])}:</strong> {L(b['texto'])}</p>{fuentes_html(b['fuentes'])}" for b in v["barrio"])
                                     or f"<p>{AVISO_BARRIO}</p>") + "</section>")
    L.nueva_seccion()
    r = v["river"]
    h.append("<section>" + S("G", "Rincón Millonario") + f"<p>{L(r['resumen'])}</p>" + "".join(
        f"<h3>{e(n['titular'])}</h3><p><em>{e(n['protagonista'])} · {e(n['estado'])}</em></p><p>{L(n['texto'])}</p>{fuentes_html(n['fuentes'])}"
        for n in r["items"]) + ("" if r["items"] else "<p>Sin novedades verificadas sobre River Plate en las fuentes consultadas hoy.</p>") + "</section>")
    h.append("<section><h2>Diccionario de esta edición</h2><dl>" + "".join(
        f'<dt><a href="{base}glosario/{f}.html#{g["id"]}">{e(g["termino"])}</a></dt><dd>{e(g["definicion"])}</dd>' for g in v["glosario"])
        + "</dl></section>")
    h.append(f"</article></main><footer><h2>Otras ediciones</h2><ul>{archivo_links}</ul></footer></body></html>")
    return "\n".join(h)


def glosario(v: dict, base: str) -> str:
    f = v["fecha"]
    cuerpo = "".join(f'<section id="{g["id"]}" class="termino"><h2>{e(g["termino"])}</h2>'
                     f'<p class="categoria">{e(g["categoria"])}</p><p>{e(g["definicion"])}</p></section>' for g in v["glosario"])
    return f"""{cabeza(f"Diccionario contextual — {v['fecha_legible']} — {SITIO}", base)}
<body class="pagina-simple">
{barra_superior(base, v)}
{cabecera(base)}
<main id="contenido" class="simple"><article>
<h1>Diccionario contextual</h1>
<p class="meta">Términos explicados en la edición del {e(v['fecha_legible'])}. <a href="{base}ediciones/{f}/">Volver a la edición</a> · <a href="{base}lectura/{f}.html">Lectura completa</a></p>
{cuerpo or "<p>Esta edición no tiene términos en su diccionario.</p>"}
</article></main>
{pie(base)}
<script src="{base}assets/js/app.js" defer></script></body></html>"""


def archivo(vistas: List[dict], base: str) -> str:
    filas = []
    for v in vistas:
        tits = "".join(f"<li>{e(g['titular'])}</li>" for g in v["grandes"])
        filas.append(f'<li class="ed" data-fecha="{v["fecha"]}"><p class="ed-fecha"><a href="{base}ediciones/{v["fecha"]}/">{e(v["fecha_legible"])}</a> '
                     f'<span>Edición N.º {e(v["numero"])}</span></p><ul class="ed-tits">{tits}</ul>'
                     f'<p class="ed-links"><a href="{base}ediciones/{v["fecha"]}/">Edición</a> · <a href="{base}lectura/{v["fecha"]}.html">Lectura completa</a> · '
                     f'<a href="{base}glosario/{v["fecha"]}.html">Diccionario</a> · <a href="{base}data/ediciones/{v["fecha"]}.json">JSON</a></p></li>')
    return f"""{cabeza(f"Archivo — {SITIO}", base)}
<body class="pagina-simple">
{barra_superior(base, None)}
{cabecera(base)}
<main id="contenido" class="simple"><article>
<h1>Archivo de ediciones</h1>
<form class="buscador" role="search" onsubmit="return false">
  <label>Ir a una fecha <input type="date" id="buscar-fecha" min="{vistas[-1]['fecha'] if vistas else ''}" max="{vistas[0]['fecha'] if vistas else ''}"></label>
  <label>Buscar noticias por palabra clave <input type="search" id="buscar-texto" placeholder="p. ej. Fed, Ormuz, Milei, Metro"></label>
</form>
<p id="buscar-estado" class="meta" aria-live="polite">{len(vistas)} ediciones publicadas.</p>
<ol id="resultados" class="resultados" hidden></ol>
<ol class="lista-ediciones" id="lista-ediciones">{"".join(filas)}</ol>
</article></main>
{pie(base)}
<script src="{base}assets/js/app.js" defer></script></body></html>"""


def estado(est: dict, indice: dict, base: str) -> str:
    hist = list(reversed(est.get("historial", [])))[:40]
    filas = "".join(f"<tr><td>{e(h.get('momento'))}</td><td>{e(h.get('fecha_edicion'))}</td><td class='r-{e(h.get('resultado'))}'>{e(h.get('resultado'))}</td>"
                    f"<td>{e(h.get('detalle'))}{' · RSS: ' + str(h['rss'].get('noticias')) + ' noticias, ' + str(len(h['rss'].get('fuentes_caidas', []))) + ' fuentes caídas' if h.get('rss') else ''}</td></tr>"
                    for h in hist)
    return f"""{cabeza(f"Estado del sistema — {SITIO}", base)}
<body class="pagina-simple">
{barra_superior(base, None)}
{cabecera(base)}
<main id="contenido" class="simple"><article>
<h1>Estado del sistema</h1>
<p>Última edición publicada: <strong>{e(indice.get('ultima_edicion') or '—')}</strong> · Total de ediciones: {e(indice.get('total_ediciones', 0))}.</p>
<p>Última ejecución del generador: {e(est.get('ultima_ejecucion') or '—')} ({e(est.get('ultimo_resultado') or '—')}).</p>
<p class="meta">El generador se ejecuta automáticamente en GitHub Actions cada 30 minutos; empieza a redactar a las 07:15 (Nueva York) y publica en cuanto la edición supera el control de calidad. Si una ejecución falla, la siguiente vuelve a intentarlo (máximo 6 intentos por día para proteger la cuota gratuita). La última edición válida nunca se borra.</p>
<div class="tabla"><table><thead><tr><th>Momento (NY)</th><th>Edición</th><th>Resultado</th><th>Detalle</th></tr></thead><tbody>{filas or '<tr><td colspan="4">Sin registros todavía.</td></tr>'}</tbody></table></div>
</article></main>
{pie(base)}
<script src="{base}assets/js/app.js" defer></script></body></html>"""


def redireccion(destino: str) -> str:
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={e(destino)}">'
            f'<link rel="canonical" href="{e(destino)}"><title>Redirigiendo…</title></head><body><p><a href="{e(destino)}">Continuar</a></p></body></html>')
