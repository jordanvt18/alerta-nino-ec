"""Verified Citizen Action v2 protocols, official primary sources, and locality aliases.

All guidance is deterministic (zero generative AI dependency) and mapped to
primary Ecuadorian institutions verified on ``2026-12-31``: ECU 911, SNGR,
INAMHI, ERFEN/INOCAR, MAG, and Ministerio de Educación.
"""

from __future__ import annotations

from typing import Any

LAST_PROTOCOL_VERIFIED_DATE = "2026-12-31"
INAMHI_ALERTS_URL = "https://servicios.inamhi.gob.ec/alertas/"
PREVENTIVE_DISCLAIMER = (
    "Índice preventivo orientativo; no es una alerta oficial ni una orden de evacuación"
)
EXTENDED_SAFETY_DISCLAIMER = (
    "Este índice climático mensual (1–6 meses) orienta la preparación preventiva. "
    "No es una alerta oficial, no reemplaza el pronóstico del tiempo a 24–72 horas del INAMHI, "
    "no predice inundaciones, deslizamientos ni caudales, no determina si una vía o puente es "
    "seguro y nunca ordena evacuaciones por color. Las órdenes oficiales de SNGR, COE Cantonal, "
    "INAMHI y ECU 911 siempre prevalecen."
)

VALID_STAGES: tuple[str, ...] = ("preparacion", "evento", "recuperacion")
VALID_EXPOSURES: tuple[str, ...] = ("auto", "zona_baja", "ladera")
VALID_ENVIRONMENTS: tuple[str, ...] = ("auto", "urbano", "rural")
VALID_VIEWS: tuple[str, ...] = ("completa", "rapida")

OFFICIAL_SOURCES: dict[str, Any] = {
    "schema_version": "1.0",
    "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
    "sources": {
        "ecu911": {
            "id": "ecu911",
            "short_name": "ECU 911",
            "name": "ECU 911 — Servicio Integrado de Seguridad",
            "role": (
                "Atención inmediata de emergencias 24/7 (inundaciones activas, rescates, "
                "deslizamientos, cables caídos, personas atrapadas y salud)"
            ),
            "contact": "Llama al 911 (24/7, gratuito)",
            "phone": "911",
            "tel_href": "tel:911",
            "url": "https://www.ecu911.gob.ec/",
            "scope": "Nacional — emergencias y despacho operativo",
            "is_emergency_line": True,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
        "sngr": {
            "id": "sngr",
            "short_name": "SNGR",
            "name": "SNGR — Secretaría Nacional de Gestión de Riesgos",
            "role": (
                "Alertas y declaratorias oficiales, coordinación de COE Cantonal/Provincial, "
                "albergues temporales, estado oficial de vías, órdenes de evacuación y "
                "autorización de retorno"
            ),
            "contact": "Alertas oficiales, vías y albergues",
            "phone": None,
            "tel_href": None,
            "url": "https://www.gestionderiesgos.gob.ec/",
            "scope": "Nacional / Cantonal (COE) — protección civil",
            "is_emergency_line": False,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
        "inamhi": {
            "id": "inamhi",
            "short_name": "INAMHI",
            "name": "INAMHI — Instituto Nacional de Meteorología e Hidrología",
            "role": (
                "Pronósticos meteorológicos a 24–72 horas, avisos oficiales de lluvias intensas, "
                "tormentas eléctricas y alertas hidrológicas"
            ),
            "contact": "Avisos y pronósticos 24–72 h",
            "phone": None,
            "tel_href": None,
            "url": INAMHI_ALERTS_URL,
            "scope": "Nacional — pronóstico del tiempo 24–72 h e hidrología",
            "is_emergency_line": False,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
        "erfen_inocar": {
            "id": "erfen_inocar",
            "short_name": "ERFEN / INOCAR",
            "name": "Comité Nacional ERFEN / INOCAR",
            "role": (
                "Monitoreo oceanográfico y atmosférico oficial del fenómeno El Niño frente a la "
                "costa ecuatoriana y comunicados estacionales"
            ),
            "contact": "Comunicados oficiales ERFEN",
            "phone": None,
            "tel_href": None,
            "url": "https://www.inocar.mil.ec/",
            "scope": "Nacional / Costa e Insular — seguimiento oceánico ENSO",
            "is_emergency_line": False,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
        "mag": {
            "id": "mag",
            "short_name": "MAG",
            "name": "MAG — Ministerio de Agricultura y Ganadería",
            "role": (
                "Recomendaciones técnicas para cultivos y ganado, prevención fitosanitaria, "
                "seguro agrícola estatal y registro oficial de afectaciones productivas"
            ),
            "contact": "Atención agrícola y ganadera",
            "phone": None,
            "tel_href": None,
            "url": "https://www.agricultura.gob.ec/",
            "scope": "Nacional / Rural — sector agropecuario",
            "is_emergency_line": False,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
        "mineduc": {
            "id": "mineduc",
            "short_name": "MinEduc",
            "name": "Ministerio de Educación del Ecuador",
            "role": (
                "Disposiciones oficiales sobre continuidad educativa, cambios de jornada, "
                "modalidad no presencial, suspensión preventiva de clases y retorno seguro "
                "a planteles"
            ),
            "contact": "Comunicados y disposiciones escolares",
            "phone": None,
            "tel_href": None,
            "url": "https://educacion.gob.ec/",
            "scope": "Nacional / Distritos Educativos — escuelas y colegios",
            "is_emergency_line": False,
            "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
        },
    },
}

OFFICIAL_ALERTS_STATUS: dict[str, Any] = {
    "schema_version": "1.0",
    "verified": False,
    "status": "unverified",
    "status_label": "Sin información oficial verificada",
    "display_label": "Sin información oficial verificada",
    "checked_at_utc": None,
    "last_verified_date": LAST_PROTOCOL_VERIFIED_DATE,
    "notice": (
        "Esta plataforma no verifica automáticamente alertas oficiales vigentes en tiempo real. "
        "La falta de registros aquí NO descarta alertas activas ni emergencias locales; "
        "consulta directamente INAMHI, SNGR, ERFEN/INOCAR y tu COE Cantonal."
    ),
    "historical_mode_notice": (
        "Estás viendo un escenario histórico de referencia; no corresponde a alertas oficiales "
        "vigentes."
    ),
    "verification_source_ids": ["inamhi", "sngr", "erfen_inocar", "ecu911"],
    "required_verified_fields": [
        "source_id",
        "source_name",
        "title",
        "level",
        "url",
        "issued_at",
        "jurisdiction",
        "valid_until",
    ],
    "alerts": [],
}

_REQUIRED_ALERT_FIELDS: tuple[str, ...] = tuple(OFFICIAL_ALERTS_STATUS["required_verified_fields"])
_OFFICIAL_DOMAINS: tuple[str, ...] = (".gob.ec", ".mil.ec")


def validate_official_alerts_status(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Fail-closed validator for official alerts status.

    Returns ``verified = False`` and ``status_label = "Sin información oficial verificada"``
    unless a non-empty timestamped list of alerts satisfies every mandatory
    official provenance field.
    """
    base = dict(OFFICIAL_ALERTS_STATUS)
    if not isinstance(payload, dict) or not payload.get("verified"):
        return base
    checked_at = str(payload.get("checked_at_utc") or "").strip()
    alerts = payload.get("alerts")
    if not checked_at or not isinstance(alerts, list) or not alerts:
        return base
    valid_sources = OFFICIAL_SOURCES["sources"]
    for item in alerts:
        if not isinstance(item, dict):
            return base
        for field in _REQUIRED_ALERT_FIELDS:
            if not str(item.get(field) or "").strip():
                return base
        if item["source_id"] not in valid_sources:
            return base
        url_low = str(item["url"]).lower()
        if not (url_low.startswith("https://") and any(d in url_low for d in _OFFICIAL_DOMAINS)):
            return base
    return {
        **base,
        "verified": True,
        "status": "verified",
        "status_label": "Alerta oficial verificada",
        "display_label": "Alerta oficial verificada",
        "checked_at_utc": checked_at,
        "alerts": alerts,
    }


def _make_alias(
    alias: str,
    pcode: str,
    canton: str,
    provincia: str,
    detail: str,
) -> dict[str, str]:
    """Build a transparent sub-cantonal search alias with explicit scale caveat."""
    return {
        "alias": alias,
        "pcode": pcode,
        "canton": canton,
        "provincia": provincia,
        "detail": detail,
        "scale_caveat": (
            f"Mostrando índice a escala cantonal para {canton} ({pcode}); "
            "no existe desagregación oficial a nivel de parroquia, comuna, recinto ni calle."
        ),
    }


LOCALITY_ALIASES: list[dict[str, str]] = [
    _make_alias("Pechiche", "EC2401", "Santa Elena", "Santa Elena", "Comuna de parroquia Chanduy"),
    _make_alias(
        "Chanduy", "EC2401", "Santa Elena", "Santa Elena", "Parroquia rural de Santa Elena"
    ),
    _make_alias("Manglaralto", "EC2401", "Santa Elena", "Santa Elena", "Parroquia rural"),
    _make_alias("Montañita", "EC2401", "Santa Elena", "Santa Elena", "Comuna de Manglaralto"),
    _make_alias("Olón", "EC2401", "Santa Elena", "Santa Elena", "Comuna de Manglaralto"),
    _make_alias("Posorja", "EC0901", "Guayaquil", "Guayas", "Parroquia rural de Guayaquil"),
    _make_alias("Chongón", "EC0901", "Guayaquil", "Guayas", "Parroquia urbana/rural de Guayaquil"),
    _make_alias("Tenguel", "EC0901", "Guayaquil", "Guayas", "Parroquia rural de Guayaquil"),
    _make_alias("Ricaurte", "EC0101", "Cuenca", "Azuay", "Parroquia rural de Cuenca"),
    _make_alias("Sayausí", "EC0101", "Cuenca", "Azuay", "Parroquia rural de Cuenca"),
    _make_alias("Misahuallí", "EC1501", "Tena", "Napo", "Parroquia rural de Tena"),
    _make_alias("El Coca", "EC2201", "Orellana", "Orellana", "Cabecera cantonal de Orellana"),
    _make_alias(
        "Puerto Francisco de Orellana",
        "EC2201",
        "Orellana",
        "Orellana",
        "Cabecera cantonal de Orellana",
    ),
    _make_alias("Puyo", "EC1601", "Pastaza", "Pastaza", "Cabecera cantonal de Pastaza"),
    _make_alias("Macas", "EC1401", "Morona", "Morona Santiago", "Cabecera cantonal de Morona"),
    _make_alias(
        "Sevilla Don Bosco",
        "EC1401",
        "Morona",
        "Morona Santiago",
        "Cantón creado en nov 2024; incluido en polígono base Morona (2022)",
    ),
    _make_alias("Puerto Ayora", "EC2003", "Santa Cruz", "Galápagos", "Cabecera de Santa Cruz"),
]


def _blk(
    prioridades: list[str],
    hoy: list[str],
    esta_semana: list[str],
    si_emergencia: list[str],
    que_evitar: list[str],
    senales_ecu911: list[str],
    checklist: list[tuple[str, str, str]],
    source_ids: list[str],
) -> dict[str, Any]:
    """Build one verified matrix cell."""
    return {
        "prioridades_3": prioridades,
        "ventanas": {
            "hoy": hoy,
            "esta_semana": esta_semana,
            "si_emergencia": si_emergencia,
        },
        "que_evitar": que_evitar,
        "senales_ecu911": senales_ecu911,
        "checklist_local": [{"id": cid, "window": win, "text": txt} for cid, win, txt in checklist],
        "source_ids": source_ids,
        "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
    }


def _ov(
    foco: str,
    window: str,
    ventana_extra: str,
    que_evitar_extra: str,
    senal_extra: str,
    cid: str,
    checklist_extra: str,
    source_ids: list[str],
) -> dict[str, Any]:
    """Build one urbano/rural context overlay."""
    return {
        "foco": foco,
        "ventana_extra": {"window": window, "text": ventana_extra},
        "que_evitar_extra": que_evitar_extra,
        "senal_ecu911_extra": senal_extra,
        "checklist_extra": {"id": cid, "window": window, "text": checklist_extra},
        "source_ids": source_ids,
        "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
    }


ACTION_GUIDE_V2: dict[str, Any] = {
    "schema_version": "2.0",
    "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
    "deterministic_only": True,
    "scope_disclaimers": {
        "short": PREVENTIVE_DISCLAIMER,
        "extended": EXTENDED_SAFETY_DISCLAIMER,
        "temporal_boundary": {
            "seasonal_title": "Perspectiva climática mensual (1–6 meses) — Alerta Niño EC / ERFEN",
            "seasonal_desc": (
                "Estima anomalías de lluvia promedio mensual para planificar prevención con "
                "semanas o meses de anticipación. No predice tormentas de hoy ni de los "
                "próximos 3 días."
            ),
            "short_term_title": "Pronóstico del tiempo 24–72 h y avisos inmediatos — INAMHI",
            "short_term_desc": (
                "Informa lluvias intensas, tormentas y crecidas de corto plazo. Consúltalo a "
                "diario antes de trasladarte o tomar decisiones operativas."
            ),
            "short_term_source_id": "inamhi",
        },
        "tier_framing": {
            "Verde": (
                "Nivel preventivo bajo: mantén vigilancia y mantenimiento rutinario. Este color "
                "no descarta tormentas locales ni crecidas súbitas; revisa avisos de 24–72 h del "
                "INAMHI."
            ),
            "Amarillo": (
                "Nivel preventivo moderado: adelanta limpieza de drenajes, mochila de emergencia "
                "y revisión de rutas. Consulta avisos diarios de INAMHI y SNGR."
            ),
            "Naranja": (
                "Nivel preventivo alto: refuerza protección de bienes, cultivos o servicios y "
                "coordinación barrial/cantonal. No implica evacuación automática; sigue avisos "
                "oficiales."
            ),
            "Rojo": (
                "Prioridad alta de preparación: revisa planes y rutas seguras con anticipación. "
                "El color por sí solo NO es una orden de evacuación; acata únicamente "
                "disposiciones oficiales de SNGR, COE Cantonal, INAMHI y ECU 911."
            ),
        },
    },
    "derivation_rules": {
        "exposicion": {
            "source_fields": ["elevation_mean_m"],
            "threshold_m": 300.0,
            "labels": {
                "zona_baja": "Zona baja (< 300 m s.n.m.) — prioridad inundaciones y drenaje",
                "ladera": "Ladera / zona alta (≥ 300 m s.n.m.) — prioridad taludes y quebradas",
            },
            "note": (
                "Derivado de la elevación media cantonal (DEM Open-Meteo). Si tu barrio o "
                "parroquia tiene relieve distinto, puedes cambiarlo manualmente."
            ),
        },
        "entorno": {
            "source_fields": ["pop_density_hab_km2", "is_znd"],
            "urban_density_threshold_hab_km2": 150.0,
            "labels": {
                "urbano": "Urbano (alta densidad)",
                "rural": "Rural (parroquia/recinto)",
            },
            "note": (
                "Derivado de la densidad cantonal (INEC Censo 2022). Puedes alternar "
                "Urbano/Rural según tu ubicación real."
            ),
        },
    },
    "global_safety_invariants": [
        {
            "id": "no_floodwater_crossing",
            "text": (
                "Nunca cruces a pie, en moto ni en vehículo calles inundadas, ríos crecidos, "
                "esteros ni puentes debilitados o cubiertos por agua."
            ),
            "source_ids": ["sngr", "ecu911"],
        },
        {
            "id": "safe_electrical_handling",
            "text": (
                "No manipules tableros eléctricos, cables, bombas ni generadores si tú, el "
                "equipo o el acceso están mojados; solicita ayuda a un electricista."
            ),
            "source_ids": ["sngr", "ecu911"],
        },
        {
            "id": "no_unauthorized_return",
            "text": (
                "No regreses a viviendas, fincas ni planteles evacuados o afectados sin "
                "autorización oficial de SNGR/COE Cantonal e inspección técnica."
            ),
            "source_ids": ["sngr", "ecu911"],
        },
        {
            "id": "official_orders_prevail",
            "text": (
                "Este índice mensual NO determina si una vía es segura ni ordena evacuaciones "
                "por color; las órdenes oficiales de SNGR, COE, INAMHI y ECU 911 prevalecen."
            ),
            "source_ids": ["sngr", "inamhi", "ecu911"],
        },
    ],
    "profiles_meta": {
        "hogar": {
            "label": "Hogar y Familia",
            "icon": "🏠",
            "primary_source_ids": ["sngr", "ecu911", "inamhi", "erfen_inocar"],
        },
        "agricultura": {
            "label": "Agricultura y Ganadería",
            "icon": "🌾",
            "primary_source_ids": ["mag", "inamhi", "erfen_inocar", "sngr", "ecu911"],
        },
        "gad": {
            "label": "Gobierno Local / GAD / Barrio",
            "icon": "🏛️",
            "primary_source_ids": ["sngr", "ecu911", "inamhi", "erfen_inocar"],
        },
        "escuela": {
            "label": "Escuela y Movilidad",
            "icon": "🏫",
            "primary_source_ids": ["mineduc", "sngr", "ecu911", "inamhi"],
        },
    },
    "stages_meta": {
        "preparacion": {
            "label": "Antes / Preparación",
            "desc": "Prevención semanal y planificación estacional",
        },
        "evento": {
            "label": "Evento observado",
            "desc": "Lluvia intensa, inundación o deslizamiento en curso",
        },
        "recuperacion": {
            "label": "Recuperación",
            "desc": "Retorno solo autorizado, saneamiento y reportes",
        },
    },
    "matrix": {
        "hogar": {
            "preparacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Limpia canaletas, bajantes, patios y sumideros frente a tu "
                            "vivienda antes de lluvias fuertes."
                        ),
                        (
                            "Arma tu mochila de emergencia (agua 3 días, documentos en "
                            "funda sellada, medicinas, linterna y radio) y define un punto "
                            "alto seguro."
                        ),
                        (
                            "Consulta a diario el pronóstico 24–72 h del INAMHI y avisos "
                            "de SNGR/COE (este sitio solo muestra tendencia mensual)."
                        ),
                    ],
                    [
                        (
                            "Guarda cédulas, escrituras, carnés médicos y recetas en funda "
                            "plástica sellada."
                        ),
                        (
                            "Ten guardado el 911, un contacto familiar fuera de tu sector "
                            "y revisa el aviso 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Destapa canaletas y desagües; eleva electrodomésticos, "
                            "colchones y cilindros de gas en zonas secas altas."
                        ),
                        (
                            "Identifica el punto alto o albergue oficial informado por "
                            "GAD/SNGR y planifica apoyo para adultos mayores, niños o "
                            "personas con movilidad reducida."
                        ),
                    ],
                    [
                        (
                            "Si el agua entra a la vivienda o existe orden oficial del "
                            "COE/SNGR, dirígete hacia zona alta con tu mochila y llama al "
                            "ECU 911 si hay personas aisladas."
                        ),
                    ],
                    [
                        "No cruces a pie ni en vehículo calles, vías, esteros o puentes inundados.",
                        (
                            "No manipules el tablero eléctrico si tú, el tablero o el "
                            "acceso están mojados. Solicita ayuda a un electricista."
                        ),
                        (
                            "No asumas que una vía es segura ni decidas evacuaciones solo "
                            "por el color mensual; sigue órdenes oficiales."
                        ),
                        "No arrojes basura ni escombros a alcantarillas, canales o esteros.",
                    ],
                    [
                        (
                            "Agua entrando a la vivienda o subiendo rápidamente en calles, "
                            "esteros o ríos cercanos."
                        ),
                        (
                            "Cables eléctricos caídos, chispas, olor a gas o inundación "
                            "cerca del medidor/tablero eléctrico."
                        ),
                        (
                            "Personas mayores, niños, enfermos o vecinos atrapados o "
                            "aislados por el agua."
                        ),
                    ],
                    [
                        (
                            "hogar_prep_zb_docs",
                            "hoy",
                            "Documentos vitales y medicinas guardados en funda hermética.",
                        ),
                        (
                            "hogar_prep_zb_inamhi",
                            "hoy",
                            "Revisado pronóstico 24–72 h del INAMHI y contacto ECU 911 guardado.",
                        ),
                        (
                            "hogar_prep_zb_drenaje",
                            "esta_semana",
                            "Canaletas, patios y alcantarillas despejados de basura.",
                        ),
                        (
                            "hogar_prep_zb_mochila",
                            "esta_semana",
                            "Mochila de emergencia lista y equipos elevados en lugar seco.",
                        ),
                        (
                            "hogar_prep_zb_ruta",
                            "esta_semana",
                            "Ruta hacia punto alto o albergue oficial acordada en familia.",
                        ),
                    ],
                    ["sngr", "inamhi", "erfen_inocar", "ecu911"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Inspecciona muros, patios, taludes y quebradas cercanas para "
                            "detectar grietas nuevas, filtraciones o suelo blando."
                        ),
                        (
                            "Mantén despejadas acequias, cunetas y canales de agua lluvia "
                            "para que no saturen cimientos ni taludes."
                        ),
                        (
                            "Ten lista tu mochila de emergencia, una ruta hacia terreno "
                            "firme y revisa a diario avisos 24–72 h del INAMHI y SNGR."
                        ),
                    ],
                    [
                        (
                            "Revisa paredes, veredas y taludes cercanos buscando grietas "
                            "recientes o humedad inusual."
                        ),
                        "Guarda documentos en funda seca y consulta el aviso 24–72 h del INAMHI.",
                    ],
                    [
                        (
                            "Limpia canales de techos, acequias y desagües sin desviar "
                            "agua hacia taludes vecinos."
                        ),
                        (
                            "Acuerda con familia y vecinos una salida rápida hacia terreno "
                            "firme y vías alternas."
                        ),
                    ],
                    [
                        (
                            "Al escuchar crujidos del suelo, caída de piedras o recibir "
                            "orden oficial del COE/SNGR, aléjate de la ladera y quebrada "
                            "hacia terreno firme y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No construyas, excaves ni acumules peso o agua cerca de "
                            "bordes de taludes o quebradas."
                        ),
                        (
                            "No cruces quebradas crecidas, puentes debilitados ni vías con "
                            "caída activa de rocas o lodo."
                        ),
                        (
                            "No manipules el tablero eléctrico si tú, el tablero o el "
                            "acceso están mojados. Solicita ayuda a un electricista."
                        ),
                    ],
                    [
                        "Grietas nuevas o ensanchándose en paredes, pisos, patios o en la ladera.",
                        (
                            "Agua lodosa o turbia brotando del talud, o puertas y ventanas "
                            "que se traban."
                        ),
                        (
                            "Postes, cercas o árboles inclinados, ruidos subterráneos o "
                            "caída de piedras."
                        ),
                    ],
                    [
                        (
                            "hogar_prep_lad_grietas",
                            "hoy",
                            "Revisión visual de grietas y humedad en paredes y taludes.",
                        ),
                        (
                            "hogar_prep_lad_docs",
                            "hoy",
                            "Documentos en funda seca y contacto ECU 911 a mano.",
                        ),
                        (
                            "hogar_prep_lad_desagues",
                            "esta_semana",
                            "Techos, acequias y desagües limpios sin descargar sobre taludes.",
                        ),
                        (
                            "hogar_prep_lad_ruta",
                            "esta_semana",
                            "Mochila de emergencia y ruta hacia terreno firme acordada.",
                        ),
                        (
                            "hogar_prep_lad_vias",
                            "esta_semana",
                            "Vías alternas identificadas ante eventuales cierres oficiales.",
                        ),
                    ],
                    ["sngr", "inamhi", "erfen_inocar", "ecu911"],
                ),
            },
            "evento": {
                "zona_baja": _blk(
                    [
                        (
                            "Protégete en un lugar alto y seguro y acata inmediatamente "
                            "las órdenes oficiales de SNGR, COE Cantonal y ECU 911."
                        ),
                        (
                            "Mantente completamente fuera del agua de inundación y alejado "
                            "de tableros, cables o postes en zonas mojadas."
                        ),
                        (
                            "Reporta emergencias, personas atrapadas o fallas eléctricas "
                            "al ECU 911 y conserva batería del celular."
                        ),
                    ],
                    [
                        (
                            "Si el agua sube cerca de tu vivienda, resguárdate en planta "
                            "alta o punto seguro siguiendo avisos oficiales."
                        ),
                        "Usa linterna (evita velas) y mantén a mano radio, documentos y medicinas.",
                    ],
                    [
                        (
                            "Revisa a diario los boletines 24–72 h del INAMHI y "
                            "comunicados oficiales del COE Cantonal sobre albergues y "
                            "estado de vías."
                        ),
                    ],
                    [
                        (
                            "Si quedas aislado o hay riesgo inminente, llama de inmediato "
                            "al ECU 911 indicando tu dirección y referencias; prioriza la "
                            "vida."
                        ),
                    ],
                    [
                        "No cruces a pie ni en vehículo calles, vías, ríos o cauces inundados.",
                        (
                            "No manipules el tablero eléctrico si tú, el tablero o el "
                            "acceso están mojados. Solicita ayuda a un electricista."
                        ),
                        (
                            "No regreses a una vivienda evacuada o inundada sin "
                            "autorización oficial de SNGR/COE Cantonal."
                        ),
                        "No difundas rumores ni cadenas no verificadas.",
                    ],
                    [
                        "Nivel del agua subiendo dentro de la casa o corriente fuerte en la calle.",
                        (
                            "Personas aisladas, heridas, adultos mayores o niños que "
                            "requieran rescate."
                        ),
                        (
                            "Cables eléctricos caídos sobre agua, chispas, olor a gas o "
                            "colapso estructural."
                        ),
                    ],
                    [
                        (
                            "hogar_ev_zb_resguardo",
                            "si_emergencia",
                            "Familia resguardada en zona alta o albergue oficial.",
                        ),
                        (
                            "hogar_ev_zb_mochila",
                            "si_emergencia",
                            "Mochila, documentos y medicinas consigo.",
                        ),
                        (
                            "hogar_ev_zb_avisos",
                            "hoy",
                            "Seguimiento activo de avisos oficiales SNGR, COE e INAMHI.",
                        ),
                        (
                            "hogar_ev_zb_911",
                            "si_emergencia",
                            "Emergencia o aislamiento reportado al ECU 911 si aplica.",
                        ),
                    ],
                    ["ecu911", "sngr", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Aléjate de inmediato de laderas empinadas, muros húmedos, "
                            "quebradas crecidas y árboles inestables hacia terreno firme."
                        ),
                        (
                            "Acata las órdenes oficiales de evacuación del COE "
                            "Cantonal/SNGR y llama al ECU 911 ante signos de deslizamiento."
                        ),
                        (
                            "Evita circular por vías de montaña durante lluvia intensa o "
                            "de noche y no te acerques a derrumbes recientes."
                        ),
                    ],
                    [
                        (
                            "Si observas grietas activas, lodo o ruidos del talud, sal "
                            "hacia terreno firme y avisa al ECU 911."
                        ),
                        (
                            "Mantén la mochila de emergencia junto a la puerta y batería "
                            "del celular cargada."
                        ),
                    ],
                    [
                        (
                            "Sigue los avisos 24–72 h del INAMHI y los cierres viales "
                            "oficiales mientras el suelo continúe saturado."
                        ),
                    ],
                    [
                        (
                            "Si hay personas atrapadas, vías colapsadas o deslizamiento "
                            "activo, llama al ECU 911 y aléjate (pueden repetirse)."
                        ),
                    ],
                    [
                        (
                            "No cruces quebradas crecidas, flujos de lodo ni puentes "
                            "debilitados a pie o en vehículo."
                        ),
                        (
                            "No regreses a viviendas evacuadas junto a taludes sin "
                            "autorización oficial de SNGR/COE Cantonal."
                        ),
                        (
                            "No manipules el tablero eléctrico si tú, el tablero o el "
                            "acceso están mojados. Solicita ayuda a un electricista."
                        ),
                    ],
                    [
                        (
                            "Desprendimiento de rocas, lodo o crujido proveniente de la "
                            "ladera o quebrada."
                        ),
                        "Aumento súbito y lodoso del caudal de una quebrada con troncos.",
                        "Grietas rápidas en vivienda/vía, postes cayendo o personas incomunicadas.",
                    ],
                    [
                        (
                            "hogar_ev_lad_firme",
                            "si_emergencia",
                            "Familia ubicada en terreno firme lejos de laderas y quebradas.",
                        ),
                        (
                            "hogar_ev_lad_911",
                            "si_emergencia",
                            "Señales de talud o emergencias reportadas al ECU 911.",
                        ),
                        (
                            "hogar_ev_lad_vias",
                            "hoy",
                            "Traslados no esenciales por vías de montaña suspendidos.",
                        ),
                        (
                            "hogar_ev_lad_avisos",
                            "hoy",
                            "Boletines oficiales de INAMHI, SNGR y COE consultados.",
                        ),
                    ],
                    ["ecu911", "sngr", "inamhi"],
                ),
            },
            "recuperacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Regresa únicamente cuando SNGR/COE Cantonal otorgue "
                            "autorización oficial y verifique seguridad estructural y "
                            "eléctrica."
                        ),
                        (
                            "Haz revisar tablero, cables y gas por un electricista o "
                            "técnico antes de volver a usarlos."
                        ),
                        (
                            "Hierve o desinfecta el agua de consumo, desecha alimentos "
                            "contaminados y elimina agua estancada."
                        ),
                    ],
                    [
                        (
                            "Confirma autorización oficial de retorno; inspecciona desde "
                            "afuera grietas o cables sueltos antes de entrar."
                        ),
                        "Usa agua hervida o embotellada y evita conectar equipos húmedos.",
                    ],
                    [
                        (
                            "Limpia lodo y desinfecta con guantes y botas tras "
                            "confirmación técnica de seguridad eléctrica; elimina "
                            "criaderos de mosquitos."
                        ),
                        "Documenta daños con fotos para reportes al GAD/SNGR.",
                    ],
                    [
                        (
                            "Si detectas chispas, olor a gas, fiebre alta o nueva crecida "
                            "de agua, aléjate y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No regreses ni habites una vivienda inundada sin autorización "
                            "oficial de SNGR/COE Cantonal."
                        ),
                        (
                            "No enciendas interruptores, tableros ni electrodomésticos "
                            "húmedos sin revisión de un electricista."
                        ),
                        (
                            "No uses generadores a combustible dentro de espacios cerrados "
                            "(riesgo de monóxido de carbono)."
                        ),
                        (
                            "No consumas alimentos o agua que tuvieron contacto con agua "
                            "de inundación."
                        ),
                    ],
                    [
                        (
                            "Paredes hundidas, grietas estructurales, techos vencidos o "
                            "pisos socavados."
                        ),
                        (
                            "Olor a gas, cables caídos o chispas al restablecerse el "
                            "servicio eléctrico."
                        ),
                        (
                            "Fiebre persistente, diarrea severa o heridas infectadas tras "
                            "contacto con agua sucia."
                        ),
                    ],
                    [
                        (
                            "hogar_rec_zb_retorno",
                            "hoy",
                            "Autorización oficial de retorno confirmada con SNGR/COE.",
                        ),
                        (
                            "hogar_rec_zb_elec",
                            "hoy",
                            "Revisión técnica eléctrica y de gas solicitada antes de reconectar.",
                        ),
                        (
                            "hogar_rec_zb_agua",
                            "hoy",
                            "Agua hervida/desinfectada y alimentos contaminados descartados.",
                        ),
                        (
                            "hogar_rec_zb_saneo",
                            "esta_semana",
                            "Limpieza con protección y eliminación de agua estancada.",
                        ),
                        (
                            "hogar_rec_zb_reporte",
                            "esta_semana",
                            "Registro fotográfico de daños preparado para GAD/SNGR.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Regresa a viviendas cercanas a deslizamientos solo con "
                            "autorización oficial e inspección técnica de SNGR/COE."
                        ),
                        (
                            "Mantén vigilancia diaria del talud: el suelo saturado puede "
                            "reactivarse incluso cuando deja de llover."
                        ),
                        (
                            "Verifica agua segura, revisión eléctrica técnica y estado "
                            "oficial de vías antes de retomar la rutina."
                        ),
                    ],
                    [
                        (
                            "Confirma autorización oficial de SNGR/COE y revisa desde zona "
                            "segura si hay nuevas grietas en accesos."
                        ),
                        "Asegura agua potable y no conectes instalaciones eléctricas húmedas.",
                    ],
                    [
                        (
                            "Coordina con técnicos del GAD la rehabilitación segura de "
                            "desagües sin excavar el pie del talud."
                        ),
                        "Reporta daños al GAD/SNGR y sigue pronósticos 24–72 h del INAMHI.",
                    ],
                    [
                        (
                            "Si aparecen nuevos desprendimientos, crujidos o grietas "
                            "crecientes, sal hacia terreno firme y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No regreses a viviendas evacuadas junto a taludes sin "
                            "autorización oficial de SNGR/COE Cantonal."
                        ),
                        (
                            "No remuevas tierra al pie de un derrumbe ni camines sobre "
                            "masa deslizada inestable."
                        ),
                        (
                            "No manipules instalaciones eléctricas afectadas por humedad o "
                            "movimiento de tierra."
                        ),
                        "No transites por vías cerradas ni puentes con estribos socavados.",
                    ],
                    [
                        "Reactivación de grietas, caída de rocas o agua lodosa brotando del talud.",
                        "Hundimiento de calzada, inclinación de muros o daños en tuberías.",
                        "Cables eléctricos expuestos o personas lesionadas durante la limpieza.",
                    ],
                    [
                        (
                            "hogar_rec_lad_retorno",
                            "hoy",
                            "Retorno con autorización oficial de SNGR/COE/GAD confirmado.",
                        ),
                        (
                            "hogar_rec_lad_tecnica",
                            "hoy",
                            "Revisión técnica solicitada para muros, grietas y electricidad.",
                        ),
                        (
                            "hogar_rec_lad_vigilancia",
                            "esta_semana",
                            "Vigilancia diaria de taludes y avisos 24–72 h INAMHI.",
                        ),
                        (
                            "hogar_rec_lad_reporte",
                            "esta_semana",
                            "Daños reportados a GAD/SNGR y agua segura garantizada.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
            },
        },
        "agricultura": {
            "preparacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Limpia canales de drenaje, compuertas y esteros internos y "
                            "consulta fechas de siembra y seguro agrícola con el MAG."
                        ),
                        (
                            "Define potreros altos y bodegas elevadas para ganado, "
                            "semillas, balanceado, maquinaria y agroquímicos."
                        ),
                        (
                            "Planifica la campaña con esta tendencia mensual (1–6 m) y "
                            "verifica a diario pronósticos 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Revisa avisos 24–72 h del INAMHI y comunicados ERFEN; asegura "
                            "agroquímicos y combustibles en seco."
                        ),
                        "Confirma contactos de técnicos locales del MAG y ECU 911.",
                    ],
                    [
                        (
                            "Profundiza zanjas de drenaje; revisa en seco y con técnico "
                            "bombas de achique y diques."
                        ),
                        (
                            "Monitorea hongos (sigatoka, monilia, pudriciones) con el MAG "
                            "y planifica traslado preventivo del ganado."
                        ),
                    ],
                    [
                        (
                            "Ante crecida rápida de ríos o esteros, prioriza primero la "
                            "vida de trabajadores y familias, aléjate del cauce y llama al "
                            "ECU 911."
                        ),
                    ],
                    [
                        (
                            "Nunca arriesgues personas para rescatar ganado, cosechas o "
                            "maquinaria durante una crecida."
                        ),
                        (
                            "No cruces esteros desbordados, vías inundadas ni puentes "
                            "debilitados a pie, en moto ni en tractor."
                        ),
                        (
                            "No manipules bombas eléctricas, tableros ni generadores si "
                            "tú, el equipo o el piso están mojados."
                        ),
                        (
                            "No siembres cultivos sensibles al anegamiento en vegas "
                            "inundables sin asesoría técnica del MAG."
                        ),
                    ],
                    [
                        (
                            "Desbordamiento inminente de ríos/esteros o fisuras en diques "
                            "cercanos a viviendas o vías."
                        ),
                        "Trabajadores o familias rurales quedando aislados por crecida de agua.",
                        (
                            "Derrame o arrastre de agroquímicos/combustibles o caída de "
                            "líneas eléctricas sobre parcelas."
                        ),
                    ],
                    [
                        (
                            "agr_prep_zb_inamhi",
                            "hoy",
                            "Avisos 24–72 h del INAMHI y contacto MAG verificados.",
                        ),
                        (
                            "agr_prep_zb_drenaje",
                            "esta_semana",
                            "Canales de drenaje, compuertas y alcantarillas despejados.",
                        ),
                        (
                            "agr_prep_zb_ganado",
                            "esta_semana",
                            "Zonas altas definidas para ganado, maquinaria y forraje.",
                        ),
                        (
                            "agr_prep_zb_quimicos",
                            "esta_semana",
                            "Agroquímicos y combustibles sellados y elevados en seco.",
                        ),
                        (
                            "agr_prep_zb_mag",
                            "esta_semana",
                            "Seguro agrícola y vigilancia de plagas consultados con MAG.",
                        ),
                    ],
                    ["mag", "inamhi", "erfen_inocar", "sngr", "ecu911"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Conserva cobertura vegetal y limpia zanjas de desviación y "
                            "acequias para frenar erosión y deslizamientos."
                        ),
                        (
                            "Protege invernaderos, establos, bodegas y reservorios; ubica "
                            "potreros seguros lejos de laderas saturadas."
                        ),
                        (
                            "Combina esta perspectiva mensual (1–6 m) con avisos 24–72 h "
                            "del INAMHI y asistencia del MAG."
                        ),
                    ],
                    [
                        (
                            "Revisa taludes sobre potreros, muros de reservorios y avisos "
                            "24–72 h del INAMHI."
                        ),
                        (
                            "Verifica techos de establos y almacena insumos secos sobre "
                            "tarimas elevadas."
                        ),
                    ],
                    [
                        (
                            "Refuerza acequias de ladera y consulta al MAG sobre control "
                            "preventivo de enfermedades por humedad."
                        ),
                        "Planifica cosecha anticipada si tu vía de salida es propensa a derrumbes.",
                    ],
                    [
                        (
                            "Si detectas grietas del terreno o crecida súbita de quebrada, "
                            "retira al personal hacia terreno firme y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No retires cobertura vegetal ni realices quemas o cortes en "
                            "pendientes inestables."
                        ),
                        (
                            "No cruces quebradas crecidas ni caminos con derrumbes activos "
                            "para sacar cosecha o ganado."
                        ),
                        (
                            "No manipules instalaciones eléctricas de establos o riego si "
                            "tú o el acceso están mojados."
                        ),
                    ],
                    [
                        (
                            "Grietas, hundimientos o filtraciones lodosas en taludes, "
                            "reservorios o caminos de finca."
                        ),
                        "Crecida súbita y turbia de quebradas junto a potreros o viviendas.",
                        "Caída de árboles/postes sobre redes eléctricas o trabajadores atrapados.",
                    ],
                    [
                        (
                            "agr_prep_lad_talud",
                            "hoy",
                            "Inspección de taludes/reservorios y aviso 24–72 h INAMHI.",
                        ),
                        (
                            "agr_prep_lad_drenaje",
                            "esta_semana",
                            "Zanjas de desviación, acequias y drenajes despejados.",
                        ),
                        (
                            "agr_prep_lad_ganado",
                            "esta_semana",
                            "Potreros seguros y reserva de forraje en terreno firme.",
                        ),
                        (
                            "agr_prep_lad_mag",
                            "esta_semana",
                            "Plan de cosecha y sanidad vegetal consultado con MAG.",
                        ),
                    ],
                    ["mag", "inamhi", "erfen_inocar", "sngr", "ecu911"],
                ),
            },
            "evento": {
                "zona_baja": _blk(
                    [
                        (
                            "Prioriza ante todo la vida de tu familia y trabajadores: "
                            "trasládense a zona alta y sigan órdenes oficiales de SNGR/COE."
                        ),
                        (
                            "Solo si es completamente seguro y en seco, mueve ganado a "
                            "zona alta; jamás ingreses a corrientes para rescatar bienes."
                        ),
                        (
                            "Sigue avisos 24–72 h del INAMHI y reporta emergencias o "
                            "personal aislado al ECU 911."
                        ),
                    ],
                    [
                        (
                            "Suspende labores en parcelas anegadas o junto a esteros "
                            "crecidos; verifica que todo el personal esté a salvo."
                        ),
                        "Consulta avisos oficiales del COE/SNGR e INAMHI.",
                    ],
                    [
                        (
                            "Coordina con tu asociación rural y técnicos del MAG un "
                            "registro preliminar seguro desde fuera del agua."
                        ),
                        "Asegura agua limpia y alimento para el ganado ya resguardado.",
                    ],
                    [
                        (
                            "Si trabajadores o familias quedan rodeados por agua o falla "
                            "un dique cerca de casas, llama de inmediato al ECU 911."
                        ),
                    ],
                    [
                        (
                            "Nunca priorices ganado, cosechas ni maquinaria por encima de "
                            "la seguridad humana."
                        ),
                        (
                            "No cruces esteros desbordados, caminos inundados ni puentes "
                            "debilitados a pie, en moto ni en tractor."
                        ),
                        (
                            "No operes bombas eléctricas, tableros ni generadores en zonas "
                            "mojadas o inundadas."
                        ),
                        (
                            "No regreses a fincas evacuadas sin autorización oficial de "
                            "SNGR/COE Cantonal."
                        ),
                    ],
                    [
                        "Trabajadores, familias o comunidades rurales aisladas por desbordamiento.",
                        "Rotura de diques o arrastre de tanques de combustible o agroquímicos.",
                        "Líneas eléctricas caídas sobre agua o personas lesionadas sin acceso.",
                    ],
                    [
                        (
                            "agr_ev_zb_vidas",
                            "si_emergencia",
                            "Personal y familias confirmados a salvo en zona alta.",
                        ),
                        (
                            "agr_ev_zb_parar",
                            "si_emergencia",
                            "Labores en zonas inundadas y equipos eléctricos suspendidos.",
                        ),
                        (
                            "agr_ev_zb_avisos",
                            "hoy",
                            "Avisos oficiales INAMHI, SNGR y COE verificados.",
                        ),
                        (
                            "agr_ev_zb_911",
                            "si_emergencia",
                            "Aislamiento o riesgo reportado al ECU 911 si aplica.",
                        ),
                    ],
                    ["ecu911", "sngr", "mag", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Retira de inmediato a trabajadores y familias de laderas "
                            "inestables, quebradas y reservorios sobrecargados."
                        ),
                        (
                            "Suspende transporte de carga por caminos rurales con lluvia "
                            "intensa y obedece cierres viales oficiales."
                        ),
                        (
                            "Llama al ECU 911 ante deslizamientos activos, vías colapsadas "
                            "o personas incomunicadas."
                        ),
                    ],
                    [
                        (
                            "Detén trabajos en pendientes saturadas, realiza conteo del "
                            "personal y verifica avisos 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Mantén el ganado en potreros firmes y reserva agua limpia y "
                            "forraje mientras duren las lluvias."
                        ),
                    ],
                    [
                        (
                            "Si un deslizamiento amenaza viviendas o corta la única "
                            "salida, aléjate del talud y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No entres a zonas de derrumbe activo para destapar acequias "
                            "ni rescatar animales o equipos."
                        ),
                        (
                            "No cruces quebradas crecidas, puentes socavados ni vías con "
                            "caída de piedras."
                        ),
                        "No manipules tableros ni bombas eléctricas si tú o el piso están mojados.",
                        (
                            "No regreses a áreas evacuadas sin autorización oficial de "
                            "SNGR/COE Cantonal."
                        ),
                    ],
                    [
                        (
                            "Grietas o filtraciones en reservorios de riego o taludes "
                            "sobre caminos y casas."
                        ),
                        "Ruidos de ladera, caída de rocas o flujo de lodo en quebradas.",
                        "Personal atrapado o comunidades agrícolas aisladas.",
                    ],
                    [
                        (
                            "agr_ev_lad_vidas",
                            "si_emergencia",
                            "Personal y familias fuera de laderas y quebradas.",
                        ),
                        (
                            "agr_ev_lad_vias",
                            "hoy",
                            "Transporte suspendido en tramos críticos o cerrados.",
                        ),
                        (
                            "agr_ev_lad_forraje",
                            "hoy",
                            "Forraje y agua limpia asegurados en terreno firme.",
                        ),
                        (
                            "agr_ev_lad_911",
                            "si_emergencia",
                            "Deslizamientos o aislamiento reportados al ECU 911.",
                        ),
                    ],
                    ["ecu911", "sngr", "mag", "inamhi"],
                ),
            },
            "recuperacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Reingresa a fincas y bodegas únicamente con autorización "
                            "oficial de SNGR/COE tras verificar ausencia de riesgos."
                        ),
                        (
                            "Documenta pérdidas de cultivos, ganado e infraestructura "
                            "(fotos y fecha) para reportar al MAG y seguro agrícola."
                        ),
                        (
                            "Solicita revisión eléctrica antes de encender bombas y "
                            "coordina saneamiento y salud animal con el MAG."
                        ),
                    ],
                    [
                        (
                            "Confirma autorización oficial de ingreso y verifica diques, "
                            "bodegas y agua limpia antes de reanudar labores."
                        ),
                    ],
                    [
                        (
                            "Envía evidencia de daños al MAG; rehabilita drenajes en "
                            "terreno estable y vigila enfermedades del ganado."
                        ),
                    ],
                    [
                        (
                            "Si hallas derrame de agroquímicos, cables energizados o nueva "
                            "crecida de río, aléjate y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No regreses a fincas evacuadas ni bodegas dañadas sin "
                            "autorización oficial e inspección de seguridad."
                        ),
                        (
                            "No enciendas bombas, motores ni tableros sumergidos sin "
                            "revisión de un electricista."
                        ),
                        (
                            "No comercialices ni consumas cosechas contaminadas sin "
                            "evaluación sanitaria."
                        ),
                    ],
                    [
                        "Derrames de combustibles o agroquímicos hacia esteros o pozos de agua.",
                        "Cables eléctricos caídos en potreros o diques con riesgo de ruptura.",
                        (
                            "Emergencias médicas (heridas graves, mordeduras de "
                            "serpientes, fiebre alta)."
                        ),
                    ],
                    [
                        (
                            "agr_rec_zb_retorno",
                            "hoy",
                            "Autorización oficial confirmada y revisión eléctrica solicitada.",
                        ),
                        (
                            "agr_rec_zb_mag",
                            "hoy",
                            "Evidencia fotográfica lista para reporte MAG / seguro agrícola.",
                        ),
                        (
                            "agr_rec_zb_agua",
                            "esta_semana",
                            "Agua limpia asegurada para trabajadores y ganado.",
                        ),
                        (
                            "agr_rec_zb_sanidad",
                            "esta_semana",
                            "Evaluación fitosanitaria y veterinaria coordinada con MAG.",
                        ),
                    ],
                    ["mag", "sngr", "ecu911", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Reingresa a parcelas cercanas a deslizamientos solo con "
                            "autorización oficial de SNGR/COE y verificación técnica."
                        ),
                        (
                            "Documenta daños en cultivos, invernaderos, reservorios y "
                            "ganado para reportes oficiales al MAG y seguros."
                        ),
                        (
                            "Reconstruye drenajes de ladera con guía técnica del MAG sin "
                            "sobrecargar taludes saturados."
                        ),
                    ],
                    [
                        (
                            "Confirma habilitación oficial de accesos rurales y revisa "
                            "desde terreno firme grietas en reservorios y establos."
                        ),
                    ],
                    [
                        (
                            "Presenta reportes de daños al MAG, solicita revisión "
                            "eléctrica de galpones y aplica manejo sanitario preventivo."
                        ),
                    ],
                    [
                        (
                            "Si un talud o reservorio muestra fisuras crecientes, retira "
                            "al personal y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No regreses a parcelas evacuadas ni camines sobre tierra "
                            "deslizada sin autorización oficial."
                        ),
                        "No excaves al pie de un deslizamiento para abrir pasos informales.",
                        (
                            "No enciendas sistemas eléctricos de riego u ordeño húmedos "
                            "sin revisión técnica."
                        ),
                    ],
                    [
                        "Grietas o filtraciones en muros de reservorios con peligro de ruptura.",
                        "Nuevos desprendimientos, hundimiento de vías rurales o cables caídos.",
                        "Accidentes laborales o emergencias médicas en zonas de difícil acceso.",
                    ],
                    [
                        (
                            "agr_rec_lad_retorno",
                            "hoy",
                            "Autorización oficial de ingreso y vías verificadas.",
                        ),
                        (
                            "agr_rec_lad_mag",
                            "hoy",
                            "Fotos y registro de daños listos para MAG / seguro.",
                        ),
                        (
                            "agr_rec_lad_tecnica",
                            "esta_semana",
                            "Revisión técnica de reservorios, taludes y electricidad.",
                        ),
                        (
                            "agr_rec_lad_sanidad",
                            "esta_semana",
                            "Plan de control de hongos y salud animal con MAG.",
                        ),
                    ],
                    ["mag", "sngr", "ecu911", "inamhi"],
                ),
            },
        },
        "gad": {
            "preparacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Ejecuta mantenimiento preventivo de alcantarillado pluvial, "
                            "sumideros, ductos cajón y esteros en condiciones seguras."
                        ),
                        (
                            "Actualiza el padrón de hogares vulnerables y verifica "
                            "albergues temporales con SNGR y COE Cantonal."
                        ),
                        (
                            "Usa esta tendencia mensual (1–6 m) para planificación "
                            "logística; activa decisiones con pronósticos 24–72 h del "
                            "INAMHI."
                        ),
                    ],
                    [
                        "Verifica enlace operativo con COE Cantonal, SNGR, INAMHI y ECU 911.",
                        (
                            "Difunde en chats barriales que este índice es orientativo y "
                            "no sustituye alertas oficiales."
                        ),
                    ],
                    [
                        (
                            "Revisa puntos críticos, señalización, estado técnico de "
                            "bombas/generadores y equipamiento de albergues con agua "
                            "segura."
                        ),
                        "Organiza mingas comunitarias en seco para despejar drenajes.",
                    ],
                    [
                        (
                            "Activa protocolos del COE Cantonal con SNGR y ECU 911, "
                            "difundiendo solo órdenes oficiales de evacuación o cierre "
                            "vial."
                        ),
                    ],
                    [
                        (
                            "No emitas órdenes de evacuación ni declares vías seguras solo "
                            "por el color mensual de este sitio."
                        ),
                        (
                            "No expongas brigadas ni voluntarios a corrientes de agua ni "
                            "equipos eléctricos en zonas mojadas."
                        ),
                        "No habilites albergues en zonas inundables ni sin aval de SNGR.",
                    ],
                    [
                        "Represamientos de basura o troncos en puentes o ductos cajón.",
                        (
                            "Fallas en plantas de agua potable, bombeo o postes "
                            "energizados en áreas inundables."
                        ),
                        (
                            "Incremento acelerado de niveles hídricos reportado en "
                            "monitoreo comunitario."
                        ),
                    ],
                    [
                        (
                            "gad_prep_zb_enlace",
                            "hoy",
                            "Enlace activo confirmado con COE, SNGR, INAMHI y ECU 911.",
                        ),
                        (
                            "gad_prep_zb_drenaje",
                            "esta_semana",
                            "Limpieza preventiva de alcantarillas, ductos y esteros.",
                        ),
                        (
                            "gad_prep_zb_albergues",
                            "esta_semana",
                            "Padrón de vulnerables y albergues verificados con SNGR.",
                        ),
                        (
                            "gad_prep_zb_equipos",
                            "esta_semana",
                            "Revisión técnica de bombas, maquinaria y kits al día.",
                        ),
                        (
                            "gad_prep_zb_canal",
                            "esta_semana",
                            "Canal único comunitario de avisos verificados socializado.",
                        ),
                    ],
                    ["sngr", "inamhi", "erfen_inocar", "ecu911"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Inspecciona técnicamente taludes, quebradas, muros de "
                            "contención, alcantarillas viales y puentes críticos."
                        ),
                        (
                            "Organiza limpieza preventiva de cunetas y actualiza el censo "
                            "de hogares en pendiente o ribera junto a SNGR."
                        ),
                        (
                            "Prevé puntos de acopio, albergues en terreno firme y "
                            "coordinación con el COE usando avisos 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Confirma enlaces con COE Cantonal, SNGR y cuerpos de socorro; "
                            "revisa pronóstico 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Programa inspecciones técnicas de taludes y puentes, mingas "
                            "seguras de cunetas y rutas alternas para recintos."
                        ),
                    ],
                    [
                        (
                            "Coordina cierres viales y evacuaciones oficiales con "
                            "COE/SNGR/autoridades viales y despacha socorro vía ECU 911."
                        ),
                    ],
                    [
                        (
                            "No declares vías seguras ni ordenes evacuaciones basándote "
                            "únicamente en el color mensual."
                        ),
                        (
                            "No envíes cuadrillas a limpiar quebradas durante lluvias "
                            "intensas o inestabilidad."
                        ),
                        (
                            "No manipules redes eléctricas ni generadores en superficies "
                            "mojadas sin personal técnico."
                        ),
                    ],
                    [
                        "Grietas en calzadas, hundimientos viales o estribos de puentes socavados.",
                        (
                            "Represamiento de agua o lodo en quebradas aguas arriba de "
                            "sectores poblados."
                        ),
                        "Inestabilidad visible en taludes, muros municipales o postes.",
                    ],
                    [
                        (
                            "gad_prep_lad_enlace",
                            "hoy",
                            "Comunicación activa con COE, SNGR, INAMHI y ECU 911.",
                        ),
                        (
                            "gad_prep_lad_inspeccion",
                            "esta_semana",
                            "Inspección técnica de taludes, quebradas y puentes registrada.",
                        ),
                        (
                            "gad_prep_lad_censo",
                            "esta_semana",
                            "Censo de hogares en pendiente y albergues firmes actualizados.",
                        ),
                        (
                            "gad_prep_lad_cunetas",
                            "esta_semana",
                            "Limpieza de cunetas y plan de maquinaria coordinados.",
                        ),
                    ],
                    ["sngr", "inamhi", "erfen_inocar", "ecu911"],
                ),
            },
            "evento": {
                "zona_baja": _blk(
                    [
                        (
                            "Articula de inmediato la respuesta en el COE Cantonal con "
                            "SNGR y ECU 911 para ejecutar solo órdenes oficiales."
                        ),
                        (
                            "Habilita albergues autorizados con agua segura, salud, "
                            "energía segura y protección infantil."
                        ),
                        (
                            "Protege servicios esenciales y difunde un solo canal oficial "
                            "y verificado de información ciudadana."
                        ),
                    ],
                    [
                        (
                            "Apoya evacuaciones oficiales en zonas inundadas con socorro "
                            "vía ECU 911 y publica cierres viales oficiales."
                        ),
                    ],
                    [
                        (
                            "Sostén monitoreo hidrológico con INAMHI/SNGR, suministros en "
                            "albergues y registro de daños verificados."
                        ),
                    ],
                    [
                        (
                            "Ante desbordamiento súbito o personas atrapadas, canaliza "
                            "despacho inmediato vía ECU 911 y COE Cantonal."
                        ),
                    ],
                    [
                        (
                            "Nunca autorices cruce de vehículos, maquinaria ni voluntarios "
                            "por calles inundadas o puentes dañados."
                        ),
                        (
                            "No operes bombas eléctricas ni generadores en áreas mojadas o "
                            "cerradas sin personal certificado."
                        ),
                        (
                            "No autorices el retorno de familias sin autorización oficial "
                            "e inspección técnica de SNGR/COE."
                        ),
                    ],
                    [
                        (
                            "Sectores poblados incomunicados o personas atrapadas en "
                            "viviendas inundadas."
                        ),
                        "Riesgo de colapso de puentes, plantas de agua o centros de salud.",
                        "Cables caídos sobre vías inundadas o emergencias médicas colectivas.",
                    ],
                    [
                        (
                            "gad_ev_zb_coe",
                            "si_emergencia",
                            "COE Cantonal activado con SNGR y ECU 911.",
                        ),
                        (
                            "gad_ev_zb_albergues",
                            "si_emergencia",
                            "Albergues oficiales con agua segura y protección infantil.",
                        ),
                        (
                            "gad_ev_zb_comunicacion",
                            "hoy",
                            "Canal único difundiendo disposiciones oficiales verificadas.",
                        ),
                        (
                            "gad_ev_zb_sngr",
                            "hoy",
                            "Registro inicial de daños y necesidades remitido a SNGR.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Coordina con SNGR, COE y autoridades viales cierres oficiales "
                            "en tramos críticos y evacuaciones oficiales."
                        ),
                        (
                            "Canaliza rescates, atención médica y apoyo a recintos "
                            "aislados mediante ECU 911 y COE Cantonal."
                        ),
                        (
                            "Difunde por radio y canales locales cierres oficiales, "
                            "albergues seguros y avisos 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Apoya señalización de cierres viales oficiales y activa "
                            "albergues en terreno firme."
                        ),
                    ],
                    [
                        (
                            "Coordina abastecimiento básico y salud en comunidades "
                            "aisladas junto a SNGR y mantiene vigilancia técnica."
                        ),
                    ],
                    [
                        (
                            "Ante deslizamiento sobre viviendas o represamiento de "
                            "quebrada, activa alerta oficial y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No habilites paso vehicular ni maquinaria bajo caída activa "
                            "de material o lluvia intensa sin aval técnico."
                        ),
                        "No permitas cruzar quebradas crecidas ni puentes con socavación visible.",
                        (
                            "No autorices el regreso de familias sin autorización oficial "
                            "de SNGR/COE Cantonal."
                        ),
                    ],
                    [
                        "Deslizamientos bloqueando ejes viales o aislando parroquias y recintos.",
                        "Represamiento activo en quebradas con amenaza de aluvión aguas abajo.",
                        "Agrietamiento acelerado en infraestructura pública o personas atrapadas.",
                    ],
                    [
                        (
                            "gad_ev_lad_coe",
                            "si_emergencia",
                            "Coordinación activa con COE, SNGR y autoridades viales.",
                        ),
                        (
                            "gad_ev_lad_cierres",
                            "si_emergencia",
                            "Cierres viales oficiales señalizados y difundidos.",
                        ),
                        (
                            "gad_ev_lad_aislados",
                            "hoy",
                            "Albergues y apoyo a recintos aislados con SNGR.",
                        ),
                        (
                            "gad_ev_lad_911",
                            "si_emergencia",
                            "Incidentes críticos reportados al ECU 911.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
            },
            "recuperacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Autoriza el retorno únicamente tras inspección técnica "
                            "(estructural, eléctrica y sanitaria) y resolución del "
                            "COE/SNGR."
                        ),
                        (
                            "Restablece agua segura, limpieza de alcantarillado, "
                            "recolección de escombros y control vectorial."
                        ),
                        "Consolida evaluación oficial de daños y necesidades para SNGR.",
                    ],
                    [
                        (
                            "Verifica redes eléctricas con la empresa eléctrica y publica "
                            "qué sectores tienen autorización oficial de retorno."
                        ),
                    ],
                    [
                        (
                            "Despliega limpieza de drenajes, manejo ordenado de residuos, "
                            "campañas contra dengue e informe a SNGR."
                        ),
                    ],
                    [
                        (
                            "Si aparecen socavones, fugas eléctricas o nuevas lluvias "
                            "intensas, restringe acceso y avisa a ECU 911/COE."
                        ),
                    ],
                    [
                        (
                            "No levantes restricciones ni autorices retorno sin "
                            "autorización oficial e inspección de SNGR/COE."
                        ),
                        "No reconectes bombas ni alumbrado sumergidos sin certificación eléctrica.",
                        "No deposites escombros cerca de cauces, esteros o alcantarillas.",
                    ],
                    [
                        (
                            "Socavamientos en calzadas, puentes debilitados o fuga en red "
                            "de agua potable."
                        ),
                        "Riesgos eléctricos residuales en espacio público o edificaciones.",
                        "Alertas sanitarias o traslados médicos urgentes desde albergues.",
                    ],
                    [
                        (
                            "gad_rec_zb_retorno",
                            "hoy",
                            "Inspecciones técnicas y autorización oficial de retorno emitidas.",
                        ),
                        (
                            "gad_rec_zb_servicios",
                            "hoy",
                            "Agua segura y revisión eléctrica pública verificadas.",
                        ),
                        (
                            "gad_rec_zb_saneo",
                            "esta_semana",
                            "Limpieza de drenajes, residuos y control de vectores.",
                        ),
                        (
                            "gad_rec_zb_sngr",
                            "esta_semana",
                            "Reporte verificado de daños remitido a SNGR.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Realiza inspecciones técnicas geotécnicas y estructurales "
                            "antes de dar autorización oficial de retorno o reapertura "
                            "vial."
                        ),
                        (
                            "Restablece conectividad con criterios técnicos seguros sin "
                            "desestabilizar taludes saturados."
                        ),
                        (
                            "Consolida reportes oficiales para SNGR y refuerza drenajes y "
                            "vigilancia con INAMHI 24–72 h."
                        ),
                    ],
                    [
                        (
                            "Coordina evaluación técnica de vías cerradas e informa rutas "
                            "oficialmente habilitadas."
                        ),
                    ],
                    [
                        (
                            "Ejecuta despeje seguro de cunetas/vías, restablecimiento de "
                            "agua y entrega de informe oficial a SNGR."
                        ),
                    ],
                    [
                        (
                            "Si se reactiva un deslizamiento o cede un muro, suspende "
                            "trabajos, aísla el perímetro y avisa al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No autorices retorno a viviendas evacuadas ni reapertura vial "
                            "sin autorización oficial de SNGR/COE."
                        ),
                        "No deposites material de derrumbe sobre cauces ni bordes de taludes.",
                        (
                            "No intervengas infraestructura eléctrica afectada sin "
                            "personal de la empresa eléctrica."
                        ),
                    ],
                    [
                        "Nueva deformación en muros de contención, puentes o calzadas habilitadas.",
                        "Reactivación de deslizamientos o represamiento en quebradas.",
                        "Emergencias en cuadrillas o comunidades con acceso limitado.",
                    ],
                    [
                        (
                            "gad_rec_lad_inspeccion",
                            "hoy",
                            "Inspección técnica oficial de taludes, puentes y viviendas.",
                        ),
                        (
                            "gad_rec_lad_vias",
                            "hoy",
                            "Boletín oficial de vías habilitadas/cerradas difundido.",
                        ),
                        (
                            "gad_rec_lad_servicios",
                            "esta_semana",
                            "Drenajes y servicios básicos rehabilitados en parroquias.",
                        ),
                        (
                            "gad_rec_lad_sngr",
                            "esta_semana",
                            "Evaluación oficial de daños remitida a SNGR.",
                        ),
                    ],
                    ["sngr", "ecu911", "inamhi"],
                ),
            },
        },
        "escuela": {
            "preparacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Revisa techos, canaletas, patios y drenajes del plantel y "
                            "eleva libros, equipos y botiquines en planta baja."
                        ),
                        (
                            "Actualiza el directorio de representantes, protocolo de "
                            "entrega segura y ejercicios preventivos (MinEduc / SNGR)."
                        ),
                        (
                            "Consulta a diario avisos 24–72 h del INAMHI y comunicados "
                            "oficiales de MinEduc/COE."
                        ),
                    ],
                    [
                        (
                            "Verifica contactos de representantes, Distrito Educativo y "
                            "ECU 911; consulta el aviso 24–72 h del INAMHI."
                        ),
                    ],
                    [
                        (
                            "Limpia drenajes y cubiertas; eleva equipos eléctricos y "
                            "define rutas alternas seguras con familias y transportistas."
                        ),
                        "Revisa agua segura, botiquín y control de mosquitos en el plantel.",
                    ],
                    [
                        (
                            "Aplica el plan institucional: resguarda estudiantes en pisos "
                            "altos, sigue órdenes de MinEduc/COE y llama al ECU 911 si hay "
                            "emergencia."
                        ),
                    ],
                    [
                        (
                            "Nunca permitas que estudiantes, docentes ni transporte "
                            "escolar crucen calles inundadas, ríos ni puentes dañados."
                        ),
                        (
                            "No manipules tableros eléctricos si tú, el tablero o el piso "
                            "están mojados. Solicita ayuda técnica."
                        ),
                        (
                            "No decidas suspensiones ni cambios de modalidad solo por el "
                            "color mensual; sigue disposiciones de MinEduc/COE."
                        ),
                        (
                            "No liberes estudiantes menores sin registro y entrega a "
                            "representantes autorizados."
                        ),
                    ],
                    [
                        (
                            "Ingreso rápido de agua a patios o aulas de planta baja con "
                            "estudiantes presentes."
                        ),
                        (
                            "Cables caídos cerca del plantel o rutas de entrada/salida "
                            "anegadas con corriente."
                        ),
                        "Estudiantes, docentes o transporte escolar atrapados por inundación.",
                    ],
                    [
                        (
                            "esc_prep_zb_contactos",
                            "hoy",
                            "Directorio de representantes, Distrito y ECU 911 actualizado.",
                        ),
                        (
                            "esc_prep_zb_avisos",
                            "hoy",
                            "Avisos 24–72 h INAMHI y canales oficiales MinEduc verificados.",
                        ),
                        (
                            "esc_prep_zb_drenaje",
                            "esta_semana",
                            "Techos, canaletas y drenajes limpios; equipos elevados.",
                        ),
                        (
                            "esc_prep_zb_rutas",
                            "esta_semana",
                            "Entrega segura y rutas alternas socializadas con familias.",
                        ),
                        (
                            "esc_prep_zb_plan",
                            "esta_semana",
                            "Botiquín, agua segura y ejercicio preventivo revisados.",
                        ),
                    ],
                    ["mineduc", "sngr", "inamhi", "ecu911"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Inspecciona muros perimetrales, techos, desagües y taludes "
                            "cercanos y reporta grietas al Distrito y SNGR."
                        ),
                        (
                            "Señaliza puntos seguros en terreno firme, actualiza contactos "
                            "y coordina protocolos con transportistas escolares."
                        ),
                        (
                            "Revisa a diario pronósticos 24–72 h del INAMHI y comunicados "
                            "oficiales de MinEduc/COE."
                        ),
                    ],
                    [
                        (
                            "Observa muros, patios y laderas colindantes; verifica "
                            "contactos de familias, Distrito y ECU 911."
                        ),
                    ],
                    [
                        (
                            "Limpia desagües y delimita patios alejados de taludes o "
                            "árboles altos para tormentas."
                        ),
                        "Revisa rutas seguras y puntos de espera ante cierres viales oficiales.",
                    ],
                    [
                        (
                            "Si aparecen grietas activas, caída de rocas o crecida de "
                            "quebrada, traslada estudiantes a terreno firme y llama al ECU "
                            "911."
                        ),
                    ],
                    [
                        (
                            "No permitas que estudiantes ni transporte crucen quebradas "
                            "crecidas, derrumbes ni puentes debilitados."
                        ),
                        (
                            "No utilices aulas junto a muros agrietados o taludes húmedos "
                            "hasta inspección técnica."
                        ),
                        (
                            "No manipules tableros o equipos eléctricos si tú o el acceso "
                            "están mojados."
                        ),
                    ],
                    [
                        "Grietas nuevas o filtraciones en muros, aulas o taludes junto al plantel.",
                        "Caída de piedras, inclinación de postes/árboles o crecida lodosa cercana.",
                        "Transporte escolar o estudiantes detenidos en vías con derrumbes.",
                    ],
                    [
                        (
                            "esc_prep_lad_muros",
                            "hoy",
                            "Inspección visual de muros, patios y taludes registrada.",
                        ),
                        (
                            "esc_prep_lad_contactos",
                            "hoy",
                            "Contactos de familias, Distrito y ECU 911 verificados.",
                        ),
                        (
                            "esc_prep_lad_seguras",
                            "esta_semana",
                            "Desagües despejados y zonas seguras señalizadas.",
                        ),
                        (
                            "esc_prep_lad_transporte",
                            "esta_semana",
                            "Protocolos de lluvia acordados con familias y transporte.",
                        ),
                    ],
                    ["mineduc", "sngr", "inamhi", "ecu911"],
                ),
            },
            "evento": {
                "zona_baja": _blk(
                    [
                        (
                            "Acata de inmediato disposiciones oficiales de MinEduc y COE "
                            "Cantonal sobre resguardo, virtualidad o suspensión."
                        ),
                        (
                            "Evita que estudiantes, docentes o buses crucen calles "
                            "inundadas o ríos; resguárdalos en pisos altos seguros."
                        ),
                        (
                            "Comunica por canales verificados con familias y llama al ECU "
                            "911 ante aislamiento o peligro."
                        ),
                    ],
                    [
                        (
                            "Mantén estudiantes en zona alta segura durante aguaceros y "
                            "organiza entrega controlada solo con vías seguras."
                        ),
                    ],
                    [
                        (
                            "Aplica lineamientos de continuidad educativa de MinEduc y "
                            "coordina con SNGR/GAD si el plantel se habilita como albergue."
                        ),
                    ],
                    [
                        (
                            "Si entra agua al plantel, hay cables caídos o personas "
                            "aisladas, llama al ECU 911 y avisa al Distrito."
                        ),
                    ],
                    [
                        (
                            "Nunca despaches estudiantes ni buses escolares por calles "
                            "inundadas o puentes cubiertos."
                        ),
                        "No manipules tableros eléctricos si el piso o acceso están mojados.",
                        (
                            "No reingreses a un plantel evacuado sin autorización oficial "
                            "de MinEduc y SNGR/COE."
                        ),
                    ],
                    [
                        "Agua entrando a aulas/patios o aislando el acceso con estudiantes dentro.",
                        (
                            "Falla eléctrica con chispas, cables caídos o emergencia "
                            "médica estudiantil."
                        ),
                        "Transporte escolar varado en vía inundada.",
                    ],
                    [
                        (
                            "esc_ev_zb_resguardo",
                            "si_emergencia",
                            "Estudiantes y personal en planta alta o punto seguro.",
                        ),
                        (
                            "esc_ev_zb_mineduc",
                            "si_emergencia",
                            "Disposiciones oficiales de MinEduc y COE aplicadas.",
                        ),
                        (
                            "esc_ev_zb_familias",
                            "hoy",
                            "Entrega ordenada y comunicación verificada con representantes.",
                        ),
                        (
                            "esc_ev_zb_911",
                            "si_emergencia",
                            "Aislamiento o emergencias reportados al ECU 911.",
                        ),
                    ],
                    ["mineduc", "ecu911", "sngr", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Aplica medidas oficiales de MinEduc/COE ante vías cortadas o "
                            "deslizamientos y suspende uso de patios junto a taludes."
                        ),
                        (
                            "Mantén estudiantes en zona firme lejos de muros agrietados o "
                            "quebradas hasta salida segura y autorizada."
                        ),
                        (
                            "Llama al ECU 911 ante caída de material o daño estructural y "
                            "avisa por canales oficiales y radio local."
                        ),
                    ],
                    [
                        (
                            "Usa solo áreas firmes seguras y coordina con Distrito y "
                            "familias el retiro según estado oficial vial."
                        ),
                    ],
                    [
                        (
                            "Sostiene virtualidad o suspensión preventiva oficial mientras "
                            "persistan cierres viales y lluvias (INAMHI 24–72 h)."
                        ),
                    ],
                    [
                        (
                            "Ante deslizamiento cercano o colapso de muro, resguarda en "
                            "terreno firme y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No utilices aulas junto a muros agrietados, filtraciones o "
                            "taludes inestables."
                        ),
                        (
                            "No envíes estudiantes ni buses por vías con derrumbes activos "
                            "o cierres oficiales."
                        ),
                        (
                            "No retornes al plantel tras evacuación sin autorización "
                            "oficial de MinEduc y SNGR/COE."
                        ),
                    ],
                    [
                        "Crujidos, grietas repentinas en aulas/muros o caída de piedras cerca.",
                        (
                            "Quebradas crecidas cortando acceso escolar o transporte en "
                            "tramo peligroso."
                        ),
                        "Personas lesionadas o comunidad educativa incomunicada.",
                    ],
                    [
                        (
                            "esc_ev_lad_firme",
                            "si_emergencia",
                            "Estudiantes en zona firme lejos de taludes y muros.",
                        ),
                        (
                            "esc_ev_lad_mineduc",
                            "si_emergencia",
                            "Disposiciones oficiales de MinEduc y COE aplicadas.",
                        ),
                        (
                            "esc_ev_lad_comunicacion",
                            "hoy",
                            "Familias y transportistas informados por canales verificados.",
                        ),
                        (
                            "esc_ev_lad_911",
                            "si_emergencia",
                            "Incidentes críticos reportados al ECU 911.",
                        ),
                    ],
                    ["mineduc", "ecu911", "sngr", "inamhi"],
                ),
            },
            "recuperacion": {
                "zona_baja": _blk(
                    [
                        (
                            "Retoma clases presenciales únicamente tras autorización "
                            "oficial de MinEduc y SNGR/COE, previa inspección técnica."
                        ),
                        (
                            "Garantiza agua segura, desinfección de aulas/baños y control "
                            "de mosquitos antes del ingreso estudiantil."
                        ),
                        (
                            "Verifica estado oficial de rutas escolares y reporta daños al "
                            "Distrito Educativo y GAD."
                        ),
                    ],
                    [
                        (
                            "Confirma autorización oficial de reingreso e inspección "
                            "eléctrica/sanitaria antes de abrir el plantel."
                        ),
                    ],
                    [
                        (
                            "Desinfecta con personal equipado (sin exponer estudiantes), "
                            "verifica rutas habilitadas y reporta daños."
                        ),
                    ],
                    [
                        (
                            "Si hallas cables dañados, paredes socavadas o nueva "
                            "inundación, suspende el ingreso y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No reabras ni reingreses al plantel sin autorización oficial "
                            "de MinEduc y SNGR/COE."
                        ),
                        "No enciendas tableros eléctricos o bombas húmedas sin revisión técnica.",
                        (
                            "No uses cisternas inundadas sin desinfección ni retomes rutas "
                            "no habilitadas."
                        ),
                    ],
                    [
                        "Daños estructurales en techos, paredes o hundimiento de patios.",
                        "Chispas, cables expuestos o fuga de gas en cocinas escolares.",
                        "Brotes sanitarios o accidentes durante limpieza.",
                    ],
                    [
                        (
                            "esc_rec_zb_autorizacion",
                            "hoy",
                            "Autorización oficial de MinEduc y SNGR/COE confirmada.",
                        ),
                        (
                            "esc_rec_zb_inspeccion",
                            "hoy",
                            "Inspección eléctrica, estructural y sanitaria lista.",
                        ),
                        (
                            "esc_rec_zb_saneo",
                            "esta_semana",
                            "Aulas/baños desinfectados, agua segura y sin criaderos.",
                        ),
                        (
                            "esc_rec_zb_rutas",
                            "esta_semana",
                            "Rutas escolares oficialmente habilitadas verificadas.",
                        ),
                    ],
                    ["mineduc", "sngr", "ecu911", "inamhi"],
                ),
                "ladera": _blk(
                    [
                        (
                            "Reanuda clases presenciales solo con autorización oficial de "
                            "MinEduc y SNGR/COE tras inspección de muros y taludes."
                        ),
                        (
                            "Mantén clausuradas aulas junto a paredes fisuradas o taludes "
                            "saturados hasta dictamen técnico."
                        ),
                        (
                            "Confirma estado oficial de vías y senderos escolares y "
                            "reporta daños al Distrito y GAD."
                        ),
                    ],
                    [
                        (
                            "Confirma autorización oficial y dictamen técnico del plantel "
                            "y accesos; revisa avisos 24–72 h INAMHI."
                        ),
                    ],
                    [
                        (
                            "Solicita revisión eléctrica, despeje técnico de desagües y "
                            "comunica modalidad oficial a familias."
                        ),
                    ],
                    [
                        (
                            "Si reaparecen grietas o caída de piedras, evacúa a terreno "
                            "firme y llama al ECU 911."
                        ),
                    ],
                    [
                        (
                            "No reingreses a un plantel evacuado sin autorización oficial "
                            "de MinEduc y SNGR/COE."
                        ),
                        (
                            "No habilites aulas junto a muros fisurados ni senderos sobre "
                            "tierra deslizada."
                        ),
                        "No manipules instalaciones eléctricas húmedas sin técnico calificado.",
                    ],
                    [
                        "Nuevas fisuras en aulas/muros o desprendimientos colindantes.",
                        "Caminos escolares hundidos o puentes peatonales socavados.",
                        "Postes inclinados o cables comprometidos en accesos escolares.",
                    ],
                    [
                        (
                            "esc_rec_lad_autorizacion",
                            "hoy",
                            "Autorización oficial y dictamen técnico confirmados.",
                        ),
                        (
                            "esc_rec_lad_inspeccion",
                            "hoy",
                            "Aulas en zona segura y electricidad verificadas.",
                        ),
                        (
                            "esc_rec_lad_vias",
                            "esta_semana",
                            "Vías y senderos escolares habilitados oficialmente.",
                        ),
                        (
                            "esc_rec_lad_reporte",
                            "esta_semana",
                            "Reporte de daños entregado al Distrito Educativo.",
                        ),
                    ],
                    ["mineduc", "sngr", "ecu911", "inamhi"],
                ),
            },
        },
    },
    "entorno_overlays": {
        "hogar": {
            "preparacion": {
                "urbano": _ov(
                    "Drenaje pluvial y red eléctrica urbana",
                    "esta_semana",
                    (
                        "Limpia sumideros frente a tu cuadra y no almacenes bienes "
                        "críticos en parqueaderos o bodegas subterráneas."
                    ),
                    (
                        "No estaciones vehículos en pasos deprimidos ni calles "
                        "históricamente inundables."
                    ),
                    "Alcantarillas expulsando agua a presión o cables del alumbrado chispeando.",
                    "ov_hog_prep_urb",
                    "Sumideros de tu cuadra revisados y bienes fuera de sótanos.",
                    ["sngr", "ecu911"],
                ),
                "rural": _ov(
                    "Posible aislamiento vial y energía",
                    "esta_semana",
                    (
                        "Almacena reserva de agua segura, víveres secos, radio a pilas y "
                        "linterna; coordina con tu junta parroquial."
                    ),
                    "No dependas de un único paso de estero o puente rural sin plan alterno.",
                    "Puente comunitario socavado o recinto quedando incomunicado.",
                    "ov_hog_prep_rur",
                    "Reserva de agua/víveres secos y enlace con junta parroquial.",
                    ["sngr", "ecu911"],
                ),
            },
            "evento": {
                "urbano": _ov(
                    "Tráfico y servicios urbanos",
                    "hoy",
                    (
                        "Evita desplazamientos urbanos innecesarios durante aguaceros y "
                        "aléjate de pasos a desnivel y postes."
                    ),
                    (
                        "No camines por aceras inundadas donde pueda haber alcantarillas "
                        "abiertas o cables sumergidos."
                    ),
                    "Vehículos atrapados en pasos deprimidos o transformadores con chispas.",
                    "ov_hog_ev_urb",
                    "Desplazamientos urbanos no esenciales suspendidos.",
                    ["ecu911", "sngr"],
                ),
                "rural": _ov(
                    "Recintos aislados y radio local",
                    "hoy",
                    (
                        "Sigue radio comunitaria y avisos de la junta parroquial si falla "
                        "la señal móvil; permanece en zona alta."
                    ),
                    (
                        "No salgas en moto, camioneta ni a pie por caminos vecinales "
                        "anegados o esteros crecidos."
                    ),
                    "Comunidad incomunicada sin agua segura o paciente que requiere rescate.",
                    "ov_hog_ev_rur",
                    "Radio comunitaria activa y permanencia en zona alta segura.",
                    ["ecu911", "sngr"],
                ),
            },
            "recuperacion": {
                "urbano": _ov(
                    "Saneamiento urbano",
                    "esta_semana",
                    (
                        "Saca residuos dañados solo en puntos y horarios del municipio "
                        "para evitar tapar alcantarillas."
                    ),
                    (
                        "No reconectes cisternas o bombas sumergidas sin limpieza y "
                        "revisión eléctrica."
                    ),
                    "Socavones en calzada o rotura de red de agua/alcantarillado.",
                    "ov_hog_rec_urb",
                    "Residuos dispuestos solo en horarios oficiales municipales.",
                    ["sngr", "ecu911"],
                ),
                "rural": _ov(
                    "Agua segura y accesos rurales",
                    "esta_semana",
                    (
                        "Desinfecta reservorios o pozos con guía sanitaria local y "
                        "confirma caminos habilitados con la junta parroquial."
                    ),
                    "No cruces puentes rurales dañados aunque ya haya bajado el nivel del río.",
                    "Fuentes de agua comunitaria contaminadas o puentes socavados.",
                    "ov_hog_rec_rur",
                    "Pozos/reservorios evaluados y rutas rurales confirmadas.",
                    ["sngr", "ecu911"],
                ),
            },
        },
        "agricultura": {
            "preparacion": {
                "urbano": _ov(
                    "Periurbano y centros de acopio",
                    "esta_semana",
                    (
                        "Eleva sacos, semillas y balanceado en centros de acopio/mercados "
                        "periurbanos y revisa drenajes internos."
                    ),
                    "No almacenes agroquímicos cerca de desagües pluviales urbanos.",
                    "Anegamiento de bodegas con químicos o tableros energizados.",
                    "ov_agr_prep_urb",
                    "Centros de acopio/bodegas periurbanas elevados y drenados.",
                    ["mag", "sngr"],
                ),
                "rural": _ov(
                    "Juntas de riego y puentes vecinales",
                    "esta_semana",
                    (
                        "Coordina con asociaciones campesinas y juntas de riego limpieza "
                        "colectiva de canales y revisión de puentes."
                    ),
                    "No postergues el traslado preventivo del ganado hasta que haya crecidas.",
                    "Obstrucción grave de puentes o canales comunitarios.",
                    "ov_agr_prep_rur",
                    "Limpieza colectiva de canales coordinada con asociación.",
                    ["mag", "sngr"],
                ),
            },
            "evento": {
                "urbano": _ov(
                    "Patios de carga periurbanos",
                    "hoy",
                    (
                        "Suspende carga y descarga en patios inundados de mercados o "
                        "bodegas periurbanas."
                    ),
                    "No entres a cuartos fríos o bodegas inundadas con energía activa.",
                    "Cortocircuitos o colapso de cubiertas en bodegas/mercados.",
                    "ov_agr_ev_urb",
                    "Operaciones en patios de acopio inundados detenidas.",
                    ["ecu911", "mag"],
                ),
                "rural": _ov(
                    "Recintos agrícolas aislados",
                    "hoy",
                    (
                        "Comunica estado de recintos aislados por radio comunitaria o "
                        "mensajería con tu asociación/junta parroquial."
                    ),
                    "No fuerces el paso de camiones con cosecha por puentes rurales debilitados.",
                    "Recinto agrícola incomunicado con familias en riesgo.",
                    "ov_agr_ev_rur",
                    "Reporte rural enviado a asociación/junta parroquial.",
                    ["ecu911", "sngr", "mag"],
                ),
            },
            "recuperacion": {
                "urbano": _ov(
                    "Bodegas de acopio",
                    "esta_semana",
                    (
                        "Limpia y desinfecta bodegas tras autorización y revisión "
                        "eléctrica antes de recibir cosecha sana."
                    ),
                    "No mezcles producto húmedo o contaminado con lotes sanos.",
                    "Derrames de insumos o daño estructural en galpones.",
                    "ov_agr_rec_urb",
                    "Bodegas desinfectadas y revisadas antes del nuevo acopio.",
                    ["mag", "sngr"],
                ),
                "rural": _ov(
                    "Caminos vecinales y riego",
                    "esta_semana",
                    (
                        "Coordina con técnicos del MAG y GAD parroquial la evaluación de "
                        "caminos vecinales y canales dañados."
                    ),
                    "No habilites pasos improvisados sobre puentes socavados.",
                    "Colapso posterior de puentes rurales o rotura de canales principales.",
                    "ov_agr_rec_rur",
                    "Evaluación de vías y canales coordinada con MAG/GAD.",
                    ["mag", "sngr"],
                ),
            },
        },
        "gad": {
            "preparacion": {
                "urbano": _ov(
                    "Pasos deprimidos y colectores urbanos",
                    "esta_semana",
                    (
                        "Coordina con empresas de agua/aseo y tránsito limpieza de "
                        "colectores y señalización de pasos inundables."
                    ),
                    "No dejes contenedores de basura junto a sumideros en zonas bajas.",
                    "Obstrucción de colectores mayores o pasos deprimidos anegados.",
                    "ov_gad_prep_urb",
                    "Colectores urbanos y señalización de pasos verificados.",
                    ["sngr", "ecu911"],
                ),
                "rural": _ov(
                    "Parroquias y radio comunitaria",
                    "esta_semana",
                    (
                        "Activa comités parroquiales con radio/perifoneo y verifica "
                        "accesos y acopios para recintos aislados."
                    ),
                    "No dependas solo de internet móvil para avisar a recintos sin señal estable.",
                    "Daño en puentes rurales de acceso único.",
                    "ov_gad_prep_rur",
                    "Comités parroquiales con radio/perifoneo activos.",
                    ["sngr", "ecu911"],
                ),
            },
            "evento": {
                "urbano": _ov(
                    "Control de tránsito urbano",
                    "hoy",
                    (
                        "Coordina control en pasos a desnivel y avenidas inundadas con "
                        "Policía/agentes municipales."
                    ),
                    "No habilites desvíos por calles secundarias también inundables.",
                    "Vehículos o buses atrapados en vías urbanas inundadas.",
                    "ov_gad_ev_urb",
                    "Control de tránsito urbano coordinado en zonas inundables.",
                    ["ecu911", "sngr"],
                ),
                "rural": _ov(
                    "Enlace con juntas parroquiales",
                    "hoy",
                    "Usa radio local/perifoneo para confirmar estado de recintos sin telefonía.",
                    "No despaches vehículos sin evaluación previa de puentes y taludes rurales.",
                    "Parroquia o recinto incomunicado con urgencia humanitaria.",
                    "ov_gad_ev_rur",
                    "Verificación radial de recintos rurales en curso.",
                    ["ecu911", "sngr"],
                ),
            },
            "recuperacion": {
                "urbano": _ov(
                    "Escombros y redes subterráneas",
                    "esta_semana",
                    "Organiza acopio temporal de voluminosos/escombros y lavado seguro de vías.",
                    (
                        "No reabras parques ni pasos deprimidos antes de revisar redes "
                        "eléctricas subterráneas."
                    ),
                    "Hundimiento de pavimento o postes dañados en espacio público.",
                    "ov_gad_rec_urb",
                    "Acopio municipal de escombros y revisión eléctrica activa.",
                    ["sngr", "ecu911"],
                ),
                "rural": _ov(
                    "Puentes vecinales y agua comunitaria",
                    "esta_semana",
                    (
                        "Prioriza junto a SNGR y Prefectura evaluación técnica de puentes "
                        "y agua entubada rural."
                    ),
                    "No restablezcas tráfico pesado por vías saturadas sin autorización técnica.",
                    "Contaminación de captaciones rurales o falla de puentes.",
                    "ov_gad_rec_rur",
                    "Puentes vecinales y agua comunitaria priorizados con SNGR.",
                    ["sngr", "ecu911"],
                ),
            },
        },
        "escuela": {
            "preparacion": {
                "urbano": _ov(
                    "Accesos y tránsito escolar urbano",
                    "esta_semana",
                    (
                        "Coordina entrada/salida escalonada lejos de pasos deprimidos y "
                        "avenidas inundables."
                    ),
                    "No estaciones buses escolares en calles con acumulación rápida de agua.",
                    "Anegamiento severo en accesos urbanos en hora pico escolar.",
                    "ov_esc_prep_urb",
                    "Plan de entrada/salida segura coordinado con tránsito.",
                    ["mineduc", "sngr"],
                ),
                "rural": _ov(
                    "Senderos y puentes escolares rurales",
                    "esta_semana",
                    (
                        "Verifica senderos, quebradas y puentes peatonales y define aviso "
                        "temprano por radio comunitaria."
                    ),
                    (
                        "No esperes al inicio de la jornada para avisar cambios oficiales "
                        "a familias rurales."
                    ),
                    "Puente peatonal o camino escolar rural dañado.",
                    "ov_esc_prep_rur",
                    "Senderos rurales y aviso por radio verificados.",
                    ["mineduc", "sngr"],
                ),
            },
            "evento": {
                "urbano": _ov(
                    "Paradas y transporte urbano",
                    "hoy",
                    (
                        "Evita liberar estudiantes hacia paradas inundadas; mantén "
                        "resguardo interno hasta retiro autorizado."
                    ),
                    "No autorices traslados urbanos en buses por avenidas anegadas.",
                    "Bus escolar varado en vía inundada o paso deprimido.",
                    "ov_esc_ev_urb",
                    "Estudiantes resguardados hasta retiro seguro urbano.",
                    ["mineduc", "ecu911"],
                ),
                "rural": _ov(
                    "Aviso por radio y docentes locales",
                    "hoy",
                    (
                        "Difunde disposiciones del Distrito por radio local ante fallas de "
                        "señal celular."
                    ),
                    "No permitas que estudiantes retornen solos cruzando quebradas o esteros.",
                    "Estudiantes o docentes incomunicados en recinto rural.",
                    "ov_esc_ev_rur",
                    "Disposiciones difundidas por radio local/docentes.",
                    ["mineduc", "ecu911"],
                ),
            },
            "recuperacion": {
                "urbano": _ov(
                    "Entorno escolar urbano",
                    "esta_semana",
                    (
                        "Verifica con el municipio limpieza de alcantarillas y seguridad "
                        "de aceras y semáforos."
                    ),
                    "No permitas circulación estudiantil junto a cables caídos o socavones.",
                    "Daño vial o eléctrico frente al ingreso escolar.",
                    "ov_esc_rec_urb",
                    "Aceras, semáforos y drenajes del entorno revisados.",
                    ["mineduc", "sngr"],
                ),
                "rural": _ov(
                    "Continuidad educativa rural",
                    "esta_semana",
                    (
                        "Coordina alternativas pedagógicas oficiales si caminos o puentes "
                        "rurales siguen cerrados."
                    ),
                    (
                        "No reanudes asistencia presencial por pasos improvisados sobre "
                        "ríos o derrumbes."
                    ),
                    "Nuevo corte de camino escolar rural tras lluvias.",
                    "ov_esc_rec_rur",
                    "Alternativa pedagógica oficial coordinada con Distrito.",
                    ["mineduc", "sngr"],
                ),
            },
        },
    },
}


def resolve_action_guide(
    profile: str,
    stage: str = "preparacion",
    exposicion: str = "zona_baja",
    entorno: str = "urbano",
) -> dict[str, Any]:
    """Deterministically resolve verified guidance, overlay, and source entries."""
    safe_prof = profile if profile in ACTION_GUIDE_V2["matrix"] else "hogar"
    safe_stage = stage if stage in VALID_STAGES else "preparacion"
    safe_exp = exposicion if exposicion in ("zona_baja", "ladera") else "zona_baja"
    safe_env = entorno if entorno in ("urbano", "rural") else "urbano"

    base = ACTION_GUIDE_V2["matrix"][safe_prof][safe_stage][safe_exp]
    ov = ACTION_GUIDE_V2["entorno_overlays"][safe_prof][safe_stage][safe_env]

    ventanas = {k: list(v) for k, v in base["ventanas"].items()}
    ex_win = ov["ventana_extra"]["window"]
    ventanas[ex_win].append(ov["ventana_extra"]["text"])

    que_evitar = [*base["que_evitar"], ov["que_evitar_extra"]]
    senales = [*base["senales_ecu911"], ov["senal_ecu911_extra"]]
    checklist = [*base["checklist_local"], ov["checklist_extra"]]

    seen_src: list[str] = []
    for sid in (*base["source_ids"], *ov["source_ids"]):
        if sid in OFFICIAL_SOURCES["sources"] and sid not in seen_src:
            seen_src.append(sid)

    return {
        "profile": safe_prof,
        "stage": safe_stage,
        "exposicion": safe_exp,
        "entorno": safe_env,
        "foco_entorno": ov["foco"],
        "prioridades_3": list(base["prioridades_3"]),
        "ventanas": ventanas,
        "que_evitar": que_evitar,
        "senales_ecu911": senales,
        "checklist_local": checklist,
        "source_ids": seen_src,
        "sources": [OFFICIAL_SOURCES["sources"][sid] for sid in seen_src],
        "last_verified": LAST_PROTOCOL_VERIFIED_DATE,
    }
