# Arquitectura · de la nube (U4) a la laptop (U5)

## Sistema actual (U4: nube)

```mermaid
flowchart LR
    U[Ingeniero de guardia] --> A[Agente LangGraph<br/>en GitHub Codespaces]
    A <--> G[Gemini 3.1 Flash-Lite<br/>API en la nube]
    A <--> S[(Google Sheets)]
    A --> Z[Servidor MCP de Zapier] --> M[Gmail]
    A -.-> L[LangSmith<br/>trazas en la nube]
```

## Sistema propuesto (U5: local)

```mermaid
flowchart LR
    U["Ingeniero de guardia<br/>(terminal)"] -->|solicitud| R0{"R0 · validar entrada"}
    R0 --> P["🧠 PLAN · Qwen2.5-1.5B INT4<br/>OpenVINO GenAI incrustado · CPU<br/>JSON restringido a esquema"]
    P --> POL{"Política (código)<br/>R1 lista blanca · R2 parámetros<br/>R3 destinatarios · R7 notas"}
    POL -->|denegar| FIN([Respuesta])
    POL -->|permitir| SK["🔧 Skill revision_diaria<br/>leer → sanear → clasificar → registrar"]
    SK <--> D[("CSV sintéticos<br/>alertas · notas SQLite")]
    SK -->|hay urgentes| AV["🧠 AVISO · el modelo escribe<br/>observaciones (JSON);<br/>el código arma el formato"]
    AV --> POL2{"R3 · R4 · R5"}
    POL2 -->|escalar R6| H["⏸ Aprobación humana"]
    H -->|aprueba| B[["bandeja_salida/"]]
    H -->|rechaza| FIN
    B --> FIN
    SK --> FIN
    G1[["Guardia de salida<br/>solo 127.0.0.1"]] -.-> P
    P -.-> LOG[["bitacora/auditoria.jsonl"]]
    POL -.-> LOG
    H -.-> LOG
```

## Una solicitud, paso a paso: «Haz la revisión diaria de los pozos del 2026-11-27…»

1. **R0** acepta la entrada (no está vacía ni es demasiado larga). Se activa el guardia de salida.
2. **Plan (modelo, 0.85 s):** el modelo lee la solicitud y decide
   `{"accion":"revision_diaria","fecha":"2026-11-27",...}`. La salida estructurada impide que responda otra cosa.
3. **Política:** acción en la lista blanca, fecha válida, sin destinatario externo → permitir.
4. **Skill `revision_diaria` (código):** lee las 8 lecturas, sanea los comentarios de campo, clasifica cada pozo contra
   su línea base (TLX-03 y TLX-05 urgentes; TLX-02 y TLX-07 por revisar) y registra 4 alertas sin duplicar.
5. **Aviso (modelo, ~4 s):** el modelo recibe **solo** los pozos urgentes (minimización) y escribe una observación por
   pozo como JSON; el código arma el aviso, descarta pozos inventados y completa los omitidos.
6. **Política del aviso:** destinatario «guardia» (R3), sin teléfonos ni correos (R4), uno por solicitud (R5) → **escalar** (R6).
7. **Persona:** lee el aviso y aprueba o rechaza. Solo si aprueba, el aviso queda en `bandeja_salida/`.
8. **Respuesta final** y tiempos; cada paso queda en la bitácora JSON con dispositivo y latencia.

## Qué cambió y por qué

| | U4 (nube) | U5 (local) |
|---|---|---|
| Quién decide | Gemini, en un bucle de hasta 40 pasos con herramientas | El modelo local toma **una** decisión acotada por esquema; el flujo crítico es una skill validada |
| Por qué | Un modelo grande en la nube encadena herramientas con soltura | Un modelo de 1.5B es confiable para una decisión, no para 15 llamadas encadenadas |
| Qué ganamos | — | Sin red, sin llaves, sin costo por uso, datos que no salen, latencia de ~2 s |
| Qué perdimos | — | Autonomía y flexibilidad del agente; calidad de redacción |
