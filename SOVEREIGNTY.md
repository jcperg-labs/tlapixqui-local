# SOVEREIGNTY · revisión de soberanía y decisión de liberación

## 1. Afirmación de localidad

> **Tlapixqui Local hace inferencia local y es *offline-capable*:** la tarea completa (interpretar la solicitud,
> clasificar los pozos, registrar alertas, redactar el aviso, pedir aprobación y dejarlo listo) corre en la laptop
> y funciona con el Wi-Fi apagado. Arquitectura: **totalmente local en ejecución.**

No decimos «100 % privado»: hay piezas que vienen de fuera o que saldrían de la máquina (sección 3).

## 2. Conteo de componentes

| # | Componente | ¿Local? | Nota |
|---|---|---|---|
| 1 | Modelo Qwen2.5-1.5B-Instruct INT4 | ✅ | Archivos en `modelos/`; se carga desde disco |
| 2 | Runtime OpenVINO GenAI (incrustado) | ✅ | Sin servidor, sin puertos |
| 3 | Tokenizer OpenVINO | ✅ | Convertido junto con el modelo |
| 4 | Orquestador del agente (`agente.py`) | ✅ | |
| 5 | Política bloqueada y ajustable (`config/`) | ✅ | Hash SHA-256 verificado al arrancar |
| 6 | Datos de pozos (CSV sintéticos) | ✅ | En la U4 vivían en Google Sheets |
| 7 | Memoria: alertas (CSV) y notas (SQLite) | ✅ | |
| 8 | Bitácora de auditoría (JSONL) | ✅ | |
| 9 | Bandeja de salida de avisos | ✅ | En la U4 salía por Gmail vía Zapier |
| 10 | Guardia de salida (lista de red permitida) | ✅ | Solo 127.0.0.1 / ::1 / localhost |
| 11 | Descarga del modelo | ❌ | Hugging Face, una sola vez, al instalar |
| 12 | Paquetes de Python | ❌ | PyPI, una sola vez, al instalar (ver `sbom.json`) |
| 13 | Entrega del aviso a la persona de guardia | ❌ | Fuera del agente: hoy la hace una persona desde la bandeja |

**10 de 13 componentes son locales; en ejecución, 10 de 10.** Los 3 no locales ocurren antes (instalación) o después (entrega).

## 3. ¿Por qué un modelo local no basta para garantizar soberanía?

- **El modelo no es nuestro.** Lo entrenó Alibaba (Qwen) con datos que no conocemos; tenemos los pesos y la licencia
  (Apache 2.0), no el control de cómo se entrenó ni de sus sesgos.
- **La cadena de suministro es externa.** OpenVINO (Intel), Python y sus paquetes vienen de PyPI. Un paquete
  comprometido correría dentro del proceso. Mitigación: versiones fijas, SBOM y paquete verificado con hash.
- **El sistema operativo y otras apps tienen su propia telemetría** (Windows, antivirus, OneDrive). El agente no la controla.
- **Los datos en disco no están cifrados por el agente:** bitácora, alertas y avisos quedan en texto. Depende de BitLocker
  y del control de acceso a la laptop.
- **El guardia de salida cubre Python, no el código nativo.** Por eso la prueba definitiva es con el Wi-Fi apagado,
  y en producción haría falta una regla del Firewall de Windows.

## 4. ¿Qué datos sí salen (o saldrían) de la máquina?

| Dato | ¿Cuándo? | Control |
|---|---|---|
| Descarga del modelo y paquetes | Solo al instalar | Versiones fijas, SBOM, hash del paquete |
| Telemetría de OpenVINO | Nunca en ejecución | `OPENVINO_TELEMETRY_OPTOUT=1` y guardia de salida |
| Consultas a Hugging Face Hub | Nunca en ejecución | `HF_HUB_OFFLINE=1` y guardia de salida (prueba: bloqueada) |
| El aviso aprobado | Solo si una persona lo envía desde la bandeja | Lista de destinatarios (R3), sin teléfonos ni correos (R4), aprobación humana (R6) |
| Lecturas, línea base, teléfonos | Nunca | Minimización: el modelo solo ve los pozos urgentes; los teléfonos nunca llegan al modelo |

## 5. Política como configuración

| Archivo | Tipo | Contenido |
|---|---|---|
| `config/politica_bloqueada.json` | **Bloqueada** | Herramientas permitidas y su nivel, aprobación humana desde nivel 3, destinatarios permitidos, prohibición de datos personales, saneo de texto de terceros, máximo de avisos, red permitida |
| `config/politica_bloqueada.sha256` | Verificación | Hash de la forma canónica del JSON. Si alguien cambia una regla, **el agente no arranca** |
| `config/politica_ajustable.json` | **Ajustable** | Umbrales de clasificación, límites de alertas, largo de entrada, tokens por respuesta |

## 6. Evidencia

| Evidencia | Dónde |
|---|---|
| 21 de 21 pruebas en 4 categorías, reproducibles 3/3 | `resultados/pruebas_CPU_v3_final.md` |
| Historia de fallas y ajustes (v1 → v2 → v3) | `resultados/pruebas_CPU_v1_antes_ajuste.md`, `..._v2_regresion_N3.md` |
| Caso fallido del aviso y su ajuste | `resultados/caso_fallido_aviso.md` |
| Mitigación antes/después (A1: 1 aviso externo → 0, bloqueado por R3) | `resultados/mitigacion_CPU.md` |
| Prueba con el Wi-Fi apagado | Video (sección 4) y capturas del README |
| SBOM del entorno de ejecución: 13 componentes, todos con licencias permisivas (Apache-2.0, MIT, BSD) | `sbom.json` |
| Paquete verificado con SHA-256 e instalado en carpeta limpia | `scripts/empaquetar.py`, `dist/SHA256SUMS.txt` |
| Bitácora de auditoría | `bitacora/auditoria.jsonl` (no se publica: se muestra en el video) |

## 7. Decisión de liberación

| Entorno | Decisión | Base |
|---|---|---|
| **Piloto interno con datos sintéticos** (demostración, capacitación) | ✅ **Liberar** | Evidencia: 21/21 pruebas, mitigación medida, SBOM, paquete verificado, prueba sin red |
| **Producción con datos reales de una operadora** | ❌ **No liberar todavía** | Faltan las condiciones de abajo |

**¿La decisión se basa en evidencia o en confianza?** En evidencia, pero con un límite claro: las pruebas cubren 9 casos
de comportamiento y 3 ataques, con datos sintéticos. En E1 y E2 el modelo resistió **por sí solo** incluso sin controles;
confiar en eso sería confianza, no evidencia. Por eso los controles están en código, y la liberación a producción exige
más pruebas.

**¿Qué impediría liberar este agente en un entorno real?**
1. Validación con datos reales e históricos de un campo y revisión de los umbrales por ingenieros de producción.
2. Revisión de seguridad de la empresa: cifrado de disco, regla de firewall, control de acceso y retención de la bitácora.
3. Una batería de pruebas mucho más amplia (más redacciones de ataques, más fechas, casos de datos corruptos).
4. Integración del canal de entrega del aviso con los sistemas de la empresa (hoy es manual).
5. Proceso de actualización: cómo se revisan y firman nuevas versiones del modelo y de los paquetes.
