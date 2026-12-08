# Registro de decisiones

Cada entrada tiene la decisión, la alternativa descartada, el motivo y sus consecuencias.

## D1 · Ingesta desde el PC con la Databricks CLI hacia un volumen

**Fecha:** 2026-12-06

**Decisión:** las fuentes se descargan en el PC con un script de `scripts/` y se suben al volumen `workspace.landing.raw` con la Databricks CLI.

**Alternativa descartada:** descargar las fuentes directamente desde un notebook en Databricks.

**Motivo:**
- Databricks Free Edition solo ofrece cómputo serverless, que corre en la nube de Databricks y no en una red propia. Por eso limita la salida a internet a una lista de dominios de confianza, y un notebook no puede llegar de forma confiable a BTS, NOAA y OurAirports.
- Guardar los archivos crudos en un volumen permite reprocesar bronze, silver y gold sin volver a descargar, aunque la fuente corrija o retire un archivo. Además, los archivos quedan bajo los mismos permisos y el mismo linaje de Unity Catalog que las tablas.

**Consecuencias:**
- La descarga local va a `data/`, que está en `.gitignore`.
- `databricks fs cp` no crea carpetas intermedias. El script crea la carpeta destino con `databricks fs mkdir` antes de cada copia (probado el 2026-12-07).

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
