#!/usr/bin/env python3
"""Generador autónomo de la edición diaria de El Observador Global (v3, modular).

  python generar_edicion.py --programado   # ejecuciones automáticas (respeta la ventana horaria)
  python generar_edicion.py                # ejecución manual

La edición se compone de bloques (ver observador/bloques.py) que se redactan, validan y guardan por
separado en data/borradores/AAAA-MM-DD/. Si una ejecución falla, la siguiente continúa desde el
último bloque aprobado, con el mismo lote de noticias: nunca se regenera lo que ya superó los controles.

- Errores críticos (bloquean el bloque): referencias inexistentes, texto que no coincide con sus
  fuentes, cifras sin respaldo, contradicciones detectadas por el verificador.
- Errores secundarios (no bloquean): extensión, diccionario incompleto, falta de fotografía. Los
  elementos secundarios (otras noticias, Washington, River, agenda) con errores críticos se retiran
  en lugar de regenerarse.
- Presupuesto: como máximo LLAMADAS_POR_EJECUCION y LLAMADAS_POR_DIA llamadas a Gemini.
- Nunca sobrescribe una edición publicada (las correcciones van a data/correcciones.json).
"""
import argparse
import json
import os
import shutil
import sys
from datetime import time as dtime

from observador import bloques, calidad, imagenes, rss, seguimiento, verificador
from observador.comun import (DATA_DIR, EDICIONES_DIR, ESTADO_PATH, INDICE_PATH, ahora_ny, contar_palabras,
                              escribir_json, fecha_legible, gh_anotar, leer_json, log)
from observador.esquema import ESQUEMA

HORA_INICIO = dtime(7, 15)          # empieza a redactar a las 07:15 (NY) para publicar hacia las 08:00
HORA_TOLERANCIA = dtime(10, 30)     # desde aquí, un bloque secundario sin verificador se publica con aviso
MAX_EJECUCIONES_DIA = 10
LLAMADAS_POR_EJECUCION = 12
LLAMADAS_POR_DIA = 30
CORRECCIONES_POR_BLOQUE_DIA = 3
MIN_NOTICIAS_LOTE = 25


class PresupuestoAgotado(Exception):
    pass


class Motor:
    """Envoltorio de Gemini que cuenta llamadas y respeta el presupuesto diario."""

    def __init__(self, prog):
        from observador.motor_gemini import MotorGemini
        self.prog = prog
        self.inicial = prog["llamadas"]
        self.m = MotorGemini(os.environ["GEMINI_API_KEY"], ESQUEMA)
        self.registro = self.m.registro

    def generar(self, mensajes, esquema=None, ligero=False):
        if self.prog["llamadas"] - self.inicial >= LLAMADAS_POR_EJECUCION or self.prog["llamadas"] >= LLAMADAS_POR_DIA:
            raise PresupuestoAgotado(f"presupuesto de llamadas agotado ({self.prog['llamadas']} hoy)")
        self.prog["llamadas"] += 1
        return self.m.generar(mensajes, esquema=esquema, ligero=ligero)


# ---------------------------------------------------------------- utilidades

def registrar_estado(fecha, resultado, detalle, extra=None):
    estado = leer_json(ESTADO_PATH, {"intentos": {}, "historial": []})
    momento = ahora_ny().isoformat(timespec="seconds")
    estado.setdefault("intentos", {})[fecha] = estado.get("intentos", {}).get(fecha, 0) + 1
    estado["intentos"] = dict(sorted(estado["intentos"].items())[-14:])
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
        ids = [i for i in item.get("fuentes", []) if isinstance(i, str) and i in lote]
        item["fuentes"] = [{"id": i, "nombre": lote[i]["fuente"], "url": lote[i]["url"],
                            "titulo": lote[i]["titulo"], "publicado": lote[i]["publicado"]} for i in ids]
    w = ed["washington_y_alrededores"]
    for n in ed["tres_grandes_noticias"] + ed["otras_noticias"] + ed["que_hay_que_seguir"] + \
            w["noticias_dmv"] + w["en_el_barrio"] + ed["rincon_millonario"]["items"]:
        conv(n)


VACIO = {"el_mundo_hoy": {"resumen_ejecutivo": "", "puntos_clave": []}, "tres_grandes_noticias": [], "otras_noticias": [],
         "el_mundo_conectado": {"titulo": "", "hechos": [], "analisis": [], "escenarios": []}, "que_hay_que_seguir": [],
         "washington_y_alrededores": {"noticias_dmv": [], "en_el_barrio": []},
         "rincon_millonario": {"resumen": "", "items": []}, "diccionario_contextual": []}


def ensamblar(prog) -> dict:
    ed = json.loads(json.dumps(VACIO))
    for b in bloques.ORDEN:
        ed.update(prog["bloques"].get(b, {}).get("contenido") or {})
    return ed


# ---------------------------------------------------------------- progreso persistente

def dir_borrador(fecha):
    return DATA_DIR / "borradores" / fecha


def cargar_progreso(fecha):
    p = leer_json(dir_borrador(fecha) / "progreso.json")
    return p or {"fecha": fecha, "ejecuciones": 0, "llamadas": 0, "bloques": {}, "avisos": [], "retirados": []}


def guardar_progreso(prog):
    escribir_json(dir_borrador(prog["fecha"]) / "progreso.json", prog)


# ---------------------------------------------------------------- bloques

def validar_mecanico(bloque, contenido, prog, lote, fecha):
    """Control mecánico del bloque en el contexto de lo ya aprobado. Devuelve errores críticos del bloque."""
    ed = ensamblar(prog)
    ed.update(contenido)
    errores, avisos = calidad.revisar(ed, lote, fecha)
    return calidad.errores_de(bloque, errores)


def retirar(contenido, errores, prog):
    """Retira elementos secundarios con errores críticos (sin regenerar)."""
    ed = json.loads(json.dumps(VACIO))
    ed.update(contenido)
    ed, retirados = calidad.podar(ed, errores)
    prog["retirados"] += retirados
    if len(ed.get("otras_noticias", [])) > 7:
        ed["otras_noticias"] = ed["otras_noticias"][:6]
    return {k: ed[k] for k in contenido}


def redactar_bloque(motor, bloque, ctx, prog, lote, fecha):
    """Redacta (o corrige) un bloque y lo aprueba si supera controles. Devuelve True si quedó aprobado."""
    est = prog["bloques"].setdefault(bloque, {"estado": "pendiente", "correcciones": 0, "intentos": 0})
    esquema = bloques.ESQUEMAS[bloque]
    base = [{"role": "user", "text": bloques.prompt(bloque, ctx)}]
    secundario = bloque in ("otras", "local")

    def generar(mensajes):
        est["intentos"] += 1
        r = motor.generar(mensajes, esquema=esquema)
        modelo, crudo = r.pop("_modelo", ""), r.pop("_texto_crudo", "")
        r = {k: r.get(k, VACIO[k]) for k in esquema["properties"]}
        est["modelo"] = modelo
        return r, crudo

    # Continuar desde un borrador rechazado en una ejecución anterior, si lo hay.
    if est.get("borrador") and est.get("problemas") and est["correcciones"] < CORRECCIONES_POR_BLOQUE_DIA:
        est["correcciones"] += 1
        contenido, crudo = generar(base + [{"role": "model", "text": json.dumps(est["borrador"], ensure_ascii=False)},
                                           {"role": "user", "text": bloques.prompt_correccion(bloque, est["problemas"])}])
    else:
        contenido, crudo = generar(base)

    while True:
        errores = validar_mecanico(bloque, contenido, prog, lote, fecha)
        if secundario and errores:
            contenido = retirar(contenido, errores, prog)
            errores = []
        if bloque == "sintesis":  # los elementos de la agenda se retiran; A y D se corrigen
            agenda = [e for e in errores if e[0][0] == "que_hay_que_seguir" and e[0][1] >= 0]
            if agenda:
                contenido = retirar(contenido, agenda, prog)
                errores = [e for e in errores if e not in agenda]
        if not errores and bloque != "sintesis":
            try:
                errores = calidad.errores_de(bloque, verificador.verificar(motor.generar, ed_para_verificar(contenido), lote))
            except PresupuestoAgotado:
                raise
            except Exception as exc:
                if secundario and ahora_ny().time() >= HORA_TOLERANCIA:
                    prog["avisos"].append(f"Bloque «{bloque}» publicado sólo con control mecánico: verificador no disponible ({str(exc)[:80]}).")
                    errores = []
                else:
                    est.update(estado="pendiente", borrador=contenido, problemas=[f"Verificación no disponible: {str(exc)[:150]}"])
                    guardar_progreso(prog)
                    raise
            if secundario and errores:
                contenido = retirar(contenido, errores, prog)
                errores = []
        if not errores:
            est.update(estado="aprobado", contenido=contenido, aprobado=ahora_ny().isoformat(timespec="seconds"))
            est.pop("borrador", None), est.pop("problemas", None)
            guardar_progreso(prog)
            log.info("✓ Bloque «%s» aprobado (%s).", bloque, est.get("modelo"))
            return True
        problemas = [m for _, m in errores]
        log.info("✗ Bloque «%s»: %d problemas críticos.", bloque, len(problemas))
        for m in problemas:
            log.info("     · %s", m)
        # Gran noticia: si tras las correcciones del día sigue fallando una, se publica con las otras dos.
        if bloque == "grandes" and est["correcciones"] >= CORRECCIONES_POR_BLOQUE_DIA:
            malas = {r[1] for r, _ in errores if r and r[1] >= 0}
            limpias = [n for i, n in enumerate(contenido["tres_grandes_noticias"]) if i not in malas]
            if len(limpias) >= 2 and not any(r and r[1] < 0 for r, _ in errores):
                prog["avisos"].append(f"Se retiraron {len(malas)} grandes noticias que no superaron la verificación.")
                prog["retirados"] += problemas
                contenido = {"tres_grandes_noticias": limpias}
                continue
        if est["correcciones"] >= CORRECCIONES_POR_BLOQUE_DIA:
            est.update(estado="fallido", borrador=contenido, problemas=problemas)
            guardar_progreso(prog)
            return False
        est.update(estado="pendiente", borrador=contenido, problemas=problemas)
        guardar_progreso(prog)
        est["correcciones"] += 1
        contenido, crudo = generar(base + [{"role": "model", "text": crudo},
                                           {"role": "user", "text": bloques.prompt_correccion(bloque, problemas)}])


def ed_para_verificar(contenido):
    ed = json.loads(json.dumps(VACIO))
    ed.update(contenido)
    return ed


# ---------------------------------------------------------------- principal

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
    prog = cargar_progreso(fecha)
    if args.programado and prog["ejecuciones"] >= MAX_EJECUCIONES_DIA:
        gh_anotar("warning", f"Máximo de {MAX_EJECUCIONES_DIA} ejecuciones para {fecha}; se conserva la última edición válida.")
        return 0
    if prog["llamadas"] >= LLAMADAS_POR_DIA:
        gh_anotar("warning", f"Presupuesto diario de {LLAMADAS_POR_DIA} llamadas a Gemini agotado para {fecha}.")
        return 0
    if not os.getenv("GEMINI_API_KEY", "").strip():
        msg = "Falta el secreto GEMINI_API_KEY en GitHub. No se puede redactar."
        log.error(msg)
        gh_anotar("error", msg)
        registrar_estado(fecha, "error", msg)
        return 1
    prog["ejecuciones"] += 1

    # Lote de noticias: se fija en la primera ejecución del día para que los bloques sean coherentes.
    lote_path = dir_borrador(fecha) / "lote.json"
    extra = {}
    if lote_path.exists():
        lote_lista = leer_json(lote_path)
        log.info("Se reanuda la edición del %s con el lote guardado (%d noticias).", fecha, len(lote_lista))
    else:
        lote_lista, inf = rss.recopilar(ahora)
        extra["rss"] = {"noticias": len(lote_lista), "fuentes_ok": len(inf["ok"]),
                        "fuentes_caidas": inf["fallidas"], "fuentes_vacias": inf["vacias"]}
        if len(lote_lista) < MIN_NOTICIAS_LOTE:
            msg = f"Sólo se obtuvieron {len(lote_lista)} noticias RSS (mínimo {MIN_NOTICIAS_LOTE}); se reintentará."
            log.error(msg)
            gh_anotar("error", msg)
            registrar_estado(fecha, "error", msg, extra)
            return 1
        escribir_json(lote_path, lote_lista)
        prog["fuentes_rss_ok"] = len(inf["ok"])
    lote = {n["id"]: n for n in lote_lista}
    guardar_progreso(prog)

    indice = leer_json(INDICE_PATH, {"ediciones": []})
    anterior = leer_json(EDICIONES_DIR / f"{indice['ultima_edicion']}.json") if indice.get("ultima_edicion") else None
    mem = seguimiento.cargar()
    ctx = {"fecha": fecha, "fecha_txt": fecha_legible(fecha), "cierre": ahora.isoformat(timespec="minutes"), "lote": lote_lista,
           "memoria": seguimiento.para_prompt(mem, fecha),
           "anteriores": [n.get("titular") for n in (anterior or {}).get("tres_grandes_noticias", []) + (anterior or {}).get("otras_noticias", [])]}

    motor = None
    try:
        motor = Motor(prog)
        for bloque in bloques.ORDEN:
            if prog["bloques"].get(bloque, {}).get("estado") == "aprobado":
                log.info("Bloque «%s» ya aprobado en una ejecución anterior; no se regenera.", bloque)
                continue
            if bloque in ("otras", "sintesis") and prog["bloques"].get("grandes", {}).get("estado") != "aprobado":
                continue  # dependen de las grandes noticias
            ed = ensamblar(prog)
            ctx["titulares_grandes"] = [n["titular"] for n in ed["tres_grandes_noticias"]]
            ctx["verificadas"] = {k: ed[k] for k in ("tres_grandes_noticias", "otras_noticias")}
            redactar_bloque(motor, bloque, ctx, prog, lote, fecha)
    except Exception as exc:
        guardar_progreso(prog)
        pend = [b for b in bloques.ORDEN if prog["bloques"].get(b, {}).get("estado") != "aprobado"]
        msg = f"Edición en curso: bloques pendientes {pend}. Motivo: {str(exc)[:300]}. La próxima ejecución continúa desde aquí."
        log.error(msg)
        gh_anotar("error", msg[:900])
        registrar_estado(fecha, "en_curso", msg, {**extra, "llamadas_hoy": prog["llamadas"], "modelos": motor.registro if motor else None})
        return 1

    pend = [b for b in bloques.ORDEN if prog["bloques"].get(b, {}).get("estado") != "aprobado"]
    if pend:
        msg = f"Bloques sin aprobar tras agotar correcciones: {pend}. " + " | ".join(
            m for b in pend for m in prog["bloques"].get(b, {}).get("problemas", [])[:3])
        log.error(msg)
        gh_anotar("error", msg[:900])
        registrar_estado(fecha, "en_curso", msg[:1500], {**extra, "llamadas_hoy": prog["llamadas"]})
        return 1

    # ------------------------------------------------ ensamblado y publicación
    ed = ensamblar(prog)
    avisos = list(prog["avisos"])
    try:
        verificador.completar_diccionario(motor.generar, ed)
    except Exception as exc:
        avisos.append(f"Diccionario no ampliado: {str(exc)[:100]}")
    errores, av = calidad.revisar(ed, lote, fecha)
    avisos += av + [m for e, m in errores if calidad.es_secundario((e, m))]
    criticos = [m for e, m in errores if not calidad.es_secundario((e, m))]
    if criticos:  # no debería ocurrir: cada bloque ya pasó sus controles
        prog["bloques"]["sintesis"]["estado"] = "pendiente"
        guardar_progreso(prog)
        msg = "El ensamblado no superó el control final: " + " | ".join(criticos[:5])
        gh_anotar("error", msg[:900])
        registrar_estado(fecha, "en_curso", msg[:1500])
        return 1
    calidad.depurar_diccionario(ed)
    adjuntar_fuentes(ed, lote)
    for n in ed["tres_grandes_noticias"]:
        img = imagenes.imagen_para(n.pop("imagen_wikipedia", ""))
        if img:
            n["imagen"] = img
        else:
            avisos.append(f"Sin fotografía libre y pertinente para «{n['titular'][:60]}».")

    if archivo.exists():
        log.info("La edición del %s apareció durante la redacción; no se sobrescribe.", fecha)
        return 0
    numero = max([e.get("numero_edicion", 0) for e in indice.get("ediciones", [])] + [0]) + 1
    palabras = contar_palabras({k: ed[k] for k in calidad.SECCIONES})
    publicado = ahora_ny()
    final = {
        "version_esquema": 2, "fecha": fecha, "fecha_legible": fecha_legible(fecha), "numero_edicion": numero,
        "publicado": publicado.isoformat(timespec="seconds"), "cierre_informativo": ctx["cierre"],
        "palabras": palabras, "tiempo_lectura_min": max(1, round(palabras / 200)),
        **{k: ed[k] for k in calidad.SECCIONES},
        "control_calidad": {"modelo": ", ".join(sorted({b.get("modelo", "") for b in prog["bloques"].values()} - {""})),
                            "bloques": {b: {k: v for k, v in s.items() if k in ("intentos", "correcciones", "modelo", "aprobado")}
                                        for b, s in prog["bloques"].items()},
                            "llamadas_gemini": prog["llamadas"], "ejecuciones": prog["ejecuciones"],
                            "avisos": avisos, "elementos_retirados": prog["retirados"],
                            "noticias_en_lote": len(lote), "verificacion": "mecánica + verificador independiente por afirmación"},
        "correcciones": [],
    }
    seguimiento.actualizar(mem, final)
    with open(archivo, "x", encoding="utf-8") as fh:  # 'x': nunca sobrescribe
        json.dump(final, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    entrada = {"fecha": fecha, "fecha_legible": final["fecha_legible"], "numero_edicion": numero,
               "publicado": final["publicado"], "titular_principal": final["tres_grandes_noticias"][0]["titular"],
               "titulares": [n["titular"] for n in final["tres_grandes_noticias"]], "archivo": f"data/ediciones/{fecha}.json"}
    ediciones = [entrada] + [e for e in indice.get("ediciones", []) if e.get("fecha") != fecha]
    escribir_json(INDICE_PATH, {"ultima_edicion": fecha, "total_ediciones": len(ediciones), "ediciones": ediciones})
    shutil.rmtree(dir_borrador(fecha), ignore_errors=True)  # el borrador queda en el historial de git
    registrar_estado(fecha, "publicada", f"Edición N.º {numero}: {palabras} palabras, {prog['llamadas']} llamadas a Gemini en "
                                         f"{prog['ejecuciones']} ejecuciones, {len(avisos)} avisos, {len(prog['retirados'])} elementos retirados.",
                     {**extra, "modelos": motor.registro})
    salida_github(nueva_edicion="true")
    log.info("Edición %s (N.º %d) archivada: %d palabras, %d llamadas a Gemini.", fecha, numero, palabras, prog["llamadas"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
