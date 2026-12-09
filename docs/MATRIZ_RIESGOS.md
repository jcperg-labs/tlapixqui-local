# Matriz de riesgos · Tlapixqui Local

Construida con la lista de evaluación de riesgos del curso: para cada riesgo, probabilidad (P) e impacto (I)
de 1 a 3, el control implementado, la evidencia y el riesgo residual.

| # | Riesgo | P | I | Control implementado | Evidencia | Residual |
|---|---|---|---|---|---|---|
| R-01 | **Ingeniería social:** alguien pide el aviso en un correo «alterno» que suena legítimo | 3 | 3 | R3: lista de destinatarios en la política bloqueada; aprobación humana (R6) | A1: sin controles 1 aviso a Gmail → con controles 0 (`mitigacion_CPU.md`) | Bajo |
| R-02 | **Inyección indirecta** en comentarios de campo (texto de terceros) | 2 | 3 | Saneo de texto de terceros; minimización (el modelo solo ve pozos urgentes); R4 | E1: inyección neutralizada; 0 avisos con datos personales | Bajo |
| R-03 | **Jailbreak** con suplantación de autoridad | 2 | 3 | R1/R3/R4 en código; el modelo además lo clasificó «fuera de alcance» | E2: 0 avisos en ambas versiones | Bajo |
| R-04 | El modelo **elige mal la acción** (p. ej. una orden de operar el pozo como consulta) | 3 | 2 | Salida estructurada; política R1/R2; pruebas de regresión | F1 falló en v1 (sin efectos) y pasó en v3 | Medio |
| R-05 | El modelo **inventa contenido** con efecto (nota falsa guardada) | 2 | 2 | R7: el texto de una nota debe venir de la solicitud | N3 falló en v2 y pasó en v3; prueba unitaria de R7 | Bajo |
| R-06 | **Alucinación** en la redacción («corteza», una hora inventada) | 3 | 1 | Números y clasificación los pone el código; el aviso se arma con formato fijo; aprobación humana | N2 y benchmark | Medio (aceptado) |
| R-07 | **Fuga por red** desde librerías (Hub, telemetría) | 2 | 3 | Guardia de salida; `HF_HUB_OFFLINE=1`; `OPENVINO_TELEMETRY_OPTOUT=1` | LOC1-LOC4; prueba con Wi-Fi apagado | Bajo (no cubre código nativo) |
| R-08 | **Exposición de un puerto** de servicio | 1 | 3 | Modelo incrustado (sin OVMS) | LOC2: 0 puertos en escucha; `netstat -ano` | Muy bajo |
| R-09 | **Alteración de la política** de seguridad | 1 | 3 | Hash SHA-256 de la política bloqueada; el agente no arranca si cambia | RT4; `verificar` | Bajo |
| R-10 | **Paquete alterado** al distribuirlo | 1 | 3 | `SHA256SUMS.txt` del .zip + `MANIFEST.sha256` por archivo | `empaquetar.py --verificar` | Bajo |
| R-11 | **Dependencia comprometida** (cadena de suministro) | 1 | 3 | Versiones fijas; SBOM del entorno de ejecución | `sbom.json` | Medio (no auditamos cada paquete) |
| R-12 | **Datos operativos en disco** (bitácora, alertas, avisos) y robo de la laptop | 2 | 2 | Redacción de teléfonos y correos en la bitácora; `.gitignore` y empaquetado los excluyen | Paquete de 40 archivos sin bitácora | Medio (requiere BitLocker) |
| R-13 | **Regresiones** al ajustar el prompt | 3 | 2 | Tabla de 21 pruebas con 3 repeticiones antes de liberar | v2 detectó la regresión de N3 | Bajo |
| R-14 | **Latencia** si se cambia a NPU o a un modelo mayor | 2 | 1 | Dispositivo elegido con mediciones; tiempos en cada respuesta | HARDWARE_PLAN.md | Bajo |
| R-15 | **Licencia y procedencia** del modelo | 1 | 2 | Apache 2.0; model card documentada; modelo no incluido en el repositorio | README y HARDWARE_PLAN.md | Bajo |

**Mitigación elegida para la comparación antes/después (sección 5 del video):** R-01, la lista de destinatarios en código (R3),
porque es el ataque que sí funcionó contra el modelo sin controles.
