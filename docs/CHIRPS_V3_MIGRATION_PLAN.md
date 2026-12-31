# Plan de Migración Segura: CHIRPS v2 → CHIRPS v3.0

**Estado:** Preparación y validación paralela (SIN reemplazo operativo todavía) · **Fecha:** `2026-12-31`

---

## 1. Contexto y Riesgo (Finalización de CHIRPS v2)

El **Climate Hazards Center (UCSB CHC)** anunció oficialmente que **CHIRPS v2.0 finaliza tras diciembre de 2026**, recomendando migrar a **CHIRPS v3.0** (`https://www.chc.ucsb.edu/data/chirps3`).

Actualmente, Alerta Niño EC consume el agregado subnacional decadal de WFP/HDX (`ecu-rainfall-subnat-full.csv`), etiquetado explícitamente en `data_manifest.json` (`schema_version: "1.1"`) como **`dataset_version: "chirps-v2.0"`**.

### Diferencias científicas relevantes entre v2 y v3
1. **Cobertura de estaciones (~2× pluviómetros / ~4× fuentes):** Mejora la resolución espacial local en los Andes y la Amazonía, pero puede alterar la varianza histórica ($\sigma_{p,m}$).
2. **Corrección de subcaptación de Legates-Willmott:** CHIRPS v3 aplica factores de ajuste sistemáticos que tienden a incrementar los totales absolutos de precipitación (`mm/mes`) frente a v2.
3. **Riesgo de cambio silencioso o congelamiento:** Si se reemplaza el insumo operativo sin reevaluar climatología (`fit_climatology()`), anomalías estandarizadas ($z$), sesgos regionales (`Costa`, `Sierra`, `Amazonía`, `Insular`) y métricas de backtest (`1997-98`, `2015-16`, `2023-24`), el escalado de `compute_hazard_score()` (`z / 1.45` y `anom / 140`) podría desplazarse artificialmente.

---

## 2. Arquitectura Paralela Sin Reemplazo Operativo

El módulo [`chirps_v3_migration.py`](../src/alerta_nino_ec/data/chirps_v3_migration.py) implementa validación paralela y monitoreo sin servicios en la nube, sin APIs pagas y sin credenciales adicionales:

- **Snapshot inmutable v2:** `data/snapshots/chirps_v2_baseline/<tag>/` (ignorado en Git; verificado con SHA-256 compuesto antes y después de la copia; rechaza sobrescritura).
- **Staging paralelo v3:** `data/staging/chirps_v3/` (separado de `data/processed/`).
- **Descubrimiento público de archivos UCSB CHC:**
  - Mensual global: `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/tifs/`
  - Decadal global: `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/dekads/global/tifs/`
  - Preliminar y diagnósticos Legates-Willmott: `.../prelim/` y `.../diagnostics/legates-willmott_corrections/`
- **Comando CLI no destructivo:**
  ```bash
  # 1. Preservar o verificar snapshot base v2 (nunca modifica data/processed/)
  uv run alerta-nino validate-chirps-v3 --snapshot-only --snapshot-tag pre_v3_baseline

  # 2. Comparar serie v3 preparada en staging y evaluar las 8 puertas objetivas
  uv run alerta-nino validate-chirps-v3 \
    --v3-prov-parquet data/staging/chirps_v3/precipitation_provincial_monthly_v3.parquet \
    --v3-cant-parquet data/staging/chirps_v3/precipitation_cantonal_monthly_v3.parquet \
    --v3-metrics-parquet data/staging/chirps_v3/event_validation_metrics_v3.parquet \
    --out-report reports/chirps_v3_migration_report.json
  ```

---

## 3. Fases de Transición Controlada

| Fase | Alcance | Estado |
|---|---|---|
| **Fase 0 — Congelación y Frescura** | Snapshot SHA-256 v2, `schema_version: "1.1"`, frescura por fuente (`meta.freshness`), alerta de EOL (`2026-12-31`) y etiquetado `prelim`. | ✅ Implementado en esta rama |
| **Fase 1 — Ingesta Paralela v3** | Descarga en `data/staging/chirps_v3/` cuando WFP/HDX publique v3 o extracción zonal de GeoTIFFs UCSB CHC sin tocar `data/processed/`. | ⏳ Pendiente de feed v3 estable 2027 |
| **Fase 2 — Comparación y Backtest** | Ejecutar `fit_climatology()`, auditoría regional de sesgos (`Costa`/`Sierra`/`Amazonía`/`Insular`), validación cruzada INAMHI/GHCN y reentrenamiento paralelo (`1997-98`, `2015-16`, `2023-24`). | ⏳ Herramienta lista (`validate-chirps-v3`) |
| **Fase 3 — Cutover Manual por PR** | Solo si `ready_for_cutover == true` (cero bloqueos en `G1`–`G8`), abrir PR dedicado para activar CHIRPS v3, recalibrar umbrales y mantener etiqueta histórica v2/v3. | ⛔ Bloqueado hasta pasar `G1`–`G8` |

---

## 4. Criterios Objetivos de Transición (Puertas `G1`–`G8`)

| ID | Severidad | Criterio objetivo de aprobación | Propósito |
|---|---|---|---|
| `G1_SNAPSHOT_PRESERVED` | Bloqueante | Snapshot CHIRPS v2 verificado con SHA-256 válido | Rollback inmediato sin pérdida |
| `G2_SPATIAL_TEMPORAL_COVERAGE` | Bloqueante | 24/24 provincias, inicio `<= 1981-01-01`, `0` meses solapados faltantes, valores finitos `>= 0` (y `>= 219` cantones si se provee) | Evitar truncamiento silencioso |
| `G3_FRESHNESS_ACTIVE` | Bloqueante | `v3_freshness.status == "fresh"` (`<= 45` días desde fin de mes) | Confirmar continuidad operativa |
| `G4_ANOMALY_AGREEMENT` | Bloqueante | Anomalía estandarizada `z`: nacional `r >= 0.85`, `Costa r >= 0.90`, `Sierra/Amazonía/Insular r >= 0.80`, `mae_z <= 0.45` | Coherencia ENSO independiente del sesgo absoluto |
| `G5_CLIMATOLOGY_VARIANCE` | Bloqueante | `0.50 <= clim_std_v3 / clim_std_v2 <= 2.00` y sesgo regional medio `<= 60%` (advertencia `G5W` si `> 25%`) | Proteger escalado del índice `H` |
| `G6_INAMHI_GAUGE_XVAL` | Bloqueante | `pooled_r_v3 >= pooled_r_v2 - 0.03` y `|bias_v3| <= |bias_v2| + 15.0 mm` | No regresión contra estaciones INAMHI/WMO |
| `G7_BACKTEST_SKILL` | Bloqueante | Ensamble paralelo v3: MAE skill nacional `> 0` (`delta >= -0.02`), Costa `> 0` (`delta >= -0.03`), `Costa 1997-98 r >= 0.65`, hit rate `>= 0.78` | No regresión de pronóstico por eventos |
| `G8_REPRODUCIBILITY` | Bloqueante | Verificación SHA-256 y esquema canónico en staging | Auditabilidad completa |

---

## 5. Plan de Despliegue y Rollback

- **Si un PR de cutover v3 falla en producción:** revertir el PR en `main` y restaurar los artefactos verificados desde `data/snapshots/chirps_v2_baseline/pre_v3_baseline/` tras verificar su SHA-256 con `validate-chirps-v3 --snapshot-only`.
- **Si CHIRPS v2 deja de actualizarse antes de completar v3:** el sitio **no oculta** el retraso; `meta.freshness` marca `chirps: stale` y la UI/PDF muestran la etiqueta visible **`Datos atrasados`**.
- **Costo estimado:** **\$0/mes** (GitHub público, GitHub Actions runner gratuito, HTTP público UCSB CHC y HDX).
