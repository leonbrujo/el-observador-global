"""Esquema JSON de la edición (v2) y prompt editorial."""
import json
from typing import Dict, List, Optional

S = {"type": "string"}
FUENTES = {"type": "array", "items": S, "description": "Identificadores del lote (F001...). Preferir dos medios distintos."}


def obj(props: dict, req=None):
    return {"type": "object", "properties": props, "required": req or list(props)}


def arr(item):
    return {"type": "array", "items": item}


SEGUIMIENTO = obj({
    "proceso_id": {"type": "string", "description": "id de proceso existente en la memoria o nuevo slug corto en minúsculas"},
    "es_continuacion": {"type": "boolean"},
    "antes_sabiamos": S, "novedad": S, "que_cambio": S, "incierto": S, "proximo_hito": S,
})

ESQUEMA = obj({
    "el_mundo_hoy": obj({"resumen_ejecutivo": S, "puntos_clave": arr(S)}),
    "tres_grandes_noticias": arr(obj({
        "categoria": S, "antetitulo": S, "titular": S, "bajada": S,
        "que_paso": S, "por_que": S, "antecedentes": S, "actores": S,
        "importancia": S, "consecuencias": S, "que_observar": S,
        "seguimiento": SEGUIMIENTO,
        "imagen_wikipedia": {"type": "string", "description": "Título exacto del artículo de Wikipedia en inglés del protagonista, lugar o institución central"},
        "fuentes": FUENTES,
    })),
    "otras_noticias": arr(obj({"categoria": S, "titular": S, "explicacion": S, "proceso_id": S, "fuentes": FUENTES})),
    "el_mundo_conectado": obj({"titulo": S, "hechos": arr(S), "analisis": arr(S), "escenarios": arr(S)}),
    "que_hay_que_seguir": arr(obj({"fecha": S, "evento": S, "relevancia": S, "fuentes": FUENTES})),
    "washington_y_alrededores": obj({
        "noticias_dmv": arr(obj({"tema": S, "titular": S, "resumen": S, "fuentes": FUENTES})),
        "en_el_barrio": arr(obj({"zona": S, "detalle": S, "fuentes": FUENTES})),
    }),
    "rincon_millonario": obj({
        "resumen": S,
        "items": arr(obj({"protagonista": S, "estado": {"type": "string", "enum": ["Confirmado", "Rumor", "Especulación"]},
                          "titular": S, "detalle": S, "fuentes": FUENTES})),
    }),
    "diccionario_contextual": arr(obj({"termino": S, "categoria": S, "definicion": S})),
})
