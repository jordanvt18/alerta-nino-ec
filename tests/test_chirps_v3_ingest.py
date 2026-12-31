from __future__ import annotations

import io
import struct
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import numpy as np
import pytest
from PIL import Image
from shapely.geometry import box

from alerta_nino_ec.config import ProjectPaths
from alerta_nino_ec.data.chirps_v3_ingest import (
    ECUADOR_GRID_SPEC,
    build_area_weighted_grid_weights,
    decode_lzw_float32_tile,
    extract_zonal_means,
    ingest_chirps_v3_staging,
    parse_geotiff_ifd_metadata,
)


def _make_single_strip_lzw_tile(arr: np.ndarray[Any, Any]) -> bytes:
    """Compress a float32 2D array into raw strip bytes using Pillow TIFF LZW."""
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.float32), mode="F").save(
        buf, format="TIFF", compression="tiff_lzw"
    )
    tiff_bytes = buf.getvalue()
    endian = "<" if tiff_bytes[:2] == b"II" else ">"
    ifd_off = struct.unpack(endian + "I", tiff_bytes[4:8])[0]
    n_ent = struct.unpack(endian + "H", tiff_bytes[ifd_off : ifd_off + 2])[0]
    strip_off = 0
    strip_cnt = 0
    for i in range(n_ent):
        pos = ifd_off + 2 + i * 12
        tag, typ, cnt, val = struct.unpack(endian + "HHII", tiff_bytes[pos : pos + 12])
        if tag == 273:
            strip_off = (
                val if cnt == 1 else struct.unpack(endian + "I", tiff_bytes[val : val + 4])[0]
            )
        elif tag == 279:
            strip_cnt = (
                val if cnt == 1 else struct.unpack(endian + "I", tiff_bytes[val : val + 4])[0]
            )
    assert strip_cnt > 0
    return tiff_bytes[strip_off : strip_off + strip_cnt]


def _make_synthetic_cog_header() -> bytes:
    """Build a minimal little-endian TIFF/COG header with GeoTIFF & tile tags."""
    # Header (8) + IFD at 8: 2 + 11*12 + 4 = 138 -> extra data starts at 146
    extra_off = 8 + 2 + 11 * 12 + 4
    scale_bytes = struct.pack("<3d", 0.05, 0.05, 0.0)
    tie_bytes = struct.pack("<6d", 0.0, 0.0, 0.0, -180.0, 60.0, 0.0)
    tile_offs = struct.pack("<2I", 4096, 8192)
    tile_cnts = struct.pack("<2I", 1024, 2048)
    nodata_bytes = b"-9999\x00"
    geokeys = struct.pack("<8H", 1, 1, 0, 1, 2048, 0, 1, 4326)

    scale_off = extra_off
    tie_off = scale_off + len(scale_bytes)
    to_off = tie_off + len(tie_bytes)
    tc_off = to_off + len(tile_offs)
    nd_off = tc_off + len(tile_cnts)
    gk_off = nd_off + len(nodata_bytes)

    entries = [
        (256, 4, 1, 7200),
        (257, 4, 1, 2400),
        (258, 3, 1, 32),
        (259, 3, 1, 5),
        (322, 4, 1, 512),
        (323, 4, 1, 512),
        (324, 4, 2, to_off),
        (325, 4, 2, tc_off),
        (33550, 12, 3, scale_off),
        (33922, 12, 6, tie_off),
        (34735, 3, 8, gk_off),
        (42113, 2, len(nodata_bytes), nd_off),
    ]
    # Recompute offset for 12 entries
    extra_off = 8 + 2 + len(entries) * 12 + 4
    scale_off = extra_off
    tie_off = scale_off + len(scale_bytes)
    to_off = tie_off + len(tie_bytes)
    tc_off = to_off + len(tile_offs)
    nd_off = tc_off + len(tile_cnts)
    gk_off = nd_off + len(nodata_bytes)

    entries = [
        (256, 4, 1, 7200),
        (257, 4, 1, 2400),
        (258, 3, 1, 32),
        (259, 3, 1, 5),
        (322, 4, 1, 512),
        (323, 4, 1, 512),
        (324, 4, 2, to_off),
        (325, 4, 2, tc_off),
        (33550, 12, 3, scale_off),
        (33922, 12, 6, tie_off),
        (34735, 3, 8, gk_off),
        (42113, 2, len(nodata_bytes), nd_off),
    ]
    buf = bytearray(b"II*\x00" + struct.pack("<I", 8))
    buf += struct.pack("<H", len(entries))
    for tag, typ, cnt, val in entries:
        buf += struct.pack("<HHII", tag, typ, cnt, val)
    buf += struct.pack("<I", 0)
    buf += scale_bytes + tie_bytes + tile_offs + tile_cnts + nodata_bytes + geokeys
    return bytes(buf)


def test_decode_lzw_float32_tile_roundtrip_with_nodata() -> None:
    arr = np.array(
        [
            [-9999.0, 0.0, 12.5, 100.25],
            [50.0, -9999.0, 220.75, 5.125],
            [0.0, 1.5, 3.25, 4.75],
            [10.0, 20.0, 30.0, -9999.0],
        ],
        dtype=np.float32,
    )
    raw_strip = _make_single_strip_lzw_tile(arr)
    decoded = decode_lzw_float32_tile(raw_strip, width=4, height=4, compression=5)
    assert decoded.shape == (4, 4)
    assert decoded.dtype == np.float32
    assert np.array_equal(decoded, arr)


def test_parse_geotiff_ifd_metadata_extracts_cog_tags() -> None:
    hdr = _make_synthetic_cog_header()
    meta = parse_geotiff_ifd_metadata(hdr)
    assert meta["width"] == 7200
    assert meta["height"] == 2400
    assert meta["tile_width"] == 512
    assert meta["tile_length"] == 512
    assert meta["compression"] == 5
    assert meta["tile_offsets"] == (4096, 8192)
    assert meta["tile_byte_counts"] == (1024, 2048)
    assert meta["pixel_scale"][:2] == pytest.approx((0.05, 0.05))
    assert meta["tiepoint"][3:5] == pytest.approx((-180.0, 60.0))
    assert meta["epsg"] == 4326
    assert meta["nodata"] == -9999.0


def test_area_weighted_zonal_means_handles_subpixel_and_ocean_nodata() -> None:
    grid_spec = {"x0": -80.0, "y0": 0.0, "dx": 0.05, "dy": 0.05, "nrows": 4, "ncols": 4}
    # 1) Regular 2x2 cell block covering [-80.00..-79.90] x [-0.10..0.00]
    poly_block = box(-80.0, -0.10, -79.90, 0.0)
    # 2) Tiny sub-pixel polygon strictly inside cell (1,1), missing center (-79.925, -0.075)
    poly_tiny = box(-79.948, -0.098, -79.938, -0.088)
    # 3) Partial-ocean island polygon straddling cells (0,2)=land and (0,3)=NoData ocean
    poly_island = box(-79.90, -0.05, -79.80, 0.0)

    gdf = gpd.GeoDataFrame(
        {
            "pcode": ["EC_BLK", "EC_TINY", "EC_ISL"],
            "geometry": [poly_block, poly_tiny, poly_island],
        },
        crs="EPSG:4326",
    )
    ids, w_mat, cov_df = build_area_weighted_grid_weights(gdf, "pcode", grid_spec)
    assert ids == ["EC_BLK", "EC_ISL", "EC_TINY"]
    assert int(cov_df.loc[cov_df["station_id"] == "EC_TINY", "n_cells_touching"].iloc[0]) == 1

    arr = np.full((4, 4), 100.0, dtype=np.float32)
    arr[0, 0] = 10.0
    arr[0, 1] = 20.0
    arr[1, 0] = 30.0
    arr[1, 1] = 40.0
    arr[0, 2] = 55.0
    arr[0, 3] = -9999.0  # ocean NoData

    res = extract_zonal_means(arr, ids, w_mat)
    by_id = res.set_index("station_id")

    # cos(lat) at -0.025 vs -0.075 gives exact weighted average close to 25.0
    assert by_id.loc["EC_BLK", "precip_mm"] == pytest.approx(25.0, abs=0.05)
    assert by_id.loc["EC_BLK", "valid_weight_fraction"] == pytest.approx(1.0)
    # Tiny sub-pixel polygon must pick up cell (1,1) = 40.0 (never NaN!)
    assert by_id.loc["EC_TINY", "precip_mm"] == pytest.approx(40.0, abs=1e-4)
    assert by_id.loc["EC_TINY", "n_valid_cells"] == 1
    # Ocean cell excluded and land cell renormalized to 55.0 with ~50% nodata_fraction
    assert by_id.loc["EC_ISL", "precip_mm"] == pytest.approx(55.0, abs=1e-4)
    assert by_id.loc["EC_ISL", "nodata_fraction"] == pytest.approx(0.5, abs=0.02)

    # Unexpected negative non-NoData value must raise ValueError
    bad_arr = arr.copy()
    bad_arr[0, 0] = -12.5
    with pytest.raises(ValueError, match="negative"):
        extract_zonal_means(bad_arr, ids, w_mat)


def test_ingest_chirps_v3_staging_uses_incremental_cache_with_zero_http(
    tmp_path: Path, monkeypatch: Any
) -> None:
    paths = ProjectPaths(
        root=tmp_path,
        data_raw=tmp_path / "data" / "raw",
        data_processed=tmp_path / "data" / "processed",
        data_manifests=tmp_path / "data" / "manifests",
        models=tmp_path / "models",
        reports=tmp_path / "reports",
    )
    paths.ensure_dirs()

    provs = gpd.GeoDataFrame(
        {
            "pcode": ["EC09", "EC20"],
            "provincia": ["Guayas", "Galápagos"],
            "region": ["Costa", "Insular"],
            "geometry": [box(-80.2, -2.5, -79.5, -1.8), box(-91.2, -1.0, -90.5, -0.3)],
        },
        crs="EPSG:4326",
    )
    cants = gpd.GeoDataFrame(
        {
            "pcode": ["EC0901", "EC2003"],
            "canton": ["Guayaquil", "Santa Cruz"],
            "prov_pcode": ["EC09", "EC20"],
            "provincia": ["Guayas", "Galápagos"],
            "region": ["Costa", "Insular"],
            "is_znd": [False, False],
            "geometry": [box(-80.05, -2.3, -79.8, -2.0), box(-90.55, -0.78, -90.15, -0.45)],
        },
        crs="EPSG:4326",
    )
    provs.to_file(paths.provinces_geojson, driver="GeoJSON")
    cants.to_file(paths.cantons_geojson, driver="GeoJSON")

    cache_dir = paths.chirps_v3_staging_dir / "raw_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    nrows = int(ECUADOR_GRID_SPEC["nrows"])
    ncols = int(ECUADOR_GRID_SPEC["ncols"])
    synth = np.full((nrows, ncols), 75.0, dtype=np.float32)
    np.savez_compressed(cache_dir / "chirps-v3.0.2026.11.npz", precip=synth)
    (cache_dir / "chirps-v3.0.2026.11.meta.json").write_text(
        '{"filename":"chirps-v3.0.2026.11.cog","date":"2026-11-01","version":"final",'
        '"is_preliminary":false,"bytes_fetched":1234,"source_url":"https://example.org/c.cog",'
        '"published_at_utc":"2026-12-16T21:25:25+00:00",'
        '"downloaded_at_utc":"2026-12-31T20:00:00+00:00","crop_sha256":"' + "a" * 64 + '"}',
        encoding="utf-8",
    )

    def _forbid_http(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("HTTP should not be called when month crop is cached")

    monkeypatch.setattr(httpx.Client, "get", _forbid_http)

    summary = ingest_chirps_v3_staging(
        paths,
        source="cog",
        months=["2026-11"],
        max_workers=1,
        verify_parity=False,
        check_prelim=False,
        fetch_diagnostics=False,
    )
    assert summary["months_processed"] == 1
    assert summary["cache_hits"] == 1
    assert summary["network_downloads"] == 0
    assert paths.chirps_v3_provincial_parquet.exists()
    assert paths.chirps_v3_cantonal_parquet.exists()
    assert (paths.chirps_v3_staging_dir / "staging_manifest.json").exists()
