from __future__ import annotations

import json
import re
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


def test_site_data_freshness_dates_and_official_alerts_guard(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    raw_json = (out_dir / "data" / "site_data.json").read_text(encoding="utf-8")
    data = json.loads(raw_json)
    html = index_path.read_text(encoding="utf-8")

    dates = data["meta"]["dates"]
    for key in (
        "enso_observation_date",
        "chirps_observation_date",
        "chirps_is_preliminary",
        "chirps_dataset_version",
        "forecast_origin_date",
        "generated_at_utc",
        "official_alerts_checked_at_utc",
        "validity_window",
    ):
        assert key in dates, f"Missing meta.dates.{key}"
    assert dates["chirps_dataset_version"] == "chirps-v2.0"

    fresh = data["meta"]["freshness"]
    assert "feeds" in fresh and "chirps_v2_eol_date" in fresh
    assert fresh["feeds"]["official_alerts"]["status"] == "missing"

    oa = data["meta"]["official_alerts"]
    assert oa["verified"] is False
    assert oa["status_label"] == "Sin información oficial verificada"
    assert "sin peligro" not in raw_json.lower()
    assert "sin peligro" not in html.lower()
    assert "sin riesgo" not in raw_json.lower()
    assert "sin riesgo" not in html.lower()


def test_locality_aliases_pechiche_chanduy_and_regional_cantons(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    data = json.loads((out_dir / "data" / "site_data.json").read_text(encoding="utf-8"))

    aliases = {a["alias"].lower(): a for a in data["locality_aliases"]}
    assert "pechiche" in aliases
    assert "chanduy" in aliases
    assert aliases["pechiche"]["pcode"] == "EC2401"
    assert aliases["chanduy"]["pcode"] == "EC2401"
    assert "cantonal" in aliases["pechiche"]["scale_caveat"].lower()

    for pcode, exp_expected in (
        ("EC0901", "zona_baja"),  # Guayaquil
        ("EC2401", "zona_baja"),  # Santa Elena (Pechiche/Chanduy)
        ("EC0101", "ladera"),  # Cuenca
        ("EC1501", "ladera"),  # Tena (Amazonía piedemonte)
        ("EC2201", "zona_baja"),  # Orellana (Amazonía llanura <300m)
    ):
        canton = data["cantons"][pcode]
        assert canton["default_exposicion"] == exp_expected
        assert canton["default_entorno"] in {"urbano", "rural"}
        assert "is_znd" in canton


def test_action_guides_v2_matrix_sources_and_safety_invariants() -> None:
    from alerta_nino_ec.pages.build_site import (
        ACTION_GUIDE_V2,
        EXTENDED_SAFETY_DISCLAIMER,
        LAST_PROTOCOL_VERIFIED_DATE,
        OFFICIAL_ALERTS_STATUS,
        OFFICIAL_SOURCES,
        validate_official_alerts_status,
    )

    assert LAST_PROTOCOL_VERIFIED_DATE == "2026-12-31"
    assert "24–72" in EXTENDED_SAFETY_DISCLAIMER
    assert "vía" in EXTENDED_SAFETY_DISCLAIMER.lower()
    assert "evacuaci" in EXTENDED_SAFETY_DISCLAIMER.lower()

    src_map = OFFICIAL_SOURCES["sources"]
    assert set(src_map.keys()) >= {"ecu911", "sngr", "inamhi", "erfen_inocar", "mag", "mineduc"}
    assert src_map["ecu911"]["tel_href"] == "tel:911"
    assert src_map["inamhi"]["url"] == "https://servicios.inamhi.gob.ec/alertas/"

    # Fail-closed official alert validator
    checked = validate_official_alerts_status(OFFICIAL_ALERTS_STATUS)
    assert checked["verified"] is False
    assert checked["status_label"] == "Sin información oficial verificada"
    bad_alert = validate_official_alerts_status(
        {"verified": True, "checked_at_utc": "2026-12-31T00:00:00Z", "alerts": [{"title": "x"}]}
    )
    assert bad_alert["verified"] is False
    assert bad_alert["status_label"] == "Sin información oficial verificada"

    banned = [
        "rodillas",
        "mitad de la llanta",
        "desconecta breakers",
        "corta energía eléctrica",
        "desconecta energía eléctrica",
        "evacúa de forma preventiva",
        "evacúa de inmediato",
        "sin peligro",
        "sin riesgo",
    ]
    profiles = ("hogar", "agricultura", "gad", "escuela")
    stages = ("preparacion", "evento", "recuperacion")
    exposures = ("zona_baja", "ladera")

    for prof in profiles:
        for stage in stages:
            for exp in exposures:
                blk = ACTION_GUIDE_V2["matrix"][prof][stage][exp]
                assert len(blk["prioridades_3"]) == 3
                assert set(blk["ventanas"].keys()) == {"hoy", "esta_semana", "si_emergencia"}
                assert all(len(v) >= 1 for v in blk["ventanas"].values())
                assert len(blk["que_evitar"]) >= 2
                assert len(blk["senales_ecu911"]) >= 2
                assert len(blk["checklist_local"]) >= 3
                assert blk["last_verified"] == "2026-12-31"
                assert blk["source_ids"] and all(s in src_map for s in blk["source_ids"])

                joined = " ".join(
                    [
                        *blk["prioridades_3"],
                        *blk["ventanas"]["hoy"],
                        *blk["ventanas"]["esta_semana"],
                        *blk["ventanas"]["si_emergencia"],
                        *blk["que_evitar"],
                        *blk["senales_ecu911"],
                        *(it["text"] for it in blk["checklist_local"]),
                    ]
                ).lower()
                for phrase in banned:
                    assert phrase not in joined, f"{phrase!r} in {prof}/{stage}/{exp}"
                if stage == "recuperacion":
                    assert "autorización oficial" in joined, (
                        f"Missing return-authorization rule in {prof}/{stage}/{exp}"
                    )

            for env in ("urbano", "rural"):
                ov = ACTION_GUIDE_V2["entorno_overlays"][prof][stage][env]
                assert ov["last_verified"] == "2026-12-31"
                assert ov["source_ids"] and all(s in src_map for s in ov["source_ids"])
                ov_text = " ".join(
                    [
                        ov["foco"],
                        ov["ventana_extra"]["text"],
                        ov["que_evitar_extra"],
                        ov["senal_ecu911_extra"],
                        ov["checklist_extra"]["text"],
                    ]
                ).lower()
                for phrase in banned:
                    assert phrase not in ov_text, f"{phrase!r} in overlay {prof}/{stage}/{env}"


def test_build_share_url_extended_params_and_backward_compat() -> None:
    from urllib.parse import parse_qs, urlparse

    from alerta_nino_ec.pages.build_site import build_share_url

    # Default stays identical 5-key schema
    base_url = build_share_url("EC0901", perfil="hogar", mode="operational", horizonte="peak_1_3m")
    assert list(parse_qs(urlparse(base_url).query).keys()) == [
        "canton",
        "perfil",
        "modo",
        "horizonte",
        "modelo",
    ]

    # Non-default extensions append cleanly in deterministic order
    ext_url = build_share_url(
        "EC2401",
        perfil="agricultura",
        mode="operational",
        horizonte="h=2",
        modelo="Ensemble (GB + TFT)",
        etapa="evento",
        exposicion="ladera",
        entorno="rural",
        vista="rapida",
    )
    ext_qs = parse_qs(urlparse(ext_url).query)
    assert list(ext_qs.keys()) == [
        "canton",
        "perfil",
        "modo",
        "horizonte",
        "modelo",
        "etapa",
        "exposicion",
        "entorno",
        "vista",
    ]
    assert ext_qs["etapa"] == ["evento"]
    assert ext_qs["exposicion"] == ["ladera"]
    assert ext_qs["entorno"] == ["rural"]
    assert ext_qs["vista"] == ["rapida"]

    # Historical mode strips operational etapa and horizonte
    hist_url = build_share_url(
        "EC0901",
        perfil="hogar",
        mode="event",
        horizonte="h=3",
        evento="1997-98",
        etapa="evento",
        vista="rapida",
    )
    hist_qs = parse_qs(urlparse(hist_url).query)
    assert "etapa" not in hist_qs
    assert "horizonte" not in hist_qs
    assert hist_qs["evento"] == ["1997-98"]
    assert hist_qs["vista"] == ["rapida"]

    # Invalid optional params drop back silently to omitted defaults
    bad_url = build_share_url(
        "EC0901",
        etapa="bogus",
        exposicion="sky",
        entorno="mars",
        vista="3d",
    )
    assert list(parse_qs(urlparse(bad_url).query).keys()) == [
        "canton",
        "perfil",
        "modo",
        "horizonte",
        "modelo",
    ]


def test_template_citizen_v2_a11y_and_quick_mode_markup(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    html = index_path.read_text(encoding="utf-8")

    for token in (
        'class="skip-link"',
        'id="official-verification-bar"',
        'href="tel:911"',
        'id="btn-quick-mode"',
        'id="priority-actions-list"',
        'id="win-hoy"',
        'id="win-semana"',
        'id="win-emergencia"',
        'id="what-to-avoid-list"',
        'id="warning-signs-list"',
        'id="freshness-strip"',
        'id="stage-tabs"',
        'id="env-tabs"',
        'id="locality-alias-banner"',
        'role="tablist"',
        'role="tabpanel"',
        'role="progressbar"',
        ":focus-visible",
        "min-height: 44px",
        "Sin información oficial verificada",
        'id="btn-copy-checklist"',
    ):
        assert token in html, f"Missing Citizen Action v2 / A11y token: {token}"


def test_template_map_roads_view_and_cantons_layer_markup(tmp_path: Path) -> None:
    out_dir = tmp_path / "docs_out"
    index_path = build_github_pages(DEFAULT_PATHS, output_dir=out_dir)
    html = index_path.read_text(encoding="utf-8")

    for token in (
        'id="btn-zoom-selected"',
        'id="map-layers-bar"',
        'id="btn-map-vias"',
        'id="btn-map-osm"',
        'id="btn-map-satelite"',
        'id="btn-layer-cantons"',
        'id="btn-layer-risk"',
        'id="btn-layer-roads"',
        'id="ctrl-canton"',
        'id="btn-reset-filters"',
        "Restablecer filtros",
        "populateGeoFilterOptions",
        "resetMapFilters",
        'id="map-roads-disclaimer"',
        "World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        "World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "World_Transportation/MapServer/tile/{z}/{y}/{x}",
        "World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        'MAP.createPane("riskPane")',
        'MAP.createPane("cantonsPane")',
        'MAP.createPane("roadsPane")',
        "NO muestra cierres en tiempo real",
        "https://www.ecu911.gob.ec/",
        "https://www.gestionderiesgos.gob.ec/",
    ):
        assert token in html, f"Missing map roads/cantons token: {token}"

    low = html.lower()
    for phrase in ("sin peligro", "sin riesgo", "vía segura garantizada"):
        assert phrase not in low, f"Found banned phrase {phrase!r} in built HTML"


def _hex_relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    assert len(h) == 6, f"Expected 6-digit hex color, got {hex_color!r}"
    channels = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _wcag_contrast_ratio(fg: str, bg: str) -> float:
    l1 = _hex_relative_luminance(fg)
    l2 = _hex_relative_luminance(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def test_template_hig_motion_accessibility_contrast_and_guards() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    template_path = repo_root / "src" / "alerta_nino_ec" / "pages" / "template.html"
    docs_index_path = repo_root / "docs" / "index.html"
    html = template_path.read_text(encoding="utf-8")
    assert docs_index_path.read_text(encoding="utf-8") == html

    style_match = re.search(r"<style>([\s\S]*?)</style>", html)
    assert style_match is not None
    css = style_match.group(1)

    root_match = re.search(r":root\s*\{([\s\S]*?)\}", css)
    assert root_match is not None
    tokens = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", root_match.group(1)))

    # Text tokens >= 4.5:1 (WCAG AA)
    text_pairs = [
        ("--text", "--bg"),
        ("--text", "--surface"),
        ("--text", "--soft"),
        ("--muted", "--bg"),
        ("--muted", "--surface"),
        ("--muted", "--soft"),
        ("--placeholder", "--surface"),
        ("--ocean", "--surface"),
        ("--sky-aa", "--surface"),
        ("--verde-ink", "--verde-bg"),
        ("--amarillo-ink", "--amarillo-bg"),
        ("--naranja-ink", "--naranja-bg"),
        ("--rojo-ink", "--rojo-bg"),
    ]
    for fg_tok, bg_tok in text_pairs:
        ratio = _wcag_contrast_ratio(tokens[fg_tok], tokens[bg_tok])
        assert ratio >= 4.5, f"{fg_tok} on {bg_tok} contrast {ratio:.2f}:1 < 4.5:1"

    white_on_tokens = ("--navy", "--ocean", "--btn-wa-bg", "--btn-pdf-bg", "--btn-emg-bg")
    for bg_tok in white_on_tokens:
        ratio = _wcag_contrast_ratio("#ffffff", tokens[bg_tok])
        assert ratio >= 4.5, f"#ffffff on {bg_tok} contrast {ratio:.2f}:1 < 4.5:1"

    # Interactive control border >= 3.0:1 (WCAG 1.4.11 non-text contrast)
    for bg_tok in ("--bg", "--surface", "--soft"):
        ratio = _wcag_contrast_ratio(tokens["--ctrl-border"], tokens[bg_tok])
        assert ratio >= 3.0, f"--ctrl-border on {bg_tok} contrast {ratio:.2f}:1 < 3.0:1"
    assert _wcag_contrast_ratio("#b45309", "#fffbeb") >= 3.0

    # Verification bar border, opaque tier badge, crisp static lights (no neon glow)
    assert "border-bottom: 2px solid #b45309;" in css
    assert "box-shadow: 0 0 8px" not in css
    assert "box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.65);" in css
    badge_tier_block = re.search(r"\.badge-tier\s*\{([^}]*)\}", css)
    assert badge_tier_block and "background: #ffffff;" in badge_tier_block.group(1)

    # Required HIG, Motion, Combobox, Progressive Disclosure, Wayfinding, and A11y tokens
    for token in (
        'id="search-combo"',
        'role="combobox"',
        'aria-autocomplete="list"',
        'aria-controls="canton-search-results"',
        'aria-activedescendant=""',
        'id="canton-search-results"',
        'role="listbox"',
        'id="btn-clear-search"',
        'id="ctx-more-details"',
        'id="ctx-more-state"',
        'id="citizen-jump-nav"',
        'id="btn-jump-to-table"',
        'id="official-channels-section"',
        'class="avoid-signs-grid"',
        'class="sem-copy"',
        "tabular-nums",
        "min-height: 44px;",
        "max-width: 72ch;",
        "prefers-reduced-motion: reduce",
        "prefers-reduced-transparency: reduce",
        "prefers-contrast: more",
        "--ease-out-fluid:",
        "--dur-press:",
        "--dur-ui:",
        "function prefersReducedMotion()",
        "function getSearchSuggestions(",
    ):
        assert token in html, f"Missing HIG/Motion/A11y token: {token}"

    # Single trailing inline script ending with init();
    scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
    assert len(scripts) == 1
    assert scripts[0].rstrip().endswith("\ninit();")

    # Zero active backdrop-filter/blur, @keyframes, external font/icon CDNs, or Apple marks
    active_blur = [
        val.strip()
        for val in re.findall(r"backdrop-filter\s*:\s*([^;}\n]+)", html, flags=re.IGNORECASE)
        if val.strip().lower() != "none"
    ]
    assert active_blur == [], f"Found active backdrop-filter: {active_blur}"
    assert "blur(" not in css.lower()
    assert "@keyframes" not in html.lower()

    low = html.lower()
    for banned in (
        "fonts.googleapis",
        "fonts.gstatic",
        "fontawesome",
        "font-awesome",
        "sf pro",
        "apple-logo",
    ):
        assert banned not in low, f"Forbidden token found in template.html: {banned!r}"

    # Static exclusion rule for risk/alert surfaces
    static_block = re.search(
        r"\.verif-bar[\s\S]*?animation:\s*none\s*!important;\s*transition:\s*none\s*!important;",
        css,
    )
    assert static_block is not None
    for cls in (".semaforo-box", ".light", ".badge-tier", ".avoid-box", ".signs-box", ".count-box"):
        assert cls in static_block.group(0), f"Missing {cls} in static alert exclusion rule"
