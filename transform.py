"""
transform.py — Limpieza, normalización y cálculo de ratios financieros
sobre los Excel de la Central de Balances del Banco de España.

Lógica:
  1. Leer hojas relevantes de cada capítulo
  2. Normalizar cabeceras y estructura (los Excel BdE tienen formato publicación,
     no formato datos — requieren limpieza manual de filas de título)
  3. Pivotar a formato tidy: una fila por (año, sector, tamaño, ratio)
  4. Calcular ratios derivados
  5. Exportar a CSVs procesados por capa
"""

import re
import logging
import numpy as np
import pandas as pd
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

RAW_DIR   = Path(__file__).parent.parent / "data" / "raw"
PROC_DIR  = Path(__file__).parent.parent / "data" / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)

YEARS = list(range(2013, 2024))

# Mapeo de nombres de sector tal como aparecen en BdE → nombre normalizado
SECTOR_MAP = {
    "Industria manufacturera":         "industria",
    "Construcción":                    "construccion",
    "Comercio y hostelería":           "comercio",
    "Actividades inmobiliarias":       "inmobiliario",
    "Resto de servicios":              "servicios",
    "Total":                           "total",
}

TAMANIO_MAP = {
    "Pequeñas empresas":   "pequeña",
    "Medianas empresas":   "mediana",
    "Grandes empresas":    "grande",
    "Total empresas":      "total",
}


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def limpiar_nombre_col(col: str) -> str:
    """Normaliza nombres de columna: minúsculas, sin tildes, sin espacios."""
    col = str(col).strip().lower()
    for a, b in [("á","a"),("é","e"),("í","i"),("ó","o"),("ú","u"),("ñ","n")]:
        col = col.replace(a, b)
    col = re.sub(r"[^a-z0-9_]", "_", col)
    col = re.sub(r"[^a-z0-9]+", "_", col)
    col = re.sub(r"_+", "_", col).strip("_")
    return col


def detectar_fila_cabecera(df: pd.DataFrame, keyword: str = "2013") -> int:
    """
    Los Excel BdE tienen filas de título antes de los datos.
    Busca la primera fila que contiene el año 2013 como indicador de inicio de datos.
    """
    for i, row in df.iterrows():
        if any(str(v).strip() == keyword for v in row.values):
            return i
    return 0


def parsear_valor(v) -> float:
    """Convierte celdas BdE (pueden tener '.', ',', 'n.d.', '—') a float."""
    s = str(v).strip().replace(",", ".").replace(" ", "")
    if s in ("", "—", "n.d.", "nd", "nan", "None", "-"):
        return np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


# ---------------------------------------------------------------------------
# CAPÍTULO 2 — Ratios por tamaño y sector
# ---------------------------------------------------------------------------

def transformar_cap2(ruta: Path) -> pd.DataFrame:
    """
    Cuadro 2.2: Ratios de rentabilidad, endeudamiento y liquidez
    desagregados por tamaño de empresa y sector de actividad.
    """
    log.info(f"Transformando capítulo 2: {ruta.name}")
    xl = pd.ExcelFile(ruta)
    frames = []

    for hoja in xl.sheet_names:
        if "2.2" not in hoja and "2.3" not in hoja:
            continue

        df_raw = xl.parse(hoja, header=None)
        fila_cab = detectar_fila_cabecera(df_raw)

        # Extraer bloque de datos desde la fila de cabecera
        df = xl.parse(hoja, header=fila_cab)
        df.columns = [limpiar_nombre_col(c) for c in df.columns]

        # Identificar columnas de años
        year_cols = [c for c in df.columns if re.match(r"20\d{2}", c)]
        if not year_cols:
            log.warning(f"  Sin columnas de año en hoja {hoja}")
            continue

        # Identificar columna de ratio/concepto
        concepto_col = df.columns[0]

        # Filtrar filas con datos válidos
        df = df.dropna(subset=[concepto_col])
        df = df[df[concepto_col].astype(str).str.len() > 3]

        # Pivotar a formato long
        df_long = df.melt(
            id_vars=[concepto_col],
            value_vars=year_cols,
            var_name="año",
            value_name="valor"
        )
        df_long["año"] = df_long["año"].astype(int)
        df_long["valor"] = df_long["valor"].apply(parsear_valor)
        df_long["ratio"] = df_long[concepto_col].astype(str).str.strip()
        df_long["hoja"] = hoja
        df_long = df_long.drop(columns=[concepto_col])

        frames.append(df_long)
        log.info(f"  ✓ Hoja {hoja}: {len(df_long)} registros")

    if not frames:
        log.warning("Cap2: sin datos extraídos")
        return pd.DataFrame()

    result = pd.concat(frames, ignore_index=True)
    result = result.dropna(subset=["valor"])
    log.info(f"  Total cap2: {len(result)} registros")
    return result


# ---------------------------------------------------------------------------
# CAPÍTULO 3 — Cuenta de resultados y balance agregados
# ---------------------------------------------------------------------------

def transformar_cap3(ruta: Path) -> pd.DataFrame:
    """
    Cuadro 3.1: Cuenta de Pérdidas y Ganancias agregada.
    Cuadro 3.2: Balance agregado — activo, pasivo, fondos propios.
    Permite calcular ratios estructurales de la PYME española media.
    """
    log.info(f"Transformando capítulo 3: {ruta.name}")
    xl = pd.ExcelFile(ruta)
    frames = []

    for hoja in xl.sheet_names:
        if not any(tag in hoja for tag in ["3.1", "3.2"]):
            continue

        df_raw = xl.parse(hoja, header=None)
        fila_cab = detectar_fila_cabecera(df_raw)
        df = xl.parse(hoja, header=fila_cab)
        df.columns = [limpiar_nombre_col(c) for c in df.columns]

        year_cols = [c for c in df.columns if re.match(r"20\d{2}", c)]
        if not year_cols:
            continue

        concepto_col = df.columns[0]
        df = df.dropna(subset=[concepto_col])

        df_long = df.melt(
            id_vars=[concepto_col],
            value_vars=year_cols,
            var_name="año",
            value_name="valor"
        )
        df_long["año"] = df_long["año"].astype(int)
        df_long["valor"] = df_long["valor"].apply(parsear_valor)
        df_long["concepto"] = df_long[concepto_col].astype(str).str.strip()
        df_long["hoja"] = hoja
        df_long = df_long.drop(columns=[concepto_col])

        frames.append(df_long)
        log.info(f"  ✓ Hoja {hoja}: {len(df_long)} registros")

    if not frames:
        return pd.DataFrame()

    result = pd.concat(frames, ignore_index=True)
    result = result.dropna(subset=["valor"])
    return result


# ---------------------------------------------------------------------------
# RATIOS DERIVADOS
# ---------------------------------------------------------------------------

def calcular_ratios_derivados(df_pyg: pd.DataFrame) -> pd.DataFrame:
    """
    A partir de la cuenta de resultados estructurada, calcula ratios
    que no aparecen directamente en los cuadros BdE.

    Requiere que df_pyg tenga columnas: año, concepto, valor
    con conceptos como: 'ventas_netas', 'ebitda', 'resultado_neto',
    'activo_total', 'fondos_propios', 'deuda_financiera'
    """
    if df_pyg.empty:
        return pd.DataFrame()

    # Pivotar para tener conceptos como columnas
    pivot = df_pyg.pivot_table(
        index="año", columns="concepto", values="valor", aggfunc="first"
    ).reset_index()

    ratios = pd.DataFrame({"año": pivot["año"]})

    # Solo calcular si las columnas base existen
    cols = pivot.columns.tolist()

    if "ventas_netas" in cols and "ebitda" in cols:
        ratios["margen_ebitda_pct"] = (pivot["ebitda"] / pivot["ventas_netas"] * 100).round(2)

    if "resultado_neto" in cols and "fondos_propios" in cols:
        ratios["roe_pct"] = (pivot["resultado_neto"] / pivot["fondos_propios"] * 100).round(2)

    if "resultado_explotacion" in cols and "activo_total" in cols:
        ratios["roa_pct"] = (pivot["resultado_explotacion"] / pivot["activo_total"] * 100).round(2)

    if "deuda_financiera" in cols and "ebitda" in cols:
        ratios["leverage_x"] = (pivot["deuda_financiera"] / pivot["ebitda"]).round(2)

    if "ventas_netas" in cols and "activo_total" in cols:
        ratios["rotacion_activos"] = (pivot["ventas_netas"] / pivot["activo_total"]).round(3)

    log.info(f"Ratios derivados calculados: {[c for c in ratios.columns if c != 'año']}")
    return ratios


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

def transformar(archivos: dict) -> dict:
    """
    Orquesta la transformación de todos los archivos extraídos.
    Retorna dict con DataFrames procesados y rutas de CSVs exportados.
    """
    log.info("=" * 60)
    log.info("TRANSFORMACIÓN — Central de Balances BdE")
    log.info("=" * 60)

    resultado = {}

    # Cap 2 — Ratios
    ruta_cap2 = archivos.get("cap2_empresarial.xlsx", {}).get("ruta")
    if ruta_cap2 and Path(ruta_cap2).exists():
        df_ratios = transformar_cap2(ruta_cap2)
        if not df_ratios.empty:
            out = PROC_DIR / "ratios_por_tamanio.csv"
            df_ratios.to_csv(out, index=False, encoding="utf-8")
            resultado["ratios"] = {"df": df_ratios, "csv": out}
            log.info(f"  → Exportado: {out}")

    # Cap 3 — PyG y Balance
    ruta_cap3 = archivos.get("cap3_economico.xlsx", {}).get("ruta")
    if ruta_cap3 and Path(ruta_cap3).exists():
        df_pyg = transformar_cap3(ruta_cap3)
        if not df_pyg.empty:
            out = PROC_DIR / "pyg_balance_agregado.csv"
            df_pyg.to_csv(out, index=False, encoding="utf-8")
            resultado["pyg"] = {"df": df_pyg, "csv": out}

            df_ratios_der = calcular_ratios_derivados(df_pyg)
            if not df_ratios_der.empty:
                out2 = PROC_DIR / "ratios_derivados.csv"
                df_ratios_der.to_csv(out2, index=False, encoding="utf-8")
                resultado["ratios_derivados"] = {"df": df_ratios_der, "csv": out2}
                log.info(f"  → Exportado: {out2}")

    log.info(f"Transformación completada: {len(resultado)} capas procesadas")
    return resultado


if __name__ == "__main__":
    # Para prueba local: asume que los Excel ya están en data/raw/
    archivos_mock = {
        "cap2_empresarial.xlsx": {"ruta": RAW_DIR / "cap2_empresarial.xlsx"},
        "cap3_economico.xlsx":   {"ruta": RAW_DIR / "cap3_economico.xlsx"},
    }
    transformar(archivos_mock)
