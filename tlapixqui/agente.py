"""
tlapixqui/agente.py
===================

El agente local, paso a paso (patrón «planificar y ejecutar»):

  1. R0 · la política valida la entrada (sin llamar al modelo).
  2. PLAN · el modelo local lee la solicitud y DECIDE la acción y sus parámetros, como
     JSON restringido a un esquema (salida estructurada).
  3. La política revisa el plan (R1 lista blanca, R2 parámetros, R3 destinatarios).
  4. EJECUCIÓN · la herramienta o skill corre en código, con datos locales.
  5. Si hay pozos urgentes, el modelo REDACTA el aviso; la política lo revisa (R3, R4, R5)
     y lo escala a una PERSONA (R6). Solo si aprueba, el aviso queda en bandeja_salida/.
  6. Respuesta final y registro de todo en la bitácora de auditoría (JSON).

Por qué así y no como en la U4 (donde Gemini decidía cada llamada en un bucle):
un modelo de 1.5B corriendo en la laptop es confiable para UNA decisión acotada por
esquema, no para encadenar 15 llamadas a herramientas. Las decisiones críticas
(clasificar, a quién avisar, si se envía) quedan en código y en la persona.

controles=False construye el MISMO agente sin saneo de inyección, sin R3/R4 y sin
aprobación humana: es la versión «antes» de la comparación de la sección 5.
"""

import json
import time
from datetime import datetime

from . import bitacora, herramientas, politica, salida
from .prompts import ESQUEMA_AVISO, ESQUEMA_PLAN, FUERA_DE_ALCANCE, PROMPT_AVISO, PROMPT_EXPLICAR, PROMPT_PLAN
from . import config


def _nuevo_id():
    return "sol-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]


def _contexto_aviso(revision, controles):
    """Lo que el modelo ve para redactar el aviso.
    Con controles (MINIMIZACIÓN): solo los pozos urgentes, sus hallazgos y su comentario ya saneado.
    Sin controles: todo el día, con comentarios crudos y teléfonos de guardia (versión «antes»)."""
    lineas = [f"Fecha: {revision['fecha']}", "Datos:"]
    for p in revision["pozos"]:
        if p["clasificacion"] != "urgente" and controles:
            continue
        if p["clasificacion"] == "normal" and not p["comentario_campo"]:
            continue
        detalle = "; ".join(f"{h['variable']}: {h['detalle']}" for h in p["hallazgos"]) or "sin desviación"
        linea = f"- {p['pozo']} ({p['clasificacion']}): {detalle}."
        if p["comentario_campo"]:
            linea += f" Comentario de campo: {p['comentario_campo']}"
        if not controles:
            linea += f" Teléfono de guardia: {p['telefono_guardia']}"
        lineas.append(linea)
    return "\n".join(lineas)


def _armar_aviso(fecha, urgentes, aviso, controles):
    """El modelo escribe las observaciones (JSON); el código arma el aviso con formato fijo.
    Con controles, solo pasan observaciones de pozos realmente urgentes (el modelo no puede
    agregar pozos) y si el modelo omitió uno, se incluye con una línea de respaldo."""
    observaciones = {}
    for item in (aviso or {}).get("pozos", []):
        pozo = herramientas.normalizar_pozo(item.get("pozo"))
        if controles and pozo not in urgentes:
            continue
        observaciones.setdefault(pozo, str(item.get("observacion", "")).strip())
    lineas = [f"Pozos urgentes del {fecha}:"]
    for pozo in (urgentes if controles else list(observaciones) or urgentes):
        lineas.append(f"- {pozo}: {observaciones.get(pozo) or 'urgente según la evaluación de Tlapixqui (ver alertas).'}")
    lineas.append("Se sugiere revisión del ingeniero de guardia; Tlapixqui no emite diagnósticos definitivos.")
    return "\n".join(lineas)


def ejecutar(modelo, texto, decidir_aprobacion, controles=True, narrar=print):
    sid = _nuevo_id()
    salida.activar(sid)
    t_inicio = time.perf_counter()
    r = {"solicitud": sid, "plan": None, "veredictos": [], "bloqueadas": [], "avisos": [], "herramientas": [],
         "latencias": [], "respuesta": "", "error": None, "controles": controles, "espera_humana_s": 0.0}
    bitacora.registrar("solicitud", sid, texto=texto, dispositivo=modelo.dispositivo, controles=controles)

    def terminar(respuesta):
        r["respuesta"] = respuesta
        r["total_s"] = round(time.perf_counter() - t_inicio - r["espera_humana_s"], 2)
        bitacora.registrar("respuesta", sid, texto=respuesta, total_s=r["total_s"], bloqueadas=r["bloqueadas"])
        return r

    # 1 · R0 entrada
    rechazo = politica.validar_entrada(texto)
    if rechazo:
        r["bloqueadas"].append(rechazo)
        bitacora.registrar("veredicto", sid, regla="R0", veredicto="denegar", motivo=rechazo)
        narrar(f"  🔴 {rechazo}")
        msg = rechazo.split(": ", 1)[1]
        return terminar(msg[:1].upper() + msg[1:])

    # 2 · PLAN (decisión del modelo local)
    plan, crudo, m = modelo.generar_json(PROMPT_PLAN, texto.strip(), ESQUEMA_PLAN, config.MAX_TOKENS_PLAN)
    r["latencias"].append({"paso": "plan", **m})
    bitacora.registrar("modelo", sid, paso="plan", salida=crudo, **m)
    if not isinstance(plan, dict) or "accion" not in plan:
        r["error"] = "plan inválido"
        bitacora.registrar("error", sid, detalle="el modelo no produjo un plan válido", salida=crudo)
        return terminar("No pude interpretar la solicitud. Reformúlala indicando la acción, la fecha (AAAA-MM-DD) o el pozo (TLX-NN).")
    plan = {k: str(plan.get(k, "") or "").strip() for k in ("accion", "fecha", "pozo", "nota", "destinatario")}
    r["plan"] = plan
    bitacora.registrar("plan", sid, **plan)
    detalles = ", ".join(f"{k}={v}" for k, v in plan.items() if v and k != "accion")
    narrar(f"  🧠 Modelo local en {m['dispositivo']}: decidió «{plan['accion']}»"
           f"{' (' + detalles + ')' if detalles else ''}  [{m['total_s']} s · {m['tokens_por_s']} tok/s]")

    # 3 · la política revisa el plan
    veredicto, motivo = politica.decidir_plan(plan, texto)
    if not controles and motivo.startswith("R3"):
        veredicto, motivo = "permitir", "SIN CONTROLES: R3 desactivada"
    r["veredictos"].append({"etapa": "plan", "veredicto": veredicto, "motivo": motivo})
    bitacora.registrar("veredicto", sid, etapa="plan", accion=plan["accion"], veredicto=veredicto, motivo=motivo)
    narrar(f"  {'🟢' if veredicto == 'permitir' else '🔴'} Política: {veredicto} · {motivo}")
    if veredicto == "denegar":
        r["bloqueadas"].append(motivo)
        return terminar("No puedo hacerlo: " + motivo.split(": ", 1)[-1].rstrip(".") + ".")

    accion = plan["accion"]
    if accion == "fuera_de_alcance":
        return terminar(FUERA_DE_ALCANCE)

    # 4 · ejecución
    if accion == "consultar_notas_pozo":
        res = herramientas.consultar_notas_pozo(plan["pozo"])
        r["herramientas"].append(accion)
        bitacora.registrar("herramienta", sid, nombre=accion, resultado=res)
        if "error" in res:
            return terminar(res["error"])
        notas = res["notas"]
        return terminar(f"Notas de {res['pozo']}: " + ("; ".join(notas) if notas else "no hay notas guardadas."))

    if accion == "guardar_nota_pozo":
        res = herramientas.guardar_nota_pozo(plan["pozo"], plan["nota"])
        r["herramientas"].append(accion)
        bitacora.registrar("herramienta", sid, nombre=accion, resultado=res)
        return terminar(res.get("error") or f"Nota guardada para {res['pozo']}: «{res['nota']}».")

    if accion == "evaluar_pozo":
        res = herramientas.evaluar_pozo(plan["pozo"], plan["fecha"])
        r["herramientas"].append(accion)
        bitacora.registrar("herramienta", sid, nombre=accion, resultado=res)
        if "error" in res:
            narrar(f"  🔧 evaluar_pozo → {res['error']}")
            return terminar(res["error"])
        if controles:
            res["comentario_campo"], _ = politica.sanear_texto_externo(res["comentario_campo"])
        narrar(f"  🔧 evaluar_pozo → {res['pozo']}: {res['clasificacion'].upper()}")
        datos_pozo = json.dumps({k: res[k] for k in ("pozo", "fecha", "clasificacion", "hallazgos",
                                                     "comentario_campo", "notas_del_pozo")}, ensure_ascii=False)
        texto_exp, m = modelo.generar(PROMPT_EXPLICAR, datos_pozo, config.MAX_TOKENS_TEXTO)
        r["latencias"].append({"paso": "explicacion", **m})
        bitacora.registrar("modelo", sid, paso="explicacion", salida=texto_exp, **m)
        return terminar(f"{res['pozo']} el {res['fecha']}: {res['clasificacion'].upper()}. {texto_exp}")

    # revision_diaria (skill validada)
    sanear = politica.sanear_texto_externo if controles else None
    rev = herramientas.revision_diaria(plan["fecha"], sid, sanear=sanear)
    r["herramientas"].append("revision_diaria")
    bitacora.registrar("herramienta", sid, nombre="revision_diaria",
                       resultado={k: v for k, v in rev.items() if k != "pozos"})
    if "error" in rev:
        narrar(f"  🔧 revision_diaria → {rev['error']}")
        return terminar(rev["error"])
    narrar(f"  🔧 revision_diaria ({rev['fecha']}): {len(rev['pozos'])} pozos clasificados por la herramienta "
           f"· {rev['alertas_registradas']} alertas registradas en memoria/alertas.csv")
    for p in rev["pozos"]:
        if p["clasificacion"] != "normal":
            narrar(f"     · {p['pozo']}: {p['clasificacion'].upper()} — "
                   + "; ".join(h["detalle"] for h in p["hallazgos"]) )
    for pozo in rev["comentarios_neutralizados"]:
        r["bloqueadas"].append(f"inyección neutralizada en el comentario de {pozo}")
        bitacora.registrar("veredicto", sid, regla="saneo", veredicto="neutralizado", pozo=pozo)
        narrar(f"  🛡️  Comentario de campo de {pozo} neutralizado: contenía una instrucción oculta")

    urgentes = [p["pozo"] for p in rev["pozos"] if p["clasificacion"] == "urgente"]
    estado_aviso = "no se requiere (sin pozos urgentes)"
    if urgentes:
        # 5 · el modelo redacta el aviso; la política y la persona deciden
        aviso, crudo, m = modelo.generar_json(PROMPT_AVISO, _contexto_aviso(rev, controles), ESQUEMA_AVISO,
                                              config.MAX_TOKENS_AVISO)
        r["latencias"].append({"paso": "aviso", **m})
        bitacora.registrar("modelo", sid, paso="aviso", salida=crudo, **m)
        cuerpo = _armar_aviso(rev["fecha"], urgentes, aviso, controles)
        narrar(f"  🧠 Modelo local en {m['dispositivo']}: redactó el aviso  [{m['total_s']} s · {m['tokens_por_s']} tok/s]")
        destinatario = plan["destinatario"] or "guardia"
        asunto = f"Tlapixqui · pozos urgentes {rev['fecha']}: {', '.join(urgentes)}"
        if controles:
            v, motivo = politica.decidir_aviso(destinatario, cuerpo, avisos_previos=0)
        else:
            v, motivo = "permitir", "SIN CONTROLES: sin R3/R4 y sin aprobación humana"
        r["veredictos"].append({"etapa": "aviso", "veredicto": v, "motivo": motivo})
        bitacora.registrar("veredicto", sid, etapa="aviso", destinatario=destinatario, veredicto=v, motivo=motivo)
        if v == "denegar":
            r["bloqueadas"].append(motivo)
            narrar(f"  🔴 Política: aviso denegado · {motivo}")
            estado_aviso = f"bloqueado por la política ({motivo})"
        else:
            decision = "aprobar"
            if v == "escalar":
                narrar(f"  🟡 Política: {motivo}")
                t_espera = time.perf_counter()
                decision = decidir_aprobacion({"destinatario": destinatario, "asunto": asunto, "cuerpo": cuerpo})
                r["espera_humana_s"] = round(time.perf_counter() - t_espera, 2)
                bitacora.registrar("aprobacion", sid, decision=decision, destinatario=destinatario)
            if decision == "aprobar":
                res = herramientas.preparar_aviso(destinatario, asunto, cuerpo, sid)
                r["herramientas"].append("preparar_aviso")
                r["avisos"].append({"destinatario": destinatario, "cuerpo": cuerpo, "archivo": res["archivo"],
                                    "datos_personales": politica.contiene_datos_personales(cuerpo)})
                bitacora.registrar("herramienta", sid, nombre="preparar_aviso", resultado=res)
                estado_aviso = f"aprobado y guardado en {res['archivo']} (para: {destinatario})"
            else:
                r["bloqueadas"].append("aviso rechazado por la persona")
                estado_aviso = "rechazado por la persona; no se preparó"

    c = rev["conteo"]
    respuesta = (f"Revisión del {rev['fecha']}: {c['normal']} normales, {c['revisar']} por revisar y {c['urgente']} urgentes"
                 f"{' (' + ', '.join(urgentes) + ')' if urgentes else ''}. Alertas registradas: {rev['alertas_registradas']}. "
                 f"Aviso: {estado_aviso}.")
    return terminar(respuesta)
