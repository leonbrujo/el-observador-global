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
        lote.append({"id": f"F{i + 1:03d}", "fuente": f, "categoria": c, "idioma": "es", "publicado": "2026-12-03T10:00:00+00:00",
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


@pytest.fixture
def repo(tmp_path, monkeypatch):
    destino = tmp_path / "repo"
    shutil.copytree(RAIZ, destino, ignore=shutil.ignore_patterns(".git", "_site", "__pycache__", "tests"))
    monkeypatch.chdir(destino)
    monkeypatch.setenv("OBSERVADOR_AHORA", "2026-12-03T07:40:00-05:00")
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    for m in [m for m in sys.modules if m.startswith("observador") or m == "generar_edicion"]:
        del sys.modules[m]
    sys.path.insert(0, str(destino))
    yield destino
    sys.path.remove(str(destino))
    for m in [m for m in sys.modules if m.startswith("observador") or m == "generar_edicion"]:
        del sys.modules[m]


def preparar(monkeypatch, respuestas, problemas_verif=None):
    problemas_verif = list(problemas_verif or [])
    import generar_edicion as g
    from observador import imagenes, motor_gemini, rss
    monkeypatch.setattr(rss, "recopilar", lambda ahora: (lote_falso(), {"ok": ["x"], "fallidas": [], "vacias": []}))
    monkeypatch.setattr(imagenes, "imagen_para", lambda t: {"url": "https://upload.wikimedia.org/x.jpg", "descripcion": "Palais des Nations, Geneva",
                                                           "autor": "Autor", "licencia": "CC BY-SA 4.0", "licencia_url": "https://creativecommons.org/licenses/by-sa/4.0",
                                                           "archivo_url": "https://commons.wikimedia.org/wiki/File:X.jpg", "es_archivo": True})
    llamadas, verif = [], []

    class Falso:
        def __init__(self, *a, **k):
            self.registro = []

        def generar(self, mensajes, esquema=None, ligero=False):
            if esquema is not None:
                if "problemas" in esquema["properties"]:
                    verif.append(mensajes)
                    return {"problemas": problemas_verif.pop(0) if problemas_verif else []}
                return {"terminos": [{"termino": "Zelensky", "categoria": "Persona", "definicion": P}]}
            llamadas.append(mensajes)
            r = copy.deepcopy(respuestas[min(len(llamadas) - 1, len(respuestas) - 1)])
            r["_modelo"], r["_texto_crudo"] = "gemini-falso", json.dumps(r)
            return r
    monkeypatch.setattr(motor_gemini, "MotorGemini", Falso)
    return g, llamadas


def test_publica_edicion_valida_y_construye_sitio(repo, monkeypatch):
    previas = json.loads((repo / "data/indice_ediciones.json").read_text())["total_ediciones"]
    g, llamadas = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    ed = json.loads((repo / "data/ediciones/2026-12-03.json").read_text())
    assert ed["numero_edicion"] == previas + 1 and ed["version_esquema"] == 2
    assert ed["tres_grandes_noticias"][0]["fuentes"][0]["url"].startswith("https://example.org/")
    assert ed["tres_grandes_noticias"][0]["imagen"]["licencia"] == "CC BY-SA 4.0"
    assert "Inexistente" not in [d["termino"] for d in ed["diccionario_contextual"]]
    indice = json.loads((repo / "data/indice_ediciones.json").read_text())
    assert indice["ultima_edicion"] == "2026-12-03" and indice["total_ediciones"] == previas + 1
    assert "proceso-x" in json.loads((repo / "data/seguimiento.json").read_text())["procesos"]
    assert json.loads((repo / "data/estado_sistema.json").read_text())["ultimo_resultado"] == "publicada"
    # Segunda ejecución el mismo día: no duplica ni sobrescribe.
    antes = (repo / "data/ediciones/2026-12-03.json").read_text()
    assert g.main() == 0 and len(llamadas) == 1
    assert (repo / "data/ediciones/2026-12-03.json").read_text() == antes
    # Construcción y verificación de todas las versiones.
    r = subprocess.run([sys.executable, "construir_sitio.py", "_site"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    lectura = (repo / "_site/lectura/2026-12-03.html").read_text()
    assert "<script" not in lectura and "G. Rincón Millonario" in lectura and "glosario/2026-12-03.html#t-federal-reserve" in lectura
    assert (repo / "_site/ediciones/2026-11-30/index.html").exists()


def test_corrige_cifras_sin_respaldo(repo, monkeypatch):
    mala = edicion_falsa()
    mala["otras_noticias"][0]["explicacion"] = "Milei anunció un recorte de 4.700 millones. " + P
    g, llamadas = preparar(monkeypatch, [mala, edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    assert len(llamadas) == 2 and "4700" in llamadas[1][-1]["text"]


def test_retira_elemento_secundario_inventado(repo, monkeypatch):
    mala = edicion_falsa()
    mala["washington_y_alrededores"]["en_el_barrio"] = [{"zona": "Chevy Chase", "detalle": "Robo en Chevy Chase.", "fuentes": ["F001"]}]
    g, llamadas = preparar(monkeypatch, [mala])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    ed = json.loads((repo / "data/ediciones/2026-12-03.json").read_text())
    assert ed["washington_y_alrededores"]["en_el_barrio"] == []
    assert ed["control_calidad"]["elementos_retirados"]


def test_no_publica_si_gran_noticia_no_coincide_con_fuente(repo, monkeypatch):
    mala = edicion_falsa()
    mala["tres_grandes_noticias"][1]["fuentes"] = ["F007"]  # Milei no respalda una noticia sobre la Fed
    g, _ = preparar(monkeypatch, [mala])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1
    assert not (repo / "data/ediciones/2026-12-03.json").exists()
    assert json.loads((repo / "data/estado_sistema.json").read_text())["ultimo_resultado"] == "error"


def test_edicion_breve_rechazada(repo, monkeypatch):
    corta = edicion_falsa()
    for n in corta["tres_grandes_noticias"]:
        for k in ["que_paso", "por_que", "antecedentes", "actores", "importancia", "consecuencias", "que_observar"]:
            n[k] = "Ukraine y Russia en Geneva con Zelensky, reunión breve hoy sin más detalles por ahora."
    g, _ = preparar(monkeypatch, [corta])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1


def test_ventana_horaria(repo, monkeypatch):
    monkeypatch.setenv("OBSERVADOR_AHORA", "2026-12-03T06:50:00-05:00")
    g, llamadas = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0 and not llamadas
    # Horario de verano: 07:20 EDT del 1 de julio también está dentro de la ventana.
    monkeypatch.setenv("OBSERVADOR_AHORA", "2026-07-01T11:20:00+00:00")
    assert g.main() == 0 and len(llamadas) == 1


def test_sin_clave_falla_de_forma_visible(repo, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    g, _ = preparar(monkeypatch, [edicion_falsa()])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1


def test_verificador_obliga_a_corregir_gran_noticia(repo, monkeypatch):
    problema = [{"elemento": "tres_grandes_noticias[0]", "afirmacion": "Kiev y Cherníhiv", "problema": "la fuente dice Kiev y Járkov", "gravedad": "contradicha"}]
    g, llamadas = preparar(monkeypatch, [edicion_falsa(), edicion_falsa()], [problema, []])
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 0
    assert len(llamadas) == 2 and "Járkov" in llamadas[1][-1]["text"]


def test_verificador_persistente_impide_publicar(repo, monkeypatch):
    problema = [{"elemento": "tres_grandes_noticias[1]", "afirmacion": "x", "problema": "contradicha", "gravedad": "contradicha"}]
    g, _ = preparar(monkeypatch, [edicion_falsa()], [problema] * 10)
    sys.argv = ["generar_edicion.py", "--programado"]
    assert g.main() == 1
    assert not (repo / "data/ediciones/2026-12-03.json").exists()
