# Registro de decisiones

Cada entrada tiene la decisión, la alternativa descartada, el motivo y sus consecuencias.

## D1 · Ingesta desde el PC hacia un volumen

**Fecha:** 2026-12-06

**Decisión:** las fuentes se descargan en el PC con el notebook `notebooks/01_landing_bts.ipynb` y se suben al volumen `workspace.landing.raw` con el SDK de Databricks para Python, que usa el mismo perfil OAuth de la CLI.

**Alternativa descartada:** descargar las fuentes directamente desde un notebook en Databricks.

**Motivo:**
- Databricks Free Edition solo ofrece cómputo serverless, que corre en la nube de Databricks y no en una red propia. Por eso limita la salida a internet a una lista de dominios de confianza, y un notebook no puede llegar de forma confiable a BTS, NOAA y OurAirports.
- Guardar los archivos crudos en un volumen permite reprocesar bronze, silver y gold sin volver a descargar, aunque la fuente corrija o retire un archivo. Además, los archivos quedan bajo los mismos permisos y el mismo linaje de Unity Catalog que las tablas.

**Consecuencias:**
- La descarga local va a `data/`, que está en `.gitignore`.
- La subida no crea carpetas intermedias por sí sola (probado con `databricks fs cp` el 2026-12-07), así que el notebook crea la carpeta destino antes de cada subida.

**Qué cambiaría en un workspace clásico en AWS:** el cómputo correría en una VPC propia y la salida a internet dependería de su NAT gateway, así que un job podría descargar las fuentes directamente.

## D2 · Autenticación de la CLI con OAuth en vez de token personal

**Fecha:** 2026-12-07

**Decisión:** la CLI se autentica con OAuth user-to-machine (`databricks auth login`), con el perfil `free`.

**Alternativa descartada:** token personal de acceso (PAT).

**Motivo:**
- Los tokens de OAuth vencen en menos de una hora y la CLI los renueva sola. Un PAT puede durar meses y sirve hasta que se revoque, así que una filtración tiene mucho más impacto.
- La documentación de autenticación de la CLI marca los PAT como obsoletos.

**Consecuencias:**
- El perfil queda en `~/.databrickscfg` y la caché de tokens en `~/.databricks/`, fuera del repo.
- Aun así, `.databrickscfg` y `.databricks/` están en el `.gitignore` como segunda barrera.

## D3 · Landing guarda el CSV de BTS recomprimido como .csv.gz

**Fecha:** 2026-12-09

**Decisión:** el notebook de landing descomprime el ZIP de BTS en el PC y sube al volumen el CSV recomprimido con gzip, en `/Volumes/workspace/landing/raw/bts/YYYY-MM/`. El ZIP original queda en `data/bts/zip/`, fuera del repo.

**Alternativas descartadas:**
- Subir el ZIP tal cual: Spark no lee `.zip`, así que haría falta un paso extra en Databricks para descomprimir.
- Subir el CSV sin comprimir: ocupa unas 9 veces más (enero de 2024: 27,6 MB en ZIP frente a 246,8 MB en CSV).

**Motivo:** el contenido del CSV queda idéntico al de BTS, solo cambia la compresión. Spark lee gzip directamente y el tamaño se mantiene cercano al del ZIP.

**Costo aceptado:** un archivo gzip no se puede dividir, así que Spark lo lee con una sola tarea. Con archivos mensuales de este tamaño no es un problema.

## D4 · Bronze guarda todo como texto y se recarga por mes

**Fecha:** 2026-12-09

**Decisión:** `bronze.bts_flights` guarda las columnas como texto, sin inferir tipos, con los metadatos `_source_file`, `_source_period`, `_ingested_at` y `_run_id`. Cada mes se escribe con `replaceWhere` sobre `_source_period`.

**Alternativas descartadas:**
- Inferir tipos al leer: Spark podría cambiar el tipo de una columna de un mes a otro y romper la carga, o convertir valores en silencio.
- Agregar con `append`: reejecutar un mes duplicaría sus filas.

**Motivo:** bronze debe ser una copia fiel y reprocesable. Los tipos y la limpieza se deciden en silver, con reglas explícitas. Reemplazar por mes hace que cualquier mes se pueda recargar sin duplicar.
