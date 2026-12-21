"""Cantonal exposure dataset: INEC Censo 2022 population density and DEM lowland metrics."""

from __future__ import annotations

import csv
import difflib
import logging
import re
import time
from io import StringIO
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
from shapely.geometry import Point

from alerta_nino_ec.config import (
    CENSO2022_URL,
    DEFAULT_HTTP_HEADERS,
    DEFAULT_PATHS,
    HDX_POP_ADM1_FALLBACK_URL,
    OPEN_METEO_ELEVATION_URL,
    ProjectPaths,
)
from alerta_nino_ec.data.boundaries import normalize_admin_name
from alerta_nino_ec.data.manifest import update_manifest

logger = logging.getLogger(__name__)

# Explicit aliases between COD-AB / GADM names and INEC Censo 2022 Tabulado 1.1 labels
CANTON_ALIASES: dict[str, str] = {
    "distrito metropolitano de quito": "quito",
    "general antonio elizalde": "general antonio elizalde",
    "bucay": "general antonio elizalde",
    "alfredo baquerizo moreno": "alfredo baquerizo moreno",
    "jujan": "alfredo baquerizo moreno",
    "coronel marcelino mariduena": "crnel marcelino mariduena",
    "crnel marcelino mariduena": "coronel marcelino mariduena",
    "banos de agua santa": "banos de agua santa",
    "banos": "banos de agua santa",
    "veinticuatro de mayo": "24 de mayo",
    "general leonidas plaza gutierrez": "limon indanza",
    "san jacinto de yaguachi": "yaguachi",
    "yaguachi": "san jacinto de yaguachi",
    "general villamil": "playas",
    "francisco de orellana": "orellana",
    "lago agrio": "lago agrio",
    "carlos julio arosemena tola": "carlos julio arosemena tola",
    "eloy alfaro": "eloy alfaro",
    "rio verde": "rioverde",
    "rioverde": "rio verde",
    "santa lucia": "santa lucia",
    "flavio alfaro": "flavio alfaro",
    "camilo ponce enriquez": "camilo ponce enriquez",
    "pablo sexto": "pablo sexto",
    "santo domingo": "santo domingo",
    "san miguel de los bancos": "san miguel de los bancos",
    "pedro vicente maldonado": "pedro vicente maldonado",
    "san miguel de urcuqui": "urcuqui",
    "urcuqui": "san miguel de urcuqui",
    "san pedro de pelileo": "pelileo",
    "pelileo": "san pedro de pelileo",
    "santiago de pillaro": "pillaro",
    "pillaro": "santiago de pillaro",
    "san pedro de huaca": "huaca",
    "huaca": "san pedro de huaca",
    "santiago de mendez": "santiago",
    "la concordia": "la concordia",
    "atacames": "atacames",
    "loreto": "loreto",
    "nobol": "nobol",
    "olmedo": "olmedo",
    "la libertad": "la libertad",
    "salinas": "salinas",
    "santa elena": "santa elena",
    "simon bolivar": "simon bolivar",
}


def parse_censo2022_csv(text: str) -> pd.DataFrame:
    """Parse INEC VIII Censo de Población y VII de Vivienda 2022 Tabulado 1.1 CSV.

    Extracts canton-level total population (``Total`` area row, excluding national
    and provincial summary rows).

    Args:
        text: Raw CSV content.

    Returns:
        DataFrame with ``provincia_raw``, ``canton_raw``, ``prov_norm``,
        ``canton_norm``, and ``population_2022``.
    """
    records: list[dict[str, Any]] = []
    reader = csv.reader(StringIO(text))
    for row in reader:
        if len(row) < 5:
            continue
        prov = row[1].strip()
        cant = row[2].strip()
        area = row[3].strip()
        pop_raw = row[4].strip()
        if not prov or not cant or not pop_raw:
            continue
        prov_low = prov.lower()
        cant_low = cant.lower()
        area_low = area.lower()
        if "total nacional" in prov_low or "provincia" in prov_low:
            continue
        if cant_low.startswith("total "):
            continue
        if area_low.startswith("total ") or area_low in {"nacional", ""}:
            digits = re.sub(r"[^\d]", "", pop_raw)
            if not digits:
                continue
            records.append(
                {
                    "provincia_raw": prov,
                    "canton_raw": cant,
                    "prov_norm": normalize_admin_name(prov),
                    "canton_norm": normalize_admin_name(cant),
                    "population_2022": int(digits),
                }
            )
    df = pd.DataFrame(records)
    if df.empty:
        return df
    return df.drop_duplicates(subset=["prov_norm", "canton_norm"], keep="first").reset_index(
        drop=True
    )


def match_canton_population(
    cantons_gdf: gpd.GeoDataFrame,
    censo_df: pd.DataFrame,
) -> pd.DataFrame:
    """Join INEC Censo 2022 canton populations to GIS cantons with alias + fuzzy matching.

    Args:
        cantons_gdf: Processed Ecuador cantons GeoDataFrame.
        censo_df: Parsed Censo 2022 canton population table.

    Returns:
        DataFrame indexed identically to ``cantons_gdf`` with ``population_2022``,
        ``pop_density_hab_km2``, ``pop_matched``, and ``pop_imputed``.
    """
    censo_lookup: dict[tuple[str, str], int] = {
        (r["prov_norm"], r["canton_norm"]): int(r["population_2022"])
        for _, r in censo_df.iterrows()
    }
    by_prov: dict[str, dict[str, int]] = {}
    for (p_n, c_n), pop in censo_lookup.items():
        by_prov.setdefault(p_n, {})[c_n] = pop

    matched_pops: list[float] = []
    matched_flags: list[bool] = []

    for _, row in cantons_gdf.iterrows():
        p_norm = normalize_admin_name(row["provincia"])
        c_norm = normalize_admin_name(row["canton"])
        alias = CANTON_ALIASES.get(c_norm)
        pop_val: int | None = None

        # 1) Exact (province, canton)
        if (p_norm, c_norm) in censo_lookup:
            pop_val = censo_lookup[(p_norm, c_norm)]
        # 2) Alias within province
        elif alias and (p_norm, alias) in censo_lookup:
            pop_val = censo_lookup[(p_norm, alias)]
        # 3) Province-scoped fuzzy or substring match
        elif p_norm in by_prov:
            candidates = by_prov[p_norm]
            close = difflib.get_close_matches(c_norm, list(candidates.keys()), n=1, cutoff=0.72)
            if close:
                pop_val = candidates[close[0]]
            else:
                for cand_key, cand_pop in candidates.items():
                    if c_norm in cand_key or cand_key in c_norm:
                        pop_val = cand_pop
                        break
        # 4) Global exact fallback (e.g., cantons reassigned between provinces like La Concordia)
        if pop_val is None:
            for (_, cand_c), cand_pop in censo_lookup.items():
                if cand_c == c_norm or (alias and cand_c == alias):
                    pop_val = cand_pop
                    break

        matched_pops.append(float(pop_val) if pop_val is not None else np.nan)
        matched_flags.append(pop_val is not None)

    out = pd.DataFrame(
        {
            "pcode": cantons_gdf["pcode"].astype(str).to_numpy(),
            "canton": cantons_gdf["canton"].astype(str).to_numpy(),
            "prov_pcode": cantons_gdf["prov_pcode"].astype(str).to_numpy(),
            "provincia": cantons_gdf["provincia"].astype(str).to_numpy(),
            "region": cantons_gdf["region"].astype(str).to_numpy(),
            "is_znd": cantons_gdf["is_znd"].astype(bool).to_numpy(),
            "area_km2": cantons_gdf["area_km2"].astype(float).to_numpy(),
            "centroid_lat": cantons_gdf["centroid_lat"].astype(float).to_numpy(),
            "centroid_lon": cantons_gdf["centroid_lon"].astype(float).to_numpy(),
            "population_2022": matched_pops,
            "pop_matched": matched_flags,
        }
    )

    out["pop_density_hab_km2"] = out["population_2022"] / out["area_km2"].clip(lower=1.0)
    out["pop_imputed"] = out["population_2022"].isna()

    # Impute rare unmatched cantons using province median density (or national median)
    prov_med_density = out.groupby("prov_pcode")["pop_density_hab_km2"].transform("median")
    nat_med_density = float(out["pop_density_hab_km2"].dropna().median())
    out["pop_density_hab_km2"] = (
        out["pop_density_hab_km2"].fillna(prov_med_density).fillna(nat_med_density)
    )
    out["population_2022"] = (
        out["population_2022"]
        .fillna((out["pop_density_hab_km2"] * out["area_km2"]).round(0))
        .astype(float)
    )
    return out


def _sample_canton_points(geom: Any, max_points: int = 5) -> list[tuple[float, float]]:
    """Sample up to ``max_points`` interior (lat, lon) coordinates within a polygon."""
    pts: list[tuple[float, float]] = []
    rep = geom.representative_point()
    pts.append((float(rep.y), float(rep.x)))
    cen = geom.centroid
    if geom.contains(cen):
        pts.append((float(cen.y), float(cen.x)))

    minx, miny, maxx, maxy = geom.bounds
    for fx, fy in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75), (0.5, 0.2), (0.5, 0.8)):
        if len(pts) >= max_points:
            break
        cand = Point(minx + (maxx - minx) * fx, miny + (maxy - miny) * fy)
        if geom.contains(cand):
            pts.append((float(cand.y), float(cand.x)))
    return pts


def fetch_elevation_metrics(
    cantons_gdf: gpd.GeoDataFrame,
    client: httpx.Client,
    cache_path: Path,
    batch_size: int = 100,
) -> pd.DataFrame:
    """Query Open-Meteo Copernicus/SRTM DEM elevation for sampled interior points per canton.

    Args:
        cantons_gdf: Cantons GeoDataFrame in EPSG:4326.
        client: Active ``httpx.Client``.
        cache_path: JSON/Parquet cache path to avoid repeated API calls.
        batch_size: Coordinates per HTTP GET request (Open-Meteo max ~100).

    Returns:
        DataFrame with ``pcode``, ``elevation_mean_m``, ``elevation_min_m``,
        ``elevation_max_m``, ``lowland_fraction_lt300m``, and ``lowland_score``.
    """
    if cache_path.exists():
        cached = pd.read_parquet(cache_path)
        if not cached.empty and cached["elevation_mean_m"].isna().sum() == 0:
            return cached
        logger.warning(
            "Cached elevation file has %d missing cantons; re-fetching from Open-Meteo.",
            int(cached["elevation_mean_m"].isna().sum()),
        )

    coords: list[tuple[float, float]] = []
    owner_pcodes: list[str] = []
    for _, row in cantons_gdf.iterrows():
        pts = _sample_canton_points(row.geometry, max_points=5)
        for lat, lon in pts:
            coords.append((lat, lon))
            owner_pcodes.append(str(row["pcode"]))

    elevations: list[float] = []
    for start in range(0, len(coords), batch_size):
        if start > 0:
            time.sleep(0.8)
        batch = coords[start : start + batch_size]
        lats = ",".join(f"{lat:.5f}" for lat, _ in batch)
        lons = ",".join(f"{lon:.5f}" for _, lon in batch)
        vals: list[float | None] | None = None
        for attempt in range(4):
            try:
                resp = client.get(
                    OPEN_METEO_ELEVATION_URL,
                    params={"latitude": lats, "longitude": lons},
                    timeout=30.0,
                )
                if resp.status_code == 429:
                    wait_s = 2.5 * (attempt + 1)
                    logger.warning("Open-Meteo 429 at batch %d; sleeping %.1fs", start, wait_s)
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                raw_vals = resp.json().get("elevation", [])
                vals = raw_vals if len(raw_vals) == len(batch) else [None] * len(batch)
                break
            except Exception as exc:
                logger.warning(
                    "Open-Meteo batch %d attempt %d failed (%s)", start, attempt + 1, exc
                )
                time.sleep(1.5 * (attempt + 1))
        if vals is None:
            vals = [None] * len(batch)
        elevations.extend([float(v) if v is not None else np.nan for v in vals])

    pt_df = pd.DataFrame({"pcode": owner_pcodes, "elev_m": elevations})
    agg = pt_df.groupby("pcode", as_index=False).agg(
        elevation_mean_m=("elev_m", "mean"),
        elevation_min_m=("elev_m", "min"),
        elevation_max_m=("elev_m", "max"),
        lowland_fraction_lt300m=(
            "elev_m",
            lambda s: float(np.mean(s.dropna() < 300.0)) if s.notna().any() else np.nan,
        ),
    )
    # Smooth lowland susceptibility score [0, 100]: high when mean elevation < 300m & min low
    mean_e = agg["elevation_mean_m"].fillna(1000.0).clip(lower=0.0)
    min_e = agg["elevation_min_m"].fillna(mean_e).clip(lower=0.0)
    elev_factor = 100.0 * np.exp(-mean_e / 450.0)
    min_factor = 100.0 * np.exp(-min_e / 250.0)
    frac_factor = 100.0 * agg["lowland_fraction_lt300m"].fillna(0.0)
    agg["lowland_score"] = (
        (0.45 * elev_factor + 0.35 * frac_factor + 0.20 * min_factor).clip(0.0, 100.0).round(2)
    )
    agg["elevation_mean_m"] = agg["elevation_mean_m"].round(1)
    agg["elevation_min_m"] = agg["elevation_min_m"].round(1)
    agg["elevation_max_m"] = agg["elevation_max_m"].round(1)
    agg["lowland_fraction_lt300m"] = agg["lowland_fraction_lt300m"].round(3)

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    agg.to_parquet(cache_path, index=False)
    return agg


def fetch_and_process_exposure(
    paths: ProjectPaths = DEFAULT_PATHS,
    force_download: bool = False,
) -> pd.DataFrame:
    """Build cantonal population density and lowland exposure dataset.

    Args:
        paths: Project filesystem paths container.
        force_download: If True, re-download Censo 2022 and re-query elevation DEM.

    Returns:
        Exposure DataFrame saved to ``paths.canton_exposure_parquet``.
    """
    paths.ensure_dirs()
    raw_dir = paths.data_raw / "exposure"
    raw_dir.mkdir(parents=True, exist_ok=True)
    censo_path = raw_dir / "censo2022_poblacion_canton.csv"
    elev_cache = raw_dir / "open_meteo_elevation_cantons.parquet"

    if force_download and elev_cache.exists():
        elev_cache.unlink()

    cantons_gdf = gpd.read_file(paths.cantons_geojson).to_crs("EPSG:4326")

    with httpx.Client(headers=DEFAULT_HTTP_HEADERS, follow_redirects=True, timeout=45.0) as client:
        if force_download or not censo_path.exists():
            try:
                logger.info("Downloading INEC Censo 2022 canton population table...")
                resp = client.get(CENSO2022_URL)
                resp.raise_for_status()
                censo_path.write_bytes(resp.content)
            except Exception as exc:
                logger.warning("Censo 2022 mirror failed (%s); falling back to HDX ADM1 pop.", exc)
                resp = client.get(HDX_POP_ADM1_FALLBACK_URL)
                resp.raise_for_status()
                censo_path.write_bytes(resp.content)

        raw_bytes = censo_path.read_bytes()
        try:
            censo_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            censo_text = raw_bytes.decode("cp1252", errors="replace")
        censo_df = parse_censo2022_csv(censo_text)
        exposure = match_canton_population(cantons_gdf, censo_df)

        elev_df = fetch_elevation_metrics(cantons_gdf, client, elev_cache)

    exposure = exposure.merge(elev_df, on="pcode", how="left")
    # Log-scaled density score [0, 100] anchored at p99 to keep Guayaquil/Quito from crushing scale
    log_d = np.log1p(exposure["pop_density_hab_km2"].clip(lower=0.0))
    d_max = float(np.nanpercentile(log_d, 99)) if len(log_d) else 1.0
    exposure["density_score"] = (100.0 * (log_d / max(d_max, 1e-6))).clip(0.0, 100.0).round(2)

    exposure.to_parquet(paths.canton_exposure_parquet, index=False)

    non_znd = exposure[~exposure["is_znd"]]
    match_rate = float(non_znd["pop_matched"].mean()) if len(non_znd) else 0.0
    update_manifest(
        "censo2022_raw",
        CENSO2022_URL,
        censo_path,
        {"provider": "INEC Censo 2022 Tabulado 1.1 (public CSV mirror)"},
        paths.manifest_file,
    )
    update_manifest(
        "canton_exposure",
        OPEN_METEO_ELEVATION_URL,
        paths.canton_exposure_parquet,
        {
            "provider": "INEC Censo 2022 + Open-Meteo DEM (Copernicus/SRTM)",
            "cantons_total": int(len(exposure)),
            "population_total": int(exposure["population_2022"].sum()),
            "census_match_rate_non_znd": round(match_rate, 4),
        },
        paths.manifest_file,
    )
    logger.info(
        "Built cantonal exposure for %d cantons (total pop=%d, census match=%.1f%%)",
        len(exposure),
        int(exposure["population_2022"].sum()),
        match_rate * 100.0,
    )
    return exposure
