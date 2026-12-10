# Diseño: descarga de BTS On-Time y subida al volumen

Script: `scripts/download_bts.py` (pendiente)
Estado: borrador

## 1. Contrato
- Parámetros de entrada:
- Salida (estructura de carpetas en `/Volumes/workspace/landing/raw/`):
- Granularidad: un archivo = un mes.

## 2. ZIP o CSV
Spark lee gzip pero no lee `.zip`. Qué se sube al volumen y por qué:

## 3. Idempotencia
- Si corro el mismo mes dos veces, qué pasa en `data/`:
- Qué pasa en el volumen:
- Cómo evito descargar de nuevo lo que ya tengo:

## 4. Validación antes de subir
Cómo distingo una descarga buena de una página de error con status 200 o de un archivo cortado:

## 5. Fallos
Si un mes da 404 o se corta la conexión:

## 6. Herramienta de subida
CLI llamada desde Python, o SDK de Databricks para Python. Elección y motivo:

## 7. airports.csv
Cómo guardo versiones para saber cuál usé en cada corrida:

## Decisiones abiertas
