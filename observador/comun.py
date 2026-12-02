"""Utilidades compartidas: rutas, fechas, registro y escritura segura."""
import json
import logging
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("OBSERVADOR_DATA_DIR") or (BASE_DIR / "data"))  # ensayos: copia aislada
EDICIONES_DIR = DATA_DIR / "ediciones"
INDICE_PATH = DATA_DIR / "indice_ediciones.json"
SEGUIMIENTO_PATH = DATA_DIR / "seguimiento.json"
ESTADO_PATH = DATA_DIR / "estado_sistema.json"
CORRECCIONES_PATH = DATA_DIR / "correcciones.json"
CONFIG_RSS_PATH = BASE_DIR / "config" / "fuentes_rss.json"

TZ_NY = ZoneInfo("America/New_York")

DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
            "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

FECHA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout)])
log = logging.getLogger("observador")


def ahora_ny() -> datetime:
    forzada = os.getenv("OBSERVADOR_AHORA")  # sólo para pruebas
    if forzada:
        return datetime.fromisoformat(forzada).astimezone(TZ_NY)
    return datetime.now(TZ_NY)


def fecha_legible(fecha: str) -> str:
    d = datetime.strptime(fecha, "%Y-%m-%d")
    return f"{DIAS_ES[d.weekday()].capitalize()}, {d.day} de {MESES_ES[d.month - 1]} de {d.year}"


def leer_json(path: Path, defecto=None):
    if not path.exists():
        return defecto
    return json.loads(path.read_text(encoding="utf-8"))


def escribir_json(path: Path, data) -> None:
    """Escritura atómica: nunca deja un JSON a medio escribir."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def gh_anotar(nivel: str, mensaje: str) -> None:
    """Anotación visible en la interfaz de GitHub Actions (error/warning/notice)."""
    if os.getenv("GITHUB_ACTIONS"):
        print(f"::{nivel}::{mensaje.replace(chr(10), ' ')}")


def contar_palabras(obj, excluir=("fuentes", "fuente", "imagen", "diccionario_contextual",
                                  "estado_sistema", "control_calidad", "seguimiento_meta")) -> int:
    if isinstance(obj, str):
        return len(obj.split())
    if isinstance(obj, dict):
        return sum(contar_palabras(v, excluir) for k, v in obj.items() if k not in excluir)
    if isinstance(obj, list):
        return sum(contar_palabras(x, excluir) for x in obj)
    return 0
