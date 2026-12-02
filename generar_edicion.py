#!/usr/bin/env python3
"""Generador autónomo de la edición diaria de El Observador Global (v2).

Uso:
  python generar_edicion.py --programado   # ejecuciones automáticas (respeta la ventana horaria)
  python generar_edicion.py                # ejecución manual (ignora la ventana horaria)

Garantías:
- Nunca sobrescribe una edición existente (las correcciones se registran en data/correcciones.json).
- Si el control de calidad no se supera, no publica: conserva la última edición válida.
- Cada ejecución deja un registro legible en data/estado_sistema.json.
"""
import argparse
import os
import sys
from datetime import time as dtime

from observador import calidad, imagenes, rss, seguimiento
from observador.comun import (EDICIONES_DIR, ESTADO_PATH, INDICE_PATH, ahora_ny, contar_palabras,
                              escribir_json, fecha_legible, gh_anotar, leer_json, log)
from observador.esquema import ESQUEMA, prompt_correccion, prompt_editorial

HORA_INICIO = dtime(7, 15)      # empieza a redactar a las 07:15 (NY) para publicar hacia las 08:00
MAX_INTENTOS_DIA = 6            # protege la cuota gratuita de Gemini
RONDAS_CORRECCION = 3
MIN_NOTICIAS_LOTE = 25


def registrar_estado(fecha, resultado, detalle, extra=None):
    estado = leer_json(ESTADO_PATH, {"intentos": {}, "historial": []})
    momento = ahora_ny().isoformat(timespec="seconds")
    if resultado not in ("omitida", "ya_publicada"):
        estado.setdefault("intentos", {})[fecha] = estado.get("intentos", {}).get(fecha, 0) + 1
    estado["intentos"] = dict(sorted(estado.get("intentos", {}).items())[-14:])
    entrada = {"momento": momento, "fecha_edicion": fecha, "resultado": resultado, "detalle": detalle}
    entrada.update(extra or {})
    estado["historial"] = (estado.get("historial", []) + [entrada])[-90:]
    estado["ultima_ejecucion"] = momento
    estado["ultimo_resultado"] = resultado
    escribir_json(ESTADO_PATH, estado)


def salida_github(**kv):
    ruta = os.getenv("GITHUB_OUTPUT")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as fh:
            for k, v in kv.items():
                fh.write(f"{k}={v}\n")


def adjuntar_fuentes(ed, lote):
    def conv(item):
        ids = [i for i in item.get("fuentes", []) if i in lote]
        item["fuentes"] = [{"id": i, "nombre": lote[i]["fuente"], "url": lote[i]["url"],
                            "titulo": lote[i]["titulo"], "publicado": lote[i]["publicado"]} for i in ids]
    for n in ed["tres_grandes_noticias"] + ed["otras_noticias"] + ed["que_hay_que_seguir"]:
        conv(n)
    for n in ed["washington_y_alrededores"]["noticias_dmv"] + ed["washington_y_alrededores"]["en_el_barrio"]:
        conv(n)
    for n in ed["rincon_millonario"]["items"]:
        conv(n)


def redactar(fecha, ahora, lote_lista, mem, anterior):
    from observador.motor_gemini import MotorGemini
    lote = {n["id"]: n for n in lote_lista}
    motor = MotorGemini(os.environ["GEMINI_API_KEY"], ESQUEMA)
    mensajes = [{"role": "user", "text": prompt_editorial(fecha, fecha_legible(fecha), ahora.isoformat(timespec="minutes"),
                                                          lote_lista, seguimiento.para_prompt(mem, fecha), anterior)}]
    try:
        return _bucle_redaccion(motor, mensajes, lote, fecha)
    except Exception as exc:
        exc.registro = motor.registro
        raise


def _es_blando(err):
    return bool(err[0]) and err[0][0] == "_blando"


def _bucle_redaccion(motor, mensajes, lote, fecha):
    from observador import verificador
    historial_qc = []
    for ronda in range(RONDAS_CORRECCION + 1):
        ed = motor.generar(mensajes)
        modelo, crudo = ed.pop("_modelo"), ed.pop("_texto_crudo")
        errores, avisos = calidad.revisar(ed, lote, fecha)
        verificado = False
        if not [e for e in errores if not _es_blando(e)]:
            try:
                errores += verificador.verificar(motor, ed, lote)
                verificado = True
            except Exception as exc:  # sin verificador disponible no se publica: se reintenta más tarde
                errores.append((None, f"No se pudo completar la verificación de datos: {str(exc)[:200]}"))
        duros = [e for e in errores if not _es_blando(e)]
        historial_qc.append({"ronda": ronda, "modelo": modelo, "errores": len(duros), "verificada": verificado})
        log.info("Control de calidad, ronda %d (%s): %d errores, %d observaciones de estilo, %d avisos.",
                 ronda, modelo, len(duros), len(errores) - len(duros), len(avisos))
        for _, e in errores:
            log.info("   ✗ %s", e)
        if not duros and (not errores or ronda == RONDAS_CORRECCION):
            avisos += [e for _, e in errores]
            return _cerrar(motor, ed, avisos, [], historial_qc, modelo)
        if ronda < RONDAS_CORRECCION:
            mensajes += [{"role": "model", "text": crudo}, {"role": "user", "text": prompt_correccion([e for _, e in errores])}]
    # Última oportunidad: retirar elementos secundarios que siguen sin respaldo.
    ed, retirados = calidad.podar(ed, duros)
    pendientes = [e for e in duros if not e[0] or e[0][0] == "tres_grandes_noticias"]
    nuevos, avisos = calidad.revisar(ed, lote, fecha)
    pendientes += [e for e in nuevos if not _es_blando(e) and e not in pendientes]
    pendientes = [e for e in pendientes if not (e[0] is None and e[1].startswith("Verificación de datos"))]
    if pendientes:
        raise RuntimeError("La edición no superó el control de calidad: " + " | ".join(e for _, e in pendientes[:8]))
    return _cerrar(motor, ed, avisos, retirados, historial_qc, modelo)


def _cerrar(motor, ed, avisos, retirados, historial_qc, modelo):
    from observador import verificador
    calidad.depurar_diccionario(ed)
    try:
        verificador.completar_diccionario(motor, ed)
    except Exception as exc:
        avisos.append(f"No se pudo ampliar el diccionario: {str(exc)[:120]}")
    return ed, avisos, retirados, historial_qc, motor.registro, modelo


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--programado", action="store_true")
    args = ap.parse_args()

    ahora = ahora_ny()
    fecha = ahora.date().isoformat()
    archivo = EDICIONES_DIR / f"{fecha}.json"
    salida_github(nueva_edicion="false")

    if archivo.exists():
        log.info("La edición del %s ya está publicada; no se duplica.", fecha)
        return 0
    if args.programado and ahora.time() < HORA_INICIO:
        log.info("Son las %s en Nueva York; la redacción comienza a las %s.", ahora.strftime("%H:%M"), HORA_INICIO)
        return 0
    intentos = leer_json(ESTADO_PATH, {}).get("intentos", {}).get(fecha, 0)
    if args.programado and intentos >= MAX_INTENTOS_DIA:
        msg = f"Se alcanzó el máximo de {MAX_INTENTOS_DIA} intentos para {fecha}; se conserva la última edición válida."
        log.error(msg)
        gh_anotar("warning", msg)
        return 0
    if not os.getenv("GEMINI_API_KEY", "").strip():
        msg = "Falta el secreto GEMINI_API_KEY en GitHub. No se puede redactar."
        log.error(msg)
        gh_anotar("error", msg)
        registrar_estado(fecha, "error", msg)
        return 1

    lote, informe_rss = rss.recopilar(ahora)
    extra = {"rss": {"noticias": len(lote), "fuentes_ok": len(informe_rss["ok"]),
                     "fuentes_caidas": informe_rss["fallidas"], "fuentes_vacias": informe_rss["vacias"]}}
    if len(lote) < MIN_NOTICIAS_LOTE:
        msg = f"Sólo se obtuvieron {len(lote)} noticias RSS (mínimo {MIN_NOTICIAS_LOTE}); se reintentará más tarde."
        log.error(msg)
        gh_anotar("error", msg)
        registrar_estado(fecha, "error", msg, extra)
        return 1

    indice = leer_json(INDICE_PATH, {"ediciones": []})
    anterior = None
    if indice.get("ultima_edicion"):
        anterior = leer_json(EDICIONES_DIR / f"{indice['ultima_edicion']}.json")
    mem = seguimiento.cargar()

    try:
        ed, avisos, retirados, rondas, registro_modelos, modelo = redactar(fecha, ahora, lote, mem, anterior)
    except Exception as exc:
        msg = f"Edición no publicada: {exc}"
        log.error(msg)
        gh_anotar("error", msg[:900])
        extra["modelos"] = getattr(exc, "registro", None)
        registrar_estado(fecha, "error", msg[:1500], extra)
        return 1

    lote_ids = {n["id"]: n for n in lote}
    adjuntar_fuentes(ed, lote_ids)
    calidad.depurar_diccionario(ed)
    for n in ed["tres_grandes_noticias"]:
        img = imagenes.imagen_para(n.pop("imagen_wikipedia", ""))
        if img:
            n["imagen"] = img

    if archivo.exists():  # otra ejecución pudo publicar mientras tanto
        log.info("La edición del %s apareció durante la redacción; no se sobrescribe.", fecha)
        return 0
    numero = max([e.get("numero_edicion", 0) for e in indice.get("ediciones", [])] + [0]) + 1
    palabras = contar_palabras({k: ed[k] for k in calidad.SECCIONES})
    publicado = ahora_ny()
    ed = {
        "version_esquema": 2, "fecha": fecha, "fecha_legible": fecha_legible(fecha), "numero_edicion": numero,
        "publicado": publicado.isoformat(timespec="seconds"), "cierre_informativo": ahora.isoformat(timespec="minutes"),
        "palabras": palabras, "tiempo_lectura_min": max(1, round(palabras / 160)),
        **{k: ed[k] for k in calidad.SECCIONES},
        "control_calidad": {"modelo": modelo, "rondas": rondas, "avisos": avisos, "elementos_retirados": retirados,
                            "noticias_en_lote": len(lote), "fuentes_rss_ok": len(informe_rss["ok"])},
        "correcciones": [],
    }
    seguimiento.actualizar(mem, ed)
    with open(archivo, "x", encoding="utf-8") as fh:  # 'x': falla si ya existe → nunca sobrescribe
        import json
        json.dump(ed, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    entrada = {"fecha": fecha, "fecha_legible": ed["fecha_legible"], "numero_edicion": numero,
               "publicado": ed["publicado"], "titular_principal": ed["tres_grandes_noticias"][0]["titular"],
               "titulares": [n["titular"] for n in ed["tres_grandes_noticias"]],
               "archivo": f"data/ediciones/{fecha}.json"}
    ediciones = [entrada] + [e for e in indice.get("ediciones", []) if e.get("fecha") != fecha]
    escribir_json(INDICE_PATH, {"ultima_edicion": fecha, "total_ediciones": len(ediciones), "ediciones": ediciones})
    extra["modelos"] = registro_modelos
    registrar_estado(fecha, "publicada", f"Edición N.º {numero}: {palabras} palabras, modelo {modelo}, "
                                         f"{len(avisos)} avisos, {len(retirados)} elementos retirados.", extra)
    salida_github(nueva_edicion="true")
    log.info("Edición %s (N.º %d) archivada: %d palabras.", fecha, numero, palabras)
    return 0


if __name__ == "__main__":
    sys.exit(main())
