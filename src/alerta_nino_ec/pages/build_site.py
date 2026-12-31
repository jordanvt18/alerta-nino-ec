"""Build self-contained, citizen-first static GitHub Pages site under ``docs/``."""

from __future__ import annotations

import json
import logging
import math
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlencode

import geopandas as gpd
import pandas as pd

from alerta_nino_ec.config import DEFAULT_PATHS, RISK_COLORS, TEST_EVENT_WINDOWS, ProjectPaths
from alerta_nino_ec.data.chirps_v3_migration import evaluate_data_freshness
from alerta_nino_ec.pages.action_guide_data import (
    ACTION_GUIDE_V2,
    EXTENDED_SAFETY_DISCLAIMER,
    INAMHI_ALERTS_URL,
    LAST_PROTOCOL_VERIFIED_DATE,
    LOCALITY_ALIASES,
    OFFICIAL_ALERTS_STATUS,
    OFFICIAL_SOURCES,
    PREVENTIVE_DISCLAIMER,
    VALID_ENVIRONMENTS,
    VALID_EXPOSURES,
    VALID_STAGES,
    VALID_VIEWS,
    resolve_action_guide,
    validate_official_alerts_status,
)

__all__ = [
    "ACTION_GUIDE_V2",
    "ACTION_PROFILES",
    "EMERGENCY_CONTACTS",
    "EXTENDED_SAFETY_DISCLAIMER",
    "INAMHI_ALERTS_URL",
    "LAST_PROTOCOL_VERIFIED_DATE",
    "LOCALITY_ALIASES",
    "OFFICIAL_ALERTS_STATUS",
    "OFFICIAL_SOURCES",
    "PAGES_URL",
    "PREVENTIVE_DISCLAIMER",
    "REPO_URL",
    "VALID_ENVIRONMENTS",
    "VALID_EXPOSURES",
    "VALID_STAGES",
    "VALID_VIEWS",
    "build_github_pages",
    "build_share_url",
    "resolve_action_guide",
    "validate_official_alerts_status",
]

logger = logging.getLogger(__name__)

REPO_URL = "https://github.com/jordanvt18/alerta-nino-ec"
PAGES_URL = "https://jordanvt18.github.io/alerta-nino-ec/"
SCHEDULE_LABEL = "Lunes y Jueves · 07:00 hora Ecuador (12:00 UTC)"
TEMPLATE_PATH = Path(__file__).with_name("template.html")

MONTH_NAMES_ES: dict[int, str] = {
    1: "Ene",
    2: "Feb",
    3: "Mar",
    4: "Abr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Ago",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dic",
}

EMERGENCY_CONTACTS: list[dict[str, str]] = [
    {
        "name": "ECU 911",
        "role": "Emergencias inmediatas (inundaciones, rescates, deslizamientos, salud)",
        "contact": "Llama al 911 (24/7, gratuito)",
        "tel": "911",
        "url": "https://www.ecu911.gob.ec/",
    },
    {
        "name": "SNGR — Secretaría Nacional de Gestión de Riesgos",
        "role": "Alertas oficiales, albergues temporales y estado de vías por cantón",
        "contact": "Alertas y mapas oficiales",
        "url": "https://www.gestionderiesgos.gob.ec/",
    },
    {
        "name": "INAMHI",
        "role": "Pronósticos diarios (24–72 h), avisos de lluvias intensas y crecidas",
        "contact": "Alertas y boletines oficiales",
        "url": INAMHI_ALERTS_URL,
    },
    {
        "name": "Comité Nacional ERFEN / INOCAR",
        "role": "Monitoreo oceánico oficial del fenómeno El Niño frente a la costa ecuatoriana",
        "contact": "Comunicados ERFEN",
        "url": "https://www.inocar.mil.ec/",
    },
    {
        "name": "MAG — Ministerio de Agricultura y Ganadería",
        "role": (
            "Recomendaciones para cultivos, ganado y seguro agrícola frente a excesos de lluvia"
        ),
        "contact": "Atención rural y agrícola",
        "url": "https://www.agricultura.gob.ec/",
    },
    {
        "name": "Ministerio de Educación del Ecuador",
        "role": (
            "Disposiciones oficiales sobre continuidad educativa, virtualidad o suspensión "
            "preventiva de clases"
        ),
        "contact": "Comunicados educativos oficiales",
        "url": "https://educacion.gob.ec/",
    },
]

# Practical, plain-Spanish checklists tailored for Ecuador by profile, alert tier & terrain
ACTION_PROFILES: dict[str, dict[str, Any]] = {
    "hogar": {
        "label": "Hogar y Familia",
        "icon": "🏠",
        "by_tier": {
            "Verde": {
                "baja": [
                    "Limpia canaletas, sumideros y patios antes del pico de lluvias.",
                    "Guarda documentos vitales (cédula, escrituras, carnés) en funda plástica.",
                    "Ubica el punto alto o albergue más cercano en tu barrio.",
                    "Sigue los avisos semanales de INAMHI y SNGR.",
                ],
                "andina": [
                    "Revisa canales de agua lluvia en techos, patios y muros de contención.",
                    "Observa si aparecen grietas nuevas en terrenos, veredas o laderas cercanas.",
                    "Guarda documentos importantes en un lugar seco y accesible.",
                    "Sigue los avisos semanales de INAMHI y SNGR.",
                ],
            },
            "Amarillo": {
                "baja": [
                    "Eleva electrodomésticos, cables y tanques de gas sobre bloques o repisas.",
                    (
                        "Prepara mochila de emergencia (agua 3 días, linterna, pilas, botiquín, "
                        "radio)."
                    ),
                    "Retira basura y escombros de alcantarillas frente a tu vivienda.",
                    "Acuerda un punto de encuentro familiar y teléfonos de respaldo.",
                ],
                "andina": [
                    "Evita construir o almacenar peso cerca de bordes de quebradas o taludes.",
                    "Prepara mochila de emergencia (agua, linterna, botiquín, ropa seca, radio).",
                    "Limpia acequias y desagües para que el agua no socave los cimientos.",
                    "Identifica vías alternas si tu calle suele cerrarse por derrumbes.",
                ],
            },
            "Naranja": {
                "baja": [
                    (
                        "No manipules el tablero eléctrico si tú, el tablero o el acceso están "
                        "mojados. Solicita ayuda a un electricista."
                    ),
                    (
                        "Traslada temporalmente adultos mayores, niños o personas con movilidad "
                        "reducida."
                    ),
                    "No cruces a pie ni en vehículo calles, vías o cauces inundados.",
                    (
                        "Elimina agua estancada en baldes y recipientes para prevenir dengue y "
                        "leptospirosis."
                    ),
                    "Mantén el celular cargado y escucha reportes del COE Cantonal y ECU 911.",
                ],
                "andina": [
                    (
                        "Vigila grietas, agua turbia brotando de laderas o inclinación de postes y "
                        "árboles."
                    ),
                    (
                        "Define una ruta rápida de salida hacia terreno firme si se escuchan "
                        "ruidos del talud."
                    ),
                    "Evita circular de noche por vías de montaña con lluvia persistente.",
                    (
                        "Ten lista la mochila de emergencia junto a la puerta y coordina con tus "
                        "vecinos."
                    ),
                ],
            },
            "Rojo": {
                "baja": [
                    (
                        "Prepara una ruta segura si vives junto a ríos o en zonas inundables y "
                        "sigue las órdenes oficiales de evacuación."
                    ),
                    (
                        "No manipules el tablero eléctrico si tú, el tablero o el acceso están "
                        "mojados. Solicita ayuda a un electricista."
                    ),
                    "No cruces a pie ni en vehículo calles, vías o cauces inundados.",
                    (
                        "Hierve o desinfecta el agua de consumo y usa botas de caucho para evitar "
                        "infecciones."
                    ),
                    "Avisa a tu familia y reporta emergencias o personas aisladas al ECU 911.",
                ],
                "andina": [
                    (
                        "Prepara una ruta segura si vives junto a ríos o en zonas inundables y "
                        "sigue las órdenes oficiales de evacuación."
                    ),
                    "Aléjate de laderas empinadas, muros húmedos y puentes sobre ríos crecidos.",
                    (
                        "No manipules el tablero eléctrico si tú, el tablero o el acceso están "
                        "mojados. Solicita ayuda a un electricista."
                    ),
                    "Sigue únicamente indicaciones del COE Cantonal, SNGR y llama al ECU 911.",
                ],
            },
        },
    },
    "agricultura": {
        "label": "Agricultura y Ganadería",
        "icon": "🌾",
        "by_tier": {
            "Verde": {
                "baja": [
                    (
                        "Limpia canales de drenaje internos en parcelas de arroz, banano, cacao o "
                        "maíz."
                    ),
                    "Revisa el estado de compuertas, alcantarillas y caminos de salida de cosecha.",
                    "Consulta la fecha recomendada de siembra con técnicos locales del MAG.",
                ],
                "andina": [
                    "Conserva cobertura vegetal y zanjas de desviación en parcelas con pendiente.",
                    "Revisa el drenaje de invernaderos y bodegas de insumos agrícolas.",
                    "Planifica cosechas considerando semanas más húmedas.",
                ],
            },
            "Amarillo": {
                "baja": [
                    "Profundiza zanjas de drenaje y verifica bombas de achique y combustible.",
                    "Monitorea hongos (sigatoka, monilia, pudriciones) por exceso de humedad.",
                    "Ubica zonas altas para trasladar ganado y almacenar balanceado o semillas.",
                ],
                "andina": [
                    (
                        "Refuerza acequias de ladera y protege cultivos sensibles a exceso de agua "
                        "y lancha."
                    ),
                    "Asegura techos de establos, galpones y depósitos de abono.",
                    "Revisa acceso a potreros seguros lejos de quebradas crecidas.",
                ],
            },
            "Naranja": {
                "baja": [
                    (
                        "Traslada ganado, maquinaria y sacos de cosecha a zonas altas antes de "
                        "lluvias fuertes."
                    ),
                    "Evita sembrar cultivos sensibles al anegamiento en vegas y bajos inundables.",
                    "Refuerza bordes de piscinas camaroneras, estanques y muros de contención.",
                    "Coordina con asociaciones rurales la limpieza colectiva de esteros y canales.",
                ],
                "andina": [
                    (
                        "Cosecha anticipadamente productos listos si tu vía de salida es propensa "
                        "a derrumbes."
                    ),
                    "Retira ganado de pendientes saturadas y riberas de ríos andinos.",
                    "Almacena insumos secos en tarimas elevadas y protege reservorios de riego.",
                ],
            },
            "Rojo": {
                "baja": [
                    (
                        "Prioriza primero la seguridad de las personas y trabajadores; luego "
                        "resguarda ganado y equipos en zonas altas."
                    ),
                    (
                        "Adelanta cosecha comercial si es posible y documenta pérdidas para seguro "
                        "agrícola (MAG)."
                    ),
                    (
                        "Cierra válvulas y asegura tanques de combustible o agroquímicos para "
                        "evitar contaminación."
                    ),
                    "No cruces esteros desbordados, puentes debilitados ni vías inundadas.",
                ],
                "andina": [
                    (
                        "Resguarda animales y personal lejos de laderas inestables o riberas "
                        "crecidas siguiendo avisos oficiales."
                    ),
                    (
                        "Documenta afectaciones productivas con fotos/fecha para reportes al MAG y "
                        "seguros."
                    ),
                    "Mantén reservas de forraje y agua limpia en zonas altas y firmes.",
                ],
            },
        },
    },
    "gad": {
        "label": "Municipio / GAD / Barrio",
        "icon": "🏛️",
        "by_tier": {
            "Verde": {
                "baja": [
                    (
                        "Realiza mantenimiento preventivo de alcantarillado pluvial, sumideros y "
                        "ductos cajón."
                    ),
                    "Actualiza el mapa comunitario de familias vulnerables y posibles albergues.",
                    (
                        "Socializa números de emergencia (ECU 911) en chats barriales y juntas "
                        "parroquiales."
                    ),
                ],
                "andina": [
                    "Inspecciona quebradas, alcantarillas viales y taludes críticos en parroquias.",
                    "Actualiza la lista de hogares en zonas de pendiente o borde de río.",
                    "Difunde contactos locales de respuesta comunitaria y ECU 911.",
                ],
            },
            "Amarillo": {
                "baja": [
                    "Organiza mingas barriales para despejar esteros, canales y pasos de agua.",
                    (
                        "Verifica disponibilidad de bombas, volquetas, maquinaria y generadores "
                        "eléctricos."
                    ),
                    "Revisa señalización en calles históricamente inundables.",
                ],
                "andina": [
                    (
                        "Realiza inspecciones técnicas en taludes, muros y puentes con "
                        "antecedentes de daños."
                    ),
                    "Organiza mingas para limpiar cunetas, alcantarillas y bocas de quebrada.",
                    "Prevé puntos de acopio y maquinaria para despeje rápido de vías.",
                ],
            },
            "Naranja": {
                "baja": [
                    (
                        "Convoca al COE Cantonal / comité barrial y activa turnos de monitoreo "
                        "hidrológico."
                    ),
                    (
                        "Preposiciona bombas de succión, costales, kits de higiene y colchonetas "
                        "en albergues."
                    ),
                    "Coordina campañas preventivas contra dengue y saneamiento de agua potable.",
                    (
                        "Establece un canal único de avisos claros para la comunidad "
                        "(WhatsApp/radio local)."
                    ),
                ],
                "andina": [
                    (
                        "Activa monitoreo comunitario de quebradas, laderas y vías estratégicas de "
                        "conexión."
                    ),
                    "Restringe temporalmente tránsito pesado o nocturno en tramos críticos.",
                    (
                        "Coordina albergues y atención médica para comunidades rurales que puedan "
                        "quedar aisladas."
                    ),
                ],
            },
            "Rojo": {
                "baja": [
                    (
                        "Coordina con el COE Cantonal la preparación y las órdenes oficiales de "
                        "evacuación en zonas bajas."
                    ),
                    (
                        "Habilita albergues dignos con agua segura, salud, energía de respaldo y "
                        "protección infantil."
                    ),
                    (
                        "Asegura continuidad de hospitales, plantas de agua potable y rutas de "
                        "abastecimiento."
                    ),
                    "Reporta daños y necesidades verificadas a SNGR para movilización de ayuda.",
                ],
                "andina": [
                    (
                        "Ejecuta cierre preventivo de vías en riesgo inminente de deslizamiento o "
                        "colapso."
                    ),
                    (
                        "Coordina con SNGR y COE Cantonal la evacuación oficial de familias junto "
                        "a quebradas o taludes inestables."
                    ),
                    (
                        "Asegura abastecimiento básico y atención médica en recintos aislados "
                        "junto a SNGR."
                    ),
                ],
            },
        },
    },
    "escuela": {
        "label": "Escuela y Movilidad",
        "icon": "🏫",
        "by_tier": {
            "Verde": {
                "baja": [
                    (
                        "Revisa techos, canaletas y drenajes de patios escolares antes de las "
                        "lluvias fuertes."
                    ),
                    "Actualiza los contactos de emergencia de madres, padres y representantes.",
                    "Realiza un ejercicio breve de evacuación por inundación con estudiantes.",
                ],
                "andina": [
                    "Inspecciona muros perimetrales, techos y desagües del plantel.",
                    "Actualiza teléfonos de emergencia y puntos seguros internos.",
                    "Verifica condiciones de senderos y transporte escolar en zonas rurales.",
                ],
            },
            "Amarillo": {
                "baja": [
                    "Eleva libros, equipos de computación y botiquines en aulas de planta baja.",
                    "Identifica vías seguras alternas para la entrada y salida de estudiantes.",
                    "Revisa cobertura de agua potable y control de vectores (mosquitos).",
                ],
                "andina": [
                    "Observa filtraciones o grietas en muros cercanos a laderas y patios.",
                    "Comunica protocolos de lluvia intensa a familias y transportistas escolares.",
                    "Asegura señalización de rutas seguras dentro del plantel.",
                ],
            },
            "Naranja": {
                "baja": [
                    (
                        "Reorganiza horarios o traslada aulas vulnerables a pisos altos si se "
                        "prevén aguaceros."
                    ),
                    "Planifica entrega ordenada de estudiantes si llueve a la hora de salida.",
                    (
                        "Evita el uso de transporte escolar por vías anegadas o puentes sin "
                        "visibilidad."
                    ),
                ],
                "andina": [
                    (
                        "Evalúa junto a autoridades educativas la seguridad de vías rurales "
                        "expuestas a derrumbes."
                    ),
                    (
                        "Cancela actividades en patios abiertos cerca de taludes o árboles altos "
                        "durante tormentas."
                    ),
                    "Mantén activos los grupos de aviso rápido con padres y madres.",
                ],
            },
            "Rojo": {
                "baja": [
                    (
                        "Sigue disposiciones oficiales del Ministerio de Educación y COE sobre "
                        "suspensión o virtualidad."
                    ),
                    (
                        "Prioriza que ningún estudiante ni docente cruce calles inundadas o ríos "
                        "crecidos."
                    ),
                    "Coordina con SNGR y GAD si el plantel debe habilitarse como albergue seguro.",
                ],
                "andina": [
                    (
                        "Aplica medidas oficiales de suspensión preventiva ante vías cortadas o "
                        "deslizamientos."
                    ),
                    (
                        "No utilices aulas junto a muros agrietados o laderas húmedas hasta "
                        "inspección técnica."
                    ),
                    "Comunica decisiones con anticipación por radio y canales locales.",
                ],
            },
        },
    },
}


def _clean_num(val: Any, digits: int = 2) -> float | None:
    """Convert numeric value to rounded finite float or ``None`` for compact JSON."""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if not math.isfinite(f):
        return None
    return round(f, digits)


def _round_coords(obj: Any, digits: int = 4) -> Any:
    """Recursively round GeoJSON coordinate lists to keep payload compact."""
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, list):
        return [_round_coords(item, digits) for item in obj]
    return obj


def _format_month_es(date_val: Any) -> str:
    """Format a timestamp into short Spanish month-year label (e.g. ``Ene 2027``)."""
    ts = pd.to_datetime(date_val)
    return f"{MONTH_NAMES_ES.get(int(ts.month), str(ts.month))} {int(ts.year)}"


VALID_OPERATIONAL_HORIZONS: tuple[str, ...] = (
    "peak_1_3m",
    "peak_1_6m",
    "h=1",
    "h=2",
    "h=3",
    "h=4",
    "h=5",
    "h=6",
)


def build_share_url(
    pcode: str,
    perfil: str = "hogar",
    mode: str = "operational",
    horizonte: str | None = None,
    evento: str | None = None,
    modelo: str | None = None,
    base_url: str = PAGES_URL,
    *,
    etapa: str | None = None,
    exposicion: str | None = None,
    entorno: str | None = None,
    vista: str | None = None,
) -> str:
    """Build canonical shareable URL matching frontend ``URLSearchParams`` order.

    Default calls emit the exact 5-key schema (``canton``, ``perfil``, ``modo``,
    ``horizonte|evento``, ``modelo``). Citizen Action v2 parameters are appended
    only when explicitly non-default and valid.
    """
    safe_perfil = perfil if perfil in ACTION_PROFILES else "hogar"
    safe_mode = mode if mode in {"operational", "event"} else "operational"
    params: list[tuple[str, str]] = [
        ("canton", pcode),
        ("perfil", safe_perfil),
        ("modo", safe_mode),
    ]
    if safe_mode == "event":
        default_event = next(iter(TEST_EVENT_WINDOWS))
        safe_event = evento if evento in TEST_EVENT_WINDOWS else default_event
        params.append(("evento", safe_event))
    else:
        safe_horizon = horizonte if horizonte in VALID_OPERATIONAL_HORIZONS else "peak_1_3m"
        params.append(("horizonte", safe_horizon))
    safe_model = modelo or "Ensemble (GB + TFT)"
    params.append(("modelo", safe_model))

    if safe_mode == "operational" and etapa in VALID_STAGES and etapa != "preparacion":
        params.append(("etapa", etapa))
    if exposicion in VALID_EXPOSURES and exposicion != "auto":
        params.append(("exposicion", exposicion))
    if entorno in VALID_ENVIRONMENTS and entorno != "auto":
        params.append(("entorno", entorno))
    if vista in VALID_VIEWS and vista != "completa":
        params.append(("vista", vista))

    clean_base = base_url.split("?", 1)[0]
    return f"{clean_base}?{urlencode(params, quote_via=quote_plus)}"


def _export_compact_geojson(src_path: Path, dst_path: Path) -> int:
    """Export simplified cantons GeoJSON with minimal properties and rounded coords."""
    gdf = gpd.read_file(src_path).to_crs("EPSG:4326")
    keep = [c for c in ("pcode", "canton", "provincia", "region", "geometry") if c in gdf.columns]
    raw_gj: dict[str, Any] = json.loads(gdf[keep].to_json())
    for feat in raw_gj.get("features", []):
        geom = feat.get("geometry")
        if geom and "coordinates" in geom:
            geom["coordinates"] = _round_coords(geom["coordinates"], digits=4)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(
        json.dumps(raw_gj, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return len(raw_gj.get("features", []))


def _build_national_summary(risk_op: pd.DataFrame, latest_enso: pd.Series) -> dict[str, Any]:
    """Build plain-language national alert summary from Ensemble peak 1–3m risk table."""
    sub = risk_op[
        (risk_op["model"] == "Ensemble (GB + TFT)") & (risk_op["period_key"] == "peak_1_3m")
    ].copy()
    if sub.empty:
        sub = risk_op.drop_duplicates("pcode").copy()

    counts = {tier: int((sub["alert_level"] == tier).sum()) for tier in RISK_COLORS}
    high_pop = int(sub.loc[sub["alert_level"].isin(["Rojo", "Naranja"]), "population_2022"].sum())
    rojo_pop = int(sub.loc[sub["alert_level"] == "Rojo", "population_2022"].sum())
    phase = str(latest_enso.get("oni_phase", "Neutral"))
    intensity = str(latest_enso.get("oni_intensity", "Neutral"))
    n_high = counts["Rojo"] + counts["Naranja"]

    if phase == "El Niño" and n_high > 0:
        headline = (
            f"El Pacífico está en fase {intensity}: {n_high} cantones requieren atención "
            f"alta (Rojo/Naranja) en los próximos 3 meses."
        )
        plain_status = (
            "Las aguas frente a Ecuador están mucho más cálidas de lo normal. "
            "Cuando esto ocurre, la Costa y zonas bajas suelen recibir lluvias "
            "mucho más intensas y frecuentes de lo habitual."
        )
    elif phase == "La Niña":
        headline = (
            f"El Pacífico está en fase {intensity}: mantén vigilancia rutinaria "
            "ante posibles variaciones de lluvia."
        )
        plain_status = (
            "El océano se encuentra más frío de lo normal, por lo que en gran parte "
            "de la Costa las lluvias suelen disminuir, aunque siempre pueden darse "
            "tormentas locales fuertes."
        )
    else:
        headline = (
            f"Condiciones ENSO neutrales ({counts['Verde']} cantones en nivel bajo "
            f"y {n_high} en atención alta)."
        )
        plain_status = (
            "No hay un evento extremo activo en el océano, pero conviene mantener "
            "limpios drenajes y revisar los boletines semanales oficiales."
        )

    return {
        "counts": counts,
        "total_cantons": int(len(sub)),
        "high_alert_cantons": n_high,
        "high_alert_population": high_pop,
        "red_population": rojo_pop,
        "headline": headline,
        "plain_status": plain_status,
    }


def _build_site_payload(
    paths: ProjectPaths,
    generated_at_utc: str | None = None,
) -> dict[str, Any]:
    """Assemble compact JSON payload powering the interactive GitHub Pages dashboard."""
    enso_df = pd.read_parquet(paths.enso_parquet).dropna(subset=["date"]).sort_values("date")
    prov_df = pd.read_parquet(paths.precip_provincial_parquet).sort_values(["station_id", "date"])
    op_fc = pd.read_parquet(paths.operational_forecasts_parquet).sort_values(
        ["station_id", "horizon"]
    )
    bt_fc = pd.read_parquet(paths.backtest_predictions_parquet).sort_values(
        ["event_name", "station_id", "horizon", "target_date"]
    )
    risk_op = pd.read_parquet(paths.canton_risk_parquet)
    risk_ev = pd.read_parquet(paths.canton_risk_events_parquet)

    latest_enso = enso_df.dropna(subset=["oni"]).iloc[-1]
    latest_n12 = (
        enso_df.dropna(subset=["nino12_anom"]).iloc[-1]
        if "nino12_anom" in enso_df.columns and enso_df["nino12_anom"].notna().any()
        else latest_enso
    )

    gen_ts_str = generated_at_utc or datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    ref_utc_dt: datetime | None = None
    if generated_at_utc:
        try:
            ref_utc_dt = datetime.fromisoformat(generated_at_utc.replace(" UTC", "+00:00").strip())
            if ref_utc_dt.tzinfo is None:
                ref_utc_dt = ref_utc_dt.replace(tzinfo=UTC)
        except ValueError:
            ref_utc_dt = None

    enso_obs_date = pd.to_datetime(latest_enso["date"]).strftime("%Y-%m-%d")
    enso_n12_date = pd.to_datetime(latest_n12["date"]).strftime("%Y-%m-%d")
    chirps_max_dt = pd.to_datetime(prov_df["date"]).max() if not prov_df.empty else None
    chirps_obs_date = chirps_max_dt.strftime("%Y-%m-%d") if chirps_max_dt is not None else None
    chirps_obs_label = _format_month_es(chirps_max_dt) if chirps_max_dt is not None else None
    chirps_is_prelim = (
        bool(
            (
                prov_df.loc[pd.to_datetime(prov_df["date"]) == chirps_max_dt, "version"] == "prelim"
            ).any()
        )
        if chirps_max_dt is not None and "version" in prov_df.columns
        else None
    )
    origin_dt = pd.to_datetime(op_fc["origin_date"]).max() if not op_fc.empty else None
    origin_date_str = origin_dt.strftime("%Y-%m-%d") if origin_dt is not None else None
    origin_label_str = _format_month_es(origin_dt) if origin_dt is not None else None

    fc_window_labels: dict[str, str] = {}
    validity_window: dict[str, str | None] = {
        "start_date": None,
        "end_date": None,
        "label": None,
        "peak_1_3m_label": None,
    }
    if not op_fc.empty and "target_date" in op_fc.columns:
        h_dates = (
            op_fc.assign(_td=pd.to_datetime(op_fc["target_date"]))
            .groupby("horizon")["_td"]
            .max()
            .sort_index()
        )
        for h_val, td in h_dates.items():
            fc_window_labels[f"h={int(h_val)}"] = _format_month_es(td)
        if not h_dates.empty:
            first_td = h_dates.iloc[0]
            last_td = h_dates.iloc[-1]
            p3_td = h_dates.get(3, last_td)
            p13_lbl = f"{_format_month_es(first_td)} – {_format_month_es(p3_td)}"
            full_lbl = f"{_format_month_es(first_td)} – {_format_month_es(last_td)}"
            fc_window_labels["peak_1_3m"] = p13_lbl
            fc_window_labels["peak_1_6m"] = full_lbl
            validity_window = {
                "start_date": first_td.strftime("%Y-%m-%d"),
                "end_date": last_td.strftime("%Y-%m-%d"),
                "label": full_lbl,
                "peak_1_3m_label": p13_lbl,
            }

    freshness_report = evaluate_data_freshness(
        enso_obs_date=enso_obs_date,
        chirps_obs_date=chirps_obs_date,
        forecast_origin_date=origin_date_str,
        generated_at_utc=gen_ts_str,
        official_alerts_checked_at_utc=None,
        chirps_is_preliminary=chirps_is_prelim,
        reference_utc=ref_utc_dt,
    )
    official_alerts_payload = validate_official_alerts_status(OFFICIAL_ALERTS_STATUS)

    meta: dict[str, Any] = {
        "generated_at_utc": gen_ts_str,
        "latest_enso_date": pd.to_datetime(latest_enso["date"]).strftime("%Y-%m"),
        "latest_enso_label": _format_month_es(latest_enso["date"]),
        "latest_oni": _clean_num(latest_enso.get("oni"), 2),
        "latest_roni": _clean_num(latest_enso.get("roni"), 2),
        "latest_nino12": _clean_num(latest_n12.get("nino12_anom"), 2),
        "oni_phase": str(latest_enso.get("oni_phase", "Neutral")),
        "oni_intensity": str(latest_enso.get("oni_intensity", "Neutral")),
        "origin_date": origin_date_str,
        "repo_url": REPO_URL,
        "pages_url": PAGES_URL,
        "disclaimer": PREVENTIVE_DISCLAIMER,
        "extended_disclaimer": EXTENDED_SAFETY_DISCLAIMER,
        "last_protocol_verified_date": LAST_PROTOCOL_VERIFIED_DATE,
        "inamhi_alerts_url": INAMHI_ALERTS_URL,
        "schedule_label": SCHEDULE_LABEL,
        "actions_url": f"{REPO_URL}/actions/workflows/weekly-update.yml",
        "ci_url": f"{REPO_URL}/actions",
        "risk_colors": RISK_COLORS,
        "national_summary": _build_national_summary(risk_op, latest_enso),
        "dates": {
            "enso_observation_date": enso_obs_date,
            "enso_observation_label": _format_month_es(latest_enso["date"]),
            "enso_nino12_observation_date": enso_n12_date,
            "chirps_observation_date": chirps_obs_date,
            "chirps_observation_label": chirps_obs_label,
            "chirps_is_preliminary": chirps_is_prelim,
            "chirps_dataset_version": "chirps-v2.0",
            "forecast_origin_date": origin_date_str,
            "forecast_origin_label": origin_label_str,
            "generated_at_utc": gen_ts_str,
            "official_alerts_checked_at_utc": official_alerts_payload["checked_at_utc"],
            "validity_window": validity_window,
            "forecast_window_labels": fc_window_labels,
        },
        "freshness": freshness_report.to_dict(),
        "official_alerts": official_alerts_payload,
    }

    enso_payload: dict[str, Any] = {
        "dates": [pd.to_datetime(d).strftime("%Y-%m") for d in enso_df["date"]],
        "oni": [_clean_num(v, 2) for v in enso_df["oni"]],
        "roni": (
            [_clean_num(v, 2) for v in enso_df["roni"]]
            if "roni" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "nino12_anom": (
            [_clean_num(v, 2) for v in enso_df["nino12_anom"]]
            if "nino12_anom" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "nino34_anom": (
            [_clean_num(v, 2) for v in enso_df["nino34_anom"]]
            if "nino34_anom" in enso_df.columns
            else [None] * len(enso_df)
        ),
        "recent_table": [
            {
                "date": pd.to_datetime(r["date"]).strftime("%Y-%m"),
                "oni": _clean_num(r.get("oni"), 2),
                "roni": _clean_num(r.get("roni"), 2),
                "nino12_anom": _clean_num(r.get("nino12_anom"), 2),
                "nino34_anom": _clean_num(r.get("nino34_anom"), 2),
                "oni_phase": str(r.get("oni_phase", "Neutral")),
                "oni_intensity": str(r.get("oni_intensity", "Neutral")),
            }
            for _, r in enso_df.dropna(subset=["oni"]).tail(12).iloc[::-1].iterrows()
        ],
        "test_events": [
            {"name": name, "start": start_s, "end": end_s}
            for name, (start_s, end_s) in TEST_EVENT_WINDOWS.items()
        ],
    }

    # Provinces payload (observed recent 18m + operational 1-6m + historical event backtest)
    provinces_payload: dict[str, Any] = {}
    for pcode, fc_grp in op_fc.groupby("station_id"):
        fc_grp = fc_grp.sort_values("horizon")
        prov_name = str(fc_grp["provincia"].iloc[0])
        region_name = str(fc_grp["region"].iloc[0])
        hist_grp = prov_df[prov_df["station_id"] == pcode].sort_values("date").tail(18)

        bt_dict: dict[str, dict[str, Any]] = {}
        bt_prov = bt_fc[bt_fc["station_id"] == pcode]
        for (ev_name, h_val), sub in bt_prov.groupby(["event_name", "horizon"]):
            sub = sub.sort_values("target_date")
            ev_map = bt_dict.setdefault(str(ev_name), {})
            ev_map[str(int(h_val))] = {
                "dates": [pd.to_datetime(d).strftime("%Y-%m") for d in sub["target_date"]],
                "obs": [_clean_num(v, 1) for v in sub["y_anom_mm"]],
                "ens": [_clean_num(v, 1) for v in sub["pred_ens_mm"]],
                "gb": [_clean_num(v, 1) for v in sub["pred_gb_mm"]],
                "tft": [_clean_num(v, 1) for v in sub["pred_tft_mm"]],
                "pers": [_clean_num(v, 1) for v in sub["pred_pers_mm"]],
            }

        provinces_payload[str(pcode)] = {
            "pcode": str(pcode),
            "provincia": prov_name,
            "region": region_name,
            "obs_dates": [pd.to_datetime(d).strftime("%Y-%m") for d in hist_grp["date"]],
            "obs_mm": [_clean_num(v, 1) for v in hist_grp["precip_mm"]],
            "fc_dates": [pd.to_datetime(d).strftime("%Y-%m") for d in fc_grp["target_date"]],
            "fc_labels": [_format_month_es(d) for d in fc_grp["target_date"]],
            "fc_horizons": [int(h) for h in fc_grp["horizon"]],
            "fc_clim": [_clean_num(v, 1) for v in fc_grp["y_clim_mean_mm"]],
            "fc_ens": [_clean_num(v, 1) for v in fc_grp["pred_ens_mm"]],
            "fc_ens_lo": [_clean_num(v, 1) for v in fc_grp["ens_lower_mm"]],
            "fc_ens_hi": [_clean_num(v, 1) for v in fc_grp["ens_upper_mm"]],
            "fc_gb": [_clean_num(v, 1) for v in fc_grp["pred_gb_mm"]],
            "fc_tft": [_clean_num(v, 1) for v in fc_grp["pred_tft_mm"]],
            "fc_pers": [_clean_num(v, 1) for v in fc_grp["pred_pers_mm"]],
            "backtest": bt_dict,
        }

    # Static cantonal metadata
    base_cantons = risk_op.drop_duplicates("pcode").sort_values("pcode")
    cantons_payload: dict[str, dict[str, Any]] = {}
    for _, r in base_cantons.iterrows():
        elev_m = float(r["elevation_mean_m"])
        dens_v = float(r["pop_density_hab_km2"])
        is_znd = (
            bool(r["is_znd"])
            if "is_znd" in r.index and pd.notna(r["is_znd"])
            else (str(r["canton"]).startswith("ZND") or str(r["pcode"]).endswith("90"))
        )
        cantons_payload[str(r["pcode"])] = {
            "pcode": str(r["pcode"]),
            "canton": str(r["canton"]),
            "prov_pcode": str(r["prov_pcode"]),
            "provincia": str(r["provincia"]),
            "region": str(r["region"]),
            "population_2022": int(round(float(r["population_2022"]))),
            "pop_density_hab_km2": _clean_num(r["pop_density_hab_km2"], 1),
            "elevation_mean_m": _clean_num(r["elevation_mean_m"], 0),
            "lowland_score": _clean_num(r["lowland_score"], 1),
            "density_score": _clean_num(r["density_score"], 1),
            "exposure_score": _clean_num(r["exposure_score"], 1),
            "canton_wet_ratio": _clean_num(r["canton_wet_ratio"], 3),
            "is_znd": is_znd,
            "default_exposicion": "zona_baja" if elev_m < 300.0 else "ladera",
            "default_entorno": "urbano" if (not is_znd and dens_v >= 150.0) else "rural",
        }

    def _pack_risk_record(row: pd.Series) -> list[Any]:
        # Compact positional array: [risk, level, hazard, anom_mm, anom_pct, fc_mm, clim_mm, lbl]
        return [
            _clean_num(row["risk_index"], 1),
            str(row["alert_level"]),
            _clean_num(row["hazard_score"], 1),
            _clean_num(row["forecast_anom_mm"], 1),
            _clean_num(row["forecast_anom_pct"], 1),
            _clean_num(row["forecast_precip_mm"], 1),
            _clean_num(row["clim_mean_mm"], 1),
            str(row["target_label"]),
        ]

    model_order = [
        "Ensemble (GB + TFT)",
        "Observado (CHIRPS v2)",
        "Gradient Boosting",
        "TFT-LSTM (PyTorch)",
        "Persistencia",
        "Climatología",
    ]

    def _model_order_key(name: str) -> tuple[int, str]:
        return (model_order.index(name) if name in model_order else 99, name)

    risk_operational: dict[str, dict[str, dict[str, list[Any]]]] = {}
    for (model_name, period_key), grp in risk_op.groupby(["model", "period_key"]):
        m_dict = risk_operational.setdefault(str(model_name), {})
        m_dict[str(period_key)] = {str(r["pcode"]): _pack_risk_record(r) for _, r in grp.iterrows()}
    risk_operational = {
        k: risk_operational[k] for k in sorted(risk_operational, key=_model_order_key)
    }

    risk_events: dict[str, dict[str, dict[str, list[Any]]]] = {}
    for (ev_name, model_name), grp in risk_ev.groupby(["period_key", "model"]):
        e_dict = risk_events.setdefault(str(ev_name), {})
        e_dict[str(model_name)] = {str(r["pcode"]): _pack_risk_record(r) for _, r in grp.iterrows()}
    risk_events = {
        ev: {k: models[k] for k in sorted(models, key=_model_order_key)}
        for ev, models in risk_events.items()
    }

    metrics_path = paths.reports / "event_validation_metrics.parquet"
    metrics_payload: dict[str, list[dict[str, Any]]] = {}
    if metrics_path.exists():
        m_df = pd.read_parquet(metrics_path)
        for slice_type, grp in m_df.groupby("slice_type"):
            metrics_payload[str(slice_type)] = [
                {
                    "slice_value": str(r["slice_value"]),
                    "model": str(r["model"]),
                    "n_samples": int(r["n_samples"]),
                    "mae_mm": _clean_num(r["mae_mm"], 2),
                    "rmse_mm": _clean_num(r["rmse_mm"], 2),
                    "skill_score_mae": _clean_num(r["skill_score_mae"], 4),
                    "skill_score_rmse": _clean_num(r["skill_score_rmse"], 4),
                    "pearson_r": _clean_num(r["pearson_r"], 4),
                    "wet_extreme_hit_rate": _clean_num(r["wet_extreme_hit_rate"], 4),
                }
                for _, r in grp.iterrows()
            ]

    bench_path = paths.reports / "benchmark_pandas_vs_polars.json"
    benchmark_payload = (
        json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.exists() else {}
    )
    xval_path = paths.reports / "inamhi_vs_chirps_validation.json"
    xval_payload = json.loads(xval_path.read_text(encoding="utf-8")) if xval_path.exists() else {}

    manifest_rows: list[dict[str, Any]] = []
    if paths.manifest_file.exists():
        manifest_raw = json.loads(paths.manifest_file.read_text(encoding="utf-8"))
        for key, entry in manifest_raw.get("datasets", {}).items():
            manifest_rows.append(
                {
                    "dataset": str(key),
                    "provider": str(entry.get("provider", "")),
                    "downloaded_at_utc": str(entry.get("downloaded_at_utc", ""))[:19],
                    "size_kb": round(float(entry.get("size_bytes", 0)) / 1024.0, 1),
                    "sha256_prefix": str(entry.get("sha256") or "")[:12],
                }
            )

    return {
        "meta": meta,
        "action_profiles": ACTION_PROFILES,
        "action_guide_v2": ACTION_GUIDE_V2,
        "official_sources": OFFICIAL_SOURCES,
        "locality_aliases": LOCALITY_ALIASES,
        "emergency_contacts": EMERGENCY_CONTACTS,
        "enso": enso_payload,
        "provinces": provinces_payload,
        "cantons": cantons_payload,
        "risk_operational": risk_operational,
        "risk_events": risk_events,
        "metrics": metrics_payload,
        "benchmark": benchmark_payload,
        "xval": xval_payload,
        "manifest": manifest_rows,
    }


def build_github_pages(
    paths: ProjectPaths = DEFAULT_PATHS,
    output_dir: Path | None = None,
    preserve_timestamp: bool = False,
) -> Path:
    """Generate static GitHub Pages bundle (HTML, GeoJSON, JSON data, sample PDF).

    Args:
        paths: Project filesystem paths container containing processed artifacts.
        output_dir: Optional override directory (defaults to ``paths.root / "docs"``).
        preserve_timestamp: Keep existing ``meta.generated_at_utc`` when rebuilding UI/copy only.

    Returns:
        Path to generated ``index.html``.
    """
    docs_dir = output_dir or (paths.root / "docs")
    data_dir = docs_dir / "data"
    reports_dir = docs_dir / "reports"
    data_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    geojson_dst = data_dir / "ecuador_cantons.geojson"
    n_features = _export_compact_geojson(paths.cantons_geojson, geojson_dst)

    site_json_path = data_dir / "site_data.json"
    existing_ts: str | None = None
    if preserve_timestamp and site_json_path.exists():
        try:
            existing_payload = json.loads(site_json_path.read_text(encoding="utf-8"))
            raw_ts = existing_payload.get("meta", {}).get("generated_at_utc")
            if isinstance(raw_ts, str) and raw_ts.strip():
                existing_ts = raw_ts
        except (OSError, json.JSONDecodeError):
            existing_ts = None

    payload = _build_site_payload(paths, generated_at_utc=existing_ts)
    site_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    sample_pdf_src = paths.reports / "sample_canton_report_guayaquil.pdf"
    if sample_pdf_src.exists():
        shutil.copy2(sample_pdf_src, reports_dir / "alerta_nino_guayaquil.pdf")

    index_html = TEMPLATE_PATH.read_text(encoding="utf-8")
    index_path = docs_dir / "index.html"
    index_path.write_text(index_html, encoding="utf-8")

    logger.info(
        "Built GitHub Pages site at %s (%d GeoJSON features, site_data=%.1f KB, geojson=%.1f KB)",
        docs_dir,
        n_features,
        site_json_path.stat().st_size / 1024.0,
        geojson_dst.stat().st_size / 1024.0,
    )
    return index_path
