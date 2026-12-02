"""Motor editorial Gemini (nivel gratuito) con rotación de modelos y conversación de corrección."""
import json
import os
import re
import time
from typing import Dict, List, Optional

from google import genai
from google.genai import types

from .comun import log

PREFERIDOS = ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-flash-latest", "gemini-3.5-flash-lite",
              "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
EXCLUIR = ("image", "tts", "audio", "live", "embedding", "vision", "thinking-exp", "computer", "robotics", "native")


class CuotaAgotada(Exception):
    pass


def _version(nombre: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", nombre)
    return float(m.group(1)) if m else 0.0


def modelos_disponibles(client) -> List[str]:
    """Combina la variable GEMINI_MODELS (prioritaria) con los modelos que la API declara disponibles."""
    configurados = [m.strip() for m in os.getenv("GEMINI_MODELS", "").split(",") if m.strip()]
    disponibles: List[str] = []
    try:
        for m in client.models.list():
            nombre = m.name.split("/")[-1]
            acciones = getattr(m, "supported_actions", None) or []
            if "generateContent" in acciones and "flash" in nombre and not any(x in nombre for x in EXCLUIR):
                disponibles.append(nombre)
        log.info("Modelos Gemini disponibles para la clave: %s", ", ".join(sorted(disponibles)) or "(lista vacía)")
    except Exception as exc:
        log.warning("No se pudo listar modelos (%s); se usarán los configurados.", exc)
    orden = configurados + [p for p in PREFERIDOS if not disponibles or p in disponibles]
    # Añadir el resto de 'flash' estables, más nuevos primero; 'lite' al final.
    extra = sorted([d for d in disponibles if "preview" not in d and "exp" not in d],
                   key=lambda n: ("lite" in n, -_version(n)))
    vistos, final = set(), []
    for m in orden + extra:
        if m not in vistos:
            vistos.add(m)
            final.append(m)
    return final


class MotorGemini:
    def __init__(self, api_key: str, esquema: dict):
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=300_000))
        self.esquema = esquema
        self.modelos = modelos_disponibles(self.client)
        self.agotados: set = set()
        self.registro: List[Dict] = []  # se publica en estado_sistema.json

    def _config(self):
        return types.GenerateContentConfig(temperature=0.3, response_mime_type="application/json",
                                           response_json_schema=self.esquema, max_output_tokens=32768)

    def generar(self, mensajes: List[Dict]) -> Optional[Dict]:
        """mensajes: [{'role': 'user'|'model', 'text': str}]. Devuelve dict o lanza si todo falla."""
        contenidos = [types.Content(role=m["role"], parts=[types.Part(text=m["text"])]) for m in mensajes]
        ultimo = None
        for modelo in self.modelos:
            if modelo in self.agotados:
                continue
            for intento in range(1, 4):
                t0 = time.time()
                try:
                    log.info("Redacción con '%s' (intento %d/3)…", modelo, intento)
                    resp = self.client.models.generate_content(model=modelo, contents=contenidos, config=self._config())
                    texto = (resp.text or "").strip()
                    if texto.startswith("```"):
                        texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto, flags=re.S)
                    data = json.loads(texto)
                    uso = getattr(resp, "usage_metadata", None)
                    self.registro.append({"modelo": modelo, "resultado": "ok", "segundos": round(time.time() - t0),
                                          "tokens_entrada": getattr(uso, "prompt_token_count", None),
                                          "tokens_salida": getattr(uso, "candidates_token_count", None)})
                    data["_modelo"] = modelo
                    data["_texto_crudo"] = texto
                    return data
                except json.JSONDecodeError as exc:
                    ultimo = exc
                    self.registro.append({"modelo": modelo, "resultado": "json_invalido", "detalle": str(exc)[:120]})
                    log.warning("JSON inválido de '%s': %s", modelo, exc)
                except Exception as exc:
                    ultimo = exc
                    msg = str(exc)
                    if "RESOURCE_EXHAUSTED" in msg or "429" in msg[:20] or "quota" in msg.lower():
                        self.agotados.add(modelo)
                        self.registro.append({"modelo": modelo, "resultado": "cuota_agotada", "detalle": msg[:200]})
                        log.warning("Cuota agotada o límite de ritmo en '%s'; se prueba el siguiente modelo.", modelo)
                        break
                    if "NOT_FOUND" in msg or "404" in msg[:20] or "not supported" in msg.lower() or "INVALID_ARGUMENT" in msg:
                        self.agotados.add(modelo)
                        self.registro.append({"modelo": modelo, "resultado": "no_disponible", "detalle": msg[:200]})
                        log.warning("Modelo '%s' no disponible: %s", modelo, msg[:200])
                        break
                    self.registro.append({"modelo": modelo, "resultado": "error_temporal", "detalle": msg[:200]})
                    log.warning("Error temporal con '%s': %s", modelo, msg[:300])
                time.sleep(min(60, 5 * 2 ** intento))
        raise RuntimeError(f"Ningún modelo Gemini pudo redactar la edición. Último error: {ultimo}")
