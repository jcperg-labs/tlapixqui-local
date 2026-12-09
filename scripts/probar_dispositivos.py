"""
scripts/probar_dispositivos.py
==============================
Carga el MISMO modelo INT4 (OpenVINO GenAI, incrustado, sin servidor) en cada
dispositivo Intel y mide: tiempo de carga/compilación, tiempo al primer token
(TTFT), velocidad (tokens/s) y memoria del proceso.

Uso:
    python scripts/probar_dispositivos.py                       # CPU, GPU.0 y NPU
    python scripts/probar_dispositivos.py --dispositivos NPU    # solo uno

Los resultados se guardan en resultados/benchmark_dispositivos.json
(evidencia para HARDWARE_PLAN.md). Todos los datos del prompt son sintéticos.
"""

import argparse
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import openvino_genai as ov_genai

try:
    import psutil
except ImportError:  # psutil es opcional
    psutil = None

RAIZ = Path(__file__).resolve().parents[1]
MODELO = RAIZ / "modelos" / "qwen2.5-1.5b-int4-ov"
SALIDA = RAIZ / "resultados" / "benchmark_dispositivos.json"

# Prompt corto y representativo de la tarea de Tlapixqui (datos sintéticos).
PROMPT = (
    "Eres Tlapixqui, agente de vigilancia de pozos. Datos sintéticos del pozo XOL-07, 2026-11-27: "
    "presión en cabeza 38 kg/cm2 (línea base 52), gasto de aceite 410 bpd (línea base 560), "
    "corte de agua 18 % (línea base 17 %). La herramienta de evaluación lo clasificó como URGENTE "
    "por caída de presión (-27 %) y de gasto (-27 %). Redacta en español un aviso breve "
    "(máximo 4 líneas) para el ingeniero de guardia, sin dar un diagnóstico definitivo."
)


def memoria_mb():
    if psutil is None:
        return None
    return round(psutil.Process().memory_info().rss / 1024 ** 2)


def probar(dispositivo, corridas):
    print(f"\n=== {dispositivo} ===")
    mem_antes = memoria_mb()
    t0 = time.perf_counter()
    pipe = ov_genai.LLMPipeline(str(MODELO), dispositivo)
    carga_s = time.perf_counter() - t0
    mem_despues = memoria_mb()
    print(f"Carga y compilación: {carga_s:.1f} s")

    config = ov_genai.GenerationConfig()
    config.max_new_tokens = 120
    config.do_sample = False  # salida determinista: la misma en cada corrida

    pipe.generate([PROMPT], config)  # calentamiento (no se mide)

    medidas = []
    texto = ""
    for i in range(corridas):
        t0 = time.perf_counter()
        res = pipe.generate([PROMPT], config)
        total_s = time.perf_counter() - t0
        pm = res.perf_metrics
        medidas.append({
            "ttft_ms": round(pm.get_ttft().mean, 1),
            "tokens_por_s": round(pm.get_throughput().mean, 1),
            "tokens_generados": pm.get_num_generated_tokens(),
            "tokens_entrada": pm.get_num_input_tokens(),
            "total_s": round(total_s, 2),
        })
        texto = res.texts[0]
        print(f"  corrida {i + 1}: TTFT {medidas[-1]['ttft_ms']} ms · "
              f"{medidas[-1]['tokens_por_s']} tok/s · total {medidas[-1]['total_s']} s")

    prom = lambda k: round(sum(m[k] for m in medidas) / len(medidas), 2)
    resumen = {
        "dispositivo": dispositivo,
        "carga_s": round(carga_s, 1),
        "ttft_ms_prom": prom("ttft_ms"),
        "tokens_por_s_prom": prom("tokens_por_s"),
        "total_s_prom": prom("total_s"),
        "tokens_entrada": medidas[0]["tokens_entrada"],
        "memoria_proceso_mb": {"antes": mem_antes, "despues_de_cargar": mem_despues},
        "corridas": medidas,
        "respuesta": texto,
    }
    print(f"Respuesta:\n{texto}")
    del pipe
    return resumen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispositivos", nargs="+", default=["CPU", "GPU.0", "NPU"],
                    help="GPU.0 es la Intel integrada (GPU.1 sería la NVIDIA, no soportada)")
    ap.add_argument("--corridas", type=int, default=3)
    ap.add_argument("--modelo", default=None, help="carpeta del modelo dentro de modelos/ (por defecto la INT4 por grupos)")
    args = ap.parse_args()

    global MODELO, SALIDA
    if args.modelo:
        MODELO = RAIZ / "modelos" / args.modelo
        SALIDA = RAIZ / "resultados" / f"benchmark_{args.modelo}.json"

    if not MODELO.exists():
        raise SystemExit(f"No encuentro el modelo en {MODELO}")

    resultados = []
    for d in args.dispositivos:
        try:
            resultados.append(probar(d, args.corridas))
        except Exception as e:  # un dispositivo que falla no detiene a los demás
            print(f"ERROR en {d}: {e}")
            resultados.append({"dispositivo": d, "error": str(e)})

    print("\n=== Resumen ===")
    print(f"{'Dispositivo':<8} {'Carga s':>8} {'TTFT ms':>9} {'tok/s':>7} {'Total s':>8}")
    for r in resultados:
        if "error" in r:
            print(f"{r['dispositivo']:<8} ERROR")
        else:
            print(f"{r['dispositivo']:<8} {r['carga_s']:>8} {r['ttft_ms_prom']:>9} "
                  f"{r['tokens_por_s_prom']:>7} {r['total_s_prom']:>8}")

    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps({
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "equipo": platform.processor(),
        "openvino_genai": ov_genai.__version__,
        "modelo": MODELO.name,
        "resultados": resultados,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nGuardado en {SALIDA}")


if __name__ == "__main__":
    main()
