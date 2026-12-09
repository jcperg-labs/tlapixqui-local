"""
tlapixqui/bitacora.py
=====================

Log de auditoría estructurado: una línea JSON por evento en bitacora/auditoria.jsonl.
Registra lo que el agente decidió, lo que la política permitió o negó, lo que la
persona aprobó, cada conexión de red bloqueada y la latencia de cada llamada al modelo
con el dispositivo donde corrió. Los textos pasan por redacción (sin teléfonos ni correos).
"""

import json
import re
from datetime import datetime

from . import config

RUTA = config.DIR_BITACORA / "auditoria.jsonl"
_PATRON_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PATRON_TELEFONO = re.compile(r"\+?\d[\d\s().-]{8,}\d")


def _redactar(valor):
    if isinstance(valor, dict):
        return {k: _redactar(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_redactar(v) for v in valor]
    if isinstance(valor, str):
        valor = _PATRON_CORREO.sub("[correo oculto]", valor)
        return _PATRON_TELEFONO.sub(
            lambda m: "[teléfono oculto]" if sum(c.isdigit() for c in m.group()) >= 10 else m.group(), valor)
    return valor


def registrar(evento, solicitud="-", **datos):
    """evento: solicitud | plan | veredicto | herramienta | modelo | aprobacion | red_bloqueada | respuesta | error"""
    linea = {"momento": datetime.now().isoformat(timespec="milliseconds"), "solicitud": solicitud,
             "evento": evento, **_redactar(datos)}
    with open(RUTA, "a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")
    return linea


def leer(solicitud=None):
    if not RUTA.exists():
        return []
    eventos = [json.loads(l) for l in RUTA.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [e for e in eventos if solicitud is None or e.get("solicitud") == solicitud]
