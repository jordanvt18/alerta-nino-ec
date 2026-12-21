from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import pandas as pd
from shapely.geometry import box

from alerta_nino_ec.data.boundaries import (
    _compute_area_and_centroids,
    _simplify_geometries,
    _try_hdx_codab,
    normalize_admin_name,
)
from alerta_nino_ec.data.exposure import (
    _sample_canton_points,
    fetch_elevation_metrics,
    match_canton_population,
    parse_censo2022_csv,
)
from alerta_nino_ec.data.manifest import load_manifest, sha256_file, update_manifest
from alerta_nino_ec.data.precipitation import (
    _assign_provinces_to_stations,
    aggregate_chirps_dekads_polars,
    aggregate_ghcn_daily_to_monthly,
    compute_inamhi_chirps_validation,
    parse_ghcn_stations_ecuador,
    write_partitioned_parquet,
)


def test_parse_ghcn_and_aggregate_monthly() -> None:
    stations_txt = (
        "ECM00084135  -1.0330  -80.4500   60.0    PORTOVIEJO\n"
        "USW00094728  40.7789  -73.9692   39.6    NEW YORK\n"
    )
    st_df = parse_ghcn_stations_ecuador(stations_txt)
    assert len(st_df) == 1
    assert st_df.loc[0, "station_id"] == "ECM00084135"

    lines = ["STATION,DATE,PRCP"]
    for day in range(1, 26):
        lines.append(f"ECM00084135,2023-03-{day:02d},100")  # 10.0 mm/day
    for day in range(1, 10):
        lines.append(f"ECM00084135,2023-04-{day:02d},50")  # incomplete month (<20 days)
    monthly = aggregate_ghcn_daily_to_monthly("\n".join(lines), st_df.iloc[0].to_dict())
    assert len(monthly) == 1
    assert monthly.loc[0, "precip_mm"] == 250.0


def test_chirps_dekadal_aggregation_and_partitioning(tmp_path: Path) -> None:
    csv_path = tmp_path / "chirps_sample.csv"
    csv_path.write_text(
        "date,adm_level,adm_id,PCODE,n_pixels,rfh,rfh_avg,r1h,r1h_avg,r3h,r3h_avg,rfq,r1q,r3q,version\n"
        "2024-01-01,1,1,EC09,200,50.0,30.0,,,,,,,,final\n"
        "2024-01-11,1,1,EC09,200,60.0,30.0,,,,,,,,final\n"
        "2024-01-21,1,1,EC09,200,40.0,30.0,,,,,,,,prelim\n"
        "2024-02-01,1,1,EC09,200,90.0,30.0,,,,,,,,final\n"
        "2024-02-11,1,1,EC09,200,99.0,30.0,,,,,,,,forecast\n",
        encoding="utf-8",
    )
    pl_out = aggregate_chirps_dekads_polars(csv_path, adm_level=1)
    assert len(pl_out) == 1  # Feb excluded (only 1 non-forecast dekad)
    assert pl_out["precip_mm"][0] == 150.0
    assert pl_out["version"][0] == "prelim"

    part_dir = tmp_path / "parquet_parts"
    n_files = write_partitioned_parquet(pl_out, part_dir, ("station_id", "year"))
    assert n_files == 1
    assert (part_dir / "station_id=EC09" / "year=2024").exists()


def test_station_spatial_assign_and_chirps_xval(tmp_path: Path) -> None:
    provs = gpd.GeoDataFrame(
        {"pcode": ["EC09"], "geometry": [box(-80.5, -2.6, -79.4, -1.5)]},
        crs="EPSG:4326",
    )
    prov_path = tmp_path / "provs.geojson"
    provs.to_file(prov_path, driver="GeoJSON")

    stations = pd.DataFrame(
        {
            "station_id": ["EC1", "EC2"],
            "station_name": ["INSIDE", "OUTSIDE_NEAR"],
            "lat": [-2.17, -2.17],
            "lon": [-79.92, -80.60],  # triggers nearest-province fallback
        }
    )
    assigned = _assign_provinces_to_stations(stations, prov_path)
    assert (assigned["prov_pcode"] == "EC09").all()

    dates = pd.date_range("2020-01-01", periods=15, freq="MS")
    st_monthly = pd.DataFrame(
        {
            "station_id": ["EC1"] * 15,
            "station_name": ["INSIDE"] * 15,
            "prov_pcode": ["EC09"] * 15,
            "date": dates,
            "precip_mm": [10.0 + i * 5.0 for i in range(15)],
        }
    )
    chirps_monthly = pd.DataFrame(
        {
            "station_id": ["EC09"] * 15,
            "date": dates,
            "precip_mm": [12.0 + i * 4.8 for i in range(15)],
        }
    )
    xval = compute_inamhi_chirps_validation(st_monthly, chirps_monthly)
    assert xval["stations_compared"] == 1
    assert xval["pooled_pearson_r"] > 0.99
    assert (
        compute_inamhi_chirps_validation(pd.DataFrame(), chirps_monthly)["stations_compared"] == 0
    )


def test_boundaries_helpers_and_codab_zip(tmp_path: Path) -> None:
    adm1 = gpd.GeoDataFrame(
        {
            "adm1_srcid": ["EC09", "EC90"],
            "adm1_name": ["Guayas", "Zona No Delimitada"],
            "geometry": [box(-80.2, -2.5, -79.6, -1.8), box(-79.5, -2.0, -79.4, -1.9)],
        },
        crs="EPSG:4326",
    )
    adm2 = gpd.GeoDataFrame(
        {
            "adm2_srcid": ["EC0901", "EC9001"],
            "adm1_srcid": ["EC09", "EC90"],
            "adm2_name": ["Guayaquil", "El Piedrero"],
            "adm1_name": ["Guayas", "Zona No Delimitada"],
            "geometry": [box(-80.2, -2.5, -79.6, -1.8), box(-79.5, -2.0, -79.4, -1.9)],
        },
        crs="EPSG:4326",
    )

    simp = _simplify_geometries(adm1, tolerance=0.004)
    metrics = _compute_area_and_centroids(simp)
    assert (metrics["area_km2"] > 0).all()
    assert metrics["centroid_lat"].notna().all()

    zip_path = tmp_path / "ecu_admin_boundaries.geojson.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ecu_admin1.geojson", adm1.to_json())
        zf.writestr("ecu_admin2.geojson", adm2.to_json())
    zip_path.write_bytes(buf.getvalue())

    with httpx.Client() as client:
        res = _try_hdx_codab(client, tmp_path)
    assert res is not None
    p_gdf, c_gdf, _, src_name = res
    assert "COD-AB" in src_name
    assert len(p_gdf) == 1  # EC90 filtered out of provinces
    assert len(c_gdf) == 2
    assert c_gdf.loc[c_gdf["pcode"] == "EC9001", "is_znd"].iloc[0]


def test_normalize_admin_name_censo_match_and_elevation_retry(
    tmp_path: Path, monkeypatch: Any
) -> None:
    assert normalize_admin_name("Baños de Agua Santa") == "banos de agua santa"
    assert normalize_admin_name("Simón Bolívar-Guayas") == "simon bolivar guayas"

    censo_csv = (
        ",,,,,, \n"
        ',Total Nacional,Nacional,Nacional,"16,938,986",,\n'
        ',Guayas,Total Guayas,Total Guayas,"4,391,923",,\n'
        ',Guayas,Guayaquil,Total Guayaquil,"2,746,403",,\n'
        ',Guayas,Guayaquil,Urbana,"2,650,288",,\n'
        ',Guayas,General Antonio Elizalde,Total General Antonio Elizalde,"11,810",,\n'
    )
    parsed = parse_censo2022_csv(censo_csv)
    assert len(parsed) == 2

    cantons = gpd.GeoDataFrame(
        {
            "pcode": ["EC0901", "EC0915", "EC9001"],
            "canton": ["Guayaquil", "Bucay", "El Piedrero"],
            "prov_pcode": ["EC09", "EC09", "EC90"],
            "provincia": ["Guayas", "Guayas", "Zona No Delimitada"],
            "region": ["Costa", "Costa", "No delimitada"],
            "is_znd": [False, False, True],
            "area_km2": [4000.0, 150.0, 100.0],
            "centroid_lat": [-2.17, -2.19, -2.20],
            "centroid_lon": [-79.92, -79.13, -79.35],
            "geometry": [
                box(-80.2, -2.4, -79.7, -1.9),
                box(-79.2, -2.3, -79.0, -2.1),
                box(-79.4, -2.3, -79.3, -2.1),
            ],
        },
        crs="EPSG:4326",
    )
    matched = match_canton_population(cantons, parsed)
    assert matched.loc[0, "population_2022"] == 2_746_403.0
    assert matched.loc[1, "population_2022"] == 11_810.0  # via alias Bucay
    assert bool(matched.loc[2, "pop_imputed"]) is True

    pts = _sample_canton_points(cantons.geometry.iloc[0], max_points=5)
    assert 1 <= len(pts) <= 5

    # Mock Open-Meteo returning 429 once then 200 OK
    monkeypatch.setattr("alerta_nino_ec.data.exposure.time.sleep", lambda _s: None)
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        n_coords = len(request.url.params["latitude"].split(","))
        return httpx.Response(200, json={"elevation": [25.0] * n_coords})

    cache_path = tmp_path / "elev.parquet"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        elev_df = fetch_elevation_metrics(cantons, client, cache_path, batch_size=50)
    assert calls["count"] == 2
    assert len(elev_df) == 3
    assert (elev_df["elevation_mean_m"] == 25.0).all()
    assert elev_df["lowland_score"].iloc[0] > 80.0

    # Manifest roundtrip + missing file default
    manifest_file = tmp_path / "manifest.json"
    assert load_manifest(manifest_file)["datasets"] == {}
    dummy = tmp_path / "sample.txt"
    dummy.write_text("alerta-nino-ec", encoding="utf-8")
    m = update_manifest("sample", "https://example.com", dummy, manifest_path=manifest_file)
    assert m["datasets"]["sample"]["sha256"] == sha256_file(dummy)
