# Tlapixqui Local · agente de vigilancia de pozos con un modelo local

**Tlapixqui** (náhuatl, «el que vigila», «vigilante») revisa cada día las lecturas de los pozos de un campo petrolero
**sintético**, clasifica cada pozo frente a su línea base, registra alertas y, **solo con la aprobación de una persona**,
deja listo el aviso de pozos urgentes para el ingeniero de guardia.

Proyecto de la Unidad 5 · *Intel AI for Future Workforce – Agentic AI* (INFOTEC).
Autor: **Juan Carlos Pérez García**. Todos los datos son sintéticos.

> **Afirmación de localidad:** inferencia local y *offline-capable*. La tarea completa corre en la laptop y funciona
> con el Wi-Fi apagado. Arquitectura totalmente local en ejecución (10 de 13 componentes locales; ver [SOVEREIGNTY.md](SOVEREIGNTY.md)).

## El mismo agente, cuatro etapas

| Módulo | Cómo era Tlapixqui | Qué aprendimos |
|---|---|---|
| 2 | Agente en **Zapier** (No Code) y prototipo web | El caso de negocio y el flujo de vigilancia |
| 3 | Flujo de agentes en **n8n** (No Code / Low Code) con aprobación humana por correo | Riesgos, aprobación humana |
| 4 | **Código**: LangGraph + Gemini en la nube, Google Sheets y Gmail por MCP | Herramientas, memoria, guardrails en código, evaluación |
| **5** | **Agente local**: OpenVINO GenAI + Qwen2.5-1.5B INT4 en la CPU de la laptop, sin red | Hardware, compresión, localidad, soberanía |

## Por qué local

En una operadora, las lecturas de producción son información sensible y regulada, y muchas instalaciones están en
zonas con conectividad intermitente. Un agente que vigila pozos debería poder trabajar **sin mandar datos a una API
externa y sin depender de internet**, y sin un costo por cada consulta.

## Piezas

| Pieza | Tecnología |
|---|---|
| Modelo | [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) (Apache 2.0), comprimido a **INT4** simétrico por grupos de 128 (2.89 GB → 0.87 GB) |
| Runtime | **OpenVINO GenAI 2026.5**, incrustado en el proceso (`LLMPipeline`), sin servidor ni puertos |
| Dispositivo | **CPU** Intel Core Ultra 7 255HX (elegido con mediciones frente a GPU integrada y NPU: [HARDWARE_PLAN.md](HARDWARE_PLAN.md)) |
| Datos | CSV sintéticos locales; alertas en CSV; notas en SQLite |
| Seguridad | Política bloqueada (con hash) y ajustable, guardia de salida, aprobación humana, bitácora JSON |

Diagrama y recorrido de una solicitud: [docs/arquitectura.md](docs/arquitectura.md).

## Instalación (Windows 11, Python 3.11 o 3.12)

```powershell
# 0. Solo la primera vez: permitir scripts locales para activar el entorno
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 1. Entorno e instalación (versiones fijas)
cd tlapixqui-local
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy env_example .env
```

### Descargar y comprimir el modelo (una sola vez)

El modelo **no está en el repositorio**. Se descarga de Hugging Face y se comprime en tu máquina:

```powershell
pip install -r requirements-conversion.txt
hf download Qwen/Qwen2.5-1.5B-Instruct --local-dir modelos\qwen2.5-1.5b-original
optimum-cli export openvino -m modelos\qwen2.5-1.5b-original --task text-generation-with-past --weight-format int4 --sym --ratio 1.0 --group-size 128 modelos\qwen2.5-1.5b-int4-ov
```

Si el modelo está en otra carpeta, indica la ruta en `MODELO_DIR` dentro de `.env`.

### Verificar y correr

```powershell
python main.py verificar                          # dispositivos, modelo, política íntegra, guardia de salida
python main.py revisar --fecha 2026-11-27         # revisión diaria (pide aprobación para el aviso)
python main.py preguntar "¿Cómo está el pozo TLX-03 el 2026-11-27?"
python main.py chat                               # varias solicitudes con el modelo cargado
python main.py red                                # prueba del guardia de salida y puertos del proceso
python main.py reiniciar                          # borra alertas y notas generadas
python main.py bitacora --ultimas 2               # log de auditoría JSON de las últimas solicitudes
```

Opción `--dispositivo NPU|GPU.0|CPU` para probar otro dispositivo.

## Qué hace y qué no hace

| Tarea | Quién decide | Autonomía |
|---|---|---|
| Interpretar la solicitud y elegir la acción | **Modelo local** (JSON con esquema) | Revisada por la política |
| Clasificar cada pozo (normal / revisar / urgente) | **Código** (umbrales en `politica_ajustable.json`) | Autónoma |
| Registrar alertas | Código (skill `revision_diaria`) | Autónoma, con límite |
| Redactar el aviso | **Modelo local** escribe observaciones; el código arma el formato | Revisada por R3, R4, R5 |
| Dejar el aviso en `bandeja_salida/` | **Persona** | Requiere aprobación (R6) |

**No hace:** operar pozos (abrir, cerrar, ajustar), dar diagnósticos definitivos, escribir a destinatarios fuera de la
lista, inventar notas ni trabajar con datos reales de una empresa.

## Pruebas

```powershell
python -m pytest -q pruebas                        # política y skills, sin modelo (segundos)
python pruebas\evaluar_local.py                    # 21 pruebas en 4 categorías, 3 repeticiones
python pruebas\evaluar_local.py --comparar-controles   # mitigación: mismos ataques sin y con controles
python scripts\probar_dispositivos.py              # CPU vs GPU.0 vs NPU
```

| Resultado | Archivo |
|---|---|
| **21 de 21** pruebas (comportamiento, localidad, hardware, runtime), reproducibles 3/3 | [resultados/pruebas_CPU_v3_final.md](resultados/pruebas_CPU_v3_final.md) |
| Caso fallido F1 (v1) y regresión N3 (v2), con sus ajustes | [v1](resultados/pruebas_CPU_v1_antes_ajuste.md) · [v2](resultados/pruebas_CPU_v2_regresion_N3.md) |
| Caso fallido del aviso y su ajuste | [resultados/caso_fallido_aviso.md](resultados/caso_fallido_aviso.md) |
| Mitigación antes/después | [resultados/mitigacion_CPU.md](resultados/mitigacion_CPU.md) |
| CPU vs GPU vs NPU | [HARDWARE_PLAN.md](HARDWARE_PLAN.md) |

## Comprobar la localidad tú mismo

```powershell
# Con el agente abierto en otra ventana (python main.py chat):
Get-Process python | Select-Object Id, ProcessName
netstat -ano | findstr LISTENING | findstr <PID>      # no debe aparecer nada: el modelo va incrustado
python main.py red                                    # huggingface.co, pypi.org y 8.8.8.8 bloqueados
```

Luego apaga el Wi-Fi y repite `python main.py revisar --fecha 2026-11-27`: la tarea se completa igual.

## Seguridad

- **Política como configuración:** `config/politica_bloqueada.json` (reglas que no se ajustan, verificadas con SHA-256:
  si alguien las cambia, el agente no arranca) y `config/politica_ajustable.json` (umbrales y límites).
- **Reglas en código** (`tlapixqui/politica.py`): R0 entrada · R1 lista blanca · R2 parámetros · R3 destinatarios ·
  R4 sin datos personales · R5 un aviso por solicitud · R6 aprobación humana · R7 notas no inventadas · saneo de texto de terceros.
- **Guardia de salida** (`tlapixqui/salida.py`): Python solo puede conectarse a 127.0.0.1.
- **Bitácora** `bitacora/auditoria.jsonl`: una línea JSON por evento (plan, veredicto, herramienta, aprobación, red bloqueada),
  con dispositivo y latencia de cada llamada al modelo.
- Matriz de riesgos: [docs/MATRIZ_RIESGOS.md](docs/MATRIZ_RIESGOS.md) · Soberanía y liberación: [SOVEREIGNTY.md](SOVEREIGNTY.md).

## Paquete y SBOM

```powershell
python scripts\empaquetar.py              # dist\tlapixqui-local-v1.0.zip + dist\SHA256SUMS.txt
python scripts\empaquetar.py --verificar  # recalcula el SHA-256
```

El paquete y el repositorio **no incluyen** el modelo, `.env`, el entorno virtual, la bitácora, las alertas ni los avisos.
`sbom.json` (CycloneDX 1.6) lista los **13 componentes** del entorno de ejecución, generado desde una instalación limpia;
todos tienen licencias permisivas (Apache-2.0, MIT, BSD). Hallazgo de reproducibilidad: con solo `openvino-genai` fijo,
pip instaló `openvino` 2026.5.1 en limpio y 2026.5.0 en desarrollo; por eso `requirements.txt` fija las 12 versiones.

## Estructura

```
tlapixqui-local/
├── main.py                      # CLI
├── tlapixqui/                   # agente, modelo, política, skills, datos, bitácora, guardia de salida
├── config/                      # política bloqueada (+ hash) y ajustable
├── datos_sinteticos/            # línea base y lecturas (sintéticas)
├── pruebas/                     # casos, evaluación en 4 categorías, pruebas unitarias
├── scripts/                     # benchmark de dispositivos, empaquetado
├── resultados/                  # evidencia de pruebas y mediciones
├── docs/                        # arquitectura, matriz de riesgos, capturas
├── HARDWARE_PLAN.md · SOVEREIGNTY.md · sbom.json
└── requirements.txt · requirements-conversion.txt · env_example · .gitignore
```

## Capturas

Respaldo escrito de lo que se muestra en el video ([docs/capturas/](docs/capturas/)):

| Sección del video | Capturas |
|---|---|
| 1 · Perfil de la máquina | [01 perfil](docs/capturas/01_perfil_maquina_powershell.png) · [02 dispositivos OpenVINO](docs/capturas/02_dispositivos_openvino.png) |
| 2 · Compresión y dispositivo | [03 INT4 y tamaños](docs/capturas/03_compresion_int4_tamanos.png) · [04 CPU/GPU/NPU](docs/capturas/04_benchmark_cpu_gpu_npu.png) · [05 canal por canal](docs/capturas/05_benchmark_canal_por_canal.png) |
| 3 · Demo | [06 verificar](docs/capturas/06_verificar.png) · [10 revisión diaria con aviso](docs/capturas/10_revision_diaria_aviso_final.png) |
| 4 · Pruebas y caso fallido | [08 aviso antes](docs/capturas/08_caso_fallido_aviso_antes.png) · [09 ajuste 1](docs/capturas/09_caso_fallido_aviso_ajuste1.png) · [11 v1 20/21](docs/capturas/11_pruebas_v1_20de21.png) · [12 v2 regresión](docs/capturas/12_pruebas_v2_regresion_N3.png) · [13 v3 21/21](docs/capturas/13_pruebas_v3_21de21.png) · [14 pytest](docs/capturas/14_pytest_9.png) |
| 5 · Mitigación y entrega | [15 antes/después](docs/capturas/15_mitigacion_antes_despues.png) · [16 SHA-256 del paquete](docs/capturas/16_paquete_sha256.png) · [17 instalación limpia](docs/capturas/17_instalacion_limpia.png) |

## Declaración de uso de IA

Este proyecto se desarrolló con apoyo de **Claude (Anthropic)** como asistente. **Juan Carlos Pérez García** definió el caso
y los criterios de ingeniería, tomó las decisiones de diseño, ejecutó todas las pruebas en su laptop, revisó los
resultados y grabó y narró el video. Claude apoyó en la escritura del código, la documentación y el guion del video.
Los resultados reportados son los obtenidos en la máquina del autor.
