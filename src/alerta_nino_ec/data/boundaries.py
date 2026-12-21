"""Download and standardize Ecuador provincial (ADM1) and cantonal (ADM2) boundaries.

Attempts GADM 4.1 first, then automatically falls back to HDX OCHA COD-AB
(exact ``EC01``–``EC24`` / ``EC0101``–``EC2403`` PCODEs matching CHIRPS v2) and
finally geoBoundaries gbOpen.
"""

from __future__ import annotations

import io
import logging
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import pandas as pd
from shapely.geometry.base import BaseGeometry

from alerta_nino_ec.config import (
    DEFAULT_HTTP_HEADERS,
    DEFAULT_PATHS,
    ECUADOR_PROVINCES,
    GADM_URLS,
    GEOBOUNDARIES_URLS,
    HDX_CODAB_URL,
    ProjectPaths,
)
from alerta_nino_ec.data.manifest import update_manifest

logger = logging.getLogger(__name__)

# Equal-area projection for reliable km² area calculation across mainland & Galápagos
EQUAL_AREA_CRS = "EPSG:6933"


def normalize_admin_name(name: str | None) -> str:
    """Normalize an Ecuadorian province or canton name for matching.

    Strips accents, lowercases, replaces hyphens/punctuation with spaces, and
    collapses whitespace.

    Args:
        name: Raw administrative unit name.

    Returns:
        Normalized ASCII uppercase/lowercase key (lowercase alphanumeric words).
    """
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", str(name))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    cleaned = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in text.lower())
    return " ".join(cleaned.split())


_PROV_NAME_TO_PCODE: dict[str, str] = {
    normalize_admin_name(prov_name): pcode for pcode, (prov_name, _) in ECUADOR_PROVINCES.items()
}


def _compute_area_and_centroids(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add ``area_km2``, ``centroid_lat``, and ``centroid_lon`` columns."""
    out = gdf.to_crs("EPSG:4326").copy()
    equal_area = out.to_crs(EQUAL_AREA_CRS)
    out["area_km2"] = (equal_area.geometry.area / 1e6).round(2)
    rep_pts_ea = equal_area.geometry.representative_point()
    rep_pts_ll = gpd.GeoSeries(rep_pts_ea, crs=EQUAL_AREA_CRS).to_crs("EPSG:4326")
    out["centroid_lat"] = rep_pts_ll.y.round(5)
    out["centroid_lon"] = rep_pts_ll.x.round(5)
    return out


def _simplify_geometries(gdf: gpd.GeoDataFrame, tolerance: float = 0.004) -> gpd.GeoDataFrame:
    """Simplify polygon geometries while preserving topology and valid shapes."""
    out = gdf.copy()

    def _safe_simplify(geom: BaseGeometry) -> BaseGeometry:
        if geom is None or geom.is_empty:
            return geom
        simp = geom.simplify(tolerance, preserve_topology=True)
        return simp if simp.is_valid and not simp.is_empty else geom

    out["geometry"] = out.geometry.apply(_safe_simplify)
    return out


def _try_gadm(
    client: httpx.Client,
    raw_dir: Path,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, str] | None:
    """Attempt to download GADM 4.1 ADM1/ADM2 GeoJSON ZIP archives."""
    try:
        gdfs: dict[str, gpd.GeoDataFrame] = {}
        for level, url in GADM_URLS.items():
            resp = client.get(url, timeout=12.0)
            resp.raise_for_status()
            zip_path = raw_dir / f"gadm41_ECU_{level}.json.zip"
            zip_path.write_bytes(resp.content)
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                json_name = next(n for n in zf.namelist() if n.endswith(".json"))
                gdf = gpd.read_file(io.BytesIO(zf.read(json_name)))
            gdfs[level] = gdf

        adm1 = gdfs["adm1"].copy()
        adm1["pcode"] = adm1["NAME_1"].apply(
            lambda n: _PROV_NAME_TO_PCODE.get(normalize_admin_name(n), "")
        )
        adm1["provincia"] = adm1["pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", ""))[0])
        adm1["provincia"] = adm1["provincia"].where(adm1["provincia"] != "", adm1["NAME_1"])
        adm1["region"] = adm1["pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1])
        adm1 = adm1[adm1["pcode"] != ""].copy()

        adm2 = gdfs["adm2"].copy()
        adm2["prov_pcode"] = adm2["NAME_1"].apply(
            lambda n: _PROV_NAME_TO_PCODE.get(normalize_admin_name(n), "")
        )
        adm2["provincia"] = adm2["prov_pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", ""))[0])
        adm2["region"] = adm2["prov_pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1])
        adm2["canton"] = adm2["NAME_2"].astype(str)
        adm2["pcode"] = adm2.groupby("prov_pcode").cumcount().add(1).map(lambda i: f"{i:02d}")
        adm2["pcode"] = adm2["prov_pcode"] + adm2["pcode"]
        adm2["is_znd"] = adm2["prov_pcode"] == ""

        adm1 = adm1[["pcode", "provincia", "region", "geometry"]]
        adm2 = adm2[["pcode", "canton", "prov_pcode", "provincia", "region", "is_znd", "geometry"]]
        return adm1, adm2, "GADM 4.1"
    except Exception as exc:
        logger.warning("GADM 4.1 unavailable (%s); falling back to HDX COD-AB.", exc)
        return None


def _try_hdx_codab(
    client: httpx.Client,
    raw_dir: Path,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, Path, str] | None:
    """Download HDX OCHA COD-AB Ecuador boundaries matching CHIRPS v2 PCODEs."""
    zip_path = raw_dir / "ecu_admin_boundaries.geojson.zip"
    try:
        if not zip_path.exists():
            logger.info("Downloading HDX OCHA COD-AB Ecuador boundaries...")
            resp = client.get(HDX_CODAB_URL, timeout=90.0)
            resp.raise_for_status()
            zip_path.write_bytes(resp.content)

        with zipfile.ZipFile(zip_path) as zf:
            adm1_raw = gpd.read_file(io.BytesIO(zf.read("ecu_admin1.geojson")))
            adm2_raw = gpd.read_file(io.BytesIO(zf.read("ecu_admin2.geojson")))

        adm1 = pd.DataFrame(adm1_raw).copy()
        adm1_gdf = gpd.GeoDataFrame(adm1, geometry="geometry", crs=adm1_raw.crs)
        adm1_gdf["pcode"] = adm1_gdf["adm1_srcid"].astype(str).str.strip()
        adm1_gdf["is_znd"] = ~adm1_gdf["pcode"].isin(ECUADOR_PROVINCES)
        adm1_gdf["provincia"] = adm1_gdf["pcode"].map(
            lambda p: ECUADOR_PROVINCES.get(p, ("", ""))[0]
        )
        adm1_gdf["provincia"] = adm1_gdf["provincia"].where(
            adm1_gdf["provincia"] != "", adm1_gdf["adm1_name"].astype(str)
        )
        adm1_gdf["region"] = adm1_gdf["pcode"].map(
            lambda p: ECUADOR_PROVINCES.get(p, ("", "No delimitada"))[1]
        )
        adm1_gdf = adm1_gdf[~adm1_gdf["is_znd"]].copy()
        adm1_gdf = adm1_gdf[["pcode", "provincia", "region", "geometry"]].reset_index(drop=True)

        adm2_gdf = adm2_raw.copy()
        adm2_gdf["pcode"] = adm2_gdf["adm2_srcid"].astype(str).str.strip()
        adm2_gdf["prov_pcode"] = adm2_gdf["adm1_srcid"].astype(str).str.strip()
        adm2_gdf["canton"] = adm2_gdf["adm2_name"].astype(str).str.strip()
        adm2_gdf["is_znd"] = ~adm2_gdf["prov_pcode"].isin(ECUADOR_PROVINCES)
        adm2_gdf["provincia"] = adm2_gdf["prov_pcode"].map(
            lambda p: ECUADOR_PROVINCES.get(p, ("", ""))[0]
        )
        adm2_gdf["provincia"] = adm2_gdf["provincia"].where(
            adm2_gdf["provincia"] != "", adm2_gdf["adm1_name"].astype(str)
        )
        adm2_gdf["region"] = adm2_gdf["prov_pcode"].map(
            lambda p: ECUADOR_PROVINCES.get(p, ("", "No delimitada"))[1]
        )
        adm2_gdf = adm2_gdf[
            ["pcode", "canton", "prov_pcode", "provincia", "region", "is_znd", "geometry"]
        ].reset_index(drop=True)

        return adm1_gdf, adm2_gdf, zip_path, "HDX OCHA COD-AB (IGM/INEC)"
    except Exception as exc:
        logger.warning("HDX COD-AB unavailable (%s); falling back to geoBoundaries.", exc)
        return None


def _try_geoboundaries(
    client: httpx.Client,
    raw_dir: Path,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, Path, str]:
    """Tertiary fallback using geoBoundaries gbOpen API."""
    gdfs: dict[str, gpd.GeoDataFrame] = {}
    last_path = raw_dir / "geoboundaries_adm2.geojson"
    for level, api_url in GEOBOUNDARIES_URLS.items():
        meta = client.get(api_url, timeout=30.0).json()
        gj_resp = client.get(meta["simplifiedGeometryGeoJSON"], timeout=45.0)
        gj_resp.raise_for_status()
        out_path = raw_dir / f"geoboundaries_{level}.geojson"
        out_path.write_bytes(gj_resp.content)
        last_path = out_path
        gdfs[level] = gpd.read_file(out_path)

    adm1 = gdfs["adm1"].copy()
    adm1["pcode"] = adm1["shapeName"].apply(
        lambda n: _PROV_NAME_TO_PCODE.get(normalize_admin_name(n), "")
    )
    adm1["provincia"] = adm1["pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", ""))[0])
    adm1["region"] = adm1["pcode"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1])
    adm1 = adm1[adm1["pcode"] != ""][["pcode", "provincia", "region", "geometry"]].reset_index(
        drop=True
    )

    adm2 = gdfs["adm2"].copy()
    joined = gpd.sjoin(
        adm2.set_geometry(adm2.geometry.representative_point()),
        adm1[["pcode", "provincia", "region", "geometry"]].rename(columns={"pcode": "prov_pcode"}),
        how="left",
        predicate="within",
    )
    adm2["prov_pcode"] = joined["prov_pcode"].reindex(adm2.index).fillna("EC90")
    adm2["provincia"] = joined["provincia"].reindex(adm2.index).fillna("No delimitada")
    adm2["region"] = joined["region"].reindex(adm2.index).fillna("No delimitada")
    adm2["canton"] = adm2["shapeName"].astype(str).str.strip()
    adm2["pcode"] = adm2["prov_pcode"] + adm2.groupby("prov_pcode").cumcount().add(1).map(
        lambda i: f"{i:02d}"
    )
    adm2["is_znd"] = adm2["prov_pcode"] == "EC90"
    adm2 = adm2[
        ["pcode", "canton", "prov_pcode", "provincia", "region", "is_znd", "geometry"]
    ].reset_index(drop=True)
    return adm1, adm2, last_path, "geoBoundaries gbOpen (CC BY 3.0)"


def fetch_and_process_boundaries(
    paths: ProjectPaths = DEFAULT_PATHS,
    force_download: bool = False,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Fetch Ecuador ADM1/ADM2 boundaries and export simplified GeoJSONs.

    Args:
        paths: Project filesystem paths container.
        force_download: If True, bypass cached raw archive and re-download.

    Returns:
        Tuple ``(provinces_gdf, cantons_gdf)`` saved to ``paths.provinces_geojson``
        and ``paths.cantons_geojson``.
    """
    paths.ensure_dirs()
    raw_dir = paths.data_raw / "boundaries"
    raw_dir.mkdir(parents=True, exist_ok=True)

    if force_download:
        for existing in raw_dir.glob("*"):
            existing.unlink()

    fallback_reasons: list[str] = []
    source_name = ""
    source_url = ""
    raw_artifact: Path = raw_dir / "ecu_admin_boundaries.geojson.zip"

    with httpx.Client(headers=DEFAULT_HTTP_HEADERS, follow_redirects=True) as client:
        # 1) Primary: GADM 4.1 (unless cached COD-AB already present & not forcing)
        cached_codab = raw_dir / "ecu_admin_boundaries.geojson.zip"
        gadm_res = (
            None if (cached_codab.exists() and not force_download) else _try_gadm(client, raw_dir)
        )
        if gadm_res is not None:
            adm1, adm2, source_name = gadm_res
            source_url = GADM_URLS["adm2"]
            raw_artifact = raw_dir / "gadm41_ECU_adm2.json.zip"
        else:
            if not (cached_codab.exists() and not force_download):
                fallback_reasons.append("GADM 4.1 timed out or unreachable from environment")
            codab_res = _try_hdx_codab(client, raw_dir)
            if codab_res is not None:
                adm1, adm2, raw_artifact, source_name = codab_res
                source_url = HDX_CODAB_URL
            else:
                fallback_reasons.append("HDX OCHA COD-AB failed")
                adm1, adm2, raw_artifact, source_name = _try_geoboundaries(client, raw_dir)
                source_url = GEOBOUNDARIES_URLS["adm2"]

    adm1 = _compute_area_and_centroids(_simplify_geometries(adm1, tolerance=0.005))
    adm2 = _compute_area_and_centroids(_simplify_geometries(adm2, tolerance=0.004))

    # Stable ordering
    adm1 = adm1.sort_values("pcode").reset_index(drop=True)
    adm2 = adm2.sort_values("pcode").reset_index(drop=True)

    adm1.to_file(paths.provinces_geojson, driver="GeoJSON")
    adm2.to_file(paths.cantons_geojson, driver="GeoJSON")

    meta: dict[str, Any] = {
        "provider": source_name,
        "fallback_notes": fallback_reasons,
        "provinces_count": int(len(adm1)),
        "cantons_count": int(len(adm2)),
        "cantons_non_znd": int((~adm2["is_znd"]).sum()),
    }
    update_manifest("boundaries_raw", source_url, raw_artifact, meta, paths.manifest_file)
    update_manifest(
        "provinces_geojson", source_url, paths.provinces_geojson, meta, paths.manifest_file
    )
    update_manifest("cantons_geojson", source_url, paths.cantons_geojson, meta, paths.manifest_file)

    logger.info(
        "Saved %d provinces and %d cantons (source=%s)",
        len(adm1),
        len(adm2),
        source_name,
    )
    return adm1, adm2
