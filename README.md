# SME Benchmark — Control de Gestión PYME
**Fuente de datos:** Banco de España, Central de Balances — Resultados anuales de empresas no financieras  
**Stack:** Python · pandas · SQLite · Power BI / HTML dashboard

## Estructura del repositorio

```
sme-benchmark/
├── etl/
│   ├── extract.py        # Descarga Excel BdE y valida integridad
│   ├── transform.py      # Limpieza, normalización, cálculo de ratios
│   ├── load.py           # Carga a SQLite (o BigQuery en producción)
│   └── pipeline.py       # Orquestador: extract → transform → load
├── data/
│   ├── raw/              # Excel BdE sin modificar (excluidos de git por tamaño)
│   ├── processed/        # CSVs limpios por capa
│   └── sme_benchmark.db  # SQLite output
├── dashboard/
│   └── index.html        # Dashboard interactivo desplegado en Vercel
├── notebooks/
│   └── exploracion.ipynb # EDA inicial sobre datos BdE
└── README.md
```

## Fuentes de datos

| Archivo BdE | Contenido | URL |
|---|---|---|
| cb2023cap2.xlsx | Análisis empresarial 2013-2023 | bde.es/wbe/es/publicaciones/... |
| cb2023cap3.xlsx | Análisis económico general | bde.es/wbe/es/publicaciones/... |
| cb2023cap4.xlsx | Trabajadores y cuentas relacionadas | bde.es/wbe/es/publicaciones/... |

## Cómo ejecutar

```bash
# 1. Instalar dependencias
pip install -r requirements.txt

# 2. Descargar datos BdE (requiere acceso a bde.es)
python etl/extract.py

# 3. Ejecutar pipeline completo
python etl/pipeline.py

# 4. Output: data/sme_benchmark.db listo para conectar a Power BI o dashboard
```

## Ratios calculados

- **ROA** — Rentabilidad económica (BAII / Activo neto)
- **ROE** — Rentabilidad financiera (Resultado neto / Fondos propios)
- **Margen EBITDA** — EBITDA / Ventas netas
- **Leverage** — Deuda financiera neta / EBITDA
- **Rotación de activos** — Ventas / Activo total
- **Fondo de maniobra** — Activo corriente − Pasivo corriente
- **Periodo medio de cobro** — (Clientes / Ventas) × 365
- **Periodo medio de pago** — (Proveedores / Compras) × 365

Todos segmentados por: **sector CNAE**, **tamaño** (micro / pequeña / mediana) y **año** (2013–2023).
