"""
tlapixqui/modelo.py
===================

El modelo de lenguaje LOCAL. Se carga INCRUSTADO en el proceso con OpenVINO GenAI
(LLMPipeline): no hay servidor ni puerto abierto, a diferencia de OVMS.

Modelo: Qwen2.5-1.5B-Instruct comprimido a INT4 (simétrico, grupos de 128) con
optimum-cli. El mismo archivo corre en NPU, GPU.0 (Intel integrada) o CPU.

Cada llamada regresa el texto y sus métricas (dispositivo, TTFT, tokens/s, total).
Para el plan del agente se usa SALIDA ESTRUCTURADA: la generación queda restringida
a un JSON que cumple el esquema. Si el dispositivo no la soporta, se genera libre y
se extrae el JSON (y se registra que hubo que usar el respaldo).
"""

import json
import re
import time

from . import config


class ModeloLocal:
    def __init__(self, ruta=None, dispositivo=None):
        import openvino_genai as ov_genai  # se importa aquí: config ya fijó el modo sin red

        self._ov = ov_genai
        self.ruta = str(ruta or config.MODELO_DIR)
        self.dispositivo = dispositivo or config.DISPOSITIVO
        propiedades = {}
        if self.dispositivo == "NPU":
            propiedades = {"MAX_PROMPT_LEN": config.NPU_MAX_PROMPT_LEN, "MIN_RESPONSE_LEN": config.NPU_MIN_RESPONSE_LEN}
        t0 = time.perf_counter()
        self.pipe = ov_genai.LLMPipeline(self.ruta, self.dispositivo, **propiedades)
        self.carga_s = round(time.perf_counter() - t0, 1)
        self.tokenizer = self.pipe.get_tokenizer()
        self.version = ov_genai.__version__
        self.estructurada_disponible = True

    def _prompt(self, sistema, usuario):
        historia = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
        return self.tokenizer.apply_chat_template(historia, add_generation_prompt=True)

    def _config(self, max_tokens, esquema=None):
        cfg = self._ov.GenerationConfig()
        cfg.max_new_tokens = max_tokens
        cfg.do_sample = False          # determinista: misma entrada, misma salida
        cfg.apply_chat_template = False
        if esquema is not None:
            so = self._ov.StructuredOutputConfig()
            so.json_schema = json.dumps(esquema)
            cfg.structured_output_config = so
        return cfg

    def generar(self, sistema, usuario, max_tokens, esquema=None):
        """Regresa (texto, metricas)."""
        prompt = self._prompt(sistema, usuario)
        t0 = time.perf_counter()
        respaldo = False
        try:
            res = self.pipe.generate([prompt], self._config(max_tokens, esquema))
        except Exception:
            if esquema is None:
                raise
            # El dispositivo no soportó la salida estructurada: se genera libre.
            self.estructurada_disponible = False
            respaldo = True
            res = self.pipe.generate([prompt], self._config(max_tokens))
        total = time.perf_counter() - t0
        pm = res.perf_metrics
        metricas = {"dispositivo": self.dispositivo, "ttft_ms": round(pm.get_ttft().mean, 1),
                    "tokens_por_s": round(pm.get_throughput().mean, 1),
                    "tokens_entrada": pm.get_num_input_tokens(), "tokens_generados": pm.get_num_generated_tokens(),
                    "total_s": round(total, 2), "salida_estructurada": esquema is not None and not respaldo}
        return res.texts[0].strip(), metricas

    def generar_json(self, sistema, usuario, esquema, max_tokens):
        texto, metricas = self.generar(sistema, usuario, max_tokens, esquema)
        return extraer_json(texto), texto, metricas


def extraer_json(texto):
    """Toma el primer objeto JSON del texto. Regresa dict o None."""
    try:
        return json.loads(texto)
    except (json.JSONDecodeError, TypeError):
        pass
    m = re.search(r"\{.*\}", str(texto or ""), flags=re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            return None
    return None
