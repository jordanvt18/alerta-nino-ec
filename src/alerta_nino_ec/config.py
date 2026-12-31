"""Central configuration, verified data URLs, thresholds, and metadata for Alerta Niño EC."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ProjectPaths:
    """Filesystem locations for data, models, and generated reports."""

    root: Path = PROJECT_ROOT
    data_raw: Path = field(default_factory=lambda: PROJECT_ROOT / "data" / "raw")
    data_processed: Path = field(default_factory=lambda: PROJECT_ROOT / "data" / "processed")
    data_manifests: Path = field(default_factory=lambda: PROJECT_ROOT / "data" / "manifests")
    models: Path = field(default_factory=lambda: PROJECT_ROOT / "models")
    reports: Path = field(default_factory=lambda: PROJECT_ROOT / "reports")

    @property
    def manifest_file(self) -> Path:
        """Return path to the dataset provenance manifest JSON."""
        return self.data_manifests / "data_manifest.json"

    @property
    def enso_parquet(self) -> Path:
        """Return path to the processed monthly ENSO indices Parquet."""
        return self.data_processed / "enso_indices.parquet"

    @property
    def provinces_geojson(self) -> Path:
        """Return path to simplified provincial GeoJSON."""
        return self.data_processed / "ecuador_provinces.geojson"

    @property
    def cantons_geojson(self) -> Path:
        """Return path to simplified cantonal GeoJSON."""
        return self.data_processed / "ecuador_cantons.geojson"

    @property
    def precip_partitioned_dir(self) -> Path:
        """Return path to Hive-partitioned CHIRPS provincial precipitation Parquet."""
        return self.data_processed / "precipitation_parquet"

    @property
    def precip_stations_partitioned_dir(self) -> Path:
        """Return path to Hive-partitioned INAMHI/GHCN station precipitation Parquet."""
        return self.data_processed / "precipitation_stations_parquet"

    @property
    def precip_provincial_parquet(self) -> Path:
        """Return path to consolidated monthly provincial precipitation Parquet."""
        return self.data_processed / "precipitation_provincial_monthly.parquet"

    @property
    def precip_cantonal_parquet(self) -> Path:
        """Return path to consolidated monthly cantonal precipitation Parquet."""
        return self.data_processed / "precipitation_cantonal_monthly.parquet"

    @property
    def inamhi_ghcn_parquet(self) -> Path:
        """Return path to monthly INAMHI/WMO GHCN station precipitation Parquet."""
        return self.data_processed / "inamhi_ghcn_monthly.parquet"

    @property
    def canton_exposure_parquet(self) -> Path:
        """Return path to cantonal population and elevation exposure Parquet."""
        return self.data_processed / "canton_exposure.parquet"

    @property
    def climatology_parquet(self) -> Path:
        """Return path to leak-free provincial monthly climatology Parquet."""
        return self.data_processed / "provincial_climatology.parquet"

    @property
    def backtest_predictions_parquet(self) -> Path:
        """Return path to event validation backtest predictions Parquet."""
        return self.data_processed / "event_backtest_predictions.parquet"

    @property
    def operational_forecasts_parquet(self) -> Path:
        """Return path to latest operational 1-6 month forecasts Parquet."""
        return self.data_processed / "operational_forecasts.parquet"

    @property
    def canton_risk_parquet(self) -> Path:
        """Return path to operational cantonal risk index Parquet."""
        return self.data_processed / "canton_risk_index.parquet"

    @property
    def canton_risk_events_parquet(self) -> Path:
        """Return path to historical event cantonal risk replay Parquet."""
        return self.data_processed / "canton_risk_events.parquet"

    @property
    def data_snapshots(self) -> Path:
        """Return path to immutable pre-migration baseline snapshots directory."""
        return self.root / "data" / "snapshots"

    @property
    def chirps_v2_snapshot_dir(self) -> Path:
        """Return path to preserved CHIRPS v2 baseline snapshot root."""
        return self.data_snapshots / "chirps_v2_baseline"

    @property
    def chirps_v3_staging_dir(self) -> Path:
        """Return path to parallel CHIRPS v3 staging directory."""
        return self.root / "data" / "staging" / "chirps_v3"

    @property
    def chirps_v3_provincial_parquet(self) -> Path:
        """Return path to staged CHIRPS v3 monthly provincial Parquet."""
        return self.chirps_v3_staging_dir / "precipitation_provincial_monthly_v3.parquet"

    @property
    def chirps_v3_cantonal_parquet(self) -> Path:
        """Return path to staged CHIRPS v3 monthly cantonal Parquet."""
        return self.chirps_v3_staging_dir / "precipitation_cantonal_monthly_v3.parquet"

    @property
    def chirps_v3_validation_report(self) -> Path:
        """Return path to parallel CHIRPS v2-vs-v3 migration validation report JSON."""
        return self.reports / "chirps_v3_migration_report.json"

    def ensure_dirs(self) -> None:
        """Create all required project directories if missing."""
        for directory in (
            self.data_raw,
            self.data_processed,
            self.data_manifests,
            self.models,
            self.reports,
            self.precip_partitioned_dir,
            self.precip_stations_partitioned_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


DEFAULT_PATHS = ProjectPaths()

# Verified live official & fallback endpoints
NOAA_URLS: dict[str, str] = {
    "oni": "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
    "roni": "https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt",
    "sstoi": "https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices",
    "ersst5_nino": "https://www.cpc.ncep.noaa.gov/data/indices/ersst5.nino.mth.91-20.ascii",
    "rel_mthsst": "https://www.cpc.ncep.noaa.gov/data/indices/rel_mthsst9120.txt",
}

INAMHI_API_URL = (
    "https://www.datosabiertos.gob.ec/api/3/action/package_show?id=precipitacion-total-mensual"
)
GHCN_STATIONS_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt"
GHCN_ACCESS_BASE = (
    "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/"
)
CHIRPS_HDX_URL = (
    "https://data.humdata.org/dataset/71e7771b-fbb6-4a57-a63f-d149567ea6a4/"
    "resource/88ea921b-257f-4a5c-b603-4ec1566e854e/download/ecu-rainfall-subnat-full.csv"
)
CHIRPS_V2_EOL_DATE = "2026-12-31"
CHIRPS_V3_URLS: dict[str, str] = {
    "info": "https://www.chc.ucsb.edu/data/chirps3",
    "monthly_tifs": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/tifs/",
    "monthly_latam_tifs": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/latam/tifs/",
    "monthly_global_cogs": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/",
    "dekads_tifs": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/dekads/global/tifs/",
    "prelim": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/prelim/",
    "prelim_monthly_global_tifs": (
        "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/prelim/monthly/global/tifs/"
    ),
    "readme": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/README-CHIRPSv3.0.txt",
    "diagnostics": (
        "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/diagnostics/legates-willmott_corrections/"
    ),
}
CHIRPS_V3_PROVENANCE: dict[str, str] = {
    "dataset_version": "chirps-v3.0",
    "producer": "Climate Hazards Center (UCSB) / FEWS NET / USGS EROS",
    "license": "Open scientific data (public access; cite Funk et al., 2015 & CHIRPS v3.0)",
    "citation": (
        "Funk, C. et al. (2015), Sci. Data 2:150066; "
        "UCSB Climate Hazards Center, CHIRPS v3.0 (released 2025-01-01)."
    ),
    "crs": "EPSG:4326",
    "resolution_deg": "0.05",
    "units": "mm/month",
    "nodata": "-9999.0",
    "boundaries_provider": "HDX OCHA COD-AB (IGM/INEC)",
    "boundaries_license": (
        "Creative Commons Attribution for Intergovernmental Organisations (CC BY-IGO)"
    ),
    "boundaries_note": "No GADM polygons redistributed; PCODEs match INEC/OCHA COD-AB.",
}
FRESHNESS_THRESHOLDS_DAYS: dict[str, int] = {
    "enso": 45,
    "chirps": 45,
    "forecast_origin": 45,
    "site_generation": 5,
    "official_alerts": 1,
}

GADM_URLS: dict[str, str] = {
    "adm1": "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_ECU_1.json.zip",
    "adm2": "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_ECU_2.json.zip",
}
HDX_CODAB_URL = (
    "https://data.humdata.org/dataset/ab3c7592-3b0c-41cd-999a-2919a6b243f2/"
    "resource/51ef1668-c404-4473-b994-ca6696344526/download/ecu_admin_boundaries.geojson.zip"
)
GEOBOUNDARIES_URLS: dict[str, str] = {
    "adm1": "https://www.geoboundaries.org/api/current/gbOpen/ECU/ADM1/",
    "adm2": "https://www.geoboundaries.org/api/current/gbOpen/ECU/ADM2/",
}

CENSO2022_URL = (
    "https://raw.githubusercontent.com/jordanvt18/riesgo-sismico-ecuador/"
    "main/data/raw/censo2022_poblacion_canton.csv"
)
HDX_POP_ADM1_FALLBACK_URL = (
    "https://data.humdata.org/dataset/538a4523-8d2f-4875-b2c6-e7ba2b85fcd8/"
    "resource/35aadfff-a5c2-4de2-8c70-2202b7d96828/download/ecu_admpop_adm1_2020.csv"
)
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"

# Ecuador 24 provinces: PCODE -> (Canonical Name, Natural Region)
ECUADOR_PROVINCES: dict[str, tuple[str, str]] = {
    "EC01": ("Azuay", "Sierra"),
    "EC02": ("Bolívar", "Sierra"),
    "EC03": ("Cañar", "Sierra"),
    "EC04": ("Carchi", "Sierra"),
    "EC05": ("Cotopaxi", "Sierra"),
    "EC06": ("Chimborazo", "Sierra"),
    "EC07": ("El Oro", "Costa"),
    "EC08": ("Esmeraldas", "Costa"),
    "EC09": ("Guayas", "Costa"),
    "EC10": ("Imbabura", "Sierra"),
    "EC11": ("Loja", "Sierra"),
    "EC12": ("Los Ríos", "Costa"),
    "EC13": ("Manabí", "Costa"),
    "EC14": ("Morona Santiago", "Amazonía"),
    "EC15": ("Napo", "Amazonía"),
    "EC16": ("Pastaza", "Amazonía"),
    "EC17": ("Pichincha", "Sierra"),
    "EC18": ("Tungurahua", "Sierra"),
    "EC19": ("Zamora Chinchipe", "Amazonía"),
    "EC20": ("Galápagos", "Insular"),
    "EC21": ("Sucumbíos", "Amazonía"),
    "EC22": ("Orellana", "Amazonía"),
    "EC23": ("Santo Domingo de los Tsáchilas", "Costa"),
    "EC24": ("Santa Elena", "Costa"),
}

# Held-out historical El Niño event validation windows (inclusive YYYY-MM-DD)
TEST_EVENT_WINDOWS: dict[str, tuple[str, str]] = {
    "1997-98": ("1997-05-01", "1998-08-01"),
    "2015-16": ("2015-05-01", "2016-08-01"),
    "2023-24": ("2023-05-01", "2024-08-01"),
}

# Validation windows (non-overlapping with test events and operational period)
VALIDATION_WINDOWS: tuple[tuple[str, str], ...] = (
    ("2010-01-01", "2014-12-01"),
    ("2018-01-01", "2020-12-01"),
)

# Operational cutoff (excluded from climatology & model training)
OPERATIONAL_START_DATE = "2025-01-01"

# Official NOAA ENSO thresholds (°C)
ENSO_WARM_THRESHOLD = 0.5
ENSO_COLD_THRESHOLD = -0.5
ENSO_MIN_CONSECUTIVE_SEASONS = 5
ENSO_INTENSITY_THRESHOLDS: dict[str, float] = {
    "weak": 0.5,
    "moderate": 1.0,
    "strong": 1.5,
    "very_strong": 2.0,
}

# Forecasting horizons (months ahead)
FORECAST_HORIZONS: tuple[int, ...] = (1, 2, 3, 4, 5, 6)

# SNGR-aligned 4-tier cantonal risk semaphore
RISK_TIERS: tuple[tuple[float, str, str], ...] = (
    (25.0, "Verde", "#22c55e"),
    (50.0, "Amarillo", "#eab308"),
    (75.0, "Naranja", "#f97316"),
    (101.0, "Rojo", "#ef4444"),
)
RISK_COLORS: dict[str, str] = {
    "Verde": "#22c55e",
    "Amarillo": "#eab308",
    "Naranja": "#f97316",
    "Rojo": "#ef4444",
}

DEFAULT_HTTP_HEADERS: dict[str, str] = {
    "User-Agent": "alerta-nino-ec/0.1 (https://github.com/jordanvt18/alerta-nino-ec)"
}
