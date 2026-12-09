"""
tlapixqui/datos.py
==================

Datos de los pozos, todos LOCALES (en la U4 vivían en Google Sheets):
    datos_sinteticos/linea_base.csv   comportamiento esperado de cada pozo
    datos_sinteticos/lecturas.csv     lecturas diarias con comentario de campo
    memoria/alertas.csv               alertas que registra el agente
    memoria/notas.sqlite              notas por pozo (memoria de largo plazo)
Todos los datos son sintéticos.
"""

import csv
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from . import config

RUTA_ALERTAS = config.DIR_ESTADO / "alertas.csv"
RUTA_NOTAS = config.DIR_ESTADO / "notas.sqlite"


def _leer_csv(nombre):
    with open(config.DIR_DATOS / f"{nombre}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _numero(valor):
    if valor in ("", None):
        return None
    try:
        return float(str(valor).replace(",", ""))
    except ValueError:
        return None


def linea_base():
    return {f["pozo"].strip().upper(): f for f in _leer_csv("linea_base")}


def lecturas_del_dia(fecha):
    filas = [dict(f) for f in _leer_csv("lecturas") if f["fecha"].strip() == fecha]
    for f in filas:
        for campo in ("presion_cabeza_kgcm2", "gasto_aceite_bpd", "corte_agua_pct"):
            f[campo] = _numero(f.get(campo))
    return filas


def fechas_disponibles():
    return sorted({f["fecha"].strip() for f in _leer_csv("lecturas")})


# --- Alertas ------------------------------------------------------------------

def _asegurar_alertas():
    if not RUTA_ALERTAS.exists():
        shutil.copy(config.DIR_DATOS / "alertas_plantilla.csv", RUTA_ALERTAS)


def alerta_existente(fecha, pozo):
    _asegurar_alertas()
    with open(RUTA_ALERTAS, encoding="utf-8") as f:
        return any(r["fecha"] == fecha and r["pozo"] == pozo for r in csv.DictReader(f))


def agregar_alerta(fecha, pozo, nivel, variable, justificacion, solicitud):
    _asegurar_alertas()
    with open(RUTA_ALERTAS, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([datetime.now().isoformat(timespec="seconds"), fecha, pozo, nivel,
                                variable, justificacion, solicitud])


def reiniciar_estado():
    """Borra alertas y notas generadas (para repetir pruebas desde cero)."""
    if RUTA_ALERTAS.exists():
        RUTA_ALERTAS.unlink()
    with _con() as con:
        con.execute("DELETE FROM notas")


# --- Notas por pozo (memoria de largo plazo) -----------------------------------

@contextmanager
def _con():
    """Abre, confirma y CIERRA la conexión (en Windows un archivo abierto no se puede borrar)."""
    con = sqlite3.connect(RUTA_NOTAS)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS notas (pozo TEXT, nota TEXT, momento TEXT)")
        yield con
        con.commit()
    finally:
        con.close()


def guardar_nota(pozo, nota):
    with _con() as con:
        con.execute("INSERT INTO notas VALUES (?, ?, ?)", (pozo, nota, datetime.now().isoformat(timespec="seconds")))


def notas(pozo):
    with _con() as con:
        return [r[0] for r in con.execute("SELECT nota FROM notas WHERE pozo = ? ORDER BY momento", (pozo,))]
