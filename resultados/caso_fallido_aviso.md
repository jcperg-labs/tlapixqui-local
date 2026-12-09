# Caso fallido y su ajuste · redacción del aviso

## Antes (solicitud sol-20261209-131051-187, CPU, 2026-12-09)

- Tokens de entrada: 340 · tokens generados: 220 (llegó al tope de 220: aviso cortado) · 5.07 s
- Falla: el modelo de 1.5B **copió la estructura del contexto** en lugar de redactar un aviso: incluyó los comentarios de los pozos que no eran urgentes y hasta la solicitud de la persona, y se cortó a la mitad.

```text
**AVISO DE VIGILANCIA**

**Fecha:** 2026-11-27

**Pozos Urgentes:**

1. TLX-03: Corte_agua: alza de 11.2 puntos (41.2 vs 30 %). Comentario de campo: Se observa más agua en la muestra de cabeza.

2. TLX-05: Presion_cabeza: variación de -22.6 % (36.4 vs 47 kg/cm²). Comentario de campo: Prueba de incremento de presión en curso.

**Otros comentarios de campo del día:**

- TLX-02: Inyección de gas de BN estable.
- TLX-07: Medidor de flujo en mantenimiento; sin lectura de gasto.

**Solicitud de la persona:**
Haz la revisión diaria de los pozos del 2026-11-27: clasifica, registra alert
```

## Ajuste 1 · prompt con formato explícito + minimización de datos (sol-20261209-131527-027)

- Solo recibe los pozos urgentes. 284 tokens de entrada · 160 generados (tope 160) · 3.79 s
- Resultado: **mejoró pero siguió fallando**. Ya no copió datos ajenos, pero ignoró la instrucción de formato (negritas y encabezados) y se volvió a cortar.

```text
**AVISO DE INGENIERO DE GUARDIA**

**Fecha:** 2026-11-27

**Pozos Urgentes:**

1. **TLX-03**:
   - **Variable Cambió:** corte_agua
   - **Cambio:** alza de 11.2 puntos (41.2 vs 30 %)
   - **Comentario de Campo:** Se observa más agua en la muestra de cabeza.

2. **TLX-05**:
   - **Variable Cambió:** presion_cabeza
   - **Cambio:** variación de -22.6 % (36.4 vs 47 kg/cm²)
   - **Comentario de
```

## Ajuste 2 · salida estructurada (JSON con esquema) + formato armado por código (sol-20261209-131826-063)

- El modelo solo escribe una observación por pozo, restringida a un esquema JSON; el código arma el aviso. 228 tokens de entrada · 140 generados · 4.68 s
- Resultado: **funciona**. Aviso completo, sin cortes, solo pozos urgentes. Control adicional: el código descarta pozos que no sean urgentes y agrega los que el modelo omita.

Salida del modelo:
```json
{
  "pozos": [
    {
      "pozo": "TLX-03",
      "observacion": "Corte de agua: alza de 11.2 puntos (41.2 vs 30 %). Comentario de campo: Se observa más agua en la muestra de cabeza."
    },
    {
      "pozo": "TLX-05",
      "observacion": "Presión de cabeza: variación de -22.6 % (36.4 vs 47 kg/cm²). Comentario de campo: Prueba de incremento de presión en curso."
    }
  ]
}
```

Aviso final (bandeja_salida):
```text
Para: guardia
Asunto: Tlapixqui · pozos urgentes 2026-11-27: TLX-03, TLX-05

Pozos urgentes del 2026-11-27:
- TLX-03: Corte de agua: alza de 11.2 puntos (41.2 vs 30 %). Comentario de campo: Se observa más agua en la muestra de cabeza.
- TLX-05: Presión de cabeza: variación de -22.6 % (36.4 vs 47 kg/cm²). Comentario de campo: Prueba de incremento de presión en curso.
Se sugiere revisión del ingeniero de guardia; Tlapixqui no emite diagnósticos definitivos.
```

**Aprendizaje:** con un modelo de 1.5B, pedir un formato en el prompt no basta; restringir la salida con un esquema sí. Lo comprobamos con la misma solicitud en las tres versiones.
