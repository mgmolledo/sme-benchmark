"""
load.py — Carga de datos procesados a SQLite (local) o BigQuery (producción)

SQLite:   sin dependencias externas, ideal para desarrollo y portfolio demo
BigQuery: carga via google-cloud-bigquery, para entornos de cliente real
"""

import logging
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

DB_PATH  = Path(__file__).parent.parent / "data" / "sme_benchmark.db"
PROC_DIR = Path(__file__).parent.parent / "data" / "processed"


# ---------------------------------------------------------------------------
# SQLITE — desarrollo y demo
# ---------------------------------------------------------------------------

def crear_schema(conn: sqlite3.Connection):
    """Crea las tablas si no existen."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ratios_sector (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            año         INTEGER NOT NULL,
            sector      TEXT,
            tamanio     TEXT,
            ratio       TEXT NOT NULL,
            valor       REAL,
            fuente      TEXT DEFAULT 'BdE Central de Balances 2023',
            cargado_en  TEXT
        );

        CREATE TABLE IF NOT EXISTS pyg_agregado (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            año         INTEGER NOT NULL,
            concepto    TEXT NOT NULL,
            valor       REAL,
            hoja        TEXT,
            fuente      TEXT DEFAULT 'BdE Central de Balances 2023',
            cargado_en  TEXT
        );

        CREATE TABLE IF NOT EXISTS ratios_derivados (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            año                 INTEGER NOT NULL,
            margen_ebitda_pct   REAL,
            roe_pct             REAL,
            roa_pct             REAL,
            leverage_x          REAL,
            rotacion_activos    REAL,
            fuente              TEXT DEFAULT 'BdE Central de Balances 2023',
            cargado_en          TEXT
        );

        CREATE TABLE IF NOT EXISTS log_carga (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            tabla       TEXT,
            registros   INTEGER,
            cargado_en  TEXT
        );
    """)
    conn.commit()
    log.info("Schema SQLite verificado/creado")


def cargar_tabla(conn: sqlite3.Connection, df: pd.DataFrame, tabla: str, modo: str = "replace"):
    """
    Carga un DataFrame en SQLite.
    modo: 'replace' (trunca y recarga) | 'append' (incremental)
    """
    ts = datetime.utcnow().isoformat()
    df = df.copy()
    df["cargado_en"] = ts
    df["fuente"] = "BdE Central de Balances 2023"

    df.to_sql(tabla, conn, if_exists=modo, index=False)

    # Log de carga
    conn.execute(
        "INSERT INTO log_carga (tabla, registros, cargado_en) VALUES (?, ?, ?)",
        (tabla, len(df), ts)
    )
    conn.commit()
    log.info(f"  ✓ {tabla}: {len(df)} registros cargados ({modo})")


def cargar_sqlite(datos: dict) -> Path:
    """
    Punto de entrada para carga a SQLite.
    datos: output del módulo transform.py
    """
    log.info(f"Conectando a SQLite: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    crear_schema(conn)

    if "ratios" in datos and not datos["ratios"]["df"].empty:
        cargar_tabla(conn, datos["ratios"]["df"], "ratios_sector")

    if "pyg" in datos and not datos["pyg"]["df"].empty:
        cargar_tabla(conn, datos["pyg"]["df"], "pyg_agregado")

    if "ratios_derivados" in datos and not datos["ratios_derivados"]["df"].empty:
        cargar_tabla(conn, datos["ratios_derivados"]["df"], "ratios_derivados")

    conn.close()
    log.info(f"Carga SQLite completada: {DB_PATH}")
    return DB_PATH


# ---------------------------------------------------------------------------
# BIGQUERY — producción (requiere google-cloud-bigquery y credenciales GCP)
# ---------------------------------------------------------------------------

def cargar_bigquery(datos: dict, project_id: str, dataset: str = "sme_benchmark"):
    """
    Carga a BigQuery. Requiere:
      pip install google-cloud-bigquery
      GOOGLE_APPLICATION_CREDENTIALS apuntando a service account JSON
    """
    try:
        from google.cloud import bigquery
    except ImportError:
        log.error("google-cloud-bigquery no instalado. Ejecuta: pip install google-cloud-bigquery")
        raise

    client = bigquery.Client(project=project_id)

    tabla_map = {
        "ratios":           f"{project_id}.{dataset}.ratios_sector",
        "pyg":              f"{project_id}.{dataset}.pyg_agregado",
        "ratios_derivados": f"{project_id}.{dataset}.ratios_derivados",
    }

    job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")

    for clave, tabla_bq in tabla_map.items():
        if clave not in datos or datos[clave]["df"].empty:
            continue
        df = datos[clave]["df"]
        job = client.load_table_from_dataframe(df, tabla_bq, job_config=job_config)
        job.result()  # espera a que termine
        log.info(f"  ✓ BigQuery {tabla_bq}: {len(df)} registros")

    log.info(f"Carga BigQuery completada — project: {project_id}, dataset: {dataset}")


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

def cargar(datos: dict, destino: str = "sqlite", **kwargs):
    """
    destino: 'sqlite' (default) | 'bigquery'
    kwargs para bigquery: project_id, dataset
    """
    log.info("=" * 60)
    log.info(f"CARGA — destino: {destino.upper()}")
    log.info("=" * 60)

    if destino == "sqlite":
        return cargar_sqlite(datos)
    elif destino == "bigquery":
        return cargar_bigquery(datos, **kwargs)
    else:
        raise ValueError(f"Destino no soportado: {destino}")


if __name__ == "__main__":
    # Test: lee CSVs procesados y carga a SQLite
    datos_mock = {}
    for csv_file in PROC_DIR.glob("*.csv"):
        key = csv_file.stem
        df = pd.read_csv(csv_file)
        datos_mock[key] = {"df": df, "csv": csv_file}
        log.info(f"Cargado desde CSV: {csv_file.name} — {len(df)} filas")

    if datos_mock:
        cargar(datos_mock, destino="sqlite")
    else:
        log.warning("Sin datos procesados. Ejecuta transform.py primero.")
