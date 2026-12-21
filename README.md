# 🌧️ Alerta Niño EC

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Polars](https://img.shields.io/badge/Polars-2.2-0284c7.svg)](https://pola.rs/)
[![PyTorch](https://img.shields.io/badge/PyTorch-CPU-ee4c2c.svg)](https://pytorch.org/)
[![GitHub Pages](https://img.shields.io/badge/Dashboard-GitHub%20Pages-0c4a6e.svg)](https://jordanvt18.github.io/alerta-nino-ec/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Dashboard interactivo en vivo (GitHub Pages):** <https://jordanvt18.github.io/alerta-nino-ec/>
>
> **Español** · [English](#-english)

---

## 🇪🇸 Español

**Alerta Niño EC** es un sistema reproducible de alerta temprana del fenómeno **El Niño** para Ecuador, publicado y actualizado automáticamente con **GitHub, GitHub Pages y GitHub Actions**. Integra índices oceánicos oficiales de **NOAA CPC** (`ONI`, `RONI`, `Niño 1+2`, `Niño 3.4`), precipitación histórica de estaciones **INAMHI/WMO** (vía GHCN-Daily) con respaldo satelital **CHIRPS v2** particionado en Parquet (`station_id/year`, `24` provincias / `1,104` particiones), límites administrativos provinciales y cantonales (**HDX OCHA COD-AB**, con intento primario **GADM 4.1**), exposición sociodemográfica y topográfica (**INEC Censo 2022** + **DEM Open-Meteo**), pronóstico a **1–6 meses** con baselines + **Gradient Boosting** + **TFT-LSTM (PyTorch)** y un tablero estático interactivo (**Leaflet + Plotly.js + jsPDF**) con **descarga de reporte PDF por cantón**.

> ⚠️ **Aviso:** Herramienta técnica abierta de apoyo a la decisión. **No reemplaza** las alertas oficiales de **SNGR**, **INAMHI** ni del Comité Nacional **ERFEN**.

### Arquitectura

```mermaid
flowchart LR
    A["NOAA CPC<br/>ONI · RONI · Niño 1+2 · 3.4"] --> D["Pipeline Python (uv)<br/>Polars + Pandas + SHA-256 Manifest"]
    B["INAMHI/WMO (GHCN)<br/>+ CHIRPS v2 (WFP/HDX)"] --> D
    C["GADM / COD-AB<br/>INEC Censo 2022 + DEM"] --> D
    D --> E["Parquet Hive<br/>station_id / year"]
    E --> F["Benchmark<br/>Pandas vs Polars"]
    E --> G["Modelos h=1..6m<br/>Climatología · Persistencia<br/>HistGB · TFT-LSTM (PyTorch)"]
    G --> H["Validación por Eventos<br/>1997-98 · 2015-16 · 2023-24"]
    G --> I["Índice Compuesto Cantonal<br/>Verde / Amarillo / Naranja / Rojo"]
    I --> J["GitHub Pages (docs/)<br/>Leaflet · Plotly.js · PDF Cantonal"]
    K["GitHub Actions<br/>CI + Deploy Pages + Update Semanal"] --> D
    K --> J
```

### Resultados Reales Verificados

#### 1. Validación cruzada INAMHI/WMO vs CHIRPS v2
- **10 estaciones comparadas** (`767` estación-meses solapados): **`r = 0.784`** agrupado (Pichilingue `r = 0.895`, San Juan La Maná `r = 0.883`, Isabel María `r = 0.876`), `MAE = 86.5 mm`, sesgo `-47.3 mm`.

#### 2. Benchmark Pandas vs Polars (`408,538` filas reales CHIRPS v2 Ecuador)
Protocolo controlado (`warmup=1`, `repeats=5`, Pandas `3.1.2` vs Polars `2.2.0`, equivalencia numérica verificada `True`):

| Operación | Pandas (s) | Polars (s) | Speedup | Pico Python Pandas (MB) | ΔRSS Polars (MB) |
|---|---:|---:|---:|---:|---:|
| Lectura CSV + Parquet (`zstd`) | 1.285 | **0.521** | **2.47×** | 0.82 | 50.34 |
| Agregación mensual + Climatología + Anomalía | 2.184 | **0.224** | **9.74×** | 82.99 | 52.74 |
| Join temporal ENSO + Lags (1–6m) + Rolling 3m | 0.427 | **0.066** | **6.44×** | 22.92 | 17.60 |
| Pipeline completo | 2.327 | **0.342** | **6.80×** | 83.00 | 63.98 |

#### 3. Validación por Eventos El Niño retenidos (`1997-98`, `2015-16`, `2023-24`, `24` provincias)
Todos los eventos de prueba quedaron excluidos de climatología, escalado, entrenamiento y *early stopping*.

| Subconjunto | Modelo | N | MAE (mm) | RMSE (mm) | Skill Score MAE | Skill Score RMSE | Pearson `r` |
|---|---|---:|---:|---:|---:|---:|---:|
| **Nacional (3 eventos)** | Climatología | 6,912 | 47.22 | 88.36 | 0.000 | 0.000 | 0.000 |
| **Nacional (3 eventos)** | Persistencia | 6,912 | 68.52 | 122.23 | -0.451 | -0.383 | 0.231 |
| **Nacional (3 eventos)** | Gradient Boosting | 6,912 | 45.29 | 76.85 | +0.041 | +0.130 | 0.520 |
| **Nacional (3 eventos)** | TFT-LSTM (PyTorch) | 6,912 | 45.05 | 77.21 | +0.046 | +0.126 | 0.481 |
| **Nacional (3 eventos)** | **Ensemble (GB+TFT)** | 6,912 | **44.04** | **74.79** | **+0.067** | **+0.154** | **0.527** |
| **Costa (3 eventos)** | Climatología | 2,016 | 72.06 | 138.63 | 0.000 | 0.000 | 0.000 |
| **Costa (3 eventos)** | **Ensemble (GB+TFT)** | 2,016 | **65.73** | **113.51** | **+0.088** | **+0.181** | **0.479** |
| **Costa 1997-98** | Gradient Boosting | 672 | 73.03 | 128.47 | +0.453 | +0.395 | 0.679 |
| **Costa 1997-98** | TFT-LSTM (PyTorch) | 672 | 80.71 | 139.83 | +0.396 | +0.341 | 0.691 |
| **Costa 1997-98** | **Ensemble (GB+TFT)** | 672 | **72.51** | **130.75** | **+0.457** | **+0.384** | **0.700** |
| **Costa 2015-16** | Climatología / Ensemble | 672 | 27.10 / 61.24 | 44.57 / 98.66 | 0.000 / -1.260 | 0.000 / -1.214 | 0.000 / 0.096 |
| **Costa 2023-24** | Climatología / Ensemble | 672 | 55.55 / 63.43 | 103.02 / 108.74 | 0.000 / -0.142 | 0.000 / -0.056 | 0.000 / 0.069 |

Ver análisis detallado (incluyendo diversidad ENSO canónico vs Pacífico central, horizontes `h=1..6`, y limitaciones) en [`docs/MODEL_CARD_AND_LIMITATIONS.md`](docs/MODEL_CARD_AND_LIMITATIONS.md).

#### 4. Estado Operativo (`origin = 2026-11-01`, `ONI = +2.73 °C`, `RONI = +2.15 °C`, `Niño 1+2 = +5.68 °C`)
Distribución del semáforo cantonal (`Ensemble (GB + TFT)`, pico `1–3` meses, `224` polígonos):
- **Rojo (≥ 75):** `45` cantones (Guayas incl. Guayaquil, Durán, Daule, Samborondón y Milagro; Los Ríos incl. Babahoyo, Quevedo y Vinces; Esmeraldas, Santo Domingo y El Carmen/Bolívar)
- **Naranja (50–75):** `59` cantones
- **Amarillo (25–50):** `68` cantones
- **Verde (< 25):** `52` cantones

### Estructura del Repositorio

```text
├── src/alerta_nino_ec/
│   ├── config.py                  # Rutas, URLs verificadas, umbrales oficiales, ventanas test
│   ├── cli.py                     # CLI: fetch-all, benchmark, train, risk, sample-pdf, build-pages, run-all
│   ├── data/                      # noaa_enso, boundaries, precipitation, exposure, manifest
│   ├── benchmarks/                # pandas_vs_polars.py
│   ├── features/                  # engineering.py (anti-fuga, lags, secuencias)
│   ├── models/                    # baselines, gradient_boosting, deep_learning (TFT-LSTM), evaluation
│   ├── risk/                      # composite_index.py (semáforo Verde/Amarillo/Naranja/Rojo)
│   ├── reports/                   # pdf_generator.py (ReportLab + Matplotlib 2 páginas)
│   └── pages/                     # build_site.py + template.html (generador GitHub Pages)
├── docs/                          # Sitio estático desplegado en GitHub Pages + Model Card
├── notebooks/                     # 4 cuadernos reproducibles y ejecutados con salidas
├── tests/                         # Suite pytest (unitarios, benchmark, integridad GitHub Pages)
└── .github/workflows/             # ci.yml · deploy-pages.yml · weekly-update.yml
```

### Reproducibilidad Local (`uv`)

```bash
uv sync
uv run alerta-nino run-all          # Descarga datos, benchmark, entrena, calcula riesgo y regenera docs/
uv run alerta-nino build-pages      # Regenera únicamente el sitio estático en docs/
uv run ruff check src/ tests/
uv run mypy src/
uv run pytest tests/ --cov=src/alerta_nino_ec --cov-report=term-missing --cov-fail-under=70
```

### Automatización en GitHub Actions
- **`ci.yml`:** matriz Python `3.11` y `3.12` (`ruff`, `mypy`, `pytest --cov-fail-under=70` y reconstrucción de `docs/`).
- **`deploy-pages.yml`:** despliega `docs/` en **GitHub Pages** en cada `push` a `main` que actualice el sitio.
- **`weekly-update.yml`:** todos los lunes (`12:00 UTC`) descarga índices NOAA CPC y CHIRPS v2 actualizados, reentrena, recalcula riesgo, regenera `docs/`, hace commit y vuelve a publicar GitHub Pages.

---

## 🇬🇧 English

**Alerta Niño EC** is a reproducible El Niño early warning system for Ecuador, published and maintained solely with **GitHub, GitHub Pages, and GitHub Actions**. It combines official **NOAA CPC** ENSO indices (`ONI`, `RONI` per NWS PNS 26-05, `Niño 1+2`, `Niño 3.4`), historical Ecuador rainfall from **INAMHI/WMO** stations (GHCN-Daily) backed by **CHIRPS v2** subnational satellite-gauge data in Hive-partitioned Parquet (`station_id/year`, `24` provinces / `1,104` partitions), administrative boundaries (**GADM 4.1** primary with **HDX OCHA COD-AB** / **geoBoundaries** fallbacks), exposure metrics (**INEC Census 2022** population density + **Open-Meteo DEM** lowland elevation), **1–6 month** provincial rainfall anomaly forecasting (baselines, **HistGradientBoosting**, and a **PyTorch TFT-LSTM**), and an interactive static dashboard on **GitHub Pages** (**Leaflet + Plotly.js + client-side jsPDF**).

**Live Dashboard:** <https://jordanvt18.github.io/alerta-nino-ec/>

> ⚠️ **Disclaimer:** Open technical decision-support tool. It does **not** replace official warnings issued by **SNGR**, **INAMHI**, or the **ERFEN** National Committee.

### Key Verified Highlights

- **INAMHI/WMO vs CHIRPS v2 cross-validation:** 10 stations (`767` station-months), pooled Pearson **`r = 0.784`** (up to `0.895` at Pichilingue), `MAE = 86.5 mm`, bias `-47.3 mm`.
- **Pandas vs Polars Benchmark (`408,538` real CHIRPS v2 Ecuador rows, numerically equivalent):** Polars is **`2.47×`** faster on CSV→Parquet IO, **`9.74×`** faster on monthly climatology & anomaly aggregation, **`6.44×`** faster on temporal ENSO join + lags, and **`6.80×`** faster end-to-end.
- **Event-based holdout validation (`1997-98`, `2015-16`, `2023-24`, all `24` provinces, excluded from climatology, scaling, training, and early stopping):**
  - **Overall (`n=6,912`):** Ensemble `MAE = 44.04 mm` (**+6.7% MAE skill**, **+15.4% RMSE skill**, `r = 0.527`, `82.8%` wet-extreme hit rate) vs Climatology `47.22 mm` and Persistence `68.52 mm` (`-45.1%`). TFT-LSTM alone achieves **`+4.6%` MAE skill** nationally.
  - **Costa (`n=2,016`):** Ensemble **`+8.8%` MAE skill**, **`+18.1%` RMSE skill**, `r = 0.479`, `82.1%` wet-extreme hit rate.
  - **Costa 1997-98 (canonical Eastern-Pacific El Niño):** Ensemble **`+45.7%` MAE skill** (`r = 0.700`), Gradient Boosting **`+45.3%`** (`r = 0.679`), TFT-LSTM **`+39.6%`** (`r = 0.691`).
  - **Costa 2015-16 & 2023-24:** ENSO-driven models overpredict during the unusually dry `2015-16` Central-Pacific coastal response (`27.10 mm` climatology MAE), documented in [`docs/MODEL_CARD_AND_LIMITATIONS.md`](docs/MODEL_CARD_AND_LIMITATIONS.md).
- **100% Census match & zero missing elevations:** `221/221` official cantons matched to INEC 2022 (`16,975,680` incl. imputed ZND) and `224/224` polygons populated with Open-Meteo DEM elevations.

### License
Distributed under the [MIT License](LICENSE). Copyright (c) 2026 Jordan Villón.
