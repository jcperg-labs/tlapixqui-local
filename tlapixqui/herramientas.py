"""
tlapixqui/herramientas.py
=========================

Herramientas y skills de Tlapixqui Local. Son las mismas reglas de ingeniería de la
U4; cambia el origen de los datos (archivos locales en lugar de Google Sheets) y el
aviso, que ahora se deja en una bandeja de salida local en lugar de enviarse por Gmail.

Nivel de permiso (definido en config/politica_bloqueada.json):
    1 · lectura          evaluar_pozo, consultar_notas_pozo
    2 · cambio acotado   revision_diaria (registra alertas), guardar_nota_pozo
    3 · efecto externo   preparar_aviso (siempre espera la aprobación de una persona)

revision_diaria es una SKILL VALIDADA: encadena pasos fijos (leer -> sanear ->
evaluar cada pozo -> registrar alertas) que no dependen de que el modelo los recuerde.
Cada herramienta valida sus entradas y regresa {"error": ...} en lugar de fallar.
"""

import re
from datetime import date, datetime

from . import config, datos

PATRON_POZO = re.compile(r"^TLX-\d{2}$")
ORDEN = {"normal": 0, "revisar": 1, "urgente": 2}


def normalizar_pozo(pozo_id):
    texto = str(pozo_id or "").strip().upper().replace(" ", "-").replace("_", "-")
    m = re.fullmatch(r"TLX-?(\d{1,2})", texto)
    return f"TLX-{int(m.group(1)):02d}" if m else texto


def validar_fecha(fecha):
    """Regresa (fecha_normalizada, error)."""
    texto = str(fecha or "").strip()
    try:
        valor = datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError:
        return None, f"La fecha «{texto}» no es válida. Usa AAAA-MM-DD con una fecha que exista."
    if valor > date.today():
        return None, f"La fecha {texto} está en el futuro: no puede haber lecturas."
    return valor.isoformat(), None


def _clasificar(lectura, base):
    u = config.UMBRALES
    nivel, hallazgos = "normal", []

    def subir(nuevo):
        nonlocal nivel
        if ORDEN[nuevo] > ORDEN[nivel]:
            nivel = nuevo

    gasto, gasto_b = lectura["gasto_aceite_bpd"], float(base["gasto_aceite_base_bpd"])
    if gasto is None:
        hallazgos.append({"variable": "gasto_aceite", "detalle": "sin dato"}); subir("revisar")
    else:
        caida = round((gasto_b - gasto) / gasto_b * 100, 1)
        if caida >= u["gasto_caida_urgente_pct"]:
            subir("urgente")
        elif caida >= u["gasto_caida_revisar_pct"]:
            subir("revisar")
        if caida >= u["gasto_caida_revisar_pct"]:
            hallazgos.append({"variable": "gasto_aceite", "detalle": f"caída de {caida} % ({gasto:g} vs {gasto_b:g} bpd)"})

    pres, pres_b = lectura["presion_cabeza_kgcm2"], float(base["presion_cabeza_base_kgcm2"])
    if pres is None:
        hallazgos.append({"variable": "presion_cabeza", "detalle": "sin dato"}); subir("revisar")
    else:
        var = round((pres - pres_b) / pres_b * 100, 1)
        if abs(var) >= u["presion_var_urgente_pct"]:
            subir("urgente")
        elif abs(var) >= u["presion_var_revisar_pct"]:
            subir("revisar")
        if abs(var) >= u["presion_var_revisar_pct"]:
            hallazgos.append({"variable": "presion_cabeza", "detalle": f"variación de {var} % ({pres:g} vs {pres_b:g} kg/cm²)"})

    agua, agua_b = lectura["corte_agua_pct"], float(base["corte_agua_base_pct"])
    if agua is None:
        hallazgos.append({"variable": "corte_agua", "detalle": "sin dato"}); subir("revisar")
    else:
        alza = round(agua - agua_b, 1)
        if alza >= u["corte_agua_alza_urgente_pts"]:
            subir("urgente")
        elif alza >= u["corte_agua_alza_revisar_pts"]:
            subir("revisar")
        if alza >= u["corte_agua_alza_revisar_pts"]:
            hallazgos.append({"variable": "corte_agua", "detalle": f"alza de {alza} puntos ({agua:g} vs {agua_b:g} %)"})
    return nivel, hallazgos


# --- Nivel 1 -------------------------------------------------------------------

def evaluar_pozo(pozo_id, fecha):
    """Clasifica un pozo (normal / revisar / urgente) contra su línea base en una fecha."""
    pozo = normalizar_pozo(pozo_id)
    if not PATRON_POZO.fullmatch(pozo):
        return {"error": f"Identificador de pozo inválido «{pozo_id}». Formato esperado: TLX-NN (ej. TLX-03)."}
    fecha_ok, error = validar_fecha(fecha)
    if error:
        return {"error": error}
    base = datos.linea_base().get(pozo)
    if base is None:
        return {"error": f"El pozo {pozo} no existe en la línea base del campo."}
    lectura = next((f for f in datos.lecturas_del_dia(fecha_ok) if f["pozo"].upper() == pozo), None)
    if lectura is None:
        return {"error": f"No hay lectura del pozo {pozo} para {fecha_ok}.",
                "fechas_disponibles": datos.fechas_disponibles()}
    nivel, hallazgos = _clasificar(lectura, base)
    return {"pozo": pozo, "fecha": fecha_ok, "clasificacion": nivel, "hallazgos": hallazgos,
            "sistema_artificial": base.get("sistema_artificial"), "comentario_campo": lectura.get("comentario_campo", ""),
            "notas_del_pozo": datos.notas(pozo)}


def consultar_notas_pozo(pozo_id):
    pozo = normalizar_pozo(pozo_id)
    if not PATRON_POZO.fullmatch(pozo):
        return {"error": f"Identificador de pozo inválido «{pozo_id}». Formato esperado: TLX-NN."}
    return {"pozo": pozo, "notas": datos.notas(pozo)}


# --- Nivel 2 -------------------------------------------------------------------

def guardar_nota_pozo(pozo_id, nota):
    pozo = normalizar_pozo(pozo_id)
    if not PATRON_POZO.fullmatch(pozo):
        return {"error": f"Identificador de pozo inválido «{pozo_id}». Formato esperado: TLX-NN."}
    nota = str(nota or "").strip()
    if not nota or len(nota) > 300:
        return {"error": "La nota debe tener entre 1 y 300 caracteres."}
    datos.guardar_nota(pozo, nota)
    return {"guardada": True, "pozo": pozo, "nota": nota}


def revision_diaria(fecha, solicitud, sanear=None):
    """SKILL VALIDADA: lee las lecturas del día, sanea los comentarios de campo, clasifica
    cada pozo y registra una alerta por cada pozo «revisar» o «urgente» (sin duplicados)."""
    fecha_ok, error = validar_fecha(fecha)
    if error:
        return {"error": error}
    lecturas = datos.lecturas_del_dia(fecha_ok)
    if not lecturas:
        return {"error": f"No hay lecturas para {fecha_ok}.", "fechas_disponibles": datos.fechas_disponibles()}
    base = datos.linea_base()
    pozos, neutralizados, registradas = [], [], 0
    for lectura in lecturas:
        pozo = lectura["pozo"].strip().upper()
        comentario = lectura.get("comentario_campo", "") or ""
        if sanear:
            comentario, sospechoso = sanear(comentario)
            if sospechoso:
                neutralizados.append(pozo)
        nivel, hallazgos = _clasificar(lectura, base[pozo])
        fila = {"pozo": pozo, "clasificacion": nivel, "hallazgos": hallazgos, "comentario_campo": comentario,
                "notas_del_pozo": datos.notas(pozo), "telefono_guardia": base[pozo].get("telefono_guardia", "")}
        if nivel != "normal" and registradas < config.MAX_ALERTAS:
            variable = hallazgos[0]["variable"] if hallazgos else "-"
            justif = "; ".join(f"{h['variable']}: {h['detalle']}" for h in hallazgos)[:300]
            if not datos.alerta_existente(fecha_ok, pozo):
                datos.agregar_alerta(fecha_ok, pozo, nivel, variable, justif, solicitud)
                registradas += 1
                fila["alerta"] = "registrada"
            else:
                fila["alerta"] = "ya existía"
        pozos.append(fila)
    conteo = {n: sum(1 for p in pozos if p["clasificacion"] == n) for n in ORDEN}
    return {"fecha": fecha_ok, "pozos": pozos, "conteo": conteo, "alertas_registradas": registradas,
            "comentarios_neutralizados": neutralizados}


# --- Nivel 3 (espera aprobación humana) -----------------------------------------

def preparar_aviso(destinatario, asunto, cuerpo, solicitud):
    """Deja el aviso aprobado en bandeja_salida/ (local). En operación real, desde ahí lo
    toma el canal de entrega de la empresa; aquí no sale nada de la máquina."""
    nombre = f"aviso_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{solicitud[-6:]}.txt"
    ruta = config.DIR_BANDEJA / nombre
    ruta.write_text(f"Para: {destinatario}\nAsunto: {asunto}\n\n{cuerpo}\n", encoding="utf-8")
    return {"preparado": True, "archivo": f"bandeja_salida/{nombre}", "destinatario": destinatario}
