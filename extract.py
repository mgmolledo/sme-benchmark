"""
extract.py — Descarga y validación de datos BdE Central de Balances
Fuente: https://www.bde.es/wbe/es/publicaciones/informacion-estadistica/central-balances/
"""

import os
import hashlib
import requests
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

BDE_BASE = "https://www.bde.es/f/webbe/SES/Secciones/Publicaciones/PublicacionesAnuales/CentralDeBalancesResultadosAnuales/23/Ficheros"

ARCHIVOS = {
    "cap2_empresarial.xlsx": {
        "url": f"{BDE_BASE}/cb2023cap2.xlsx",
        "descripcion": "Análisis empresarial 2013-2023 — ratios por tamaño y sector",
        "hojas_esperadas": ["Cuadro 2.1", "Cuadro 2.2", "Cuadro 2.3"],
    },
    "cap3_economico.xlsx": {
        "url": f"{BDE_BASE}/cb2023cap3.xlsx",
        "descripcion": "Análisis económico general — cuenta de resultados y balance agregados",
        "hojas_esperadas": ["Cuadro 3.1", "Cuadro 3.2"],
    },
    "cap4_trabajadores.xlsx": {
        "url": f"{BDE_BASE}/cb2023cap4.xlsx",
        "descripcion": "Trabajadores y cuentas relacionadas — coste laboral y productividad",
        "hojas_esperadas": ["Cuadro 4.1"],
    },
}


def descargar_archivo(nombre: str, config: dict, forzar: bool = False) -> Path:
    """Descarga un archivo BdE si no existe o si forzar=True."""
    destino = RAW_DIR / nombre

    if destino.exists() and not forzar:
        log.info(f"Ya existe: {nombre} ({destino.stat().st_size / 1024:.0f} KB) — omitiendo descarga")
        return destino

    log.info(f"Descargando: {nombre}")
    log.info(f"  URL: {config['url']}")
    log.info(f"  Descripción: {config['descripcion']}")

    try:
        response = requests.get(config["url"], timeout=60, stream=True)
        response.raise_for_status()

        with open(destino, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        size_kb = destino.stat().st_size / 1024
        log.info(f"  ✓ Descargado: {size_kb:.0f} KB")
        return destino

    except requests.HTTPError as e:
        log.error(f"  ✗ HTTP error {e.response.status_code}: {e}")
        raise
    except requests.ConnectionError as e:
        log.error(f"  ✗ Error de conexión (¿VPN / acceso a bde.es?): {e}")
        raise


def validar_excel(ruta: Path, hojas_esperadas: list) -> bool:
    """Verifica que el Excel tiene las hojas mínimas esperadas."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        hojas_presentes = wb.sheetnames
        wb.close()

        faltantes = [h for h in hojas_esperadas if h not in hojas_presentes]
        if faltantes:
            log.warning(f"  ⚠ Hojas no encontradas en {ruta.name}: {faltantes}")
            log.warning(f"  Hojas disponibles: {hojas_presentes}")
            return False

        log.info(f"  ✓ Validación OK: {ruta.name} — {len(hojas_presentes)} hojas")
        return True

    except Exception as e:
        log.error(f"  ✗ Error leyendo {ruta.name}: {e}")
        return False


def calcular_sha256(ruta: Path) -> str:
    """Hash SHA256 para trazabilidad de la fuente de datos."""
    sha = hashlib.sha256()
    with open(ruta, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha.update(chunk)
    return sha.hexdigest()


def extraer(forzar: bool = False) -> dict:
    """
    Punto de entrada principal del módulo de extracción.
    Retorna dict con rutas de archivos descargados y metadatos.
    """
    log.info("=" * 60)
    log.info("EXTRACCIÓN — Banco de España Central de Balances 2023")
    log.info("=" * 60)

    resultado = {}

    for nombre, config in ARCHIVOS.items():
        try:
            ruta = descargar_archivo(nombre, config, forzar=forzar)
            valido = validar_excel(ruta, config["hojas_esperadas"])
            sha = calcular_sha256(ruta)

            resultado[nombre] = {
                "ruta": ruta,
                "valido": valido,
                "sha256": sha,
                "size_kb": ruta.stat().st_size / 1024,
            }
            log.info(f"  SHA256: {sha[:16]}...")

        except Exception as e:
            log.error(f"Fallo en {nombre}: {e}")
            resultado[nombre] = {"ruta": None, "valido": False, "error": str(e)}

    exitosos = sum(1 for v in resultado.values() if v.get("valido"))
    log.info(f"\nExtracción completada: {exitosos}/{len(ARCHIVOS)} archivos válidos")
    return resultado


if __name__ == "__main__":
    extraer()
