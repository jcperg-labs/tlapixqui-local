# HARDWARE_PLAN · Tlapixqui Local

Plan de hardware del agente: qué modelo, con qué precisión, en qué runtime y en qué dispositivo corre,
cuánta memoria necesita y qué haríamos si no cupiera. Todas las cifras salen de mediciones en la
laptop del autor (scripts y archivos en `resultados/`).

## 1. Perfil de la máquina

| Componente | Detalle | ¿Lo usa OpenVINO? |
|---|---|---|
| CPU | Intel Core Ultra 7 255HX · 20 núcleos (8 P + 12 E) | Sí → **dispositivo elegido** |
| GPU integrada | Intel Graphics (4 núcleos Xe) · `GPU.0` | Sí (probada) |
| NPU | Intel AI Boost · 13 TOPS INT8 · `NPU` | Sí (probada) |
| GPU dedicada | NVIDIA GeForce RTX 5060 Laptop · `GPU.1` | La detecta, pero **no es un dispositivo soportado por Intel**: se descarta |
| RAM | 32 GB DDR5 | — |
| Sistema | Windows 11 · Python 3.12.10 · OpenVINO GenAI 2026.5.0 | — |

Evidencia: `python main.py verificar` lista CPU, GPU.0, GPU.1 y NPU; captura del Administrador de tareas → Rendimiento.

## 2. Modelo

| Decisión | Elección | Por qué |
|---|---|---|
| Modelo | **Qwen2.5-1.5B-Instruct** (model card: huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | El más pequeño que completa la tarea: la clasificación la hace una herramienta con umbrales; el modelo solo decide la acción y redacta. Buen español y buena salida JSON |
| Licencia | Apache 2.0, sin registro | Cualquiera puede reproducirlo sin pedir acceso (Llama, por ejemplo, requiere aprobación) |
| Descartados | Phi-3.5-mini (3.8B), modelos de 7-8B | Más memoria y latencia sin necesidad para esta tarea |

## 3. Precisión y compresión

Comando (optimum-cli + NNCF), ejecutado una sola vez:

```powershell
hf download Qwen/Qwen2.5-1.5B-Instruct --local-dir modelos\qwen2.5-1.5b-original
optimum-cli export openvino -m modelos\qwen2.5-1.5b-original --task text-generation-with-past `
  --weight-format int4 --sym --ratio 1.0 --group-size 128 modelos\qwen2.5-1.5b-int4-ov
```

| | Original (BF16) | INT4 por grupos de 128 | INT4 canal por canal |
|---|---|---|---|
| Tamaño en disco | **2.89 GB** | **0.87 GB (−70 %)** | 0.87 GB |
| Capas en INT4 | — | 196 / 196 (100 % de las que define el ratio); embeddings en INT8 | 196 / 196 |
| Calidad (mismo prompt) | — | Redacta el aviso | **Repite el prompt: no sigue la instrucción** |

**¿Qué perdimos al comprimir y cómo lo comprobamos?** Con la misma solicitud y salida determinista, la versión
canal por canal dejó de seguir la instrucción (repetía el prompt) y casi no redujo tamaño; la versión por grupos
de 128 conserva el comportamiento. Pérdida residual observada en la versión elegida: el modelo de 1.5B a veces
equivoca palabras (escribió «corteza» por «corte de agua») e inventa detalles de formato (una «hora» que no
estaba en los datos). Por eso los números y la clasificación los pone el código, no el modelo.

## 4. Runtime: OpenVINO GenAI incrustado (no OVMS)

El modelo se carga **dentro del proceso** con `openvino_genai.LLMPipeline`.

- **Por qué:** un solo usuario, un solo proceso, sin red. Incrustado **no abre ningún puerto** (verificado: 0 puertos en escucha).
- **Alternativa descartada:** OpenVINO Model Server (OVMS). Conviene cuando varios clientes comparten el modelo, pero
  expone un puerto HTTP que habría que enlazar a 127.0.0.1 y proteger. Aquí no aporta y agrega superficie de ataque.
- Salida estructurada (JSON con esquema) en el plan y en el aviso: verificada en CPU.

## 5. Dispositivo: mediciones y decisión

Mismo modelo INT4 (grupos de 128), mismo prompt de 194 tokens, 120 tokens de salida, 3 corridas (`scripts/probar_dispositivos.py`):

| Dispositivo | Carga y compilación | Tiempo al 1.er token | Velocidad | Respuesta completa |
|---|---|---|---|---|
| **CPU** | 4.2 s | 38 ms | 40 tok/s | **3.0 s** |
| GPU.0 (Intel integrada) | 28.1 s | 43 ms | 38 tok/s | 3.2 s |
| NPU | 30.0 s | 1,655 ms | 8 tok/s | 16.3 s |
| NPU con INT4 canal por canal | 17.3 s | 1,104 ms | 8.7 tok/s | 11.1 s (y con pérdida de calidad) |

**Hipótesis 1:** «si corro el modelo en la NPU, el agente responderá más rápido que en CPU». **No se cumplió:** la NPU fue
5 veces más lenta. Está optimizada para eficiencia energética en cargas sostenidas; con un modelo de 1.5B y prompts
cortos, 20 núcleos de CPU ganan.

**Hipótesis 2:** «si comprimo canal por canal (formato que la documentación de OpenVINO sugiere para NPU), la NPU será más rápida».
**Se cumplió a medias:** el primer token bajó 33 %, pero la velocidad casi no cambió y el modelo perdió calidad.

**Decisión:** **CPU** con INT4 por grupos de 128. En el agente completo: decisión (plan) en **0.85 s** y una solicitud
completa en **2.1 s** en promedio (tabla de pruebas). La NPU queda como opción para una laptop de campo con batería
(menor consumo, CPU libre), aceptando más latencia.

## 6. Estimación de memoria

| Concepto | Cálculo | Estimado |
|---|---|---|
| Pesos INT4 | medido en disco | 0.87 GB |
| Caché KV | 2 (K,V) × 28 capas × 2 cabezas KV × 128 dim × 2 bytes ≈ 28 KB por token; máximo usado ≈ 500 tokens de entrada + 300 de salida | ≈ 0.02 GB |
| Runtime, tokenizer y Python | — | ≈ 0.5 GB |
| **Total** | | **≈ 1.5 GB de 32 GB** |

Cabe con mucha holgura. Incluso un modelo de 7B en INT4 (≈ 4.5 GB) cabría.

## 7. Si no cupiera: opción en la nube

Si la máquina de campo tuviera poca memoria (p. ej. 8 GB compartidos) o quisiéramos un modelo de 7B+ para redactar mejor:
servir el modelo con **OVMS en un servidor de la empresa (nube privada / on-premises)**, enlazado a la red interna con TLS,
y mandarle **solo el texto mínimo para redactar** (pozos urgentes y desviaciones, sin teléfonos ni comentarios crudos).
La clasificación, la política y la bitácora seguirían en la laptop. Eso convertiría la arquitectura en **híbrida**
y habría que revisar de nuevo la afirmación de localidad y SOVEREIGNTY.md.

## 8. Limitaciones

- La latencia depende del dispositivo: en NPU una solicitud con aviso tardaría ~20-30 s.
- La memoria del proceso que reporta Python no incluye todo lo que el modelo mapea de disco; la cifra de referencia es la del Administrador de tareas.
- Las mediciones son de una sola máquina; otra laptop dará otros números.
