# 🌧️ Alerta Niño EC

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Polars](https://img.shields.io/badge/Polars-2.2-0284c7.svg)](https://pola.rs/)
[![PyTorch](https://img.shields.io/badge/PyTorch-CPU%2FGPU-ee4c2c.svg)](https://pytorch.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-ff4b4b.svg)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Español** · [English](#-english)

---

## 🇪🇸 Español

**Alerta Niño EC** es un sistema reproducible de alerta temprana del fenómeno **El Niño** para Ecuador. Integra índices oceánicos oficiales de **NOAA CPC** (`ONI`, `RONI`, `Niño 1+2`, `Niño 3.4`), precipitación histórica de estaciones **INAMHI/WMO** (vía GHCN-Daily) con respaldo satelital **CHIRPS v2** particionado en Parquet (`station_id/year`), límites administrativos provinciales y cantonales (**HDX OCHA COD-AB**, con intento primario **GADM 4.1**), exposición sociodemográfica y topográfica (**INEC Censo 2022** + **DEM Open-Meteo**), pronóstico a **1–6 meses** con baselines + **Gradient Boosting** + **TFT-LSTM (PyTorch)** y un dashboard interactivo en **Streamlit + Folium + Plotly** con generación de **reportes PDF por cantón**.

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
    I --> J["Dashboard Streamlit<br/>Folium · Plotly · PDF Cantonal"]
    K["GitHub Actions<br/>CI + Actualización Semanal"] --> D
```

### Resultados Reales Verificados

#### 1. Validación cruzada INAMHI/WMO vs CHIRPS v2
- **10 estaciones comparadas** (`767` estación-meses solapados): **`r = 0.784`** agrupado (Pichilingue `r = 0.895`, San Juan La Maná `r = 0.883`, Isabel María `r = 0.876`), `MAE = 86.5 mm`, sesgo `-47.3 mm`.

#### 2. Benchmark Pandas vs Polars (`408,538` filas reales CHIRPS v2 Ecuador)
Protocolo controlado (`warmup=1`, `repeats=5`, Pandas `3.1.2` vs Polars `2.2.0`, equivalencia numérica verificada `True`):

| Operación | Pandas (s) | Polars (s) | Speedup | Pico Python Pandas (MB) | ΔRSS Polars (MB) |
|---|---:|---:|---:|---:|---:|
| Lectura CSV + Parquet (`zstd`) | 1.352 | **0.287** | **4.71×** | 0.82 | 100.29 |
| Agregación mensual + Climatología + Anomalía | 1.497 | **0.111** | **13.47×** | 82.99 | 51.49 |
| Join temporal ENSO + Lags (1–6m) + Rolling 3m | 0.384 | **0.033** | **11.57×** | 22.92 | 18.73 |
| Pipeline completo | 2.042 | **0.152** | **13.47×** | 83.00 | 43.79 |

#### 3. Validación por Eventos El Niño retenidos (`1997-98`, `2015-16`, `2023-24`)
Todos los eventos de prueba quedaron excluidos de climatología, escalado, entrenamiento y *early stopping*.

| Subconjunto | Modelo | MAE (mm) | RMSE (mm) | Skill Score MAE | Skill Score RMSE | Pearson `r` |
|---|---|---:|---:|---:|---:|---:|
| **Nacional (3 eventos)** | Climatología | 48.11 | 89.96 | 0.000 | 0.000 | 0.000 |
| **Nacional (3 eventos)** | Persistencia | 69.95 | 124.47 | -0.454 | -0.384 | 0.231 |
| **Nacional (3 eventos)** | Gradient Boosting | 46.05 | 77.61 | **+0.043** | **+0.137** | **0.515** |
| **Nacional (3 eventos)** | TFT-LSTM (PyTorch) | 48.61 | 82.25 | -0.010 | +0.086 | 0.373 |
| **Nacional (3 eventos)** | **Ensemble (GB+TFT)** | **45.94** | **76.76** | **+0.045** | **+0.147** | 0.502 |
| **Costa (3 eventos)** | Climatología | 72.06 | 138.63 | 0.000 | 0.000 | 0.000 |
| **Costa (3 eventos)** | **Ensemble (GB+TFT)** | **65.40** | **112.89** | **+0.092** | **+0.186** | **0.463** |
| **Costa 1997-98** | **Gradient Boosting** | **75.71** | **132.42** | **+0.433** | **+0.376** | 0.666 |
| **Costa 1997-98** | TFT-LSTM (PyTorch) | 102.95 | 169.37 | +0.229 | +0.202 | 0.673 |
| **Costa 2015-16** | Climatología / Ensemble | 27.10 / 48.34 | 44.57 / 74.93 | 0.000 / -0.784 | 0.000 / -0.681 | 0.000 / 0.102 |
| **Costa 2023-24** | Climatología / Ensemble | 55.55 / 63.60 | 103.02 / 106.77 | 0.000 / -0.145 | 0.000 / -0.036 | 0.000 / 0.042 |

Ver análisis detallado (incluyendo diversidad ENSO canónico vs Pacífico central, horizontes `h=1..6`, y limitaciones) en [`docs/MODEL_CARD_AND_LIMITATIONS.md`](docs/MODEL_CARD_AND_LIMITATIONS.md).

#### 4. Estado Operativo (`origin = 2026-11-01`, `ONI = +2.73 °C`, `RONI = +2.15 °C`, `Niño 1+2 = +5.68 °C`)
Distribución del semáforo cantonal (`Ensemble (GB + TFT)`, pico `1–3` meses, `224` polígonos):
- **Rojo (≥ 75):** `1` cantón (`La Concordia`)
- **Naranja (50–75):** `95` cantones (principalmente Esmeraldas, Santo Domingo, Los Ríos, Guayas, Manabí, El Oro)
- **Amarillo (25–50):** `100` cantones
- **Verde (< 25):** `28` cantones

### Estructura del Repositorio

```text
├── src/alerta_nino_ec/
│   ├── config.py                  # Rutas, URLs verificadas, umbrales oficiales, ventanas test
│   ├── cli.py                     # CLI: fetch-all, benchmark, train, risk, sample-pdf, run-all
│   ├── data/                      # noaa_enso, boundaries, precipitation, exposure, manifest
│   ├── benchmarks/                # pandas_vs_polars.py
│   ├── features/                  # engineering.py (anti-fuga, lags, secuencias)
│   ├── models/                    # baselines, gradient_boosting, deep_learning (TFT-LSTM), evaluation
│   ├── risk/                      # composite_index.py (semáforo Verde/Amarillo/Naranja/Rojo)
│   └── reports/                   # pdf_generator.py (ReportLab + Matplotlib 2 páginas)
├── app/streamlit_app.py           # Dashboard Streamlit + Folium + Plotly + descarga PDF
├── notebooks/                     # 4 cuadernos reproducibles y ejecutados con salidas
├── tests/                         # Suite pytest (unitarios, benchmark, humo Streamlit)
├── docs/MODEL_CARD_AND_LIMITATIONS.md
├── Dockerfile                     # Multi-stage CPU/GPU (ARG TORCH_VARIANT=cpu|cu124)
├── docker-compose.yml             # dashboard, pipeline, trainer-gpu, jupyter
└── .github/workflows/             # ci.yml + weekly-update.yml (lunes 12:00 UTC)
```

### Inicio Rápido

#### Opción A: `uv` local
```bash
uv sync
uv run alerta-nino run-all          # Descarga datos, benchmark, entrena y calcula riesgo
uv run streamlit run app/streamlit_app.py
```

#### Opción B: Docker Compose (CPU por defecto / GPU opcional)
```bash
docker compose up --build           # Dashboard en http://localhost:8501

# Perfil GPU (NVIDIA Container Toolkit)
TORCH_VARIANT=cu124 docker compose --profile gpu up --build trainer-gpu

# Actualizar pipeline en contenedor o abrir JupyterLab
docker compose --profile pipeline up --build pipeline
docker compose --profile dev up --build jupyter
```

### Calidad y Pruebas
```bash
uv run ruff check src/ app/ tests/
uv run mypy src/
uv run pytest tests/ --cov=src/alerta_nino_ec --cov-report=term-missing
```

---

## 🇬🇧 English

**Alerta Niño EC** is a reproducible El Niño early warning system for Ecuador. It combines official **NOAA CPC** ENSO indices (`ONI`, `RONI` per NWS PNS 26-05, `Niño 1+2`, `Niño 3.4`), historical Ecuador rainfall from **INAMHI/WMO** stations (GHCN-Daily) backed by **CHIRPS v2** subnational satellite-gauge data stored in Hive-partitioned Parquet (`station_id/year`), administrative boundaries (**GADM 4.1** primary with **HDX OCHA COD-AB** / **geoBoundaries** fallbacks), exposure metrics (**INEC Census 2022** population density + **Open-Meteo Copernicus/SRTM DEM** lowland elevation), **1–6 month** provincial rainfall anomaly forecasting (baselines, **HistGradientBoosting**, and a **PyTorch TFT-LSTM**), and an interactive **Streamlit + Folium + Plotly** dashboard with downloadable **2-page per-canton PDF bulletins**.

> ⚠️ **Disclaimer:** Open technical decision-support tool. It does **not** replace official warnings issued by **SNGR**, **INAMHI**, or the **ERFEN** National Committee.

### Key Verified Highlights

- **INAMHI/WMO vs CHIRPS v2 cross-validation:** 10 stations (`767` station-months), pooled Pearson **`r = 0.784`** (up to `0.895` at Pichilingue), `MAE = 86.5 mm`, bias `-47.3 mm`.
- **Pandas vs Polars Benchmark (`408,538` real CHIRPS v2 Ecuador rows, numerically equivalent):** Polars is **`4.71×`** faster on CSV→Parquet IO, **`13.47×`** faster on monthly climatology & anomaly aggregation, **`11.57×`** faster on temporal ENSO join + lags, and **`13.47×`** faster end-to-end.
- **Event-based holdout validation (`1997-98`, `2015-16`, `2023-24` excluded from climatology, scaling, training, and early stopping):**
  - **Overall (all 3 events, `n=6,624`):** Ensemble `MAE = 45.94 mm` (**+4.5% MAE skill**, **+14.7% RMSE skill**, `r = 0.502`) vs Climatology `48.11 mm` and Persistence `69.95 mm` (`-45.4%`).
  - **Costa (all 3 events, `n=2,016`):** Ensemble **`+9.2%` MAE skill**, **`+18.6%` RMSE skill**, `r = 0.463`, `79.2%` wet-extreme hit rate.
  - **Costa 1997-98 (canonical Eastern-Pacific El Niño):** Gradient Boosting **`+43.3%` MAE skill** (`r = 0.666`), TFT-LSTM **`+22.9%`** (`r = 0.673`), Ensemble **`+36.9%`** (`r = 0.681`).
  - **Costa 2015-16 & 2023-24:** ENSO-driven models overpredict during the unusually dry `2015-16` Central-Pacific coastal response (`27.10 mm` climatology MAE), illustrating classic ENSO diversity documented in [`docs/MODEL_CARD_AND_LIMITATIONS.md`](docs/MODEL_CARD_AND_LIMITATIONS.md).
- **100% Census match & zero missing elevations:** `221/221` official cantons matched to INEC 2022 (`16,975,680` incl. imputed ZND) and `224/224` polygons populated with Open-Meteo DEM elevations.

### Quickstart

```bash
# Local (uv)
uv sync
uv run alerta-nino run-all
uv run streamlit run app/streamlit_app.py

# Docker Compose (CPU default; pass TORCH_VARIANT=cu124 for GPU profile)
docker compose up --build
```

### Automation & Reproducibility
- **Notebooks (`/notebooks`):** 4 fully executed Spanish notebooks covering data/benchmarks, ENSO EDA, event-based modeling, and cantonal risk/PDF reporting.
- **CI (`.github/workflows/ci.yml`):** Python `3.11` & `3.12` matrix running `ruff`, `mypy`, `pytest --cov-fail-under=70`, and a CPU Docker build check.
- **Weekly updates (`.github/workflows/weekly-update.yml`):** Scheduled Mondays `12:00 UTC` to refresh NOAA CPC & CHIRPS v2 data, retrain/refresh forecasts, recompute cantonal risk, run smoke tests, and commit updates.

### License
Distributed under the [MIT License](LICENSE). Copyright (c) 2026 Jordan Villón.
