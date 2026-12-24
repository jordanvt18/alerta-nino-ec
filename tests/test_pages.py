from __future__ import annotations

import json
from pathlib import Path

from alerta_nino_ec.config import DEFAULT_PATHS
from alerta_nino_ec.pages.build_site import build_github_pages


def test_build_github_pages_outputs_valid_bundle(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)

    assert index_path.exists()
    assert (out_dir / ".nojekyll").exists()
    assert (out_dir / "reports" / "alerta_nino_guayaquil.pdf").exists()

    html = index_path.read_text(encoding="utf-8")
    assert "Alerta Niño EC" in html
    assert "leaflet" in html.lower()
    assert "plotly" in html.lower()
    assert "jspdf" in html.lower()
    assert "WhatsApp" in html
    assert "GPS" in html
    assert "ECU 911" in html
    assert "¿Cómo afecta El Niño a tu cantón?" in html
    assert 'rel="icon"' in html
    assert "no simula inundaciones, deslizamientos ni caudales" in html
    assert "Sevilla Don Bosco" in html

    data = json.loads((out_dir / "data" / "site_data.json").read_text(encoding="utf-8"))
    assert len(data["provinces"]) == 24
    assert len(data["cantons"]) == 224
    assert data["meta"]["national_summary"]["total_cantons"] == 224
    assert "Lunes y Jueves" in data["meta"]["schedule_label"]
    assert set(data["action_profiles"].keys()) >= {"hogar", "agricultura", "gad", "escuela"}
    assert len(data["emergency_contacts"]) >= 5
    assert all("fc_labels" in p and len(p["fc_labels"]) == 6 for p in data["provinces"].values())
    assert set(data["risk_events"].keys()) == {"1997-98", "2015-16", "2023-24"}
    assert "Ensemble (GB + TFT)" in data["risk_operational"]
    assert next(iter(data["risk_operational"])) == "Ensemble (GB + TFT)"
    assert all(
        next(iter(ev_models)) == "Ensemble (GB + TFT)" for ev_models in data["risk_events"].values()
    )
    assert data["benchmark"]["all_equivalent"] is True
    assert data["xval"]["stations_compared"] >= 10
    assert len(data["manifest"]) > 0

    gj = json.loads((out_dir / "data" / "ecuador_cantons.geojson").read_text(encoding="utf-8"))
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) == 224
