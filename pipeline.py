"""
pipeline.py — Orquestador del pipeline ETL completo
Banco de España Central de Balances → SQLite / BigQuery

Uso:
  python etl/pipeline.py                        # SQLite local
  python etl/pipeline.py --destino bigquery     # BigQuery (requiere GCP)
  python etl/pipeline.py --forzar-descarga      # Re-descarga aunque existan archivos
"""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from extract import extraer
from transform import transformar
from load import cargar

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("pipeline.log", encoding="utf-8"),
    ]
)
log = logging.getLogger(__name__)


def run(destino: str = "sqlite", forzar_descarga: bool = False, **kwargs):
    t0 = time.time()

    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║  SME BENCHMARK — Pipeline ETL                       ║")
    log.info("║  Fuente: Banco de España, Central de Balances 2023  ║")
    log.info("╚══════════════════════════════════════════════════════╝")

    # STEP 1 — EXTRACT
    log.info("\n[1/3] EXTRACCIÓN")
    archivos = extraer(forzar=forzar_descarga)

    validos = {k: v for k, v in archivos.items() if v.get("valido")}
    if not validos:
        log.error("Sin archivos válidos. Verifica acceso a bde.es y vuelve a ejecutar.")
        sys.exit(1)

    # STEP 2 — TRANSFORM
    log.info("\n[2/3] TRANSFORMACIÓN")
    datos = transformar(validos)

    if not datos:
        log.error("Transformación sin output. Revisa el formato de los Excel BdE.")
        sys.exit(1)

    # STEP 3 — LOAD
    log.info("\n[3/3] CARGA")
    output = cargar(datos, destino=destino, **kwargs)

    elapsed = time.time() - t0
    log.info(f"\n{'='*60}")
    log.info(f"Pipeline completado en {elapsed:.1f}s")
    log.info(f"Output: {output}")
    log.info(f"{'='*60}")

    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ETL BdE Central de Balances")
    parser.add_argument(
        "--destino",
        choices=["sqlite", "bigquery"],
        default="sqlite",
        help="Destino de carga (default: sqlite)"
    )
    parser.add_argument(
        "--forzar-descarga",
        action="store_true",
        help="Re-descarga archivos BdE aunque ya existan localmente"
    )
    parser.add_argument("--bq-project", default=None, help="GCP project ID (solo BigQuery)")
    parser.add_argument("--bq-dataset", default="sme_benchmark", help="BigQuery dataset")

    args = parser.parse_args()

    kwargs = {}
    if args.destino == "bigquery":
        if not args.bq_project:
            parser.error("--bq-project requerido para destino bigquery")
        kwargs["project_id"] = args.bq_project
        kwargs["dataset"] = args.bq_dataset

    run(destino=args.destino, forzar_descarga=args.forzar_descarga, **kwargs)
