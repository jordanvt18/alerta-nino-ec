# 🌧️ Alerta Niño EC

[![CI](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/ci.yml/badge.svg)](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/ci.yml)
[![Deploy GitHub Pages](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/deploy-pages.yml)
[![Actualización Lun/Jue 07:00 ECT](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/weekly-update.yml/badge.svg)](https://github.com/jordanvt18/alerta-nino-ec/actions/workflows/weekly-update.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Polars](https://img.shields.io/badge/Polars-2.2-0284c7.svg)](https://pola.rs/)
[![PyTorch](https://img.shields.io/badge/PyTorch-CPU-ee4c2c.svg)](https://pytorch.org/)
[![GitHub Pages](https://img.shields.io/badge/Dashboard-GitHub%20Pages-0c4a6e.svg)](https://jordanvt18.github.io/alerta-nino-ec/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Herramienta ciudadana en vivo (GitHub Pages):** <https://jordanvt18.github.io/alerta-nino-ec/>
>
> **Español** · [English](#-english)

---

## 🇪🇸 Español

**Alerta Niño EC** transforma pronósticos climáticos complejos del fenómeno **El Niño** en **decisiones claras y accionables para cualquier persona en Ecuador**. Se publica y actualiza automáticamente **dos veces por semana (Lunes y Jueves, 07:00 hora Ecuador)** usando únicamente **GitHub, GitHub Pages y GitHub Actions**.

> ⚠️ **Aviso:** Herramienta abierta de prevención y apoyo a la decisión ciudadana. **No reemplaza** las alertas oficiales de **SNGR**, **INAMHI**, **ERFEN** ni **ECU 911**.

### Impacto social: de los datos a la acción ciudadana

Cualquier familia, agricultor, docente o junta parroquial puede usarla en menos de 30 segundos sin conocimientos técnicos:

- **Buscador de cantón sin tildes y detección GPS local:** el botón *"Usar mi ubicación"* cruza tus coordenadas en el navegador contra los 224 polígonos cantonales (sin enviar tu ubicación a ningún servidor). También incluye accesos rápidos y enlaces compartibles (`?canton=...&perfil=...`).
- **Semáforo visual de 4 niveles (Verde / Amarillo / Naranja / Rojo) en lenguaje simple:** explica por qué tu cantón está en alerta y si el riesgo principal es **inundación** (zonas bajas `< 300 m`) o **quebradas/deslizamientos** (zonas altas `≥ 300 m`).
- **Calendario visual de lluvia a 6 meses:** muestra cuánto lloverá frente a lo normal mes a mes (`Ene 2027`, `Feb 2027`, etc.).
- **Checklists interactivos por perfil (guardados en tu navegador):** listas prácticas adaptadas al nivel de alerta y terreno para **Hogar y Familia**, **Agricultura y Ganadería**, **Municipio / GAD / Barrio** y **Escuela y Movilidad**, con barra de progreso persistida en `localStorage`.
- **Compartir y actuar rápido:** botón directo para **enviar el resumen por WhatsApp**, copiar el texto o descargar una **guía PDF ciudadana de 2 páginas** específica de tu cantón.
- **Directorio oficial de emergencia en Ecuador:** enlaces y líneas directas a **ECU 911**, **SNGR**, **INAMHI**, **ERFEN / INOCAR** y **MAG**.

### Base Técnica y Fuentes Abiertas

Por debajo de la interfaz ciudadana corre un pipeline reproducible que integra índices oceánicos oficiales de **NOAA CPC** (`ONI`, `RONI`, `Niño 1+2`, `Niño 3.4`), precipitación histórica de estaciones **INAMHI/WMO** (vía GHCN-Daily) con respaldo satelital **CHIRPS v2** particionado en Parquet (`station_id/year`, `24` provincias / `1,104` particiones), límites administrativos provinciales y cantonales (**HDX OCHA COD-AB**, con intento primario **GADM 4.1**), exposición sociodemográfica y topográfica (**INEC Censo 2022** + **DEM Open-Meteo**) y pronóstico a **1–6 meses** con baselines + **Gradient Boosting** + **TFT-LSTM (PyTorch)**.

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
    I --> J["GitHub Pages (docs/)<br/>Guía Ciudadana · WhatsApp · GPS · PDF"]
    K["GitHub Actions<br/>CI · Deploy Pages · Lun/Jue 07:00 ECT"] --> D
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
│   ├── cli.py                     # CLI: fetch-all, update-live, benchmark, train, risk, sample-pdf, build-pages, run-all
│   ├── data/                      # noaa_enso, boundaries, precipitation, exposure, manifest
│   ├── benchmarks/                # pandas_vs_polars.py
│   ├── features/                  # engineering.py (anti-fuga, lags, secuencias)
│   ├── models/                    # baselines, gradient_boosting, deep_learning (TFT-LSTM), evaluation
│   ├── risk/                      # composite_index.py (semáforo Verde/Amarillo/Naranja/Rojo)
│   ├── reports/                   # pdf_generator.py (guía ciudadana PDF de 2 páginas)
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
uv run alerta-nino update-live      # Actualización programada: refresca NOAA/CHIRPS y reutiliza capas estáticas
uv run alerta-nino build-pages      # Regenera únicamente el sitio estático en docs/
uv run ruff check src/ tests/
uv run mypy src/
uv run pytest tests/ --cov=src/alerta_nino_ec --cov-report=term-missing --cov-fail-under=70
```

### Automatización en GitHub Actions (Node 24)
- **`ci.yml` (`Alerta Niño EC CI`):** matriz Python `3.11` y `3.12` (`ruff`, `mypy`, `pytest --cov-fail-under=70`, reconstrucción de `docs/` y verificación de bloques ciudadanos).
- **`deploy-pages.yml` (`Deploy GitHub Pages`):** despliega `docs/` en **GitHub Pages** en cada `push` a `main` que actualice el sitio.
- **`weekly-update.yml` (`Actualización Automática Programada (Lun/Jue 07:00 ECT)`):** se ejecuta cada **lunes y jueves a las 07:00 hora Ecuador (`cron: "0 12 * * 1,4"`)** o bajo demanda (`workflow_dispatch`). Ejecuta `uv run alerta-nino update-live --epochs 40`, corre smoke tests, guarda cambios si los hay y republica **GitHub Pages**.

---

## 🇬🇧 English

**Alerta Niño EC** turns complex **El Niño** climate forecasts into **clear, plain-Spanish, actionable decisions for anyone in Ecuador**. It is published and automatically updated **every Monday and Thursday at 07:00 ECT (`12:00 UTC`)** using **GitHub, GitHub Pages, and GitHub Actions only**.

**Live Citizen App:** <https://jordanvt18.github.io/alerta-nino-ec/>

> ⚠️ **Disclaimer:** Open civic early-warning decision-support tool. It does **not** replace official warnings issued by **SNGR**, **INAMHI**, **ERFEN**, or **ECU 911**.

### Social Impact: From Climate Models to Everyday Action

- **Local GPS canton detection & accent-insensitive search:** client-side ray-casting against all `224` canton polygons (zero coordinates ever leave the user's browser), quick city chips, and shareable deep links (`?canton=...&perfil=...`).
- **4-tier visual semaphore (`Verde` / `Amarillo` / `Naranja` / `Rojo`):** explains risk in plain Spanish tailored to terrain (`< 300 m` flooding vs `≥ 300 m` landslides/ravines).
- **6-month visual rainfall calendar** comparing expected monthly precipitation vs climatology.
- **Interactive action checklists (`localStorage`):** practical steps for **Households**, **Agriculture & Livestock**, **Municipalities / Neighborhoods (GAD)**, and **Schools & Mobility**.
- **One-tap sharing & PDF guide:** direct **WhatsApp** share (`wa.me`), copy summary, downloadable **2-page canton PDF guide**, and official Ecuador emergency directory (**ECU 911**, **SNGR**, **INAMHI**, **ERFEN/INOCAR**, **MAG**).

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
