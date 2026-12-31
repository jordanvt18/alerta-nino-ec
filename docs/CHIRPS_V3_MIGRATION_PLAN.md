# Plan y Resultado de Migración Segura: CHIRPS v2.0 → CHIRPS v3.0

**Estado:** Validación real completada en *staging* (**`NO CUTOVER`**, producción intacta en CHIRPS v2.0) · **Fecha:** `2026-12-31`  
**Rama:** `feature/chirps-v3-real-validation` · **Resumen científico:** [`reports/chirps_v3_validation_summary.md`](../reports/chirps_v3_validation_summary.md) · **Notebook CPU (I-GUIDE):** [`notebooks/05_chirps_v3_migration_iguide_benchmark.ipynb`](../notebooks/05_chirps_v3_migration_iguide_benchmark.ipynb)

> **Advertencia preventiva:** Los datos de precipitación mensual (`mm/mes`, cuadrícula `0.05°`) y los índices derivados orientan la prevención; **no** constituyen alertas oficiales ni pronostican inundaciones, deslizamientos, caudales o condiciones viales. En Ecuador prevalecen **INAMHI** (`https://servicios.inamhi.gob.ec/alertas/`), **SNGR** y **ECU 911**.

---

## 1. Contexto y Procedencia

El **Climate Hazards Center (UCSB CHC)** finaliza la producción de **CHIRPS v2.0** tras diciembre de 2026 y recomienda migrar a **CHIRPS v3.0** (`https://www.chc.ucsb.edu/data/chirps3`).

- **Lluvia operativa (`main` / `18b8a43`):** CSV decadal WFP/HDX etiquetado como `dataset_version: "chirps-v2.0"` en `data_manifest.json` (`schema_version: "1.1"`).
- **Lluvia paralela en *staging*:** COG globales oficiales de UCSB CHC (`https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/`), recortados vía rangos HTTP (`1.23–1.24 MB/mes`, **3.41×–3.42×** más eficiente que los GeoTIFF LATAM completos y **bit a bit idéntico**, `max_abs_diff = 0.0`).
- **Límites administrativos:** **HDX OCHA COD-AB (IGM/INEC)**, licencia **`CC BY-IGO`** (`221` cantones + `3` zonas no delimitadas = `224` polígonos). **No se redistribuyen polígonos GADM.**
- **Fuentes adicionales abiertas:** NOAA CPC (`ONI`, `RONI`, `Niño 1+2`, `Niño 3.4`), NOAA NCEI GHCN-Daily (`EC*` / WMO-INAMHI) y factores de corrección Legates-Willmott `0.5°` de UCSB CHC.

---

## 2. Ejecución Real en *Staging* (`2026-12-31`, `551` meses)

### Reproducibilidad (100% CPU, USD 0/mes)

```bash
# 1. Preservar o verificar snapshot inmutable v2 (no modifica data/processed/)
uv run alerta-nino validate-chirps-v3 --snapshot-only --snapshot-tag pre_v3_baseline_18b8a43

# 2. Prueba piloto (24 meses) con verificación COG vs LATAM y Legates-Willmott
uv run alerta-nino ingest-chirps-v3 --source cog --pilot --max-workers 4 --snapshot-tag pre_v3_baseline_18b8a43

# 3. Corrida completa (551 meses: 1981-01..2026-11, backtests CPU, preview privado y gates G1–G8)
uv run alerta-nino ingest-chirps-v3 --source cog --max-workers 6 --snapshot-tag pre_v3_baseline_18b8a43 --device cpu --epochs 60
```

- **Volumen:** `551` meses completos (`1981-01-01`–`2026-11-01`, `2026-11` ya publicado como `final` el `2026-12-16T21:25:25Z`), `24/24` provincias (`13,224` filas), `224/224` cantones/ZND (`123,424` filas, `0` `NaN`), `1,104` particiones Parquet, `2,248` archivos en `data/staging/chirps_v3/` (`64.40 MB` en disco; `618.0 MiB` descargados en corrida completa + `24` aciertos de caché piloto).
- **Verificación contra UCSB CHIRPS v2.0 GeoTIFF:** Nuestra agregación espacial `intersección × cos(lat)` reproduce el CSV operativo WFP/HDX v2 dentro de `<0.8%` en 4 meses de control (`1997-12`, `1998-04`, `2026-10`, `2026-11`), confirmando ausencia de sesgo de ETL.

---

## 3. Fases de Transición Controlada

| Fase | Alcance | Estado (`2026-12-31`) |
| --- | --- | --- |
| **Fase 0 — Congelación y Frescura** | Snapshot SHA-256 v2 (`ba92ffc0...06d96ce`), `schema_version: "1.1"`, frescura por fuente (`meta.freshness`), alerta EOL y etiquetado `prelim`. | ✅ Implementado y verificado |
| **Fase 1 — Ingesta Paralela v3** | Ingesta real `551` meses desde UCSB COG en `data/staging/chirps_v3/`, caché incremental y paridad bit a bit con LATAM TIFF. | ✅ Ejecutado (`24/24` provs, `224/224` cantones) |
| **Fase 2 — Comparación y Backtest** | Climatología sin fuga, sesgos regionales + Legates-Willmott, validación cruzada INAMHI/GHCN (`14` estaciones) y backtest *holdout* CPU (`1997-98`, `2015-16`, `2023-24`). | ✅ Ejecutado (`NO CUTOVER`: `G4`, `G5`, `G7` bloquean) |
| **Fase 3 — Recalibración y Cutover Manual** | Solo después de estabilizar varianza, recalibrar TFT-LSTM/Amazonía/intervalos y aprobar `G1`–`G8` en un PR dedicado. | ⛔ Bloqueado (`ready_for_cutover = false`) |

---

## 4. Resultado Real de las Compuertas *Fail-Closed* (`G1`–`G8`)

| ID | Severidad | Resultado | Observado | Umbral |
| --- | --- | --- | --- | --- |
| `G1_SNAPSHOT_PRESERVED` | Bloqueante | **PASS** | `verified` (`ba92ffc0...06d96ce`) | SHA-256 verificado |
| `G2_SPATIAL_TEMPORAL_COVERAGE` | Bloqueante | **PASS** | `provs=24, cantons=224, missing=0` | `provs=24, cantons>=219, missing=0, valid>=0` |
| `G3_FRESHNESS_ACTIVE` | Bloqueante | **PASS** | `status=fresh, age=30 d` (`final`) | `status=fresh` |
| `G4_ANOMALY_AGREEMENT` | Bloqueante | **FAIL** | `nat_r=0.7939, costa_r=0.8400, mae_z=0.5282` | `nat>=0.85, costa>=0.90, reg>=0.80, mae_z<=0.45` |
| `G5_CLIMATOLOGY_VARIANCE` | Bloqueante | **FAIL** | `std=[0.628, 47.837], max_reg_pct=327.37%` | `std in [0.50, 2.00], max_reg_pct<=60%` |
| `G5W_REGIONAL_MEAN_BIAS` | Advertencia | **WARN** | `max_reg_pct=327.37%` (Insular `EC20`) | `<=25%` |
| `G6_INAMHI_GAUGE_XVAL` | Bloqueante | **PASS** | `v3_r=0.779 (v2=0.784), bias=-10.2 (v2=-47.3)` | `r >= v2-0.03, |bias| <= |v2|+15mm` |
| `G7_BACKTEST_SKILL` | Bloqueante | **FAIL** | `ov_skill=0.102 (+0.038), costa_skill=0.134 (+0.050), c97_r=0.547, hit=0.768` | `ov>0 (d>=-0.02), costa>0 (d>=-0.03), c97_r>=0.65, hit>=0.78` |
| `G8_REPRODUCIBILITY` | Bloqueante | **PASS** | `verified` (SHA-256 + esquema en *staging*) | `verified` |

> **Nota sobre snapshot local:** Los 4 Parquet procesados versionados coinciden con `18b8a43`; el CSV crudo ignorado por git presente en el runner local (`79baef7b...`, 28 dic) difiere del CSV descargado por CI en `18b8a43` (`88d02a20...`, 31 dic), documentado transparentemente en [`reports/chirps_v3_validation_summary.md`](../reports/chirps_v3_validation_summary.md).

---

## 5. Requisitos antes de un Futuro Cutover y Rollback

1. **Estabilización de varianza (`log1p` / cuantiles)** y **entrenamiento regionalizado o pérdida Huber** en TFT-LSTM para corregir la caída en Costa `1997-98` (`r: 0.699 → 0.547`) y Amazonía (`r: +0.283 → -0.064`).
2. **Intervalos conformes por región/horizonte** para elevar la cobertura empírica en Costa (`57.2%` actual vs `90%` nominal).
3. **Revisión científica documentada de `G4`/`G5`**, considerando que CHIRPS v2.0 subestimaba severamente Galápagos (`EC20`: `84.1 → 356.2 mm/año`) y Santa Elena en El Niño (`1997-12`: `11.5 → 378.6 mm`).
4. **Validación insular adicional** con pluviómetros locales de Galápagos (GHCN-Daily solo aporta `n = 2` meses).
5. **Rollback / contingencia:** Si en producción CHIRPS v2 deja de actualizarse antes de aprobar el cutover, `meta.freshness` marcará `chirps: stale` y la UI/PDF mostrarán `Datos atrasados` sin ocultar la brecha. Cualquier PR futuro de cutover se revierte restaurando `data/snapshots/chirps_v2_baseline/pre_v3_baseline_18b8a43/`.
6. **Costo estimado:** **USD 0/mes** (GitHub Actions runner gratuito, HTTP público UCSB CHC y HDX, ejecución 100% CPU).
