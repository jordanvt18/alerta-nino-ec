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


def test_protocols_exclude_dangerous_instructions_and_match_safety_guidance() -> None:
    from alerta_nino_ec.pages.build_site import (
        ACTION_PROFILES,
        EMERGENCY_CONTACTS,
        INAMHI_ALERTS_URL,
        PREVENTIVE_DISCLAIMER,
    )

    assert (
        PREVENTIVE_DISCLAIMER
        == "Índice preventivo orientativo; no es una alerta oficial ni una orden de evacuación"
    )
    assert INAMHI_ALERTS_URL == "https://servicios.inamhi.gob.ec/alertas/"
    inamhi_entries = [c for c in EMERGENCY_CONTACTS if "INAMHI" in c["name"]]
    assert len(inamhi_entries) == 1
    assert inamhi_entries[0]["url"] == INAMHI_ALERTS_URL

    banned_phrases = [
        "rodillas",
        "mitad de la llanta",
        "desconecta breakers",
        "corta energía eléctrica",
        "desconecta energía eléctrica",
        "evacúa de forma preventiva",
        "evacúa de inmediato",
        "no intentes cruzar esteros desbordados ni puentes debilitados con carga pesada",
    ]
    for profile_key, profile in ACTION_PROFILES.items():
        for tier, terrains in profile["by_tier"].items():
            for terrain, items in terrains.items():
                joined = " ".join(items).lower()
                for phrase in banned_phrases:
                    assert phrase not in joined, (
                        f"Dangerous phrase {phrase!r} found in {profile_key}/{tier}/{terrain}"
                    )

    flood_msg = "No cruces a pie ni en vehículo calles, vías o cauces inundados."
    electric_msg = (
        "No manipules el tablero eléctrico si tú, el tablero o el acceso están mojados. "
        "Solicita ayuda a un electricista."
    )
    evac_msg = (
        "Prepara una ruta segura si vives junto a ríos o en zonas inundables y "
        "sigue las órdenes oficiales de evacuación."
    )

    hogar_naranja_baja = ACTION_PROFILES["hogar"]["by_tier"]["Naranja"]["baja"]
    hogar_rojo_baja = ACTION_PROFILES["hogar"]["by_tier"]["Rojo"]["baja"]
    hogar_rojo_andina = ACTION_PROFILES["hogar"]["by_tier"]["Rojo"]["andina"]

    assert len(hogar_naranja_baja) == 5
    assert len(hogar_rojo_baja) == 5
    assert len(hogar_rojo_andina) == 4

    assert electric_msg in hogar_naranja_baja
    assert flood_msg in hogar_naranja_baja
    assert evac_msg in hogar_rojo_baja
    assert electric_msg in hogar_rojo_baja
    assert flood_msg in hogar_rojo_baja
    assert evac_msg in hogar_rojo_andina
    assert electric_msg in hogar_rojo_andina


def test_template_safety_copy_and_links(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    html = index_path.read_text(encoding="utf-8")

    assert "Prioridad alta de preparación: consulta avisos oficiales" in html
    assert "Compartir resumen preventivo por WhatsApp" in html
    assert "Compartir alerta por WhatsApp" not in html
    assert "Habitantes en nivel alto" in html
    assert "Habitantes en alerta alta" not in html
    assert (
        "Índice preventivo orientativo; no es una alerta oficial ni una orden de evacuación" in html
    )
    assert "https://servicios.inamhi.gob.ec/alertas/" in html
    assert 'https://servicios.inamhi.gob.ec/"' not in html
    assert "'https://servicios.inamhi.gob.ec/'" not in html
    assert "Alerta crítica — Sigue evacuación preventiva" not in html
    assert "seguir evacuaciones preventivas" not in html


def test_build_github_pages_preserves_timestamp(tmp_path: Path) -> None:
    from alerta_nino_ec.pages.build_site import PREVENTIVE_DISCLAIMER

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    fixed_ts = "2026-12-24 03:16 UTC"
    (data_dir / "site_data.json").write_text(
        json.dumps({"meta": {"generated_at_utc": fixed_ts}}),
        encoding="utf-8",
    )

    build_github_pages(DEFAULT_PATHS, output_dir=tmp_path, preserve_timestamp=True)
    data = json.loads((tmp_path / "data" / "site_data.json").read_text(encoding="utf-8"))
    assert data["meta"]["generated_at_utc"] == fixed_ts
    assert data["meta"]["disclaimer"] == PREVENTIVE_DISCLAIMER


def test_build_share_url_canonical_schema_and_fallbacks() -> None:
    from urllib.parse import parse_qs, urlparse

    from alerta_nino_ec.pages.build_site import PAGES_URL, build_share_url

    op_url = build_share_url(
        "EC0901",
        perfil="hogar",
        mode="operational",
        horizonte="peak_1_3m",
        evento="1997-98",  # cross-mode param must be excluded
        modelo="Ensemble (GB + TFT)",
    )
    assert op_url.startswith(PAGES_URL + "?")
    op_qs = parse_qs(urlparse(op_url).query)
    assert list(op_qs.keys()) == ["canton", "perfil", "modo", "horizonte", "modelo"]
    assert op_qs == {
        "canton": ["EC0901"],
        "perfil": ["hogar"],
        "modo": ["operational"],
        "horizonte": ["peak_1_3m"],
        "modelo": ["Ensemble (GB + TFT)"],
    }
    assert "evento=" not in op_url
    assert op_url.endswith("modelo=Ensemble+%28GB+%2B+TFT%29")

    ev_url = build_share_url(
        "EC0901",
        perfil="gad",
        mode="event",
        horizonte="h=2",  # cross-mode param must be excluded
        evento="2023-24",
        modelo="Observado (CHIRPS v2)",
    )
    ev_qs = parse_qs(urlparse(ev_url).query)
    assert list(ev_qs.keys()) == ["canton", "perfil", "modo", "evento", "modelo"]
    assert ev_qs["evento"] == ["2023-24"]
    assert "horizonte=" not in ev_url

    # Invalid values fall back safely without raising
    fb_op = build_share_url("EC2401", perfil="invalid", mode="bogus", horizonte="h=99")
    fb_op_qs = parse_qs(urlparse(fb_op).query)
    assert fb_op_qs["perfil"] == ["hogar"]
    assert fb_op_qs["modo"] == ["operational"]
    assert fb_op_qs["horizonte"] == ["peak_1_3m"]
    assert fb_op_qs["modelo"] == ["Ensemble (GB + TFT)"]

    fb_ev = build_share_url("EC2401", perfil="hogar", mode="event", evento="1900-01")
    fb_ev_qs = parse_qs(urlparse(fb_ev).query)
    assert fb_ev_qs["evento"] == ["1997-98"]


def test_template_temporal_separation_and_share_controls(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    html = index_path.read_text(encoding="utf-8")

    for token in (
        'id="historical-mode-banner"',
        'id="cal-operational-section"',
        'id="cal-historical-section"',
        'id="hist-cal-grid"',
        'id="hist-enso-strip"',
        'id="btn-copy-link"',
        'id="btn-back-operational"',
        'id="checklist-hist-note"',
        "function buildShareUrl(",
        "function copyLink(",
        "function getHistoricalEnsoSummary(",
        "function getHistoricalMonthlySeries(",
    ):
        assert token in html, f"Missing expected temporal/share token: {token}"
