# Ficha Técnica del Modelo y Limitaciones / Model Card & Limitations

**Alerta Niño EC** · Versión `0.1.0` · Última validación: `2026-12-21`

---

## 1. Propósito y Alcance / Purpose & Scope

Alerta Niño EC es un sistema reproducible y de código abierto de alerta temprana climática para Ecuador que pronostica la **anomalía mensual de precipitación por provincia** (horizontes de `1` a `6` meses) a partir de índices oceánicos oficiales de **NOAA CPC** y transforma ese pronóstico en un **índice compuesto de riesgo por cantón** con semáforo de cuatro niveles (`Verde`, `Amarillo`, `Naranja`, `Rojo`).

> **Advertencia operativa:** Este sistema constituye una herramienta técnica de apoyo a la decisión y **no sustituye** las alertas, declaratorias ni boletines oficiales de la Secretaría Nacional de Gestión de Riesgos (**SNGR**), el Instituto Nacional de Meteorología e Hidrología (**INAMHI**) ni el Comité Nacional **ERFEN**.

---

## 2. Fuentes de Datos y Versionado / Data Sources & Versioning

Todos los archivos descargados y procesados quedan registrados con suma de verificación **SHA-256** en [`data/manifests/data_manifest.json`](../data/manifests/data_manifest.json).

| Componente | Fuente primaria / respaldo | Cobertura | Notas de acceso |
|---|---|---|---|
| Índices ENSO | NOAA CPC (`oni.ascii.txt`, `RONI.ascii.txt`, `sstoi.indices`, `ersst5.nino.mth.91-20.ascii`, `rel_mthsst9120.txt`) | 1950–nov 2026 | Incluye **RONI** oficial adoptado por NWS/CPC (`PNS 26-05`, 2026). |
| Estaciones de superficie | INAMHI Datos Abiertos → respaldo WMO/INAMHI vía **NOAA NCEI GHCN-Daily** | 15 estaciones `EC*` (1,647 estación-meses completos) | `datosabiertos.gob.ec` bloquea descargas en IPs cloud (HTTP 403 CloudFront); el pipeline lo registra y cae con gracia a GHCN-Daily. |
| Precipitación subnacional | **CHIRPS v2** (WFP/HDX, 408,538 filas decadales) | ene 1981–nov 2026 · **24 provincias** y 219 cantones | Almacenado en Parquet Hive particionado por `station_id/year` (`1,104` particiones provinciales; `13,224` filas provinciales y `120,669` cantonales). Se colapsan `PCODE` multipolígono (`EC10`, `EC1304`, `EC1003`, `EC0304`) vía media ponderada por `n_pixels` antes de sumar las 3 décadas. |
| Límites administrativos | Intento primario GADM 4.1 → respaldo **HDX OCHA COD-AB (IGM/INEC)** | 24 provincias · 224 polígonos (221 cantones + 3 ZND) | PCODEs `EC01`–`EC24` y `EC0101`–`EC2403` coinciden exactamente con CHIRPS v2. |
| Exposición poblacional | **INEC VIII Censo de Población y VII de Vivienda 2022** (Tabulado 1.1, espejo CSV público) | 221/221 cantones (**100.0% de coincidencia**) | Codificación `cp1252`/UTF-8 con normalización y tabla de alias (`Quito`, `Bucay`, `Juján`, etc.). Total nacional + ZND imputadas: `16,975,680` hab. |
| Elevación ("zonas bajas") | **Open-Meteo Elevation API** (DEM Copernicus/SRTM) | 224/224 cantones (**0 valores faltantes**) | Hasta 5 puntos interiores por cantón para elevación media, mínima y fracción `< 300 m s.n.m.`. |

### Validación cruzada INAMHI/WMO vs CHIRPS v2

Comparación de estaciones pluviométricas puntuales (`GHCN-Daily`) contra la media espacial provincial de **CHIRPS v2** (`767` estación-meses solapados en `10` estaciones):

- **Correlación de Pearson agrupada (`r`):** `0.784` (Pichilingue `EC000000006`: `0.895`, San Juan La Maná `EC000000124`: `0.883`, Isabel María `EC000000036`: `0.876`).
- **MAE agrupado:** `86.5 mm/mes` · **Sesgo agrupado:** `-47.3 mm/mes`.
- **Interpretación:** Los pluviómetros puntuales registran máximos locales orográficos superiores al promedio espacial provincial, pero la fuerte correlación temporal valida a CHIRPS v2 para modelar el ciclo estacional y la variabilidad interanual ENSO.

---

## 3. Diseño Experimental y Prevención de Fuga de Datos

- **Climatología sin fuga (`fit_climatology`):** La media y desviación estándar mensual por provincia $(\mu_{p,m}, \sigma_{p,m})$ se ajustan **exclusivamente** fuera de las tres ventanas de prueba (`1997-05..1998-08`, `2015-05..2016-08`, `2023-05..2024-08`) y fuera del período operativo (`>= 2025-01`).
- **Partición temporal estricta:**
  - `train`: `1981–2022` excluyendo validación, eventos de prueba y operativo.
  - `val`: `2010–2014` y `2018–2020` (utilizado para *early stopping*, *permutation importance* y calibración conformal de bandas al 80%).
  - `test` (evaluación por eventos): **1997-98**, **2015-16** y **2023-24** — excluidos tanto como `target_date` como en las ventanas de entrada `origin_date` / secuencias de 12 meses.
  - `operational`: `>= 2025-01` (pronósticos vivos generados desde `origin = 2026-11-01`).
- **Objetivo normalizado:** Todos los modelos aprenden la anomalía estandarizada $z_{p,t+h} = (y_{p,t+h} - \mu_{p,m}) / \sigma_{p,m}$ para equilibrar provincias secas (Galápagos, Santa Elena) y húmedas (Los Ríos, Pastaza), reescalando luego a `mm/mes`.

---

## 4. Arquitecturas y Resultados de Validación por Eventos

### Modelos evaluados
1. **Climatología (baseline nulo):** $\hat{a} = 0\text{ mm}$.
2. **Persistencia (baseline ingenuo):** $\hat{a}_{t+h} = a_t$.
3. **Gradient Boosting (`HistGradientBoostingRegressor`):** Modelos directos para `h = 1..6` con pérdida `absolute_error` (MAE), `max_depth=5`, `l2_regularization=5.0` e intervalos conformales 10–90% en validación.
4. **TFT-LSTM (`PyTorch`):** Arquitectura compacta inspirada en *Temporal Fusion Transformer* (`VariableSelectionNetwork` + `GatedResidualNetwork` + *embedding* provincial + `LSTM` de 12 meses + `MultiheadAttention` de 4 cabezas + salida directa `1..6m`), `L1Loss`, `AdamW`, `ReduceLROnPlateau` y *early stopping* en CPU.
5. **Ensemble (`GB + TFT`):** Promedio simple `(0.5 * GB + 0.5 * TFT-LSTM)`.

### Resultados Globales y por Región (`1997-98` + `2015-16` + `2023-24`, `24` provincias)

| Subconjunto | Modelo | N | MAE (mm) | RMSE (mm) | Skill MAE vs Clim. | Skill RMSE vs Clim. | Pearson `r` | Hit Rate (>+1σ) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Nacional (todos)** | Climatología | 6,912 | 47.22 | 88.36 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Nacional (todos)** | Persistencia | 6,912 | 68.52 | 122.23 | -0.451 | -0.383 | 0.231 | 0.714 |
| **Nacional (todos)** | Gradient Boosting | 6,912 | 45.29 | 76.85 | +0.041 | +0.130 | 0.520 | 0.803 |
| **Nacional (todos)** | TFT-LSTM (PyTorch) | 6,912 | 45.05 | 77.21 | +0.046 | +0.126 | 0.481 | 0.770 |
| **Nacional (todos)** | **Ensemble (GB+TFT)** | 6,912 | **44.04** | **74.79** | **+0.067** | **+0.154** | **0.527** | **0.828** |
| **Costa (todos)** | Climatología | 2,016 | 72.06 | 138.63 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa (todos)** | Persistencia | 2,016 | 110.00 | 188.63 | -0.527 | -0.361 | 0.123 | 0.790 |
| **Costa (todos)** | Gradient Boosting | 2,016 | 69.81 | 118.03 | +0.031 | +0.149 | 0.468 | 0.800 |
| **Costa (todos)** | TFT-LSTM (PyTorch) | 2,016 | 66.34 | 116.64 | +0.079 | +0.159 | 0.442 | 0.794 |
| **Costa (todos)** | **Ensemble (GB+TFT)** | 2,016 | **65.73** | **113.51** | **+0.088** | **+0.181** | **0.479** | **0.821** |
| **Costa 1997-98** | Climatología | 672 | 133.53 | 212.27 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 1997-98** | Gradient Boosting | 672 | 73.03 | 128.47 | +0.453 | +0.395 | 0.679 | 0.835 |
| **Costa 1997-98** | TFT-LSTM (PyTorch) | 672 | 80.71 | 139.83 | +0.396 | +0.341 | 0.691 | 0.823 |
| **Costa 1997-98** | **Ensemble (GB+TFT)** | 672 | **72.51** | **130.75** | **+0.457** | **+0.384** | **0.700** | **0.829** |
| **Costa 2015-16** | Climatología | 672 | **27.10** | **44.57** | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 2015-16** | Ensemble (GB+TFT) | 672 | 61.24 | 98.66 | -1.260 | -1.214 | 0.096 | 0.417 |
| **Costa 2023-24** | Climatología | 672 | **55.55** | **103.02** | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 2023-24** | Ensemble (GB+TFT) | 672 | 63.43 | 108.74 | -0.142 | -0.056 | 0.069 | 0.974 |

### Interpretación por Horizonte (Nacional, Ensemble vs GB)

- `h=1`: GB **+0.156** MAE skill (`r=0.657`), TFT-LSTM **+0.094**, Ensemble **+0.140** (`r=0.649`, hit rate `93.5%`).
- `h=2`: GB **+0.140**, TFT-LSTM **+0.094**, Ensemble **+0.139**.
- `h=3`: GB **+0.074**, Ensemble **+0.033** (`+0.099` RMSE skill).
- `h=4`: GB **+0.024**, TFT-LSTM **+0.034**, Ensemble **+0.051** (`+0.138` RMSE skill).
- `h=5–6`: TFT-LSTM sostiene **+0.043** y **+0.070** MAE skill (`r=0.503` en `h=6`); Ensemble sostiene **+0.089 / +0.134 RMSE skill**.

---

## 5. Índice Compuesto de Riesgo Cantonal

- **Peligro (`H`):** $H_c = 0.60 \cdot 100(1 - e^{-z^+ / 1.45}) + 0.40 \cdot 100(1 - e^{-\text{anom}^+ / 140})$, donde la anomalía cantonal escala la provincial por la razón histórica de sensibilidad en fases cálidas (recortada a `[0.55, 1.65]` y calculada sin eventos de prueba).
- **Exposición (`E`):** $E_c = 0.55 L_c + 0.45 D_c$, con $L_c$ derivada de elevación media, mínima y fracción `< 300 m` (DEM) y $D_c$ de densidad poblacional `INEC Censo 2022` log-escalada.
- **Riesgo Final (`R`):** $R_c = 0.55 H_c + 0.45 \sqrt{H_c \cdot E_c} \in [0, 100]$.
- **Semáforo:** `Verde (< 25)`, `Amarillo (25–50)`, `Naranja (50–75)`, `Rojo (≥ 75)`.

---

## 6. Limitaciones Clave / Key Limitations

1. **Diversidad ENSO (Canónico vs Pacífico Central):** El contraste entre **Costa 1997-98** (`+45.7%` MAE skill con Ensemble, `r=0.700`) y **Costa 2015-16** (`-126.0%` Ensemble frente a una climatología excepcionalmente seca de `27.1 mm` MAE) refleja un fenómeno real documentado en la literatura climática: dos eventos con alto `ONI` producen respuestas pluviales muy distintas en la Costa ecuatoriana según la magnitud relativa en `Niño 1+2` y el gradiente zonal. En 2023-24 se observó un `wet_extreme_hit_rate` de `97.4%` con sobreestimación de magnitud (`-14.2%` MAE skill).
2. **Tamaño muestral de eventos extremos:** Desde 1981 solo existen unos pocos eventos El Niño muy fuertes en el registro satelital; los modelos de aprendizaje profundo están propensos a sobreajustar eventos individuales y los intervalos conformales deben interpretarse como orientación de incertidumbre, no garantías exactas.
3. **Resolución espacial y ausencia de hidrología:** No se modelan caudales de ríos, saturación de suelos, deslizamientos, mareas de sicigia ni infraestructura de drenaje o muros de contención. La asignación cantonal no distingue micro-cuencas urbanas dentro de un mismo cantón (p. ej., zonas rurales altas vs esteros en Guayaquil).
4. **Habilidad decreciente en horizontes largos y regiones no costeras:** Aunque el Ensemble supera a la climatología en las 4 regiones (`Costa +8.8%`, `Amazonía +5.1%`, `Sierra +5.1%`, `Insular +1.1%` MAE skill), la correlación fuera de la Costa y Galápagos sigue siendo moderada (`Amazonía r=0.277`) y decae más allá de `h=3–4` meses (especialmente a través de la *spring predictability barrier* boreal).
5. **Dependencia de fuentes satelitales:** Mientras `datosabiertos.gob.ec` mantenga bloqueos automáticos, el monitoreo depende de la latencia de **CHIRPS v2 prelim/final** (`WFP/HDX`) y de las `15` estaciones `GHCN-Daily`.
6. **Extremos inéditos:** En `2026-11` NOAA CPC registra `ONI = +2.73 °C` y `Niño 1+2 = +5.68 °C`, valores que superan parcialmente el rango de entrenamiento histórico; tanto GB como TFT-LSTM recortan la extrapolación estandarizada a `±4.5σ` para evitar predicciones numéricamente divergentes.
