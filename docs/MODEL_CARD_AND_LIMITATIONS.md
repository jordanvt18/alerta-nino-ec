# Ficha Técnica del Modelo y Limitaciones / Model Card & Limitations

**Alerta Niño EC** · Versión `0.1.0` · Última validación: `2026-12-24`

---

## 1. Propósito y Alcance / Purpose & Scope

Alerta Niño EC es un sistema reproducible y de código abierto de alerta temprana climática para Ecuador que pronostica la **anomalía mensual de precipitación por provincia** (horizontes de `1` a `6` meses) a partir de índices oceánicos oficiales de **NOAA CPC** y transforma ese pronóstico en un **índice compuesto de riesgo por cantón** con semáforo de cuatro niveles (`Verde`, `Amarillo`, `Naranja`, `Rojo`).

> **Advertencia operativa:** El índice cantonal orienta la prevención; **no simula inundaciones, deslizamientos ni caudales** y **no sustituye** las alertas, declaratorias ni boletines oficiales de la Secretaría Nacional de Gestión de Riesgos (**SNGR**), el Instituto Nacional de Meteorología e Hidrología (**INAMHI**), el Comité Nacional **ERFEN** ni el **ECU 911**.

---

## 2. Fuentes de Datos y Versionado / Data Sources & Versioning

Todos los archivos descargados y procesados quedan registrados con suma de verificación **SHA-256** en [`data/manifests/data_manifest.json`](../data/manifests/data_manifest.json).

| Componente | Fuente primaria / respaldo | Cobertura | Notas de acceso |
|---|---|---|---|
| Índices ENSO | NOAA CPC (`oni.ascii.txt`, `RONI.ascii.txt`, `sstoi.indices`, `ersst5.nino.mth.91-20.ascii`, `rel_mthsst9120.txt`) | 1950–nov 2026 | Incluye **RONI** oficial adoptado por NWS/CPC (`PNS 26-05`, 2026). |
| Estaciones de superficie | INAMHI Datos Abiertos → respaldo WMO/INAMHI vía **NOAA NCEI GHCN-Daily** | 15 estaciones `EC*` (1,647 estación-meses completos) | `datosabiertos.gob.ec` bloquea descargas en IPs cloud (HTTP 403 CloudFront); el pipeline lo registra y cae con gracia a GHCN-Daily. |
| Precipitación subnacional | **CHIRPS v2** (WFP/HDX, 408,538 filas decadales) | ene 1981–nov 2026 · **24 provincias** y 219 cantones | Almacenado en Parquet Hive particionado por `station_id/year` (`1,104` particiones provinciales; `13,224` filas provinciales y `120,669` cantonales). Se colapsan `PCODE` multipolígono (`EC10`, `EC1304`, `EC1003`, `EC0304`) vía media ponderada por `n_pixels` antes de sumar las 3 décadas. |
| Límites administrativos | Intento primario GADM 4.1 → respaldo **HDX OCHA COD-AB (IGM/INEC)** | 24 provincias · 224 polígonos (221 cantones base 2022 + 3 ZND) | PCODEs `EC01`–`EC24` y `EC0101`–`EC2403` coinciden con CHIRPS v2. Ecuador cuenta actualmente con 222 cantones tras la creación de **Sevilla Don Bosco** (Morona Santiago, nov 2024), integrado en el cantón Morona en la cartografía abierta base. |
| Exposición poblacional | **INEC VIII Censo de Población y VII de Vivienda 2022** (Tabulado 1.1, espejo CSV público) | 221/221 cantones de la base censal 2022 (**100.0% de coincidencia**) | Codificación `cp1252`/UTF-8 con normalización y tabla de alias (`Quito`, `Bucay`, `Juján`, etc.). Total nacional + ZND imputadas: `16,975,680` hab. (Sevilla Don Bosco contabilizado dentro de Morona según el Censo 2022). |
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
| **Nacional (todos)** | TFT-LSTM (PyTorch) | 6,912 | 45.24 | 77.19 | +0.042 | +0.126 | 0.486 | 0.799 |
| **Nacional (todos)** | **Ensemble (GB+TFT)** | 6,912 | **44.23** | **74.93** | **+0.063** | **+0.152** | **0.527** | **0.836** |
| **Costa (todos)** | Climatología | 2,016 | 72.06 | 138.63 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa (todos)** | Persistencia | 2,016 | 110.00 | 188.63 | -0.527 | -0.361 | 0.123 | 0.790 |
| **Costa (todos)** | Gradient Boosting | 2,016 | 69.81 | 118.03 | +0.031 | +0.149 | 0.468 | 0.800 |
| **Costa (todos)** | TFT-LSTM (PyTorch) | 2,016 | 66.26 | 116.30 | +0.081 | +0.161 | 0.447 | 0.807 |
| **Costa (todos)** | **Ensemble (GB+TFT)** | 2,016 | **65.95** | **113.66** | **+0.085** | **+0.180** | **0.480** | **0.826** |
| **Costa 1997-98** | Climatología | 672 | 133.53 | 212.27 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 1997-98** | Gradient Boosting | 672 | 73.03 | 128.47 | +0.453 | +0.395 | 0.679 | 0.835 |
| **Costa 1997-98** | TFT-LSTM (PyTorch) | 672 | 78.67 | 137.30 | +0.411 | +0.353 | 0.697 | 0.833 |
| **Costa 1997-98** | **Ensemble (GB+TFT)** | 672 | **71.98** | **129.91** | **+0.461** | **+0.388** | **0.701** | **0.835** |
| **Costa 2015-16** | Climatología | 672 | **27.10** | **44.57** | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 2015-16** | Ensemble (GB+TFT) | 672 | 61.73 | 99.34 | -1.278 | -1.229 | 0.097 | 0.427 |
| **Costa 2023-24** | Climatología | 672 | **55.55** | **103.02** | 0.000 | 0.000 | 0.000 | 0.000 |
| **Costa 2023-24** | Ensemble (GB+TFT) | 672 | 64.13 | 109.60 | -0.155 | -0.064 | 0.070 | 0.974 |

### Interpretación por Horizonte (Nacional, Ensemble vs GB)

- `h=1`: GB **+0.156** MAE skill (`r=0.657`), TFT-LSTM **+0.087**, Ensemble **+0.136** (`r=0.649`, hit rate `93.8%`).
- `h=2`: GB **+0.140**, TFT-LSTM **+0.087**, Ensemble **+0.135**.
- `h=3`: GB **+0.074**, Ensemble **+0.026** (`+0.094` RMSE skill).
- `h=4`: GB **+0.024**, TFT-LSTM **+0.033**, Ensemble **+0.048** (`+0.139` RMSE skill).
- `h=5–6`: TFT-LSTM sostiene **+0.044** y **+0.069** MAE skill (`r=0.509` en `h=6`); Ensemble sostiene **+0.087 / +0.134 RMSE skill** (`+0.041` MAE skill en `h=6`).

---

## 5. Índice Compuesto de Riesgo Cantonal

- **Peligro (`H`):** $H_c = 0.60 \cdot 100(1 - e^{-z^+ / 1.45}) + 0.40 \cdot 100(1 - e^{-\text{anom}^+ / 140})$, donde la anomalía cantonal escala la provincial por la razón histórica de sensibilidad en fases cálidas (recortada a `[0.55, 1.65]` y calculada sin eventos de prueba).
- **Exposición (`E`):** $E_c = 0.55 L_c + 0.45 D_c$, con $L_c$ derivada de elevación media, mínima y fracción `< 300 m` (DEM) y $D_c$ de densidad poblacional `INEC Censo 2022` log-escalada.
- **Riesgo Final (`R`):** $R_c = 0.55 H_c + 0.45 \sqrt{H_c \cdot E_c} \in [0, 100]$.
- **Semáforo:** `Verde (< 25)`, `Amarillo (25–50)`, `Naranja (50–75)`, `Rojo (≥ 75)`.

---

## 6. Limitaciones Clave / Key Limitations

1. **Diversidad ENSO (Canónico vs Pacífico Central):** El contraste entre **Costa 1997-98** (`+46.1%` MAE skill con Ensemble, `r=0.701`) y **Costa 2015-16** (`-127.8%` Ensemble frente a una climatología excepcionalmente seca de `27.10 mm` MAE) refleja un fenómeno real documentado en la literatura climática: dos eventos con alto `ONI` producen respuestas pluviales muy distintas en la Costa ecuatoriana según la magnitud relativa en `Niño 1+2` y el gradiente zonal. En 2023-24 se observó un `wet_extreme_hit_rate` de `97.4%` con sobreestimación de magnitud (`-15.5%` MAE skill).
2. **Tamaño muestral de eventos extremos:** Desde 1981 solo existen unos pocos eventos El Niño muy fuertes en el registro satelital; los modelos de aprendizaje profundo están propensos a sobreajustar eventos individuales y los intervalos conformales deben interpretarse como orientación de incertidumbre, no garantías exactas.
3. **Índice orientativo sin simulación hidrológica ni geotécnica:** El índice cantonal orienta la prevención; **no simula inundaciones, deslizamientos ni caudales fluviales**, saturación de suelos, mareas de sicigia ni infraestructura de drenaje o muros de contención. La asignación cantonal no distingue micro-cuencas urbanas dentro de un mismo cantón (p. ej., zonas rurales altas vs esteros en Guayaquil).
4. **Habilidad decreciente en horizontes largos y regiones no costeras:** Aunque el Ensemble supera a la climatología en las 4 regiones (`Costa +8.5%`, `Sierra +4.9%`, `Amazonía +4.4%`, `Insular +1.6%` MAE skill), la correlación fuera de la Costa y Galápagos sigue siendo moderada (`Amazonía r=0.280`) y decae más allá de `h=3–4` meses (especialmente a través de la *spring predictability barrier* boreal).
5. **Dependencia de fuentes satelitales:** Mientras `datosabiertos.gob.ec` mantenga bloqueos automáticos, el monitoreo depende de la latencia de **CHIRPS v2 prelim/final** (`WFP/HDX`) y de las `15` estaciones `GHCN-Daily`.
6. **Extremos inéditos:** En `2026-11` NOAA CPC registra `ONI = +2.73 °C` y `Niño 1+2 = +5.68 °C`, valores que superan parcialmente el rango de entrenamiento histórico; tanto GB como TFT-LSTM recortan la extrapolación estandarizada a `±4.5σ` para evitar predicciones numéricamente divergentes.
7. **Cobertura cartográfica vigente (222 cantones en Ecuador):** Tras la creación de **Sevilla Don Bosco** (Morona Santiago, noviembre de 2024), Ecuador cuenta oficialmente con `222` cantones. Las capas abiertas de referencia empleadas en el pipeline (`HDX OCHA COD-AB` e `INEC Censo 2022`) contienen `221` cantones más `3` zonas no delimitadas (`224` polígonos), manteniendo a Sevilla Don Bosco integrado dentro del cantón Morona hasta que dichas fuentes publiquen el polígono y censo desagregado.

---

## 7. Separación Temporal y Contrato de Enlaces Compartibles

Para garantizar reproducibilidad entre la interfaz web, WhatsApp, `Copiar enlace`, `Copiar resumen` y los boletines PDF (dinámicos jsPDF y estáticos ReportLab), la plataforma centraliza la construcción y validación de URLs mediante `URLSearchParams` (JS) y `build_share_url()` (Python):

- **Modo operativo:** `?canton=<pcode>&perfil=<perfil>&modo=operational&horizonte=<horizonte>&modelo=<modelo>`
  - `horizonte` válido: `peak_1_3m`, `peak_1_6m`, `h=1`..`h=6`.
  - Ejemplo: `https://jordanvt18.github.io/alerta-nino-ec/?canton=EC0901&perfil=hogar&modo=operational&horizonte=peak_1_3m&modelo=Ensemble+%28GB+%2B+TFT%29`
- **Escenario histórico:** `?canton=<pcode>&perfil=<perfil>&modo=event&evento=<evento>&modelo=<modelo>`
  - `evento` válido: `1997-98`, `2015-16`, `2023-24`.
  - Ejemplo: `https://jordanvt18.github.io/alerta-nino-ec/?canton=EC0901&perfil=hogar&modo=event&evento=1997-98&modelo=Ensemble+%28GB+%2B+TFT%29`
- **Compatibilidad y seguridad:** Los enlaces antiguos (`?canton=...&perfil=...`) se abren en modo operativo (`peak_1_3m`, `Ensemble (GB + TFT)`). Cualquier parámetro inválido o cruzado (`evento` en modo operativo o `horizonte` en modo histórico) se descarta y revierte al valor predeterminado seguro.
- **Extensiones opcionales Ciudadano v2 (omitidas cuando son predeterminadas):**
  - `etapa`: `preparacion` (predeterminado), `evento`, `recuperacion` (desactivado y omitido en modo histórico).
  - `exposicion`: `auto` (predeterminado según elevación `< 300 m` / `>= 300 m`), `zona_baja`, `ladera`.
  - `entorno`: `auto` (predeterminado según densidad Censo 2022 `>= 150 hab/km²`), `urbano`, `rural`.
  - `vista`: `completa` (predeterminado), `rapida` (modo bajo consumo sin carga inicial de Leaflet/Plotly/jsPDF).
- **Alias de localidades sub-cantonales:** El buscador incluye localidades como **Pechiche** y **Chanduy** mapeadas transparentemente a su cantón correspondiente (`EC2401`, Santa Elena) con aviso explícito de escala cantonal.
- **Aislamiento temporal y alertas oficiales:** En modo histórico se oculta y limpia el calendario futuro de 6 meses, nunca se muestran `latest_oni` ni `latest_nino12` como si fueran históricos, y las marcas se guardan bajo claves separadas en `localStorage` (`alerta_nino_ec_chk_hist_<evento>_...`). El estado de alertas oficiales opera en modo fallo cerrado (`Sin información oficial verificada`) mientras no exista integración verificable en tiempo real.

---

## 8. Finalización de CHIRPS v2 y Migración Segura a CHIRPS v3.0

El **Climate Hazards Center (UCSB CHC)** estableció que **CHIRPS v2.0 finaliza tras diciembre de 2026**. Este repositorio **NO reemplaza** todavía los datos operativos v2; en su lugar incorpora:

- Snapshot inmutable y verificación SHA-256 (`validate-chirps-v3 --snapshot-only`).
- Esquema de manifiesto `schema_version: "1.1"` con `dataset_version`, `source_product` y bandera `is_preliminary`.
- Monitoreo de frescura por fuente (`meta.freshness`) y etiquetas visibles `Datos atrasados` / `Sin datos`.
- Plan completo y 8 puertas objetivas de aprobación (`G1`–`G8`) en [`docs/CHIRPS_V3_MIGRATION_PLAN.md`](CHIRPS_V3_MIGRATION_PLAN.md).
