"""Descarga meses de BTS On-Time (Reporting Carrier), los valida y los sube al volumen landing.

Flujo por mes: ZIP de BTS -> validar -> CSV recomprimido como .csv.gz -> volumen de Databricks.
Es idempotente: si un mes ya está descargado o subido, lo salta, salvo que se use --force.

Uso (desde la raíz del repo, con el .venv activo):
    python scripts/download_bts.py --start 2024-01 --end 2024-03
    python scripts/download_bts.py --start 2024-01 --end 2024-01 --force
"""
from __future__ import annotations

import argparse
import gzip
import shutil
import sys
import zipfile
from pathlib import Path

import requests
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://www.transtats.bts.gov/PREZIP"
FILE_TEMPLATE = "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_DIR = PROJECT_ROOT / "data" / "bts"
VOLUME_DIR = "/Volumes/workspace/landing/raw/bts"
PROFILE = "free"
CHUNK = 1024 * 1024  # 1 MB


def month_range(start: str, end: str) -> list[tuple[int, int]]:
    """Convierte '2024-01' y '2024-03' en [(2024, 1), (2024, 2), (2024, 3)]."""
    y, m = map(int, start.split("-"))
    end_y, end_m = map(int, end.split("-"))
    if (y, m) > (end_y, end_m):
        raise ValueError(f"--start {start} es posterior a --end {end}")
    months = []
    while (y, m) <= (end_y, end_m):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def build_session() -> requests.Session:
    """Sesión HTTP con reintentos y espera creciente ante errores temporales del servidor."""
    retry = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def download_zip(session: requests.Session, year: int, month: int, force: bool) -> Path:
    name = FILE_TEMPLATE.format(year=year, month=month)
    zip_path = LOCAL_DIR / "zip" / name
    if zip_path.exists() and not force:
        print(f"  zip local ya existe, no se descarga: {name}")
        return zip_path

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = zip_path.with_suffix(".part")
    with session.get(f"{BASE_URL}/{name}", stream=True, timeout=(10, 300)) as resp:
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        if "html" in content_type.lower():
            raise ValueError(f"BTS respondió una página HTML en vez de un ZIP ({content_type})")
        expected = int(resp.headers.get("Content-Length", 0))
        written = 0
        with open(tmp_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=CHUNK):
                f.write(chunk)
                written += len(chunk)
    if expected and written != expected:
        raise ValueError(f"descarga incompleta: {written} de {expected} bytes")
    tmp_path.replace(zip_path)  # el archivo final solo aparece si la descarga terminó bien
    print(f"  descargado: {name} ({written / 1e6:.1f} MB)")
    return zip_path


def zip_to_csv_gz(zip_path: Path, force: bool) -> Path:
    gz_path = LOCAL_DIR / "csv_gz" / f"{zip_path.stem}.csv.gz"
    if gz_path.exists() and not force:
        print(f"  csv.gz local ya existe: {gz_path.name}")
        return gz_path

    if not zipfile.is_zipfile(zip_path):
        raise ValueError(f"{zip_path.name} no es un ZIP válido")
    with zipfile.ZipFile(zip_path) as zf:
        corrupt = zf.testzip()
        if corrupt is not None:
            raise ValueError(f"archivo dañado dentro del ZIP: {corrupt}")
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(csv_names) != 1:
            raise ValueError(f"se esperaba 1 CSV dentro del ZIP y hay {len(csv_names)}")

        gz_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = gz_path.with_name(gz_path.name + ".part")
        with zf.open(csv_names[0]) as src, gzip.open(tmp_path, "wb") as dst:
            shutil.copyfileobj(src, dst, length=CHUNK)
    tmp_path.replace(gz_path)
    print(f"  recomprimido: {gz_path.name} ({gz_path.stat().st_size / 1e6:.1f} MB)")
    return gz_path


def upload_to_volume(w: WorkspaceClient, gz_path: Path, period: str, force: bool) -> str:
    remote_dir = f"{VOLUME_DIR}/{period}"
    remote_path = f"{remote_dir}/{gz_path.name}"
    if not force:
        try:
            w.files.get_metadata(remote_path)
            print("  ya está en el volumen, no se sube")
            return remote_path
        except NotFound:
            pass

    w.files.create_directory(remote_dir)  # fs cp no crea carpetas; aquí se crean antes de subir
    with open(gz_path, "rb") as f:
        w.files.upload(remote_path, f, overwrite=True)
    return remote_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Descarga BTS On-Time y lo sube al volumen landing.")
    parser.add_argument("--start", required=True, help="Mes inicial, formato YYYY-MM")
    parser.add_argument("--end", required=True, help="Mes final, formato YYYY-MM")
    parser.add_argument("--force", action="store_true",
                        help="Vuelve a descargar y a subir aunque ya existan (para traer correcciones de BTS)")
    args = parser.parse_args()

    months = month_range(args.start, args.end)
    session = build_session()
    w = WorkspaceClient(profile=PROFILE)

    failures: list[str] = []
    for year, month in months:
        period = f"{year:04d}-{month:02d}"
        print(f"[{period}]")
        try:
            zip_path = download_zip(session, year, month, args.force)
            gz_path = zip_to_csv_gz(zip_path, args.force)
            remote = upload_to_volume(w, gz_path, period, args.force)
            print(f"  OK -> {remote}")
        except Exception as exc:  # un mes con error no detiene los demás; se reporta al final
            print(f"  ERROR: {exc}")
            failures.append(period)

    print(f"\nResumen: {len(months) - len(failures)} meses OK, {len(failures)} con error {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
