"""SHA-256 dataset versioning and provenance manifest utilities."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alerta_nino_ec.config import DEFAULT_PATHS


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the SHA-256 hex digest for a local file.

    Args:
        path: Path to the file to hash.
        chunk_size: Read buffer size in bytes.

    Returns:
        Lowercase hexadecimal SHA-256 digest string.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(manifest_path: Path | None = None) -> dict[str, Any]:
    """Load the dataset provenance manifest JSON, or return an empty template.

    Args:
        manifest_path: Optional override path for the manifest file.

    Returns:
        Parsed manifest dictionary with a top-level ``datasets`` mapping.
    """
    target = manifest_path or DEFAULT_PATHS.manifest_file
    if not target.exists():
        return {"schema_version": "1.0", "updated_at_utc": None, "datasets": {}}
    with target.open("r", encoding="utf-8") as handle:
        data: dict[str, Any] = json.load(handle)
    data.setdefault("schema_version", "1.0")
    data.setdefault("datasets", {})
    return data


def update_manifest(
    dataset_key: str,
    source_url: str,
    local_path: Path,
    extra_meta: dict[str, Any] | None = None,
    manifest_path: Path | None = None,
    *,
    dataset_version: str | None = None,
    source_product: str | None = None,
    snapshot_sha256: str | None = None,
    is_preliminary: bool | None = None,
    observation_end_date: str | None = None,
) -> dict[str, Any]:
    """Record or update a dataset entry atomically with SHA-256 checksum.

    Supports additive ``schema_version = "1.1"`` versioning metadata while
    reading existing ``"1.0"`` manifests seamlessly.

    Args:
        dataset_key: Unique logical key (e.g. ``noaa_oni`` or ``chirps_subnat``).
        source_url: Canonical URL used to obtain the file.
        local_path: Local file path on disk (hashed for versioning).
        extra_meta: Optional dictionary of additional provenance metadata.
        manifest_path: Optional override path for the manifest JSON.
        dataset_version: Optional explicit version tag (e.g. ``chirps-v2.0``).
        source_product: Optional upstream product identifier.
        snapshot_sha256: Optional SHA-256 digest of a preserved rollback snapshot.
        is_preliminary: Optional flag indicating preliminary observations.
        observation_end_date: Optional ISO date of latest observation period.

    Returns:
        Updated manifest dictionary.
    """
    target = manifest_path or DEFAULT_PATHS.manifest_file
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(target)
    now = datetime.now(UTC).isoformat()

    rel_path = str(local_path)
    with contextlib.suppress(ValueError):
        rel_path = str(local_path.resolve().relative_to(DEFAULT_PATHS.root.resolve()))

    entry: dict[str, Any] = {
        "source_url": source_url,
        "local_path": rel_path,
        "downloaded_at_utc": now,
        "size_bytes": local_path.stat().st_size if local_path.exists() else 0,
        "sha256": sha256_file(local_path) if local_path.exists() and local_path.is_file() else None,
    }
    if extra_meta:
        entry.update(extra_meta)

    version_fields = {
        "dataset_version": dataset_version,
        "source_product": source_product,
        "snapshot_sha256": snapshot_sha256,
        "is_preliminary": is_preliminary,
        "observation_end_date": observation_end_date,
    }
    has_v11_meta = False
    for key, val in version_fields.items():
        if val is not None:
            entry[key] = val
            has_v11_meta = True

    if has_v11_meta:
        manifest["schema_version"] = "1.1"

    manifest["datasets"][dataset_key] = entry
    manifest["updated_at_utc"] = now

    tmp_path = target.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False, sort_keys=True)
    os.replace(tmp_path, target)
    return manifest
