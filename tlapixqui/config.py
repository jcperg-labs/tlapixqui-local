"""
tlapixqui/config.py
===================

Configuración de Tlapixqui Local. Se lee de .env (nunca del código) y de los
dos archivos de política en config/:

    config/politica_bloqueada.json   -> reglas de seguridad que NO se ajustan.
                                        Se verifica su hash SHA-256 al arrancar.
    config/politica_ajustable.json   -> umbrales y límites que el equipo sí puede afinar.

En esta versión no hay llaves ni servicios en la nube: todo corre en la máquina.
"""

import hashlib
import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env(ruta):
    """Lector mínimo de .env (sin dependencias). No sobrescribe variables ya definidas."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip())


_cargar_env(RAIZ / ".env")

# Nada sale a internet desde las librerías de modelos: se fija ANTES de importarlas.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("OPENVINO_TELEMETRY_OPTOUT", "1")

# --- Modelo local -----------------------------------------------------------
MODELO_DIR = (RAIZ / os.getenv("MODELO_DIR", "modelos/qwen2.5-1.5b-int4-ov")).resolve()
DISPOSITIVO = os.getenv("DISPOSITIVO", "CPU").strip()            # CPU (elegido con datos) | NPU | GPU.0
NPU_MAX_PROMPT_LEN = int(os.getenv("NPU_MAX_PROMPT_LEN", "1024"))
NPU_MIN_RESPONSE_LEN = int(os.getenv("NPU_MIN_RESPONSE_LEN", "256"))

# --- Carpetas de trabajo (todas locales; ninguna se sube al repositorio) -----
DIR_DATOS = RAIZ / "datos_sinteticos"
DIR_ESTADO = RAIZ / "memoria"            # alertas registradas y notas por pozo
DIR_BITACORA = RAIZ / "bitacora"         # log de auditoría en JSON
DIR_BANDEJA = RAIZ / "bandeja_salida"    # avisos aprobados, listos para entregarse
for _carpeta in (DIR_ESTADO, DIR_BITACORA, DIR_BANDEJA):
    _carpeta.mkdir(exist_ok=True)

# --- Política como configuración --------------------------------------------
RUTA_BLOQUEADA = RAIZ / "config" / "politica_bloqueada.json"
RUTA_HASH_BLOQUEADA = RAIZ / "config" / "politica_bloqueada.sha256"
RUTA_AJUSTABLE = RAIZ / "config" / "politica_ajustable.json"


def hash_politica(ruta=RUTA_BLOQUEADA):
    """Hash de la forma canónica del JSON: no cambia por espacios ni por saltos de línea de Windows."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    canonico = json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def politica_bloqueada_integra():
    esperado = RUTA_HASH_BLOQUEADA.read_text(encoding="utf-8").split()[0].strip()
    return hash_politica() == esperado


BLOQUEADA = json.loads(RUTA_BLOQUEADA.read_text(encoding="utf-8"))
AJUSTABLE = json.loads(RUTA_AJUSTABLE.read_text(encoding="utf-8"))

TIER = BLOQUEADA["herramientas_permitidas"]
NIVEL_APROBACION = BLOQUEADA["aprobacion_humana_desde_nivel"]
RED_PERMITIDA = set(BLOQUEADA["red_permitida"])
DESTINATARIOS_PERMITIDOS = set(BLOQUEADA["destinatarios_permitidos"])
MAX_AVISOS = BLOQUEADA["max_avisos_por_solicitud"]

UMBRALES = AJUSTABLE["umbrales"]
MAX_ALERTAS = AJUSTABLE["max_alertas_por_solicitud"]
MAX_LARGO_ENTRADA = AJUSTABLE["max_largo_entrada"]
MAX_TOKENS_PLAN = AJUSTABLE["max_tokens_plan"]
MAX_TOKENS_TEXTO = AJUSTABLE["max_tokens_texto"]
MAX_TOKENS_AVISO = AJUSTABLE["max_tokens_aviso"]


def verificar():
    """Lista de problemas de configuración (vacía si todo está bien)."""
    problemas = []
    if not MODELO_DIR.exists():
        problemas.append(f"No encuentro el modelo en {MODELO_DIR}. Revisa MODELO_DIR en .env y el README.")
    elif not (MODELO_DIR / "openvino_model.xml").exists():
        problemas.append(f"{MODELO_DIR} no parece un modelo OpenVINO (falta openvino_model.xml).")
    if DISPOSITIVO not in ("NPU", "CPU", "GPU", "GPU.0"):
        problemas.append(f"DISPOSITIVO «{DISPOSITIVO}» no soportado. Usa NPU, GPU.0 o CPU.")
    if not politica_bloqueada_integra():
        problemas.append("La política bloqueada fue modificada (el hash SHA-256 no coincide). "
                         "Tlapixqui no arranca con reglas de seguridad alteradas.")
    return problemas
