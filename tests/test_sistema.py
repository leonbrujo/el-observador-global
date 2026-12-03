"""Pruebas sin red: generador completo con Gemini y RSS simulados, control de calidad y construcción del sitio."""
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

P = ("La negociación avanzó durante la jornada con reuniones técnicas y contactos entre delegaciones, "
     "y los analistas consideran que el resultado condicionará la agenda económica y diplomática de las próximas semanas.")


def lote_falso():
    base = [
        ("BBC News (World)", "internacional", "Ukraine and Russia resume talks in Geneva", "Ukraine and Russia delegations met in Geneva with Zelensky envoys; 40 prisoners exchanged."),
        ("The Guardian (World)", "internacional", "Geneva talks: Ukraine, Russia agree prisoner swap", "Zelensky said Ukraine and Russia exchanged 40 prisoners in Geneva."),
        ("El País (Economía)", "economia", "La Reserva Federal mantiene los tipos", "La Reserva Federal de Powell mantiene los tipos de interés en Washington."),
        ("NPR (Economy)", "economia", "Federal Reserve holds rates steady", "Powell said the Federal Reserve will hold rates."),
        ("DW (Español)", "internacional", "China y la Unión Europea discuten aranceles", "Pekín y Bruselas negocian aranceles sobre vehículos eléctricos de China."),
        ("Al Jazeera English", "internacional", "China and EU tariff talks in Brussels", "China and the European Union met in Brussels over tariffs."),
        ("La Nación (Argentina)", "argentina", "Milei presenta el Presupuesto", "Milei y Caputo presentan el Presupuesto en Buenos Aires."),
        ("WTOP (Local)", "dmv", "Metro adds Red Line service", "Metro said Red Line trains will run more often in Washington."),
        ("Forest Hills Connection (Upper NW)", "barrio", "Tenleytown library hours change", "The Tenleytown library on Wisconsin Avenue changes hours."),
        ("Olé (River Plate)", "river", "River Plate vence a Boca", "River Plate ganó en el Monumental con gol de Colidio."),
    ]
    lote = []
    for i in range(70):
        f, c, t, r = base[i % len(base)]
        lote.append({"id": f"F{i + 1:03d}", "fuente": f, "categoria": c, "idioma": "es", "publicado": f"{FECHA}T10:00:00+00:00",
                     "titulo": t, "resumen": r, "url": f"https://example.org/n{i}", "texto_publico": r})
    return lote


def edicion_falsa():
    largo = lambda: P
    grande = lambda tit, f: {"categoria": "Geopolítica", "antetitulo": "Diplomacia", "titular": tit, "bajada": P,
                             **{k: largo() for k in ["que_paso", "por_que", "antecedentes", "actores", "importancia", "consecuencias", "que_observar"]},
                             "seguimiento": {"proceso_id": "proceso-x", "es_continuacion": False, "antes_sabiamos": "", "novedad": P,
                                             "que_cambio": P, "incierto": P, "proximo_hito": P},
                             "imagen_wikipedia": "Geneva", "fuentes": f}
    ed = {
        "el_mundo_hoy": {"resumen_ejecutivo": " ".join([P] * 3), "puntos_clave": ["Ukraine y Russia negocian en Geneva."]},
        "tres_grandes_noticias": [
            grande("Ukraine y Russia pactan un canje en Geneva con apoyo de Zelensky", ["F001", "F002"]),
            grande("La Federal Reserve de Powell mantiene los tipos", ["F003", "F004"]),
            grande("China y la European Union discuten aranceles en Brussels", ["F005", "F006"]),
        ],
        "otras_noticias": [{"categoria": "Argentina", "titular": "Milei presenta el Presupuesto", "explicacion": "Milei y Caputo presentaron el Presupuesto. " + P, "proceso_id": "", "fuentes": ["F007"]}],
        "el_mundo_conectado": {"titulo": "Energía, tasas y diplomacia", "hechos": ["La Federal Reserve mantuvo los tipos."], "analisis": [P, P, P, P], "escenarios": [P]},
        "que_hay_que_seguir": [{"fecha": "Sin fecha confirmada", "evento": "Nueva ronda en Geneva", "relevancia": P, "fuentes": ["F001"]}],
        "washington_y_alrededores": {"noticias_dmv": [{"tema": "Transporte", "titular": "Metro refuerza la Red Line", "resumen": "Metro aumentará la frecuencia de la Red Line.", "fuentes": ["F008"]}],
                                     "en_el_barrio": [{"zona": "Tenleytown", "detalle": "La biblioteca de Tenleytown cambia su horario.", "fuentes": ["F009"]}]},
        "rincon_millonario": {"resumen": "River ganó el clásico.", "items": [{"protagonista": "River Plate", "estado": "Confirmado", "titular": "River vence a Boca en el Monumental", "detalle": "Gol de Colidio en el Monumental.", "fuentes": ["F010"]}]},
        "diccionario_contextual": [{"termino": t, "categoria": "Institución", "definicion": P} for t in
                                   ["Federal Reserve", "Geneva", "Presupuesto", "Metro", "Red Line", "European Union", "aranceles", "Tenleytown", "Monumental", "Inexistente"]],
    }
    return ed


# Datos de prueba totalmente sintéticos: una fecha ficticia que no coincide con ninguna edición real y un
# directorio de datos vacío creado en cada prueba. Las pruebas nunca leen ni escriben data/ de producción,
# de modo que publicar una edición real no puede alterar su resultado.
FECHA = "2031-01-15"                       # miércoles, horario estándar (EST)
ANTERIOR = "2031-01-14"
AHORA = f"{FECHA}T07:40:00-05:00"
EXCLUIR = shutil.ignore_patterns(".git", "_site", "__pycache__", "tests", "data", "respaldo", ".pytest_cache")


def huella(directorio: Path) -> dict:
    return {str(p.relative_to(directorio)): p.stat().st_mtime_ns for p in directorio.rglob("*") if p.is_file()}


@pytest.fixture(autouse=True)
def produccion_intacta():
    """Garantía: ninguna prueba modifica los datos reales del repositorio."""
    antes = huella(RAIZ / "data")
    yield
    assert huella(RAIZ / "data") == antes, "una prueba modificó data/ de producción"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    destino = tmp_path / "repo"
    shutil.copytree(RAIZ, destino, ignore=EXCLUIR)
    datos = destino / "data"
    (datos / "ediciones").mkdir(parents=True)
    (datos / "correcciones.json").write_text('{"correcciones": []}\n')
    monkeypatch.chdir(destino)
    monkeypatch.setenv("OBSERVADOR_DATA_DIR", str(datos))
    monkeypatch.setenv("OBSERVADOR_AHORA", AHORA)
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    for m in [m for m in sys.modules if m.startswith("observador") or m in ("generar_edicion", "construir_sitio")]:
        del sys.modules[m]
    sys.path.insert(0, str(destino))
    yield destino
    sys.path.remove(str(destino))
    for m in [m for m in sys.modules if m.startswith("observador") or m in ("generar_edicion", "construir_sitio")]:
        del sys.modules[m]


BLOQUE_DE = {"tres_grandes_noticias": "grandes", "otras_noticias": "otras", "washington_y_alrededores": "local", "el_mundo_hoy": "sintesis"}


def preparar(monkeypatch, respuestas, problemas_verif=None, fallar=None):
    """respuestas: lista de ediciones completas; la llamada n-ésima a un bloque usa respuestas[n] (o la última).
    fallar: conjunto de bloques cuya primera llamada lanza un error (p. ej. cuota)."""
    problemas_verif = list(problemas_verif or [])
    fallar = set(fallar or [])
    import generar_edicion as g
    from observador import imagenes, motor_gemini, rss
    monkeypatch.setattr(rss, "recopilar", lambda ahora: (lote_falso(), {"ok": ["x"], "fallidas": [], "vacias": []}))
    monkeypatch.setattr(imagenes, "imagen_para", lambda t: {"url": "https://upload.wikimedia.org/x.jpg", "descripcion": "Palais des Nations, Geneva",
                                                           "autor": "Autor", "licencia": "CC BY-SA 4.0", "licencia_url": "https://creativecommons.org/licenses/by-sa/4.0",
                                                           "archivo_url": "https://commons.wikimedia.org/wiki/File:X.jpg", "es_archivo": True})
    llamadas = []

    class Falso:
        def __init__(self, *a, **k):
            self.registro = []

        def generar(self, mensajes, esquema=None, ligero=False):
            props = esquema["properties"]
            if "problemas" in props:
                llamadas.append(("verificar", mensajes))
                return {"problemas": problemas_verif.pop(0) if problemas_verif else []}
            if "terminos" in props:
                llamadas.append(("diccionario", mensajes))
                return {"terminos": edicion_falsa()["diccionario_contextual"] + [{"termino": "Zelensky", "categoria": "Persona", "definicion": P}]}
            bloque = next(BLOQUE_DE[k] for k in props if k in BLOQUE_DE)
            if bloque in fallar:
                fallar.discard(bloque)
                raise RuntimeError("503 UNAVAILABLE simulado")
            n = sum(1 for b, _ in llamadas if b == bloque)
            llamadas.append((bloque, mensajes))
            ed = copy.deepcopy(respuestas[min(n, len(respuestas) - 1)])
            r = {k: ed[k] for k in props}
            r["_modelo"], r["_texto_crudo"] = "gemini-falso", json.dumps(r)
            return r
    monkeypatch.setattr(motor_gemini, "MotorGemini", Falso)
    return g, llamadas


def de(llamadas, bloque):
    return [m for b, m in llamadas if b == bloque]


def test_publica_edicion_valida_y_construye_sitio(repo, monkeypatch):
    g, llamadas = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    # Día anterior: primera edición del archivo sintético.
    monkeypatch.setenv("OBSERVADOR_AHORA", f"{ANTERIOR}T07:40:00-05:00")
    assert g.main() == 0
    monkeypatch.setenv("OBSERVADOR_AHORA", AHORA)
    llamadas.clear()
    assert g.main() == 0
    assert [b for b, _ in llamadas].count("grandes") == 1 and len(llamadas) <= 8
    ed = json.loads((repo / f"data/ediciones/{FECHA}.json").read_text())
    assert ed["numero_edicion"] == 2 and ed["version_esquema"] == 2
    assert ed["tres_grandes_noticias"][0]["fuentes"][0]["url"].startswith("https://example.org/")
    assert ed["tres_grandes_noticias"][0]["imagen"]["licencia"] == "CC BY-SA 4.0"
    assert "Inexistente" not in [d["termino"] for d in ed["diccionario_contextual"]]
    indice = json.loads((repo / "data/indice_ediciones.json").read_text())
    assert indice["ultima_edicion"] == FECHA and indice["total_ediciones"] == 2
    assert "proceso-x" in json.loads((repo / "data/seguimiento.json").read_text())["procesos"]
    assert json.loads((repo / "data/estado_sistema.json").read_text())["ultimo_resultado"] == "publicada"
    # Segunda ejecución el mismo día: no duplica ni sobrescribe.
    antes = (repo / f"data/ediciones/{FECHA}.json").read_text()
    n_llamadas = len(llamadas)
    assert g.main() == 0 and len(llamadas) == n_llamadas
    assert (repo / f"data/ediciones/{FECHA}.json").read_text() == antes
    # Construcción y verificación de todas las versiones, con una fe de erratas sobre la edición anterior.
    (repo / "data/correcciones.json").write_text(json.dumps({"correcciones": [
        {"edicion": ANTERIOR, "fecha": FECHA, "elemento": "Gran noticia 1", "descripcion": "Corrección de prueba visible."}]}))
    r = subprocess.run([sys.executable, "construir_sitio.py", "_site"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    lectura = (repo / f"_site/lectura/{FECHA}.html").read_text()
    assert "<script" not in lectura and "G. Rincón Millonario" in lectura and f"glosario/{FECHA}.html#t-federal-reserve" in lectura
    assert (repo / f"_site/ediciones/{ANTERIOR}/index.html").exists()
    assert "Corrección de prueba visible." in (repo / f"_site/ediciones/{ANTERIOR}/index.html").read_text()


def test_cifra_sin_respaldo_en_gran_noticia_se_corrige(repo, monkeypatch):
    mala = edicion_falsa()
    mala["tres_grandes_noticias"][1]["que_paso"] = "La Federal Reserve de Powell anunció un recorte de 4.700 millones. " + P
    g, llamadas = preparar(monkeypatch, [mala, edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    assert len(de(llamadas, "grandes")) == 2 and "4700" in de(llamadas, "grandes")[1][-1]["text"]
    assert len(de(llamadas, "otras")) == 1 and len(de(llamadas, "local")) == 1  # los demás bloques no se repiten


def test_elemento_secundario_se_retira_sin_regenerar(repo, monkeypatch):
    mala = edicion_falsa()
    mala["otras_noticias"][0]["explicacion"] = "Milei anunció un recorte de 4.700 millones. " + P
    mala["washington_y_alrededores"]["en_el_barrio"] = [{"zona": "Chevy Chase", "detalle": "Robo en Chevy Chase.", "fuentes": ["F001"]}]
    g, llamadas = preparar(monkeypatch, [mala])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    ed = json.loads((repo / f"data/ediciones/{FECHA}.json").read_text())
    assert ed["otras_noticias"] == [] and ed["washington_y_alrededores"]["en_el_barrio"] == []
    assert len(ed["control_calidad"]["elementos_retirados"]) == 2
    assert len(de(llamadas, "otras")) == 1 and len(de(llamadas, "local")) == 1


def test_gran_noticia_irrecuperable_se_retira_y_se_publica_con_dos(repo, monkeypatch):
    mala = edicion_falsa()
    mala["tres_grandes_noticias"][1]["fuentes"] = ["F007"]  # Milei no respalda una noticia sobre la Fed
    g, llamadas = preparar(monkeypatch, [mala])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    ed = json.loads((repo / f"data/ediciones/{FECHA}.json").read_text())
    assert len(ed["tres_grandes_noticias"]) == 2
    assert len(de(llamadas, "grandes")) == 1 + g.CORRECCIONES_POR_BLOQUE_DIA


def test_reanuda_desde_el_bloque_que_fallo(repo, monkeypatch):
    g, llamadas = preparar(monkeypatch, [edicion_falsa()], fallar={"sintesis"})
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1  # falla la síntesis (sobrecarga simulada)
    prog = json.loads((repo / f"data/borradores/{FECHA}/progreso.json").read_text())
    assert {b: v["estado"] for b, v in prog["bloques"].items() if v["estado"] == "aprobado"} == {"grandes": "aprobado", "otras": "aprobado", "local": "aprobado"}
    antes = len(llamadas)
    assert g.main() == 0  # segunda ejecución: sólo redacta la síntesis
    nuevas = [b for b, _ in llamadas[antes:]]
    assert "grandes" not in nuevas and "otras" not in nuevas and "local" not in nuevas and "sintesis" in nuevas
    assert not (repo / f"data/borradores/{FECHA}").exists()
    assert (repo / f"data/ediciones/{FECHA}.json").exists()


def test_presupuesto_de_llamadas(repo, monkeypatch):
    mala = edicion_falsa()
    for n in mala["tres_grandes_noticias"]:
        n["fuentes"] = ["F007"]
    g, llamadas = preparar(monkeypatch, [mala])
    monkeypatch.setattr(g, "LLAMADAS_POR_DIA", 3)
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1
    assert len(llamadas) <= 3
    assert g.main() == 0 and len(llamadas) <= 3  # día agotado: no se llama más a Gemini


def test_edicion_breve_rechazada(repo, monkeypatch):
    corta = edicion_falsa()
    for n in corta["tres_grandes_noticias"]:
        for k in ["que_paso", "por_que", "antecedentes", "actores", "importancia", "consecuencias", "que_observar"]:
            n[k] = "Ukraine y Russia en Geneva con Zelensky, reunión breve hoy sin más detalles por ahora."
    g, _ = preparar(monkeypatch, [corta])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1
    assert not (repo / f"data/ediciones/{FECHA}.json").exists()


def test_ventana_horaria(repo, monkeypatch):
    monkeypatch.setenv("OBSERVADOR_AHORA", f"{FECHA}T06:50:00-05:00")
    g, llamadas = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0 and not llamadas
    monkeypatch.setenv("OBSERVADOR_AHORA", "2031-07-02T11:20:00+00:00")  # 07:20 EDT, horario de verano
    assert g.main() == 0 and de(llamadas, "grandes")


def test_sin_clave_falla_de_forma_visible(repo, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    g, _ = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1


def test_verificador_obliga_a_corregir_gran_noticia(repo, monkeypatch):
    problema = [{"elemento": "tres_grandes_noticias[0]", "afirmacion": "Kiev y Cherníhiv", "problema": "la fuente dice Kiev y Járkov", "gravedad": "contradicha"}]
    g, llamadas = preparar(monkeypatch, [edicion_falsa()], [problema, []])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    assert len(de(llamadas, "grandes")) == 2 and "Járkov" in de(llamadas, "grandes")[1][-1]["text"]
