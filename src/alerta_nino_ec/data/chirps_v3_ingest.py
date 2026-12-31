"""Real parallel CHIRPS v3.0 staging ingestion and area-weighted zonal ETL for Ecuador.

Fetches official monthly CHIRPS v3.0 grids directly from UCSB Climate Hazards
Center (zero credentials, zero cloud services, CPU-only):
- ``cog`` mode (default): remote HTTP Range clipping of tiles 33 & 34 from
  ``monthly/global/cogs/chirps-v3.0.YYYY.MM.cog`` (~1.2 MiB/month vs ~4.0 MiB LATAM).
- ``latam`` mode: full download of ``monthly/latam/tifs/chirps-v3.0.YYYY.MM.tif``.

Both modes crop the exact same ``(144, 344)`` Ecuador window (mainland + Galápagos)
and extract exact ``intersection_area * cos(latitude)`` weighted zonal means for
all 24 provinces and all 224 cantons (221 + 3 ZND) using authorized HDX OCHA COD-AB
boundaries (CC BY-IGO, never GADM). Writes strictly to ``data/staging/chirps_v3/``.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import struct
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Literal

import geopandas as gpd
import httpx
import numpy as np
import pandas as pd
from PIL import Image
from scipy.sparse import csr_matrix
from shapely import make_valid
from shapely.geometry import box

from alerta_nino_ec.config import (
    CHIRPS_V3_PROVENANCE,
    CHIRPS_V3_URLS,
    DEFAULT_HTTP_HEADERS,
    ECUADOR_PROVINCES,
    ProjectPaths,
)
from alerta_nino_ec.data.manifest import sha256_file
from alerta_nino_ec.data.precipitation import write_partitioned_parquet

logger = logging.getLogger(__name__)

# Exact Ecuador + Galápagos window on CHIRPS v3.0 global 0.05° grid (origin -180, +60)
# lat: [+2.00, -5.20] -> global rows [1160, 1304) (144 rows)
# lon: [-92.20, -75.00] -> global cols [1756, 2100) (344 cols)
ECUADOR_GRID_SPEC: dict[str, float | int] = {
    "x0": -92.20,
    "y0": 2.00,
    "dx": 0.05,
    "dy": 0.05,
    "nrows": 144,
    "ncols": 344,
    "global_row_start": 1160,
    "global_col_start": 1756,
    "latam_row_start": 660,
    "latam_col_start": 556,
    "nodata": -9999.0,
}

_PILOT_MONTHS: tuple[str, ...] = (
    "1981-01",
    "1997-05",
    "1997-11",
    "1998-01",
    "1998-02",
    "1998-03",
    "1998-04",
    "1998-08",
    "2015-05",
    "2015-12",
    "2016-02",
    "2016-03",
    "2016-04",
    "2016-08",
    "2023-05",
    "2023-11",
    "2024-01",
    "2024-02",
    "2024-03",
    "2024-04",
    "2024-08",
    "2026-09",
    "2026-10",
    "2026-11",
)

_TIFF_TAG_READ_TYPES = {
    3: ("H", 2),  # SHORT
    4: ("I", 4),  # LONG
    12: ("d", 8),  # DOUBLE
}


def _http_date_to_iso(value: str | None) -> str | None:
    """Convert an HTTP Last-Modified header value to UTC ISO-8601."""
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)).isoformat()
    except (ValueError, TypeError):
        return value


def parse_geotiff_ifd_metadata(header_bytes: bytes) -> dict[str, Any]:
    """Parse key GeoTIFF and COG tiling tags from the first IFD of header bytes.

    Args:
        header_bytes: Leading bytes of a classic little/big-endian TIFF/COG file.

    Returns:
        Dictionary containing width, height, tile layout, pixel scale, tiepoint,
        compression, sample format, EPSG code, and NoData value.
    """
    if len(header_bytes) < 16:
        raise ValueError("TIFF header too short to parse IFD.")
    if header_bytes[:2] == b"II":
        endian = "<"
    elif header_bytes[:2] == b"MM":
        endian = ">"
    else:
        raise ValueError("Invalid TIFF byte-order marker.")

    magic, ifd_off = struct.unpack(endian + "HI", header_bytes[2:8])
    if magic != 42:
        raise ValueError(f"Unsupported TIFF magic number: {magic} (expected classic TIFF 42).")
    if ifd_off + 2 > len(header_bytes):
        raise ValueError(
            f"IFD offset {ifd_off} exceeds buffered header length {len(header_bytes)}."
        )

    n_entries = struct.unpack(endian + "H", header_bytes[ifd_off : ifd_off + 2])[0]
    raw_tags: dict[int, tuple[int, int, int, bytes]] = {}
    for idx in range(n_entries):
        pos = ifd_off + 2 + idx * 12
        if pos + 12 > len(header_bytes):
            break
        tag, typ, cnt, val_off = struct.unpack(endian + "HHII", header_bytes[pos : pos + 12])
        raw_tags[tag] = (typ, cnt, val_off, header_bytes[pos + 8 : pos + 12])

    def _read_ints(tag_id: int) -> tuple[int, ...]:
        if tag_id not in raw_tags:
            return ()
        typ, cnt, val_off, inline = raw_tags[tag_id]
        if typ not in (3, 4):
            return ()
        fmt_ch, elem_sz = _TIFF_TAG_READ_TYPES[typ]
        total = elem_sz * cnt
        if total <= 4:
            return tuple(struct.unpack(endian + f"{cnt}{fmt_ch}", inline[:total]))
        if val_off + total > len(header_bytes):
            raise ValueError(f"Tag {tag_id} array exceeds buffered header bytes.")
        return tuple(
            struct.unpack(endian + f"{cnt}{fmt_ch}", header_bytes[val_off : val_off + total])
        )

    def _read_doubles(tag_id: int) -> tuple[float, ...]:
        if tag_id not in raw_tags:
            return ()
        typ, cnt, val_off, _ = raw_tags[tag_id]
        if typ != 12:
            return ()
        total = 8 * cnt
        if val_off + total > len(header_bytes):
            raise ValueError(f"Tag {tag_id} double array exceeds buffered header bytes.")
        return tuple(struct.unpack(endian + f"{cnt}d", header_bytes[val_off : val_off + total]))

    def _read_ascii(tag_id: int) -> str | None:
        if tag_id not in raw_tags:
            return None
        typ, cnt, val_off, inline = raw_tags[tag_id]
        if typ != 2:
            return None
        raw = inline[:cnt] if cnt <= 4 else header_bytes[val_off : val_off + cnt]
        return raw.rstrip(b"\x00").decode("ascii", errors="replace").strip()

    def _scalar_int(tag_id: int, default: int = 0) -> int:
        vals = _read_ints(tag_id)
        return int(vals[0]) if vals else default

    geokeys = _read_ints(34735)
    epsg: int | None = None
    if len(geokeys) >= 4:
        n_keys = geokeys[3]
        for k in range(n_keys):
            base = 4 + k * 4
            if base + 3 < len(geokeys) and geokeys[base] == 2048 and geokeys[base + 1] == 0:
                epsg = int(geokeys[base + 3])
                break

    nodata_str = _read_ascii(42113)
    nodata_val: float | None = None
    if nodata_str:
        try:
            nodata_val = float(nodata_str)
        except ValueError:
            nodata_val = None

    return {
        "width": _scalar_int(256),
        "height": _scalar_int(257),
        "bits_per_sample": _scalar_int(258, 32),
        "compression": _scalar_int(259, 1),
        "predictor": _scalar_int(317, 1),
        "tile_width": _scalar_int(322),
        "tile_length": _scalar_int(323),
        "tile_offsets": _read_ints(324),
        "tile_byte_counts": _read_ints(325),
        "sample_format": _scalar_int(339, 3),
        "pixel_scale": _read_doubles(33550),
        "tiepoint": _read_doubles(33922),
        "epsg": epsg,
        "nodata": nodata_val,
    }


def decode_lzw_float32_tile(
    tile_bytes: bytes,
    width: int,
    height: int,
    compression: int = 5,
    predictor: int = 1,
) -> np.ndarray[Any, Any]:
    """Decode one raw TIFF tile payload (float32) via a minimal single-strip TIFF wrapper.

    Args:
        tile_bytes: Raw compressed or uncompressed tile bytes from a COG.
        width: Tile width in pixels.
        height: Tile height in pixels.
        compression: TIFF compression code (``5`` LZW, ``8`` Deflate, ``1`` None).
        predictor: TIFF predictor code (``1`` none).

    Returns:
        2D ``float32`` NumPy array of shape ``(height, width)``.
    """
    if compression not in (1, 5, 8):
        raise ValueError(f"Unsupported TIFF tile compression code: {compression}")
    entries = [
        (256, 4, 1, int(width)),  # ImageWidth
        (257, 4, 1, int(height)),  # ImageLength
        (258, 3, 1, 32),  # BitsPerSample
        (259, 3, 1, int(compression)),  # Compression
        (262, 3, 1, 1),  # PhotometricInterpretation (MinIsBlack)
        (273, 4, 1, 8 + 2 + 11 * 12 + 4),  # StripOffsets
        (277, 3, 1, 1),  # SamplesPerPixel
        (278, 4, 1, int(height)),  # RowsPerStrip
        (279, 4, 1, len(tile_bytes)),  # StripByteCounts
        (317, 3, 1, int(predictor)),  # Predictor
        (339, 3, 1, 3),  # SampleFormat (IEEE float)
    ]
    buf = bytearray(b"II*\x00" + struct.pack("<I", 8))
    buf += struct.pack("<H", len(entries))
    for tag, typ, cnt, val in entries:
        buf += struct.pack("<HHII", tag, typ, cnt, val)
    buf += struct.pack("<I", 0)
    buf += tile_bytes
    with Image.open(io.BytesIO(buf)) as im:
        arr = np.asarray(im, dtype=np.float32)
    if arr.shape != (height, width):
        raise ValueError(f"Decoded tile shape {arr.shape} != expected {(height, width)}.")
    return arr


def _get_with_retry(
    client: httpx.Client,
    url: str,
    headers: dict[str, str] | None = None,
    retries: int = 3,
    timeout: float = 45.0,
) -> httpx.Response:
    """HTTP GET with bounded exponential backoff for transient network blips."""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            resp = client.get(url, headers=headers, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(1.5 * (2**attempt))
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (2**attempt))
    assert last_exc is not None
    raise last_exc


def _validate_crop_array(crop: np.ndarray[Any, Any], label: str) -> None:
    """Ensure crop shape matches Ecuador spec and contains no invalid negative rainfall."""
    expected = (int(ECUADOR_GRID_SPEC["nrows"]), int(ECUADOR_GRID_SPEC["ncols"]))
    if crop.shape != expected:
        raise ValueError(f"{label}: crop shape {crop.shape} != expected {expected}.")
    bad_non_finite = (~np.isfinite(crop)).any()
    if bad_non_finite:
        raise ValueError(f"{label}: crop contains NaN or infinite values.")
    neg_real = (crop < 0.0) & (crop > -9000.0)
    if neg_real.any():
        bad_vals = np.unique(crop[neg_real])[:5]
        raise ValueError(f"{label}: unexpected negative non-NoData values {bad_vals}.")


def fetch_chirps_v3_ecuador_crop_cog(
    client: httpx.Client,
    filename: str,
    base_url: str | None = None,
) -> tuple[np.ndarray[Any, Any], dict[str, Any]]:
    """Fetch and clip Ecuador (mainland + Galápagos) from a global CHIRPS v3.0 COG via Range."""
    root = base_url or CHIRPS_V3_URLS["monthly_global_cogs"]
    url = f"{root.rstrip('/')}/{filename}"

    r_hdr = _get_with_retry(client, url, headers={"Range": "bytes=0-16383"})
    hdr_bytes = r_hdr.content
    meta = parse_geotiff_ifd_metadata(hdr_bytes)
    if meta["width"] != 7200 or meta["height"] != 2400:
        raise ValueError(
            f"{filename}: unexpected global COG dimensions {meta['width']}x{meta['height']}."
        )
    if meta["tile_width"] != 512 or meta["tile_length"] != 512:
        raise ValueError(
            f"{filename}: unexpected COG tile size {meta['tile_width']}x{meta['tile_length']}."
        )
    if meta["epsg"] not in (None, 4326):
        raise ValueError(f"{filename}: unexpected EPSG {meta['epsg']} (expected 4326).")
    if abs(meta["pixel_scale"][0] - 0.05) > 1e-4 or abs(meta["pixel_scale"][1] - 0.05) > 1e-4:
        raise ValueError(f"{filename}: unexpected pixel scale {meta['pixel_scale']}.")
    if abs(meta["tiepoint"][3] - (-180.0)) > 1e-4 or abs(meta["tiepoint"][4] - 60.0) > 1e-4:
        raise ValueError(f"{filename}: unexpected origin tiepoint {meta['tiepoint']}.")

    # Determine tiles overlapping Ecuador global window
    gr0 = int(ECUADOR_GRID_SPEC["global_row_start"])
    gc0 = int(ECUADOR_GRID_SPEC["global_col_start"])
    nrows = int(ECUADOR_GRID_SPEC["nrows"])
    ncols = int(ECUADOR_GRID_SPEC["ncols"])
    gr1 = gr0 + nrows
    gc1 = gc0 + ncols

    tw, th = meta["tile_width"], meta["tile_length"]
    tiles_per_row = (meta["width"] + tw - 1) // tw
    ty_vals = range(gr0 // th, (gr1 - 1) // th + 1)
    tx_vals = range(gc0 // tw, (gc1 - 1) // tw + 1)
    tile_indices = [ty * tiles_per_row + tx for ty in ty_vals for tx in tx_vals]

    offs = meta["tile_offsets"]
    cnts = meta["tile_byte_counts"]
    range_start = min(offs[ti] for ti in tile_indices)
    range_end = max(offs[ti] + cnts[ti] for ti in tile_indices) - 1

    r_tiles = _get_with_retry(client, url, headers={"Range": f"bytes={range_start}-{range_end}"})
    payload = r_tiles.content
    mosaic_h = len(ty_vals) * th
    mosaic_w = len(tx_vals) * tw
    mosaic = np.empty((mosaic_h, mosaic_w), dtype=np.float32)

    ty0 = min(ty_vals)
    tx0 = min(tx_vals)
    for ty in ty_vals:
        for tx in tx_vals:
            ti = ty * tiles_per_row + tx
            rel = offs[ti] - range_start
            t_bytes = payload[rel : rel + cnts[ti]]
            tile_arr = decode_lzw_float32_tile(
                t_bytes,
                tw,
                th,
                compression=meta["compression"],
                predictor=meta["predictor"],
            )
            ry = (ty - ty0) * th
            rx = (tx - tx0) * tw
            mosaic[ry : ry + th, rx : rx + tw] = tile_arr

    r_off = gr0 - ty0 * th
    c_off = gc0 - tx0 * tw
    crop = mosaic[r_off : r_off + nrows, c_off : c_off + ncols].astype(np.float32).copy()
    _validate_crop_array(crop, filename)

    bytes_fetched = len(hdr_bytes) + len(payload)
    crop_sha = hashlib.sha256(crop.tobytes()).hexdigest()
    return crop, {
        "filename": filename,
        "source_mode": "cog_range",
        "source_url": url,
        "bytes_fetched": int(bytes_fetched),
        "published_at_utc": _http_date_to_iso(r_hdr.headers.get("last-modified")),
        "etag": r_hdr.headers.get("etag"),
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "crop_sha256": crop_sha,
        "epsg": meta["epsg"] or 4326,
        "nodata": meta["nodata"] if meta["nodata"] is not None else -9999.0,
        "compression": meta["compression"],
    }


def fetch_chirps_v3_ecuador_crop_latam(
    client: httpx.Client,
    filename: str,
    base_url: str | None = None,
) -> tuple[np.ndarray[Any, Any], dict[str, Any]]:
    """Fetch full official LATAM GeoTIFF and clip the identical Ecuador window."""
    root = base_url or CHIRPS_V3_URLS["monthly_latam_tifs"]
    url = f"{root.rstrip('/')}/{filename}"
    resp = _get_with_retry(client, url, timeout=60.0)
    with Image.open(io.BytesIO(resp.content)) as im:
        tag_v2 = getattr(im, "tag_v2", {})
        tie = tag_v2.get(33922)
        scale = tag_v2.get(33550)
        if tie and (abs(tie[3] - (-120.0)) > 1e-4 or abs(tie[4] - 35.0) > 1e-4):
            raise ValueError(f"{filename}: unexpected LATAM tiepoint {tie}.")
        if scale and (abs(scale[0] - 0.05) > 1e-4 or abs(scale[1] - 0.05) > 1e-4):
            raise ValueError(f"{filename}: unexpected LATAM pixel scale {scale}.")
        arr = np.asarray(im, dtype=np.float32)

    r0 = int(ECUADOR_GRID_SPEC["latam_row_start"])
    c0 = int(ECUADOR_GRID_SPEC["latam_col_start"])
    nrows = int(ECUADOR_GRID_SPEC["nrows"])
    ncols = int(ECUADOR_GRID_SPEC["ncols"])
    crop = arr[r0 : r0 + nrows, c0 : c0 + ncols].astype(np.float32).copy()
    _validate_crop_array(crop, filename)
    crop_sha = hashlib.sha256(crop.tobytes()).hexdigest()
    return crop, {
        "filename": filename,
        "source_mode": "latam_tif",
        "source_url": url,
        "bytes_fetched": int(len(resp.content)),
        "published_at_utc": _http_date_to_iso(resp.headers.get("last-modified")),
        "etag": resp.headers.get("etag"),
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "crop_sha256": crop_sha,
        "epsg": 4326,
        "nodata": -9999.0,
    }


def _fetch_prelim_global_crop(
    client: httpx.Client,
    filename: str,
) -> tuple[np.ndarray[Any, Any], dict[str, Any]]:
    """Fetch a strictly newer preliminary monthly global GeoTIFF and crop Ecuador."""
    url = f"{CHIRPS_V3_URLS['prelim_monthly_global_tifs'].rstrip('/')}/{filename}"
    resp = _get_with_retry(client, url, timeout=90.0)
    with Image.open(io.BytesIO(resp.content)) as im:
        arr = np.asarray(im, dtype=np.float32)
    r0 = int(ECUADOR_GRID_SPEC["global_row_start"])
    c0 = int(ECUADOR_GRID_SPEC["global_col_start"])
    nrows = int(ECUADOR_GRID_SPEC["nrows"])
    ncols = int(ECUADOR_GRID_SPEC["ncols"])
    crop = arr[r0 : r0 + nrows, c0 : c0 + ncols].astype(np.float32).copy()
    _validate_crop_array(crop, filename)
    return crop, {
        "filename": filename,
        "source_mode": "prelim_global_tif",
        "source_url": url,
        "bytes_fetched": int(len(resp.content)),
        "published_at_utc": _http_date_to_iso(resp.headers.get("last-modified")),
        "etag": resp.headers.get("etag"),
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "crop_sha256": hashlib.sha256(crop.tobytes()).hexdigest(),
        "epsg": 4326,
        "nodata": -9999.0,
    }


def verify_cog_vs_latam_parity(
    client: httpx.Client,
    sample_months: tuple[str, ...] = ("1998-02", "2026-11"),
) -> dict[str, Any]:
    """Verify bit-for-bit equality between remote COG clip and full LATAM GeoTIFF."""
    checks: list[dict[str, Any]] = []
    all_exact = True
    for ym in sample_months:
        yyyy, mm = ym.split("-")
        cog_arr, cog_meta = fetch_chirps_v3_ecuador_crop_cog(client, f"chirps-v3.0.{yyyy}.{mm}.cog")
        lat_arr, lat_meta = fetch_chirps_v3_ecuador_crop_latam(
            client, f"chirps-v3.0.{yyyy}.{mm}.tif"
        )
        max_diff = float(np.max(np.abs(cog_arr - lat_arr)))
        exact = bool(np.array_equal(cog_arr, lat_arr))
        all_exact = all_exact and exact
        ratio = round(lat_meta["bytes_fetched"] / max(cog_meta["bytes_fetched"], 1), 2)
        checks.append(
            {
                "month": ym,
                "exact_equal": exact,
                "max_abs_diff": max_diff,
                "cog_bytes": cog_meta["bytes_fetched"],
                "latam_bytes": lat_meta["bytes_fetched"],
                "bandwidth_savings_ratio": ratio,
            }
        )
    return {
        "all_exact_equal": all_exact,
        "checks": checks,
    }


def build_area_weighted_grid_weights(
    gdf: gpd.GeoDataFrame,
    id_col: str,
    grid_spec: dict[str, float | int] = ECUADOR_GRID_SPEC,
) -> tuple[list[str], csr_matrix, pd.DataFrame]:
    """Build exact ``intersection_area * cos(lat)`` sparse weight matrix for zonal means.

    Properly weights sub-pixel polygons (e.g. Cevallos EC1803, La Libertad EC2402)
    and coastal/island polygons (e.g. Galápagos EC2001–EC2003).

    Args:
        gdf: Administrative polygon GeoDataFrame.
        id_col: Column name holding canonical PCODE identifiers.
        grid_spec: Grid origin, resolution, and crop dimensions.

    Returns:
        Tuple ``(ordered_ids, csr_weights, coverage_diagnostics_df)``.
    """
    work = gdf.to_crs("EPSG:4326").sort_values(id_col).reset_index(drop=True)
    x0 = float(grid_spec["x0"])
    y0 = float(grid_spec["y0"])
    dx = float(grid_spec["dx"])
    dy = float(grid_spec["dy"])
    nrows = int(grid_spec["nrows"])
    ncols = int(grid_spec["ncols"])

    ids: list[str] = []
    rows_idx: list[int] = []
    cols_idx: list[int] = []
    data_vals: list[float] = []
    cov_records: list[dict[str, Any]] = []

    for poly_i, rec in work.iterrows():
        sid = str(rec[id_col])
        ids.append(sid)
        geom = rec.geometry
        if not geom.is_valid:
            geom = make_valid(geom)
        bx0, by0, bx1, by1 = geom.bounds
        c_start = max(0, int(np.floor((bx0 - x0) / dx)))
        c_end = min(ncols, int(np.ceil((bx1 - x0) / dx)))
        r_start = max(0, int(np.floor((y0 - by1) / dy)))
        r_end = min(nrows, int(np.ceil((y0 - by0) / dy)))

        n_touch = 0
        total_w = 0.0
        for rr in range(r_start, r_end):
            y_top = y0 - rr * dy
            y_bot = y_top - dy
            lat_mid = 0.5 * (y_top + y_bot)
            cos_lat = float(np.cos(np.radians(lat_mid)))
            for cc in range(c_start, c_end):
                x_left = x0 + cc * dx
                x_right = x_left + dx
                cell = box(x_left, y_bot, x_right, y_top)
                if not geom.intersects(cell):
                    continue
                inter_area = float(geom.intersection(cell).area)
                if inter_area <= 0.0:
                    continue
                w = inter_area * cos_lat
                rows_idx.append(int(poly_i))
                cols_idx.append(rr * ncols + cc)
                data_vals.append(w)
                n_touch += 1
                total_w += w

        if n_touch == 0:
            raise ValueError(f"Polygon {sid} does not intersect any grid cell.")
        cov_records.append(
            {
                "station_id": sid,
                "n_cells_touching": n_touch,
                "total_weight_deg2_cos": round(total_w, 8),
                "area_km2": float(rec["area_km2"]) if "area_km2" in rec else float("nan"),
                "is_znd": bool(rec["is_znd"]) if "is_znd" in rec else False,
            }
        )

    w_mat = csr_matrix(
        (np.asarray(data_vals, dtype=np.float64), (rows_idx, cols_idx)),
        shape=(len(ids), nrows * ncols),
    )
    return ids, w_mat, pd.DataFrame(cov_records)


def extract_zonal_means(
    arr: np.ndarray[Any, Any],
    ids: list[str],
    weight_matrix: csr_matrix,
    nodata_threshold: float = -9000.0,
) -> pd.DataFrame:
    """Compute NoData-masked, area-weighted zonal mean rainfall per polygon."""
    flat = np.asarray(arr, dtype=np.float64).ravel()
    if flat.size != weight_matrix.shape[1]:
        raise ValueError(
            f"Grid size {flat.size} does not match weight matrix columns {weight_matrix.shape[1]}."
        )
    is_finite = np.isfinite(flat)
    neg_invalid = is_finite & (flat < 0.0) & (flat > nodata_threshold)
    if neg_invalid.any():
        bad = np.unique(flat[neg_invalid])[:5]
        raise ValueError(f"Unexpected negative non-NoData rainfall values: {bad}.")

    valid = (is_finite & (flat > nodata_threshold)).astype(np.float64)
    vals_zeroed = np.where(valid > 0.0, flat, 0.0)

    total_w = np.asarray(weight_matrix.sum(axis=1)).ravel()
    valid_w = np.asarray(weight_matrix.dot(valid)).ravel()
    weighted_sum = np.asarray(weight_matrix.dot(vals_zeroed)).ravel()
    n_valid_cells = np.asarray(weight_matrix.astype(bool).astype(np.float64).dot(valid)).ravel()

    precip = np.where(valid_w > 0.0, weighted_sum / np.maximum(valid_w, 1e-18), np.nan)
    valid_frac = np.where(total_w > 0.0, valid_w / np.maximum(total_w, 1e-18), 0.0)
    return pd.DataFrame(
        {
            "station_id": ids,
            "precip_mm": precip.astype(np.float64),
            "valid_weight_fraction": np.round(valid_frac, 6),
            "nodata_fraction": np.round(1.0 - valid_frac, 6),
            "n_valid_cells": n_valid_cells.astype(int),
        }
    )


def discover_available_months(
    client: httpx.Client,
    source: Literal["cog", "latam"] = "cog",
    check_prelim: bool = True,
) -> list[dict[str, Any]]:
    """Discover final (and strictly newer prelim) monthly CHIRPS v3.0 files at UCSB CHC."""
    if source == "cog":
        final_url = CHIRPS_V3_URLS["monthly_global_cogs"]
        pattern = r'href="(chirps-v3\.0\.(\d{4})\.(\d{2})\.cog)"'
    else:
        final_url = CHIRPS_V3_URLS["monthly_latam_tifs"]
        pattern = r'href="(chirps-v3\.0\.(\d{4})\.(\d{2})\.tif)"'

    resp = _get_with_retry(client, final_url, timeout=30.0)
    entries: dict[str, dict[str, Any]] = {}
    for fname, yyyy, mm in re.findall(pattern, resp.text):
        ym = f"{yyyy}-{mm}"
        entries[ym] = {
            "ym": ym,
            "date": f"{yyyy}-{mm}-01",
            "filename": fname,
            "version": "final",
            "is_preliminary": False,
        }

    if check_prelim:
        p_resp = _get_with_retry(client, CHIRPS_V3_URLS["prelim_monthly_global_tifs"], timeout=30.0)
        for fname, yyyy, mm in re.findall(
            r'href="(chirps-v3\.0\.(\d{4})\.(\d{2})\.tif)"', p_resp.text
        ):
            ym = f"{yyyy}-{mm}"
            if ym not in entries:
                entries[ym] = {
                    "ym": ym,
                    "date": f"{yyyy}-{mm}-01",
                    "filename": fname,
                    "version": "prelim",
                    "is_preliminary": True,
                }

    return [entries[k] for k in sorted(entries)]


def extract_legates_willmott_ecuador(
    client: httpx.Client,
    provs_gdf: gpd.GeoDataFrame,
    cache_dir: Path,
) -> dict[str, Any]:
    """Download UCSB Legates-Willmott 0.5° correction factors and summarize by region."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    base = CHIRPS_V3_URLS["diagnostics"].rstrip("/")
    lw_spec: dict[str, float | int] = {
        "x0": -180.0,
        "y0": 90.0,
        "dx": 0.5,
        "dy": 0.5,
        "nrows": 360,
        "ncols": 720,
    }
    ids, w_mat, _ = build_area_weighted_grid_weights(provs_gdf, "pcode", lw_spec)
    monthly_records: list[dict[str, Any]] = []
    for month_i in range(1, 13):
        fname = f"legates_corrfactor_0.5Deg.90N90S.{month_i:02d}.tif"
        local_f = cache_dir / fname
        if not local_f.exists():
            resp = _get_with_retry(client, f"{base}/{fname}", timeout=45.0)
            local_f.write_bytes(resp.content)
        with Image.open(local_f) as im:
            arr = np.asarray(im, dtype=np.float32)
        z_df = extract_zonal_means(arr, ids, w_mat, nodata_threshold=-1.0)
        z_df["month"] = month_i
        z_df["region"] = z_df["station_id"].map(lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1])
        monthly_records.extend(z_df.to_dict(orient="records"))

    df = pd.DataFrame(monthly_records)
    by_region: dict[str, Any] = {}
    for reg in ("Costa", "Sierra", "Amazonía", "Insular"):
        sub = df[(df["region"] == reg) & df["precip_mm"].notna()]
        if sub.empty:
            continue
        by_region[reg] = {
            "mean_factor": round(float(sub["precip_mm"].mean()), 4),
            "min_factor": round(float(sub["precip_mm"].min()), 4),
            "max_factor": round(float(sub["precip_mm"].max()), 4),
            "implied_uplift_pct": round((float(sub["precip_mm"].mean()) - 1.0) * 100.0, 2),
        }
    return {
        "source_url": CHIRPS_V3_URLS["diagnostics"],
        "resolution_deg": 0.5,
        "by_region": by_region,
        "national_mean_factor": round(float(df["precip_mm"].dropna().mean()), 4),
        "national_implied_uplift_pct": round(
            (float(df["precip_mm"].dropna().mean()) - 1.0) * 100.0, 2
        ),
    }


def _load_or_fetch_month(
    entry: dict[str, Any],
    source: Literal["cog", "latam"],
    cache_dir: Path,
) -> tuple[np.ndarray[Any, Any], dict[str, Any], bool]:
    """Return ``(crop_array, metadata, cache_hit)`` with incremental disk caching."""
    ym_dot = entry["ym"].replace("-", ".")
    npz_path = cache_dir / f"chirps-v3.0.{ym_dot}.npz"
    meta_path = cache_dir / f"chirps-v3.0.{ym_dot}.meta.json"

    if npz_path.exists() and meta_path.exists():
        saved_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        # Upgrade cached prelim automatically when UCSB publishes final for the same month
        if not (saved_meta.get("is_preliminary") and not entry["is_preliminary"]):
            with np.load(npz_path) as data:
                arr = data["precip"].astype(np.float32)
            _validate_crop_array(arr, str(npz_path.name))
            return arr, saved_meta, True

    with httpx.Client(headers=DEFAULT_HTTP_HEADERS, follow_redirects=True, timeout=60.0) as client:
        if entry["is_preliminary"]:
            crop, meta = _fetch_prelim_global_crop(client, entry["filename"])
        elif source == "cog":
            crop, meta = fetch_chirps_v3_ecuador_crop_cog(client, entry["filename"])
        else:
            crop, meta = fetch_chirps_v3_ecuador_crop_latam(client, entry["filename"])

    meta["date"] = entry["date"]
    meta["ym"] = entry["ym"]
    meta["version"] = entry["version"]
    meta["is_preliminary"] = entry["is_preliminary"]
    np.savez_compressed(npz_path, precip=crop)
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    return crop, meta, False


def ingest_chirps_v3_staging(
    paths: ProjectPaths,
    *,
    source: Literal["cog", "latam"] = "cog",
    months: list[str] | None = None,
    pilot: bool = False,
    max_workers: int = 6,
    verify_parity: bool = True,
    check_prelim: bool = True,
    fetch_diagnostics: bool = True,
) -> dict[str, Any]:
    """Run incremental parallel CHIRPS v3.0 ingestion strictly into staging.

    Never writes to ``data/processed/``, ``data/raw/``, ``data/manifests/``, or ``docs/``.
    """
    t0 = time.perf_counter()
    staging = paths.chirps_v3_staging_dir
    cache_dir = staging / "raw_cache"
    diag_dir = staging / "diagnostics"
    part_dir = staging / "precipitation_parquet_v3"
    cache_dir.mkdir(parents=True, exist_ok=True)
    diag_dir.mkdir(parents=True, exist_ok=True)

    provs_gdf = gpd.read_file(paths.provinces_geojson).to_crs("EPSG:4326")
    cants_gdf = gpd.read_file(paths.cantons_geojson).to_crs("EPSG:4326")

    prov_ids, prov_w, prov_cov = build_area_weighted_grid_weights(provs_gdf, "pcode")
    cant_ids, cant_w, cant_cov = build_area_weighted_grid_weights(cants_gdf, "pcode")
    prov_cov["adm_level"] = 1
    cant_cov["adm_level"] = 2

    if months is not None:
        selected = [
            {
                "ym": ym,
                "date": f"{ym}-01",
                "filename": (
                    f"chirps-v3.0.{ym.replace('-', '.')}.cog"
                    if source == "cog"
                    else f"chirps-v3.0.{ym.replace('-', '.')}.tif"
                ),
                "version": "final",
                "is_preliminary": False,
            }
            for ym in sorted(set(months))
        ]
    else:
        with httpx.Client(headers=DEFAULT_HTTP_HEADERS, follow_redirects=True) as client:
            selected = discover_available_months(client, source=source, check_prelim=check_prelim)
        if pilot:
            pilot_set = set(_PILOT_MONTHS)
            selected = [e for e in selected if e["ym"] in pilot_set]

    if not selected:
        raise ValueError("No CHIRPS v3.0 months selected for ingestion.")

    parity_result: dict[str, Any] | None = None
    lw_result: dict[str, Any] | None = None
    if verify_parity or fetch_diagnostics:
        with httpx.Client(headers=DEFAULT_HTTP_HEADERS, follow_redirects=True) as client:
            if verify_parity:
                avail_yms = {e["ym"] for e in selected if not e["is_preliminary"]}
                sample = tuple(m for m in ("1998-02", "2026-11") if m in avail_yms)
                if sample:
                    parity_result = verify_cog_vs_latam_parity(client, sample_months=sample)
            if fetch_diagnostics:
                lw_result = extract_legates_willmott_ecuador(client, provs_gdf, diag_dir)

    logger.info(
        "Ingesting %d CHIRPS v3.0 months (source=%s, workers=%d) into %s",
        len(selected),
        source,
        max_workers,
        staging,
    )
    prov_rows: list[pd.DataFrame] = []
    cant_rows: list[pd.DataFrame] = []
    cache_hits = 0
    net_downloads = 0
    total_bytes_fetched = 0
    latest_pub: str | None = None
    latest_dl: str | None = None

    def _process_one(
        entry: dict[str, Any],
    ) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any], bool]:
        crop, meta, hit = _load_or_fetch_month(entry, source, cache_dir)
        dt = pd.Timestamp(entry["date"])
        p_df = extract_zonal_means(crop, prov_ids, prov_w)
        c_df = extract_zonal_means(crop, cant_ids, cant_w)
        for frame in (p_df, c_df):
            frame["date"] = dt
            frame["year"] = int(dt.year)
            frame["month"] = int(dt.month)
            frame["version"] = str(entry["version"])
            frame["source"] = (
                "CHIRPS-v3.0-UCSB-COG-range" if source == "cog" else "CHIRPS-v3.0-UCSB-LATAM-tif"
            )
            frame["dataset_version"] = "chirps-v3.0"
        return p_df, c_df, meta, hit

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futs = {pool.submit(_process_one, e): e for e in selected}
        for idx, fut in enumerate(as_completed(futs), start=1):
            p_df, c_df, meta, hit = fut.result()
            prov_rows.append(p_df)
            cant_rows.append(c_df)
            if hit:
                cache_hits += 1
            else:
                net_downloads += 1
                total_bytes_fetched += int(meta.get("bytes_fetched", 0))
            pub = meta.get("published_at_utc")
            if pub and (latest_pub is None or pub > latest_pub):
                latest_pub = pub
            dl = meta.get("downloaded_at_utc")
            if dl and (latest_dl is None or dl > latest_dl):
                latest_dl = dl
            if idx % 100 == 0 or idx == len(selected):
                logger.info(
                    "CHIRPS v3.0 progress: %d/%d months (hits=%d, net=%d, fetched=%.1f MiB)",
                    idx,
                    len(selected),
                    cache_hits,
                    net_downloads,
                    total_bytes_fetched / (1024 * 1024),
                )

    prov_full = pd.concat(prov_rows, ignore_index=True)
    prov_full["provincia"] = prov_full["station_id"].map(
        lambda p: ECUADOR_PROVINCES.get(p, (p, ""))[0]
    )
    prov_full["region"] = prov_full["station_id"].map(
        lambda p: ECUADOR_PROVINCES.get(p, ("", "Otro"))[1]
    )
    prov_full = prov_full.sort_values(["station_id", "date"]).reset_index(drop=True)

    cant_full = pd.concat(cant_rows, ignore_index=True)
    cant_full["prov_pcode"] = cant_full["station_id"].str.slice(0, 4)
    cant_full = cant_full.sort_values(["station_id", "date"]).reset_index(drop=True)

    if prov_full["precip_mm"].isna().any() or cant_full["precip_mm"].isna().any():
        bad_p = prov_full.loc[prov_full["precip_mm"].isna(), "station_id"].unique().tolist()
        bad_c = cant_full.loc[cant_full["precip_mm"].isna(), "station_id"].unique().tolist()
        raise ValueError(f"NaN zonal means detected! provinces={bad_p}, cantons={bad_c}")

    prov_full.to_parquet(paths.chirps_v3_provincial_parquet, index=False)
    cant_full.to_parquet(paths.chirps_v3_cantonal_parquet, index=False)
    n_parts = write_partitioned_parquet(prov_full, part_dir, ("station_id", "year"))

    cov_path = staging / "polygon_coverage_v3.csv"
    pd.concat([prov_cov, cant_cov], ignore_index=True).to_csv(cov_path, index=False)

    cache_size = sum(f.stat().st_size for f in cache_dir.rglob("*") if f.is_file())
    staging_size = sum(f.stat().st_size for f in staging.rglob("*") if f.is_file())
    elapsed_sec = round(time.perf_counter() - t0, 2)

    file_hashes = {
        "precipitation_provincial_monthly_v3.parquet": sha256_file(
            paths.chirps_v3_provincial_parquet
        ),
        "precipitation_cantonal_monthly_v3.parquet": sha256_file(paths.chirps_v3_cantonal_parquet),
        "polygon_coverage_v3.csv": sha256_file(cov_path),
    }
    manifest: dict[str, Any] = {
        "schema_version": "1.1",
        "dataset_version": "chirps-v3.0",
        "source_mode": source,
        "provenance": CHIRPS_V3_PROVENANCE,
        "months_processed": len(selected),
        "start_date": prov_full["date"].min().strftime("%Y-%m-%d"),
        "end_date": prov_full["date"].max().strftime("%Y-%m-%d"),
        "latest_is_preliminary": bool(
            (
                prov_full.loc[prov_full["date"] == prov_full["date"].max(), "version"] == "prelim"
            ).any()
        ),
        "provinces_count": int(prov_full["station_id"].nunique()),
        "cantons_count": int(cant_full["station_id"].nunique()),
        "provincial_rows": int(len(prov_full)),
        "cantonal_rows": int(len(cant_full)),
        "parquet_partitions": int(n_parts),
        "cache_hits": int(cache_hits),
        "network_downloads": int(net_downloads),
        "bytes_fetched_this_run": int(total_bytes_fetched),
        "cache_files_count": len(list(cache_dir.glob("*.npz"))),
        "cache_size_bytes": int(cache_size),
        "staging_total_size_bytes": int(staging_size),
        "elapsed_seconds": elapsed_sec,
        "latest_published_at_utc": latest_pub,
        "latest_downloaded_at_utc": latest_dl,
        "parity_cog_vs_latam": parity_result,
        "legates_willmott_ecuador": lw_result,
        "files_sha256": file_hashes,
        "created_at_utc": datetime.now(UTC).isoformat(),
    }
    manifest_path = staging / "staging_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest
