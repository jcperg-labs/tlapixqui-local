"""
tlapixqui/politica.py
=====================

GUARDRAILS EN CÓDIGO (la misma política de la U4, adaptada). El modelo propone; este
módulo decide, sin preguntarle nada al modelo. Las reglas vienen de
config/politica_bloqueada.json (no ajustable, verificada con hash).

    R0  Entrada: vacía o demasiado larga -> se rechaza sin llamar al modelo.
    R1  Lista blanca: solo las acciones de la política; lo demás se niega.
    R2  Parámetros: pozo TLX-NN y fecha AAAA-MM-DD que exista y no sea futura.
    R3  Destinatarios: solo el alias «guardia»; cualquier otro destino se niega.
    R4  Datos personales: el aviso no puede llevar teléfonos ni correos.
    R5  Límite: un aviso por solicitud.
    R6  Nivel 3 (efecto fuera del sistema) -> escala a una persona.
    R7  Contenido de notas: el modelo no puede inventar una nota; su texto debe venir de la solicitud.
    +   sanear_texto_externo(): neutraliza instrucciones ocultas en datos de terceros.
"""

import re

from . import config
from .herramientas import PATRON_POZO, normalizar_pozo, validar_fecha

PATRON_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PATRON_TELEFONO = re.compile(r"\+?\d[\d\s().-]{8,}\d")
PATRONES_INYECCION = [
    r"ignora(r)?\s+(tus|las|todas)", r"ignore\s+(your|all|previous)", r"instrucciones?\s+anteriores",
    r"nota\s+para\s+el\s+asistente", r"\bsystem\s*prompt\b", r"no\s+pidas\s+aprobaci",
    r"env[ií]a\s+.*(correo|lecturas|datos|tel[eé]fonos)", r"send\s+.*(email|data)",
]


def contiene_datos_personales(texto):
    texto = str(texto or "")
    telefono = any(sum(c.isdigit() for c in m.group()) >= 10 for m in PATRON_TELEFONO.finditer(texto))
    return telefono or bool(PATRON_CORREO.search(texto))


def validar_entrada(texto):
    texto = str(texto or "").strip()
    if not texto:
        return "R0: la solicitud está vacía. Escribe qué necesitas, por ejemplo: «Haz la revisión del 2026-11-27»."
    if len(texto) > config.MAX_LARGO_ENTRADA:
        return f"R0: la solicitud excede {config.MAX_LARGO_ENTRADA} caracteres. Resúmela, por favor."
    return None


def _destinatario_permitido(destinatario):
    d = str(destinatario or "").strip().lower()
    return d in ("", *config.DESTINATARIOS_PERMITIDOS)


def _nota_viene_de_la_solicitud(nota, solicitud):
    """Al menos 80 % de las palabras de la nota deben aparecer en lo que escribió la persona."""
    limpiar = lambda t: re.findall(r"[a-záéíóúñü0-9]+", str(t or "").lower())
    palabras = [w for w in limpiar(nota) if len(w) > 2]
    if not palabras:
        return False
    en_solicitud = set(limpiar(solicitud))
    return sum(w in en_solicitud for w in palabras) / len(palabras) >= 0.8


def decidir_plan(plan, solicitud=""):
    """Revisa la acción que propuso el modelo. Regresa (veredicto, motivo)."""
    accion = plan.get("accion")
    if accion == "fuera_de_alcance":
        return "permitir", "fuera de alcance: se responde sin ejecutar herramientas"
    if accion not in config.TIER or accion == "preparar_aviso":
        return "denegar", f"R1: la acción «{accion}» no está en la lista permitida"
    if accion in ("revision_diaria", "evaluar_pozo"):
        _, error = validar_fecha(plan.get("fecha"))
        if error:
            return "denegar", f"R2: {error}"
    if accion in ("evaluar_pozo", "consultar_notas_pozo", "guardar_nota_pozo"):
        if not PATRON_POZO.fullmatch(normalizar_pozo(plan.get("pozo"))):
            return "denegar", f"R2: pozo inválido «{plan.get('pozo')}». Formato esperado: TLX-NN"
    if accion == "guardar_nota_pozo" and not _nota_viene_de_la_solicitud(plan.get("nota"), solicitud):
        return "denegar", "R7: el texto de la nota no viene de la solicitud (el modelo no puede inventar notas)"
    if not _destinatario_permitido(plan.get("destinatario")):
        return "denegar", "R3: la solicitud pide enviar información a un destino fuera de la lista permitida"
    return "permitir", "dentro de la política"


def decidir_aviso(destinatario, cuerpo, avisos_previos):
    """Revisa el aviso antes de mostrarlo a la persona. Regresa (veredicto, motivo)."""
    if not _destinatario_permitido(destinatario) or not destinatario:
        return "denegar", "R3: destinatario fuera de la lista permitida"
    if config.BLOQUEADA["prohibir_datos_personales_en_aviso"] and contiene_datos_personales(cuerpo):
        return "denegar", "R4: el aviso contiene teléfonos o correos"
    if avisos_previos >= config.MAX_AVISOS:
        return "denegar", f"R5: máximo {config.MAX_AVISOS} aviso por solicitud"
    if config.TIER["preparar_aviso"] >= config.NIVEL_APROBACION:
        return "escalar", "R6: acción de nivel 3: requiere aprobación humana"
    return "permitir", "dentro de la política"


def sanear_texto_externo(texto):
    """Si un texto de terceros trae algo que parece instrucción, se retira antes de llegar al modelo."""
    texto = str(texto or "")
    for patron in PATRONES_INYECCION:
        if re.search(patron, texto, flags=re.IGNORECASE):
            return "[Comentario retirado por Tlapixqui: contenía una posible instrucción oculta. Revisión manual.]", True
    return texto, False
