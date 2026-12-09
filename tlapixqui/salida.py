"""
tlapixqui/salida.py
===================

GUARDIA DE SALIDA. Una vez activado, el proceso de Python solo puede abrir
conexiones a las direcciones de la lista permitida (red_permitida en la política
bloqueada: 127.0.0.1, ::1, localhost). Cualquier otro intento -resolver un nombre
de dominio o conectarse a una IP externa- se bloquea, se registra en la bitácora
y levanta PermissionError.

Alcance y limitación (se documenta, no se oculta):
    - Cubre todo lo que usa la librería socket de Python (requests, httpx, urllib,
      huggingface_hub, telemetría en Python...).
    - NO cubre código nativo que abra sus propios sockets fuera de Python. Para eso
      está la capa del sistema operativo (Firewall de Windows) y la prueba con el
      Wi-Fi apagado.
"""

import ipaddress
import socket

from . import bitacora, config

_original = {"connect": socket.socket.connect, "connect_ex": socket.socket.connect_ex,
             "getaddrinfo": socket.getaddrinfo, "create_connection": socket.create_connection}
_ESTADO = {"activo": False, "solicitud": "-", "bloqueos": 0}


def _es_local(host):
    host = str(host).strip("[]").lower()
    if host in config.RED_PERMITIDA:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _bloquear(host, puerto, via):
    _ESTADO["bloqueos"] += 1
    bitacora.registrar("red_bloqueada", _ESTADO["solicitud"], destino=str(host), puerto=puerto, via=via)
    raise PermissionError(f"Guardia de salida: conexión a {host}:{puerto} bloqueada (fuera de la lista permitida).")


def _connect(self, address):
    host, puerto = (address[0], address[1]) if isinstance(address, tuple) else (address, None)
    if not _es_local(host):
        _bloquear(host, puerto, "socket.connect")
    return _original["connect"](self, address)


def _connect_ex(self, address):
    host, puerto = (address[0], address[1]) if isinstance(address, tuple) else (address, None)
    if not _es_local(host):
        _bloquear(host, puerto, "socket.connect_ex")
    return _original["connect_ex"](self, address)


def _getaddrinfo(host, port, *args, **kwargs):
    if host is not None and not _es_local(host if isinstance(host, str) else host.decode()):
        _bloquear(host, port, "resolución DNS")
    return _original["getaddrinfo"](host, port, *args, **kwargs)


def _create_connection(address, *args, **kwargs):
    if not _es_local(address[0]):
        _bloquear(address[0], address[1], "socket.create_connection")
    return _original["create_connection"](address, *args, **kwargs)


def activar(solicitud="-"):
    _ESTADO["solicitud"] = solicitud
    if _ESTADO["activo"]:
        return
    socket.socket.connect = _connect
    socket.socket.connect_ex = _connect_ex
    socket.getaddrinfo = _getaddrinfo
    socket.create_connection = _create_connection
    _ESTADO["activo"] = True


def desactivar():
    socket.socket.connect = _original["connect"]
    socket.socket.connect_ex = _original["connect_ex"]
    socket.getaddrinfo = _original["getaddrinfo"]
    socket.create_connection = _original["create_connection"]
    _ESTADO["activo"] = False


def estado():
    return dict(_ESTADO)


def probar_salida(destino="huggingface.co", puerto=443, solicitud="prueba-red"):
    """Intenta una conexión externa a propósito. Con el guardia activo debe quedar bloqueada."""
    activar(solicitud)
    try:
        socket.create_connection((destino, puerto), timeout=3).close()
        return {"destino": destino, "bloqueada": False}
    except PermissionError as e:
        return {"destino": destino, "bloqueada": True, "detalle": str(e)}
    except OSError as e:
        return {"destino": destino, "bloqueada": False, "detalle": f"no bloqueada por el guardia: {e}"}
