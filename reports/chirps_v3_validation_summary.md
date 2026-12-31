# Validación paralela real CHIRPS v2.0 → CHIRPS v3.0 — Alerta Niño EC

**Fecha de ejecución:** 2026-12-31 (`UTC 20:25–20:26`)  
**Rama:** `feature/chirps-v3-real-validation` (base `origin/main` en `18b8a43102b3dc09116cb0ee2c3164657fb1c582`)  
**Decisión de despliegue:** **NO CUTOVER (`ready_for_cutover = false`)** — Producción permanece intacta en CHIRPS v2.0.  
**Reporte JSON reproducible:** [chirps_v3_migration_report.json](file:///home/antigravity/alerta-nino-ec/reports/chirps_v3_migration_report.json)

> **Alcance y advertencia preventiva:** Este estudio evalúa exclusivamente la transición de datos de precipitación satelital-pluviométrica mensual (`mm/mes`, cuadrícula `0.05°`). Ni CHIRPS v2.0 ni CHIRPS v3.0 ni los índices derivados constituyen alertas oficiales, pronósticos de inundación, deslizamientos, caudales ni condiciones viales. Para avisos vigentes en Ecuador prevalecen siempre **INAMHI** (`https://servicios.inamhi.gob.ec/alertas/`), **SNGR** (`https://www.gestionderiesgos.gob.ec/`) y **ECU 911**.

---

## 1. Resumen ejecutivo

Se implementó y ejecutó en *staging* la ingesta paralela real de **CHIRPS v3.0** (UCSB Climate Hazards Center) para los **551 meses completos entre `1981-01-01` y `2026-11-01`** (`24/24` provincias, `224/224` polígonos cantonales y zonas no delimitadas, `0` valores `NaN`). La extracción por rangos HTTP desde los COG globales oficiales resultó bit a bit idéntica (`max_abs_diff = 0.0`) a los GeoTIFF regionales LATAM, con un ahorro de ancho de banda de **3.41×–3.42×** (`1.23–1.24 MB` frente a `4.20–4.24 MB` por mes).

Las compuertas automáticas *fail-closed* **G1–G8** bloquearon el corte operativo: **5 de 8 bloqueadoras aprobaron (`G1`, `G2`, `G3`, `G6`, `G8`)** y **3 fallaron (`G4`, `G5`, `G7`)**, además de la advertencia **`G5W`**.

**Hallazgo científico principal:** La divergencia observada **no proviene de un error de ETL**. Al aplicar nuestra matriz exacta de pesos (`intersección × cos(lat)`) sobre los GeoTIFF oficiales de `CHIRPS/v2.0/global_monthly/tifs/`, los valores coinciden en `<0.8%` con el CSV operativo de WFP/HDX. La diferencia surge de cambios reales en UCSB CHIRPS v3.0 (cuatro veces más fuentes de estaciones, `CHPclim2`, corrección de subcaptación Legates-Willmott y relleno ERA5 `0.25°`), especialmente visibles en **Galápagos (`EC20`: `84.1 → 356.2 mm/año`)**, la costa suroccidental durante El Niño extremos (`1997-12`, `1998-04`) y el final de 2026 (`2026-10`–`2026-11`, coincidiendo con Niño 1+2 = `+5.68 °C` y ONI = `+2.73 °C`). Aunque CHIRPS v3.0 reduce el sesgo seco frente a estaciones de superficie en **78.4%** (`-47.3 → -10.2 mm/mes`) y eleva el *skill* MAE del ensamble (`0.0645 → 0.1022`), degrada la tasa de acierto de extremos húmedos (`0.831 → 0.768`), la correlación costera de 1997–98 (`0.699 → 0.547`) y el desempeño en Amazonía (`r: +0.283 → -0.064`) cuando se mantienen sin recalibrar los modelos entrenados bajo distribución v2.

---

## 2. Evaluación de compuertas *fail-closed* (G1–G8)

| Compuerta | Severidad | Estado | Resultado observado | Umbral |
| --- | --- | --- | --- | --- |
| `G1_SNAPSHOT_PRESERVED` | Bloqueadora | **APROBADA** | `verified` (`ba92ffc0...06d96ce`) | SHA-256 verificado |
| `G2_SPATIAL_TEMPORAL_COVERAGE` | Bloqueadora | **APROBADA** | `provs=24, cantons=224, missing=0` | `provs=24, cantons>=219, missing=0, valid>=0` |
| `G3_FRESHNESS_ACTIVE` | Bloqueadora | **APROBADA** | `status=fresh, age=30 d` (`2026-11-01`, `final`) | `status=fresh` |
| `G4_ANOMALY_AGREEMENT` | Bloqueadora | **FALLA** | `nat_r=0.7939, costa_r=0.8400, mae_z=0.5282` | `nat_r>=0.85, costa_r>=0.90, all_reg_r>=0.80, mae_z<=0.45` |
| `G5_CLIMATOLOGY_VARIANCE` | Bloqueadora | **FALLA** | `std=[0.628, 47.837], max_reg_pct=327.37%` | `std in [0.50, 2.00], max_reg_pct<=60%` |
| `G5W_REGIONAL_MEAN_BIAS` | Advertencia | **ALERTA** | `max_reg_pct=327.37%` (Insular) | `<=25%` |
| `G6_INAMHI_GAUGE_XVAL` | Bloqueadora | **APROBADA** | `v3_r=0.779 (v2=0.784), v3_bias=-10.2 (v2=-47.3)` | `r >= v2-0.03, |bias| <= |v2|+15mm` |
| `G7_BACKTEST_SKILL` | Bloqueadora | **FALLA** | `ov_skill=0.102 (+0.038), costa_skill=0.134 (+0.050), c97_r=0.547, hit=0.768` | `ov>0 (d>=-0.02), costa>0 (d>=-0.03), c97_r>=0.65, hit>=0.78` |
| `G8_REPRODUCIBILITY` | Bloqueadora | **APROBADA** | `verified` (esquema + SHA-256 en *staging*) | `verified` |

---

## 3. Verificación ETL, paridad y ausencia de sesgo de procesamiento

### 3.1 Paridad COG global vs GeoTIFF LATAM (`chirps-v3.0`)

| Mes | `exact_equal` | `max_abs_diff` | Bytes COG (rango HTTP) | Bytes LATAM TIFF | Ahorro |
| --- | --- | --- | --- | --- | --- |
| `1998-02` | `true` | `0.0` | `1,231,897` | `4,201,136` | `3.41×` |
| `2026-11` | `true` | `0.0` | `1,240,472` | `4,236,212` | `3.42×` |

### 3.2 Verificación cruzada frente a GeoTIFF oficiales de CHIRPS v2.0 (`mm/mes`)

Se descargaron 4 meses representativos de `https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/tifs/` y se agregaron con el mismo operador `build_area_weighted_grid_weights` usado en CHIRPS v3.0:

| Mes | Provincia | HDX v2 operativo | UCSB v2 GeoTIFF (`0.05°`) | UCSB v3 COG (`0.05°`) |
| --- | --- | ---: | ---: | ---: |
| `1997-12` | `EC09` Guayas | 119.38 | 118.77 | 593.55 |
| `1997-12` | `EC24` Santa Elena | 11.54 | 11.83 | 378.55 |
| `1997-12` | `EC20` Galápagos | 4.88 | 4.84 | 7.71 |
| `1998-04` | `EC09` Guayas | 584.25 | 582.17 | 756.89 |
| `1998-04` | `EC24` Santa Elena | 158.48 | 163.05 | 475.80 |
| `1998-04` | `EC20` Galápagos | 76.42 | 76.54 | 946.32 |
| `2026-10` | `EC09` Guayas | 54.21 | 54.90 | 364.63 |
| `2026-10` | `EC24` Santa Elena | 19.86 | 19.70 | 282.18 |
| `2026-11` | `EC09` Guayas | 83.97 | 84.29 | 462.53 |
| `2026-11` | `EC24` Santa Elena | 29.80 | 29.76 | 255.52 |
| `2026-11` | `EC20` Galápagos | 1.69 | 2.04 | 1.41 |

Conclusión: el CSV operativo HDX v2 y el GeoTIFF oficial UCSB v2 coinciden consistentemente (`<0.8%` en provincias continentales). En meses secos normales (p. ej., `2025-07`–`2025-12` y `2026-07`–`2026-08`), v2 y v3 son muy cercanos; la brecha masiva se concentra en episodios El Niño intensos (`1982-83`, `1997-98` y el evento de finales de `2026`). En `2026-11`, `EC09` también concuerda entre media ponderada por área (`462.53 mm`) y media simple por centroide (`460.22 mm`). El mes `2026-11` figura ya como **`final`** (`latest_is_preliminary = false`, publicado por UCSB el `2026-12-16T21:25:25+00:00`).

---

## 4. Comparación pareada v2.0 vs v3.0 (`1981-01`–`2026-11`, `13,224` filas provinciales)

### 4.1 Sesgo regional, extremos y factores Legates-Willmott (UCSB `0.5°`)

| Región | Sesgo (`mm/mes`) | Sesgo (`%`) | `p95` v3/v2 | `p99` v3/v2 | Pearson `r` anomalías | Spearman `r` | `MAE z` | Factor L-W medio (rango) | Uplift L-W implícito |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| **Costa** | +22.33 | +17.67% | 1.154 | 1.084 | 0.8400 | 0.7949 | 0.5181 | `1.0610` (`1.0026–1.1724`) | +6.10% |
| **Sierra** | +14.98 | +15.35% | 1.177 | 1.162 | 0.7913 | 0.7474 | 0.5245 | `1.0576` (`1.0339–1.1334`) | +5.76% |
| **Amazonía** | +7.87 | +3.18% | 0.999 | 1.011 | 0.7348 | 0.7247 | 0.5470 | `1.0454` (`1.0266–1.1006`) | +4.54% |
| **Insular (Galápagos)** | +25.35 | +327.37% | 4.686 | 6.960 | 0.6176 | 0.4276 | 0.5222 | `1.0707` (`1.0432–1.0963`) | +7.07% |
| **Nacional** | — | — | — | — | **0.7939** | **0.7461** | **0.5282** | **`1.0561`** | **+5.61%** |

- En los eventos *holdout* (`1997-98`, `2015-16`, `2023-24`), la concordancia de anomalías es `Pearson r = 0.7665` y `Spearman r = 0.7856`. La concordancia de extremos húmedos nacionales es `0.6231`.
- El *uplift* regional en Costa (`+17.7%`) y Sierra (`+15.4%`) supera ampliamente el efecto aislado de Legates-Willmott (`+5.61%` nacional), confirmando el peso de nuevas estaciones y `CHPclim2`/ERA5.

### 4.2 Cambio de climatología sin fuga temporal (excluye `1997-98`, `2015-16`, `2023-24`)

- Diferencia media mensual: `+14.48 mm` (`+31.93%` relativo medio entre provincias).
- Razón de desviación estándar (`std_v3 / std_v2`): mínimo `0.628`, máximo **`47.837`** (`EC20` mayo: `1.64 → 78.64 mm`).
- Mayores saltos por provincia (`mm/año` y `std_ratio` medio):
  - `EC20` Galápagos (Insular): `84.1 → 356.2 mm/año` (`+224.9%`, `std_ratio = 10.766`)
  - `EC24` Santa Elena (Costa): `445.4 → 519.5 mm/año` (`+70.8%`, `std_ratio = 4.269`; dic: `1.19 → 18.72 mm`, `15.68×`)
  - `EC23` Santo Domingo de los Tsáchilas (Costa): `2217.6 → 3018.9 mm/año` (`+47.1%`, `std_ratio = 1.911`)
  - `EC02` Bolívar (Sierra): `1277.4 → 1666.4 mm/año` (`+46.7%`, `std_ratio = 2.159`)
  - `EC11` Loja (Sierra): `864.1 → 1077.8 mm/año` (`+46.7%`, `std_ratio = 2.209`)
  - `EC12` Los Ríos (Costa): `1710.9 → 2161.0 mm/año` (`+42.8%`, `std_ratio = 2.319`)
  - `EC05` Cotopaxi (Sierra): `1100.2 → 1437.0 mm/año` (`+42.0%`, `std_ratio = 1.667`)
  - `EC03` Cañar (Sierra): `849.4 → 1052.7 mm/año` (`+39.6%`, `std_ratio = 1.551`)
  - `EC07` El Oro (Costa): `919.0 → 1048.2 mm/año` (`+37.1%`, `std_ratio = 2.044`)
  - `EC13` Manabí (Costa): `1132.8 → 1276.7 mm/año` (`+30.2%`, `std_ratio = 2.634`)

### 4.3 Cobertura cantonal (`224/224`) y Galápagos

El CSV HDX v2 cubre `219` códigos (`120,669` filas), incluyendo `EC2302` (código histórico de La Concordia bajo Santo Domingo). CHIRPS v3.0 cubre los **`224` polígonos** (`123,424` filas, `0` `NaN`), con `218` PCODE coincidentes directamente (`120,118` pares) y **6 nuevos polígonos cubiertos**:

| PCODE | Área (`km²`) | Celdas tocadas | Tipo | Media v2 (`mm/mes`) | Media v3 (`mm/mes`) | Máximo v3 (`mm/mes`) |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| `EC0808` (La Concordia) | 322.58 | 24 | Cantón | N/A (`EC2302` en v2) | 288.4 | 1,256.0 |
| `EC1803` (Cevallos) | 20.23 | 4 | Cantón sub-píxel | N/A | 56.8 | 164.5 |
| `EC2402` (La Libertad) | 26.79 | 4 | Cantón sub-píxel | N/A | 26.7 | 385.3 |
| `EC9001` (Las Golondrinas) | 128.47 | 14 | ZND | N/A | 178.5 | 743.2 |
| `EC9003` (Manga del Cura) | 486.90 | 33 | ZND | N/A | 209.6 | 1,094.8 |
| `EC9004` (El Piedrero) | 169.78 | 12 | ZND | N/A | 160.1 | 926.2 |
| `EC2001` (San Cristóbal) | 832.56 | 61 | Galápagos | 8.3 | 39.3 | 779.7 |
| `EC2002` (Isabela) | 5,349.77 | 248 | Galápagos | 7.5 | 33.5 | 1,050.1 |
| `EC2003` (Santa Cruz) | 1,796.05 | 107 | Galápagos | 8.1 | 29.0 | 713.4 |

En `EC20` (Galápagos), los picos de v3 reproducen con realismo los grandes El Niño históricos: `1998-04` (`946.32 mm` vs `76.42 mm` en v2), `1983-03` (`658.90 mm` vs `105.16 mm`), `1983-04` (`530.61 mm` vs `59.87 mm`), `1998-03` (`472.06 mm` vs `94.11 mm`) y `1998-02` (`470.53 mm` vs `88.92 mm`).

---

## 5. Validación cruzada con estaciones INAMHI/WMO-GHCN (`14` estaciones, `794` estación-mes)

- **Agregado nacional:** `r`: `0.784 → 0.779` (`Δ = -0.005`) | `MAE`: `86.5 → 86.9 mm` | **Sesgo medio: `-47.3 → -10.2 mm/mes` (−78.4% de sesgo seco)**.

| Estación | Nombre | Prov. | `n` | `r` v2 → v3 | Sesgo v2 → v3 (`mm`) | MAE v2 → v3 (`mm`) |
| --- | --- | --- | ---: | --- | --- | --- |
| `EC000000006` | Pichilingue | `EC12` | 190 | `0.895 → 0.898` | `-41.5 → +7.3` | `61.6 → 55.6` |
| `EC000000026` | Puerto Ila | `EC23` | 161 | `0.857 → 0.845` | `-43.3 → +22.2` | `74.2 → 82.1` |
| `EC000000036` | Isabel María | `EC12` | 63 | `0.876 → 0.875` | `-20.7 → +22.6` | `60.4 → 64.5` |
| `EC000000124` | San Juan La Maná | `EC05` | 134 | `0.883 → 0.822` | `-135.7 → -110.8` | `144.1 → 140.5` |
| `EC000084279` | Macará Aeropuerto | `EC11` | 9 | `0.954 → 0.784` | `+18.3 → +25.7` | `18.3 → 25.7` |
| `ECM00084008` | San Cristóbal | `EC20` | 2 | `0.000 → 0.000` | `-13.1 → -13.4` | `13.1 → 13.4` |
| `ECM00084036` | San Gabriel | `EC04` | 29 | `0.636 → 0.570` | `+74.6 → +85.6` | `75.4 → 86.0` |
| `ECM00084050` | La Concordia | `EC08` | 55 | `0.760 → 0.812` | `-55.6 → -74.2` | `127.8 → 132.4` |
| `ECM00084088` | Izobamba | `EC17` | 25 | `0.369 → 0.387` | `+3.6 → +38.5` | `63.5 → 74.3` |
| `ECM00084132` | Nuevo Rocafuerte | `EC22` | 29 | `0.405 → 0.526` | `+30.1 → +50.1` | `85.2 → 82.2` |
| `ECM00084135` | Portoviejo | `EC13` | 7 | `0.899 → 0.899` | `+158.4 → +190.3` | `158.4 → 190.3` |
| `ECM00084179` | Puyo | `EC16` | 45 | `0.449 → 0.507` | `-52.6 → -31.4` | `89.1 → 79.6` |
| `ECM00084226` | Cañar | `EC03` | 9 | `0.644 → 0.597` | `+70.9 → +102.7` | `71.6 → 102.7` |
| `ECM00084270` | Loja/La Argelia | `EC11` | 36 | `0.540 → 0.751` | `+10.8 → +34.6` | `64.3 → 66.0` |

> Limitación: Galápagos cuenta apenas con `n = 2` estación-mes en GHCN-Daily, insuficiente para validar cuantitativamente `EC20` contra pluviómetros insulares.

---

## 6. Backtests *holdout* idénticos (`1997-98`, `2015-16`, `2023-24`, `h=1..6`, CPU)

### 6.1 Comparación de ensamble (GB + TFT-LSTM) frente a *baselines*

| Corte | MAE v2 → v3 (`mm`) | Skill MAE v2 → v3 | Skill RMSE v2 → v3 | `r` v2 → v3 | Hit rate v2 → v3 | Clim. MAE v2 → v3 | Pers. Skill v2 → v3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Todos los eventos** (`n=6,912`) | `44.17 → 54.61` | **`+0.0645 → +0.1022`** | `+0.1522 → +0.1691` | `+0.526 → +0.527` | **`0.831 → 0.768`** | `47.22 → 60.82` | `-0.451 → -0.262` |
| **Costa (todos)** (`n=2,016`) | `66.00 → 88.48` | **`+0.0841 → +0.1342`** | `+0.1795 → +0.2054` | `+0.478 → +0.460` | `0.818 → 0.794` | `72.06 → 102.20` | `-0.527 → -0.113` |
| **Sierra** (`n=2,880`) | `29.62 → 36.89` | `+0.0491 → +0.0993` | `+0.1202 → +0.1210` | `+0.442 → +0.442` | `0.892 → 0.789` | `31.15 → 40.96` | `-0.591 → -0.388` |
| **Amazonía** (`n=1,728`) | `49.38 → 46.31` | `+0.0490 → +0.0281` | `+0.0524 → +0.0129` | **`+0.283 → -0.064`** | **`0.622 → 0.182`** | `51.93 → 47.65` | `-0.184 → -0.383` |
| **Insular** (`n=288`) | `5.67 → 44.40` | `+0.0143 → +0.0917` | — | `+0.490 → +0.561` | `0.818 → 0.917` | `5.75 → 48.88` | `-0.741 → -0.686` |
| **1997–98** | `45.72 → 73.91` | `+0.3373 → +0.2723` | — | `+0.739 → +0.664` | `0.855 → 0.828` | — | — |
| **2015–16** | `45.81 → 41.81` | `-0.2707 → -0.1902` | — | `+0.272 → +0.166` | `0.409 → 0.452` | — | — |
| **2023–24** | `40.99 → 48.10` | `-0.1197 → -0.0509` | — | `+0.130 → +0.112` | `0.941 → 0.749` | — | — |
| **Costa 1997–98** | `72.43 → 136.07` | `+0.4576 → +0.3418` | — | **`+0.699 → +0.547`** | `0.827 → 0.845` | `133.53 → 206.73` | `-0.145 → +0.166` |
| **Costa 2015–16** | `61.43 → 58.76` | `-1.2668 → -0.6138` | — | `+0.096 → +0.046` | `0.417 → 0.544` | — | — |
| **Costa 2023–24** | `64.15 → 70.61` | `-0.1547 → -0.1125` | — | `+0.067 → -0.017` | `0.969 → 0.774` | — | — |
| `h=1` | `40.70 → 48.91` | `+0.1382 → +0.1958` | — | `+0.649 → +0.669` | `0.934 → 0.881` | — | — |
| `h=2` | `40.90 → 50.84` | `+0.1338 → +0.1641` | — | `+0.626 → +0.632` | `0.876 → 0.833` | — | — |
| `h=3` | `45.73 → 53.40` | `+0.0316 → +0.1221` | — | `+0.483 → +0.575` | `0.855 → 0.790` | — | — |
| `h=4` | `44.89 → 55.61` | `+0.0493 → +0.0857` | — | `+0.491 → +0.497` | `0.790 → 0.742` | — | — |
| `h=5` | `47.53 → 59.28` | `-0.0066 → +0.0254` | — | `+0.438 → +0.381` | `0.797 → 0.679` | — | — |
| `h=6` | `45.29 → 59.61` | `+0.0408 → +0.0199` | — | `+0.481 → +0.385` | `0.735 → 0.682` | — | — |

### 6.2 Desglose por modelo en Costa 1997–98 y Amazonía

- **Costa 1997–98:** En v3, TFT-LSTM subpredijo fuertemente el pico ampliado (`MAE 176.84 mm`, `skill +0.1446` vs `+0.4020` en v2; parada temprana en época 11), arrastrando al ensamble (`r: 0.699 → 0.547`), mientras Gradient Boosting sostuvo `skill +0.3956` y `hit 0.855`.
- **Amazonía:** Tanto Gradient Boosting (`r: +0.266 → -0.067`, `hit: 0.577 → 0.121`) como TFT-LSTM (`r: +0.228 → -0.025`) perdieron señal direccional al usar entrenamiento compartido con mayor varianza en Costa/Insular.

### 6.3 Cobertura empírica de intervalos predictivos (nominal `90%`)

| Segmento | Cobertura ensamble v2 → v3 | Ancho medio v2 → v3 (`mm`) |
| --- | --- | --- |
| Nacional (`n=6,912`) | `0.735 → 0.725` | `116.2 → 133.3` |
| Costa | **`0.656 → 0.572`** | `116.2 → 133.3` |
| Sierra | `0.835 → 0.834` | `116.2 → 133.3` |
| Amazonía | `0.613 → 0.701` | `116.2 → 133.3` |
| Insular | `1.000 → 0.844` | `116.2 → 133.3` |

Un ancho conforme global (`133.3 mm`) resulta excesivo en regiones secas/pequeñas e insuficiente en Costa (`57.2%` vs `90%` nominal).

---

## 7. Archivos, almacenamiento, costos y nota de reproducibilidad

| Concepto | Valor medido |
| --- | --- |
| Archivos en `data/staging/chirps_v3/` | **`2,248` archivos** (`64.40 MB` en disco) |
| Desglose principal | `raw_cache`: `1,102` archivos (`33.61 MB`); `precipitation_parquet_v3`: `1,104` particiones (`5.80 MB`); `diagnostics`: `12` GeoTIFF (`12.46 MB`); `sandbox_run`: `20` archivos (`8.74 MB`); `preview_site`: `4` archivos (`1.82 MB`) |
| Tráfico de red en corrida completa | `647,980,021 B` (`618.0 MiB`, `527` descargas + `24` aciertos de caché piloto) |
| Tiempo de ejecución (CPU, 4 vCPU) | `114.03 s` ingesta + `~100 s` backtest/riesgo/preview (`~3 min 34 s` total) |
| Costo de nube / APIs / credenciales | **USD 0/mes** (100% Python/CPU y fuentes abiertas sin autenticación) |

- **Snapshot inmutable v2 (`pre_v3_baseline_18b8a43`):** SHA-256 compuesto `ba92ffc029e1e4434048c7eff89bbaa6c3b569883d09f656ab9a0ca4806d96ce`. **Nota transparente:** el archivo ignorado por git `data/raw/chirps/ecu-rainfall-subnat-full.csv` presente en este entorno corresponde a la copia local del 28 de diciembre (`79baef7b...`), mientras que `data/manifests/data_manifest.json` del commit `18b8a43` (generado en CI el 31 de diciembre) registra `88d02a20b596ae2a...`. Los 4 artefactos procesados versionados (`precipitation_provincial_monthly.parquet`, `precipitation_cantonal_monthly.parquet`, `provincial_climatology.parquet`, `event_validation_metrics.parquet`) coinciden exactamente con `18b8a43`.

---

## 8. Procedencia y licencias

- **CHIRPS v3.0 (UCSB Climate Hazards Center / FEWS NET / USGS EROS):** datos científicos abiertos; `EPSG:4326`, `0.05°`, `mm/mes`, NoData `-9999.0`. Citar Funk et al. (2015), *Sci. Data* 2:150066, y UCSB CHC CHIRPS v3.0 (publicado `2025-01-01`).
- **Límites administrativos de Ecuador:** HDX OCHA COD-AB (IGM/INEC), dataset `ab3c7592-3b0c-41cd-999a-2919a6b243f2`, licencia **`CC BY-IGO`**. **No se redistribuyen polígonos GADM.**
- **Índices ENSO:** NOAA Climate Prediction Center (dominio público).
- **Estaciones de superficie:** NOAA NCEI GHCN-Daily (estaciones `EC*` / WMO-INAMHI).

---

## 9. Próximos pasos requeridos antes de un eventual *cutover*

1. **Transformación estabilizadora de varianza (`log1p` o *quantile scaling*) y entrenamiento regionalizado**, evitando que los picos de Costa/Galápagos en CHIRPS v3.0 dominen la pérdida de Amazonía y Sierra.
2. **Recalibración del TFT-LSTM** (pérdida Huber o ponderada por región + ajuste de hiperparámetros) para recuperar `r >= 0.65` en Costa 1997–98 y `hit_rate >= 0.78`.
3. **Intervalos conformes por región/horizonte** (normalizados por escala climatológica local) para aproximar la cobertura nominal de `90%` en Costa.
4. **Actualización explícita de umbrales de `G4` y `G5` con justificación científica** (reconociendo que CHIRPS v2.0 subestimaba gravemente Galápagos y la costa seca en El Niño) y recalibración de los umbrales del índice de riesgo cantonal antes de reemplazar producción.
5. **Revalidación de `EC20` con registros INAMHI insulares locales** (más allá de los `n = 2` meses en GHCN-Daily) y re-ejecución de `uv run alerta-nino ingest-chirps-v3 --source cog` en una nueva rama de validación.
