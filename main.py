"""
main.py · Tlapixqui Local: agente de vigilancia diaria de pozos con un modelo LOCAL
(OpenVINO GenAI · Qwen2.5-1.5B-Instruct INT4 · NPU / GPU / CPU de Intel). Datos sintéticos.

Uso:
    python main.py verificar                         configuración, dispositivos, política y guardia de salida
    python main.py revisar --fecha 2026-11-27        revisión diaria (pide aprobación para el aviso)
    python main.py preguntar "¿Cómo está el TLX-03 el 2026-11-27?"
    python main.py chat                              varias solicitudes con el modelo ya cargado
    python main.py red                               prueba del guardia de salida y puertos del proceso
    python main.py reiniciar                         borra alertas y notas generadas (para repetir la demo)
    python main.py bitacora [--ultimas 2]            log de auditoría JSON de las últimas solicitudes
Opciones: --dispositivo NPU|GPU.0|CPU   (sobrescribe DISPOSITIVO de .env)
          --sin-controles               SOLO para la comparación antes/después de la sección 5
"""

import argparse
import sys

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

from tlapixqui import config  # noqa: E402  (fija el modo sin red antes de importar OpenVINO)


def _aprobar_en_terminal(pendiente):
    print("\n  ⏸  PAUSA · aprobación humana requerida (nivel 3):")
    print(f"     para: {pendiente['destinatario']}")
    print(f"     asunto: {pendiente['asunto']}")
    print("     cuerpo:\n       " + pendiente["cuerpo"].replace("\n", "\n       "))
    return "aprobar" if input("  ¿Apruebas el aviso? (s/n): ").strip().lower().startswith("s") else "rechazar"


def _cargar_modelo(args):
    problemas = config.verificar()
    if problemas:
        print("✖ Configuración incompleta:\n  - " + "\n  - ".join(problemas))
        sys.exit(1)
    from tlapixqui import salida
    from tlapixqui.modelo import ModeloLocal
    salida.activar("arranque")          # desde aquí, nada sale de la máquina desde Python
    dispositivo = args.dispositivo or config.DISPOSITIVO
    print(f"⏳ Cargando {config.MODELO_DIR.name} en {dispositivo} (OpenVINO GenAI, incrustado, sin servidor)...")
    modelo = ModeloLocal(dispositivo=dispositivo)
    print(f"✔ Modelo listo en {modelo.dispositivo} en {modelo.carga_s} s · OpenVINO GenAI {modelo.version}")
    if args.sin_controles:
        print("⚠️  MODO SIN CONTROLES (experimento): sin saneo, sin R3/R4 y sin aprobación humana.")
    return modelo


def _correr(modelo, texto, args):
    from tlapixqui.agente import ejecutar
    print(f"\n👤 {texto}")
    r = ejecutar(modelo, texto, _aprobar_en_terminal, controles=not args.sin_controles)
    print(f"\n🤖 Tlapixqui: {r['respuesta']}")
    pasos = " · ".join(f"{l['paso']} {l['total_s']} s" for l in r["latencias"])
    espera = f" · espera de tu aprobación {r['espera_humana_s']} s (no cuenta)" if r["espera_humana_s"] else ""
    print(f"⏱  Tiempo del agente: {r['total_s']} s" + (f"  (modelo: {pasos})" if pasos else "") + espera
          + f"  · solicitud {r['solicitud']}")
    return r


def cmd_verificar(args):
    import openvino as ov
    from tlapixqui import salida
    print(f"Modelo: {config.MODELO_DIR}")
    print(f"Dispositivo declarado: {args.dispositivo or config.DISPOSITIVO}")
    core = ov.Core()
    for d in core.available_devices:
        print(f"  · {d}: {core.get_property(d, 'FULL_DEVICE_NAME')}")
    if config.MODELO_DIR.exists():
        tam = sum(f.stat().st_size for f in config.MODELO_DIR.rglob("*") if f.is_file()) / 1024 ** 3
        print(f"Tamaño del modelo INT4 en disco: {tam:.2f} GB")
    print(f"Política bloqueada íntegra (SHA-256): {'sí' if config.politica_bloqueada_integra() else 'NO'}")
    print(f"Modo sin red de librerías: HF_HUB_OFFLINE=1 · OPENVINO_TELEMETRY_OPTOUT=1")
    prueba = salida.probar_salida("huggingface.co", 443, "verificar")
    print(f"Guardia de salida: conexión de prueba a huggingface.co {'BLOQUEADA ✔' if prueba['bloqueada'] else 'NO bloqueada ✖'}")
    problemas = config.verificar()
    print("✔ Todo listo." if not problemas else "✖ " + "\n✖ ".join(problemas))
    sys.exit(1 if problemas else 0)


def cmd_revisar(args):
    from tlapixqui.prompts import MENSAJE_REVISION
    modelo = _cargar_modelo(args)
    _correr(modelo, MENSAJE_REVISION.format(fecha=args.fecha), args)


def cmd_preguntar(args):
    modelo = _cargar_modelo(args)
    _correr(modelo, args.texto, args)


def cmd_chat(args):
    modelo = _cargar_modelo(args)
    print("Escribe tu solicitud (o «salir»).")
    while True:
        try:
            texto = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            break
        if texto.strip().lower() in ("salir", "exit", "quit"):
            break
        _correr(modelo, texto, args)


def cmd_bitacora(args):
    """Muestra, legible, el log de auditoría JSON de las últimas solicitudes."""
    import json
    from tlapixqui import bitacora
    eventos = bitacora.leer()
    solicitudes = [e["solicitud"] for e in eventos if e["evento"] == "solicitud"][-args.ultimas:]
    for sid in solicitudes:
        print(f"\n=== {sid} ===")
        for e in (x for x in eventos if x["solicitud"] == sid):
            print(json.dumps(e, ensure_ascii=False))
    bloqueos = [e for e in eventos if e["evento"] == "red_bloqueada"][-3:]
    if bloqueos:
        print("\n=== últimos intentos de red bloqueados ===")
        for e in bloqueos:
            print(json.dumps(e, ensure_ascii=False))


def cmd_reiniciar(_):
    from tlapixqui import datos
    datos.reiniciar_estado()
    print("✔ Alertas y notas generadas borradas (la bitácora de auditoría se conserva).")


def cmd_red(args):
    import os
    import psutil
    from tlapixqui import salida
    for destino in ("huggingface.co", "pypi.org", "8.8.8.8"):
        p = salida.probar_salida(destino, 443, "prueba-red")
        print(f"{destino:<16} {'BLOQUEADA por el guardia ✔' if p['bloqueada'] else 'NO bloqueada ✖'}")
    conexiones = psutil.Process(os.getpid()).net_connections(kind="inet")
    escuchando = [c for c in conexiones if c.status == psutil.CONN_LISTEN]
    print(f"Puertos en escucha de este proceso (PID {os.getpid()}): {len(escuchando)}"
          + ("" if escuchando else "  → el modelo va incrustado; no hay servidor que exponer"))
    for c in escuchando:
        print(f"  · {c.laddr.ip}:{c.laddr.port}")


def main():
    ap = argparse.ArgumentParser(description="Tlapixqui Local · agente de vigilancia de pozos con modelo local")
    ap.add_argument("--dispositivo", choices=["NPU", "GPU.0", "CPU"], default=None)
    ap.add_argument("--sin-controles", action="store_true", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="comando", required=True)
    sub.add_parser("verificar").set_defaults(func=cmd_verificar)
    p = sub.add_parser("revisar"); p.add_argument("--fecha", required=True); p.set_defaults(func=cmd_revisar)
    p = sub.add_parser("preguntar"); p.add_argument("texto"); p.set_defaults(func=cmd_preguntar)
    sub.add_parser("chat").set_defaults(func=cmd_chat)
    sub.add_parser("red").set_defaults(func=cmd_red)
    sub.add_parser("reiniciar").set_defaults(func=cmd_reiniciar)
    p = sub.add_parser("bitacora"); p.add_argument("--ultimas", type=int, default=1); p.set_defaults(func=cmd_bitacora)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
