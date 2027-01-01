import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";
import { execFileSync } from "node:child_process";

const REPO_ROOT = process.cwd();
const TEMPLATE_PATH = path.join(REPO_ROOT, "src/alerta_nino_ec/pages/template.html");

const EXPECTED_DISCLAIMER =
  "Índice preventivo orientativo; no es una alerta oficial ni una orden de evacuación";
const EXPECTED_INAMHI_URL = "https://servicios.inamhi.gob.ec/alertas/";
const BANNED_PHRASES = [
  "rodillas",
  "mitad de la llanta",
  "desconecta breakers",
  "corta energía eléctrica",
  "desconecta energía eléctrica",
  "evacúa de forma preventiva",
  "evacúa de inmediato",
];

function loadProfilesFromPython() {
  const out = execFileSync(
    "uv",
    [
      "run",
      "python",
      "-c",
      "import json; from alerta_nino_ec.pages.build_site import ACTION_PROFILES, EMERGENCY_CONTACTS, ACTION_GUIDE_V2, OFFICIAL_SOURCES, OFFICIAL_ALERTS_STATUS, LOCALITY_ALIASES, EXTENDED_SAFETY_DISCLAIMER, LAST_PROTOCOL_VERIFIED_DATE; print(json.dumps({'action_profiles': ACTION_PROFILES, 'emergency_contacts': EMERGENCY_CONTACTS, 'action_guide_v2': ACTION_GUIDE_V2, 'official_sources': OFFICIAL_SOURCES, 'official_alerts': OFFICIAL_ALERTS_STATUS, 'locality_aliases': LOCALITY_ALIASES, 'extended_disclaimer': EXTENDED_SAFETY_DISCLAIMER, 'last_protocol_verified_date': LAST_PROTOCOL_VERIFIED_DATE}, ensure_ascii=False))",
    ],
    { cwd: REPO_ROOT, encoding: "utf8" },
  );
  return JSON.parse(out);
}

function getPythonShareUrl(args) {
  const payload = JSON.stringify(args);
  return execFileSync(
    "uv",
    [
      "run",
      "python",
      "-c",
      `import json, sys; from alerta_nino_ec.pages.build_site import build_share_url; a = json.loads(sys.argv[1]); print(build_share_url(**a), end="")`,
      payload,
    ],
    { cwd: REPO_ROOT, encoding: "utf8" },
  );
}

function buildEnsoSeriesFixture(includeHistorical = true) {
  const dates = [];
  const oni = [];
  const roni = [];
  const nino12_anom = [];

  if (includeHistorical) {
    const events = [
      { start: [1997, 5], peakOni: 2.37, peakRoni: 2.28, peakN12: 3.96 },
      { start: [2015, 5], peakOni: 2.59, peakRoni: 2.25, peakN12: 2.48 },
      { start: [2023, 5], peakOni: 1.99, peakRoni: 1.42, peakN12: 3.3 },
    ];
    for (const ev of events) {
      for (let i = 0; i < 16; i++) {
        const y = ev.start[0] + Math.floor((ev.start[1] - 1 + i) / 12);
        const m = ((ev.start[1] - 1 + i) % 12) + 1;
        dates.push(`${y}-${String(m).padStart(2, "0")}`);
        oni.push(i === 7 ? ev.peakOni : 1.1);
        roni.push(i === 7 ? ev.peakRoni : 0.9);
        nino12_anom.push(i === 3 ? ev.peakN12 : 1.4);
      }
    }
  }
  dates.push("2026-10", "2026-11");
  oni.push(2.73, 2.73);
  roni.push(2.15, 2.15);
  nino12_anom.push(5.68, 5.68);

  return {
    dates,
    oni,
    roni,
    nino12_anom,
    test_events: [
      { name: "1997-98", start: "1997-05-01", end: "1998-08-01" },
      { name: "2015-16", start: "2015-05-01", end: "2016-08-01" },
      { name: "2023-24", start: "2023-05-01", end: "2024-08-01" },
    ],
  };
}

function buildBacktestEvent(startYear, startMonth, peakObs, peakEns) {
  const dates = [];
  const obs = [];
  const ens = [];
  const gb = [];
  const tft = [];
  const pers = [];
  for (let i = 0; i < 16; i++) {
    const y = startYear + Math.floor((startMonth - 1 + i) / 12);
    const m = ((startMonth - 1 + i) % 12) + 1;
    dates.push(`${y}-${String(m).padStart(2, "0")}`);
    const factor = i === 9 ? 1.0 : i === 8 || i === 10 ? 0.65 : 0.15;
    obs.push(Number((peakObs * factor).toFixed(1)));
    ens.push(Number((peakEns * factor).toFixed(1)));
    gb.push(Number((peakEns * factor * 0.95).toFixed(1)));
    tft.push(Number((peakEns * factor * 1.05).toFixed(1)));
    pers.push(Number((peakEns * factor * 0.4).toFixed(1)));
  }
  return { "1": { dates, obs, ens, gb, tft, pers } };
}

function buildSiteFixture({
  includeHistoricalEnso = true,
  includeBacktest = true,
  staleFreshness = false,
  missingDates = false,
} = {}) {
  const {
    action_profiles,
    emergency_contacts,
    action_guide_v2,
    official_sources,
    official_alerts,
    locality_aliases,
    extended_disclaimer,
    last_protocol_verified_date,
  } = loadProfilesFromPython();
  const makeBt = (obsPeak, ensPeak) =>
    includeBacktest
      ? {
          "1997-98": buildBacktestEvent(1997, 5, obsPeak, ensPeak),
          "2015-16": buildBacktestEvent(2015, 5, 83.6, 153.0),
          "2023-24": buildBacktestEvent(2023, 5, 554.3, 149.9),
        }
      : {};

  return {
    meta: {
      pages_url: "https://jordanvt18.github.io/alerta-nino-ec/",
      schedule_label: "Lunes y Jueves · 07:00 hora Ecuador (12:00 UTC)",
      generated_at_utc: "2026-12-24 03:16 UTC",
      origin_date: missingDates ? null : "2026-11-01",
      latest_enso_date: missingDates ? null : "2026-10",
      latest_enso_label: missingDates ? "Sin datos" : "Oct 2026",
      latest_oni: 2.73,
      latest_roni: 2.15,
      latest_nino12: 5.68,
      disclaimer: EXPECTED_DISCLAIMER,
      extended_disclaimer,
      last_protocol_verified_date,
      inamhi_alerts_url: EXPECTED_INAMHI_URL,
      dates: {
        enso_observation_date: missingDates ? null : "2026-10-01",
        enso_observation_label: missingDates ? null : "Oct 2026",
        enso_nino12_observation_date: missingDates ? null : "2026-11-01",
        chirps_observation_date: missingDates ? null : "2026-11-01",
        chirps_observation_label: missingDates ? null : "Nov 2026",
        chirps_is_preliminary: true,
        chirps_dataset_version: "chirps-v2.0",
        forecast_origin_date: missingDates ? null : "2026-11-01",
        forecast_origin_label: missingDates ? null : "Nov 2026",
        generated_at_utc: missingDates ? null : "2026-12-24 03:16 UTC",
        official_alerts_checked_at_utc: null,
        validity_window: {
          start_date: "2026-12-01",
          end_date: "2027-05-01",
          label: "Dic 2026 – May 2027",
          peak_1_3m_label: "Dic 2026 – Feb 2027",
        },
        forecast_window_labels: {
          peak_1_3m: "Dic 2026 – Feb 2027",
          peak_1_6m: "Dic 2026 – May 2027",
          "h=1": "Dic 2026",
          "h=2": "Ene 2027",
          "h=3": "Feb 2027",
        },
      },
      freshness: {
        overall_status: staleFreshness ? "stale" : "fresh",
        chirps_v2_eol_date: "2026-12-31",
        days_to_chirps_v2_eol: 7,
        eol_warning_active: true,
        stale_feeds: staleFreshness ? ["enso", "chirps"] : [],
        missing_feeds: missingDates ? ["enso", "chirps", "official_alerts"] : ["official_alerts"],
        feeds: {
          enso: { status: missingDates ? "missing" : (staleFreshness ? "stale" : "fresh"), observation_date: missingDates ? null : "2026-10-01", age_days: staleFreshness ? 90 : 24, threshold_days: 45 },
          chirps: { status: missingDates ? "missing" : (staleFreshness ? "stale" : "fresh"), observation_date: missingDates ? null : "2026-11-01", age_days: staleFreshness ? 80 : 24, threshold_days: 45, is_preliminary: true },
          forecast_origin: { status: missingDates ? "missing" : (staleFreshness ? "stale" : "fresh"), observation_date: missingDates ? null : "2026-11-01", age_days: staleFreshness ? 80 : 24, threshold_days: 45 },
          site_generation: { status: staleFreshness ? "stale" : "fresh", observation_date: "2026-12-24T03:16:00+00:00", age_days: staleFreshness ? 20 : 0, threshold_days: 5 },
          official_alerts: { status: "missing", observation_date: null, age_days: null, threshold_days: 1 },
        },
      },
      official_alerts,
    },
    action_profiles,
    action_guide_v2,
    official_sources,
    locality_aliases,
    emergency_contacts,
    enso: buildEnsoSeriesFixture(includeHistoricalEnso),
    provinces: {
      EC24: {
        pcode: "EC24",
        provincia: "Santa Elena",
        region: "Costa",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [25, 145, 200, 210, 110, 30],
        fc_ens: [40, 152, 190, 180, 90, 20],
        fc_gb: [35, 140, 175, 165, 80, 15],
        fc_tft: [45, 164, 205, 195, 100, 25],
        fc_pers: [10, 25, 20, 15, 10, 5],
        backtest: makeBt(636.6, 311.3),
      },
      EC09: {
        pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [30, 194, 240, 260, 150, 45],
        fc_ens: [55, 225, 260, 250, 130, 30],
        fc_gb: [48, 210, 245, 235, 120, 28],
        fc_tft: [62, 240, 275, 265, 140, 32],
        fc_pers: [15, 35, 30, 25, 12, 8],
        backtest: makeBt(828.1, 451.7),
      },
      EC01: {
        pcode: "EC01",
        provincia: "Azuay",
        region: "Sierra",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [90, 120, 146, 150, 130, 80],
        fc_ens: [25, 45, 62, 50, 20, 10],
        fc_gb: [20, 40, 58, 46, 18, 8],
        fc_tft: [30, 50, 66, 54, 22, 12],
        fc_pers: [5, 10, 12, 8, 5, 2],
        backtest: makeBt(190.0, 90.0),
      },
      EC15: {
        pcode: "EC15",
        provincia: "Napo",
        region: "Amazonía",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [220, 254, 240, 260, 280, 250],
        fc_ens: [-5, -5, 2, -2, 0, -4],
        fc_gb: [-4, -4, 1, -1, 0, -3],
        fc_tft: [-6, -6, 3, -3, 0, -5],
        fc_pers: [0, 0, 0, 0, 0, 0],
        backtest: makeBt(110.0, 20.0),
      },
      EC22: {
        pcode: "EC22",
        provincia: "Orellana",
        region: "Amazonía",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [200, 224, 215, 235, 245, 220],
        fc_ens: [-4, -4, 0, -2, 1, -3],
        fc_gb: [-3, -3, 0, -1, 1, -2],
        fc_tft: [-5, -5, 0, -3, 1, -4],
        fc_pers: [0, 0, 0, 0, 0, 0],
        backtest: makeBt(95.0, 15.0),
      },
    },
    cantons: {
      EC0901: {
        pcode: "EC0901",
        canton: "Guayaquil",
        prov_pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        population_2022: 2746403,
        pop_density_hab_km2: 626.5,
        elevation_mean_m: 19,
        exposure_score: 84.1,
        density_score: 72.0,
        lowland_score: 94.0,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "zona_baja",
        default_entorno: "urbano",
      },
      EC2401: {
        pcode: "EC2401",
        canton: "Santa Elena",
        prov_pcode: "EC24",
        provincia: "Santa Elena",
        region: "Costa",
        population_2022: 186687,
        pop_density_hab_km2: 51.6,
        elevation_mean_m: 87,
        exposure_score: 71.8,
        density_score: 52.0,
        lowland_score: 88.0,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "zona_baja",
        default_entorno: "rural",
      },
      EC0907: {
        pcode: "EC0907",
        canton: "Duran",
        prov_pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        population_2022: 303910,
        pop_density_hab_km2: 935.0,
        elevation_mean_m: 3,
        exposure_score: 88.1,
        density_score: 76.0,
        lowland_score: 98.0,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "zona_baja",
        default_entorno: "urbano",
      },
      EC0101: {
        pcode: "EC0101",
        canton: "Cuenca",
        prov_pcode: "EC01",
        provincia: "Azuay",
        region: "Sierra",
        population_2022: 596101,
        pop_density_hab_km2: 186.5,
        elevation_mean_m: 3239,
        exposure_score: 34.6,
        density_score: 76.8,
        lowland_score: 0.1,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "ladera",
        default_entorno: "urbano",
      },
      EC1501: {
        pcode: "EC1501",
        canton: "Tena",
        prov_pcode: "EC15",
        provincia: "Napo",
        region: "Amazonía",
        population_2022: 80816,
        pop_density_hab_km2: 20.7,
        elevation_mean_m: 1060,
        exposure_score: 18.0,
        density_score: 30.0,
        lowland_score: 8.0,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "ladera",
        default_entorno: "rural",
      },
      EC2201: {
        pcode: "EC2201",
        canton: "Orellana",
        prov_pcode: "EC22",
        provincia: "Orellana",
        region: "Amazonía",
        population_2022: 95130,
        pop_density_hab_km2: 13.5,
        elevation_mean_m: 298,
        exposure_score: 40.0,
        density_score: 26.0,
        lowland_score: 52.0,
        canton_wet_ratio: 1.0,
        is_znd: false,
        default_exposicion: "zona_baja",
        default_entorno: "rural",
      },
    },
    risk_operational: {
      "Ensemble (GB + TFT)": {
        peak_1_3m: {
          EC0901: [77.7, "Rojo", 72.7, 170.2, 116.1, 316.8, 146.6, "Pico 1–3m"],
          EC2401: [70.8, "Naranja", 69.3, 152.3, 105.0, 297.4, 145.1, "Pico 1–3m"],
          EC0907: [81.4, "Rojo", 76.6, 225.3, 116.1, 419.4, 194.1, "Pico 1–3m"],
          EC0101: [44.8, "Amarillo", 48.1, 62.4, 42.7, 208.4, 146.0, "Pico 1–3m"],
          EC1501: [0.0, "Verde", 0.0, -5.1, -2.0, 248.9, 254.0, "Pico 1–3m"],
          EC2201: [0.0, "Verde", 0.0, -4.5, -2.0, 219.8, 224.3, "Pico 1–3m"],
        },
        peak_1_6m: {
          EC0901: [79.1, "Rojo", 75.0, 200.0, 120.0, 360.0, 160.0, "Pico 1–6m"],
          EC2401: [72.0, "Naranja", 71.0, 170.0, 110.0, 320.0, 150.0, "Pico 1–6m"],
          EC0907: [82.5, "Rojo", 78.2, 240.0, 122.0, 440.0, 200.0, "Pico 1–6m"],
          EC0101: [46.0, "Amarillo", 50.0, 68.0, 45.0, 214.0, 146.0, "Pico 1–6m"],
          EC1501: [0.0, "Verde", 0.0, -5.0, -2.0, 249.0, 254.0, "Pico 1–6m"],
          EC2201: [0.0, "Verde", 0.0, -4.0, -1.8, 220.3, 224.3, "Pico 1–6m"],
        },
        "h=3": {
          EC0901: [74.0, "Naranja", 68.0, 145.0, 90.0, 305.0, 160.0, "2027-02"],
          EC2401: [68.0, "Naranja", 64.0, 130.0, 88.0, 280.0, 150.0, "2027-02"],
          EC0907: [78.0, "Rojo", 72.0, 190.0, 95.0, 390.0, 200.0, "2027-02"],
          EC0101: [42.0, "Amarillo", 44.0, 52.0, 35.0, 198.0, 146.0, "2027-02"],
          EC1501: [0.0, "Verde", 0.0, -2.0, -0.8, 252.0, 254.0, "2027-02"],
          EC2201: [0.0, "Verde", 0.0, -1.0, -0.4, 223.3, 224.3, "2027-02"],
        },
      },
      "Gradient Boosting": {
        peak_1_3m: {
          EC0901: [75.2, "Rojo", 70.0, 160.0, 109.1, 306.6, 146.6, "Pico 1–3m"],
          EC2401: [69.0, "Naranja", 67.0, 140.0, 96.5, 285.1, 145.1, "Pico 1–3m"],
          EC0907: [79.5, "Rojo", 74.0, 210.0, 108.2, 404.1, 194.1, "Pico 1–3m"],
          EC0101: [43.0, "Amarillo", 46.0, 58.0, 39.7, 204.0, 146.0, "Pico 1–3m"],
          EC1501: [0.0, "Verde", 0.0, -4.0, -1.6, 250.0, 254.0, "Pico 1–3m"],
          EC2201: [0.0, "Verde", 0.0, -3.0, -1.3, 221.3, 224.3, "Pico 1–3m"],
        },
        "h=3": {
          EC0901: [72.0, "Naranja", 65.0, 135.0, 84.0, 295.0, 160.0, "2027-02"],
          EC2401: [66.0, "Naranja", 61.0, 120.0, 80.0, 270.0, 150.0, "2027-02"],
          EC0907: [76.0, "Rojo", 70.0, 180.0, 90.0, 380.0, 200.0, "2027-02"],
          EC0101: [40.0, "Amarillo", 42.0, 48.0, 32.0, 194.0, 146.0, "2027-02"],
          EC1501: [0.0, "Verde", 0.0, -2.0, -0.8, 252.0, 254.0, "2027-02"],
          EC2201: [0.0, "Verde", 0.0, -1.0, -0.4, 223.3, 224.3, "2027-02"],
        },
      },
      Climatología: {
        peak_1_3m: {
          EC0901: [0.0, "Verde", 0.0, 0.0, 0.0, 146.6, 146.6, "Pico 1–3m"],
          EC2401: [0.0, "Verde", 0.0, 0.0, 0.0, 145.1, 145.1, "Pico 1–3m"],
          EC0907: [0.0, "Verde", 0.0, 0.0, 0.0, 194.1, 194.1, "Pico 1–3m"],
          EC0101: [0.0, "Verde", 0.0, 0.0, 0.0, 146.0, 146.0, "Pico 1–3m"],
          EC1501: [0.0, "Verde", 0.0, 0.0, 0.0, 254.0, 254.0, "Pico 1–3m"],
          EC2201: [0.0, "Verde", 0.0, 0.0, 0.0, 224.3, 224.3, "Pico 1–3m"],
        },
      },
    },
    risk_events: {
      "1997-98": {
        "Ensemble (GB + TFT)": {
          EC0901: [86.3, "Rojo", 83.5, 349.0, 150.0, 581.6, 232.6, "Pico El Niño 1997-98"],
          EC2401: [81.0, "Rojo", 82.6, 313.7, 206.9, 465.3, 151.6, "Pico El Niño 1997-98"],
          EC0907: [86.0, "Rojo", 84.0, 280.0, 144.3, 474.1, 194.1, "Pico El Niño 1997-98"],
          EC0101: [48.0, "Amarillo", 51.0, 70.0, 47.0, 216.0, 146.0, "Pico El Niño 1997-98"],
          EC1501: [12.0, "Verde", 14.0, 20.0, 8.0, 274.0, 254.0, "Pico El Niño 1997-98"],
          EC2201: [10.0, "Verde", 12.0, 15.0, 6.7, 239.3, 224.3, "Pico El Niño 1997-98"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [98.5, "Rojo", 96.0, 828.1, 340.0, 1060.7, 232.6, "Pico El Niño 1997-98"],
          EC2401: [92.1, "Rojo", 91.0, 636.6, 420.0, 788.2, 151.6, "Pico El Niño 1997-98"],
          EC0907: [96.0, "Rojo", 94.0, 790.0, 320.0, 984.1, 194.1, "Pico El Niño 1997-98"],
          EC0101: [52.0, "Naranja", 56.0, 95.0, 65.0, 241.0, 146.0, "Pico El Niño 1997-98"],
          EC1501: [15.0, "Verde", 18.0, 25.0, 9.8, 279.0, 254.0, "Pico El Niño 1997-98"],
          EC2201: [14.0, "Verde", 16.0, 22.0, 9.8, 246.3, 224.3, "Pico El Niño 1997-98"],
        },
        "Gradient Boosting": {
          EC0901: [84.0, "Rojo", 81.0, 330.0, 141.9, 562.6, 232.6, "Pico El Niño 1997-98"],
          EC2401: [79.0, "Rojo", 79.0, 290.0, 191.3, 441.6, 151.6, "Pico El Niño 1997-98"],
          EC0907: [83.5, "Rojo", 81.5, 260.0, 134.0, 454.1, 194.1, "Pico El Niño 1997-98"],
          EC0101: [46.0, "Amarillo", 49.0, 66.0, 45.2, 212.0, 146.0, "Pico El Niño 1997-98"],
          EC1501: [11.0, "Verde", 13.0, 18.0, 7.1, 272.0, 254.0, "Pico El Niño 1997-98"],
          EC2201: [9.0, "Verde", 11.0, 12.0, 5.4, 236.3, 224.3, "Pico El Niño 1997-98"],
        },
      },
      "2015-16": {
        "Ensemble (GB + TFT)": {
          EC0901: [66.8, "Naranja", 59.5, 118.2, 80.6, 264.8, 146.6, "Pico El Niño 2015-16"],
          EC2401: [60.6, "Naranja", 56.6, 107.4, 74.0, 252.5, 145.1, "Pico El Niño 2015-16"],
          EC0907: [69.0, "Naranja", 62.0, 130.0, 67.0, 324.1, 194.1, "Pico El Niño 2015-16"],
          EC0101: [30.0, "Amarillo", 32.0, 30.0, 20.5, 176.0, 146.0, "Pico El Niño 2015-16"],
          EC1501: [0.0, "Verde", 0.0, -8.0, -3.1, 246.0, 254.0, "Pico El Niño 2015-16"],
          EC2201: [0.0, "Verde", 0.0, -6.0, -2.7, 218.3, 224.3, "Pico El Niño 2015-16"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [60.9, "Naranja", 53.0, 83.6, 57.0, 230.2, 146.6, "Pico El Niño 2015-16"],
          EC2401: [42.0, "Amarillo", 34.0, 24.0, 16.5, 169.1, 145.1, "Pico El Niño 2015-16"],
          EC0907: [63.0, "Naranja", 56.0, 90.0, 46.4, 284.1, 194.1, "Pico El Niño 2015-16"],
          EC0101: [26.0, "Amarillo", 28.0, 20.0, 13.7, 166.0, 146.0, "Pico El Niño 2015-16"],
          EC1501: [0.0, "Verde", 0.0, -10.0, -3.9, 244.0, 254.0, "Pico El Niño 2015-16"],
          EC2201: [0.0, "Verde", 0.0, -7.0, -3.1, 217.3, 224.3, "Pico El Niño 2015-16"],
        },
      },
      "2023-24": {
        "Ensemble (GB + TFT)": {
          EC0901: [77.4, "Rojo", 72.3, 115.8, 254.5, 161.3, 45.5, "Pico El Niño 2023-24"],
          EC2401: [45.1, "Amarillo", 38.1, 84.1, 55.5, 235.7, 151.6, "Pico El Niño 2023-24"],
          EC0907: [79.0, "Rojo", 74.0, 140.0, 220.0, 203.6, 63.6, "Pico El Niño 2023-24"],
          EC0101: [36.0, "Amarillo", 38.0, 40.0, 27.4, 186.0, 146.0, "Pico El Niño 2023-24"],
          EC1501: [0.0, "Verde", 0.0, -4.0, -1.6, 250.0, 254.0, "Pico El Niño 2023-24"],
          EC2201: [0.0, "Verde", 0.0, -3.0, -1.3, 221.3, 224.3, "Pico El Niño 2023-24"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [95.8, "Rojo", 92.0, 554.3, 310.0, 733.1, 178.8, "Pico El Niño 2023-24"],
          EC2401: [78.0, "Rojo", 75.0, 302.8, 199.7, 454.4, 151.6, "Pico El Niño 2023-24"],
          EC0907: [96.5, "Rojo", 93.0, 580.0, 300.0, 774.1, 194.1, "Pico El Niño 2023-24"],
          EC0101: [44.0, "Amarillo", 48.0, 55.0, 37.7, 201.0, 146.0, "Pico El Niño 2023-24"],
          EC1501: [8.0, "Verde", 9.0, 12.0, 4.7, 266.0, 254.0, "Pico El Niño 2023-24"],
          EC2201: [6.0, "Verde", 7.0, 9.0, 4.0, 233.3, 224.3, "Pico El Niño 2023-24"],
        },
      },
    },
  };
}

class MockOption {
  constructor(text, value) {
    this.text = text;
    this.value = value !== undefined ? String(value) : String(text);
  }
}

function makeMockElement(id, initialValue = "") {
  const listeners = {};
  const attrs = {};
  const classes = new Set();
  let _innerHTML = "";
  const el = {
    id,
    value: initialValue,
    textContent: "",
    options: [],
    style: { display: "" },
    dataset: {},
    checked: false,
    disabled: false,
    attributes: attrs,
    children: [],
    className: "",
    classList: {
      toggle(cls, force) {
        const shouldAdd = force === undefined ? !classes.has(cls) : Boolean(force);
        if (shouldAdd) classes.add(cls);
        else classes.delete(cls);
        return shouldAdd;
      },
      add(...clsList) {
        clsList.forEach((c) => classes.add(c));
      },
      remove(...clsList) {
        clsList.forEach((c) => classes.delete(c));
      },
      contains(cls) {
        return classes.has(cls);
      },
    },
    setAttribute(k, v) {
      attrs[k] = String(v);
    },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null;
    },
    removeAttribute(k) {
      delete attrs[k];
    },
    hasAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrs, k);
    },
    focus() {},
    closest() {
      return null;
    },
    get innerHTML() {
      return _innerHTML;
    },
    set innerHTML(val) {
      _innerHTML = String(val);
      el.options = [];
      const optRe = /<option\s+value="([^"]*)"[^>]*>([^<]*)<\/option>/g;
      let om;
      while ((om = optRe.exec(_innerHTML)) !== null) {
        el.options.push(new MockOption(om[2], om[1]));
      }
      if (el.options.length > 0) el.value = el.options[0].value;
    },
    add(opt) {
      el.options.push(opt);
      if (el.options.length === 1) el.value = opt.value;
    },
    appendChild(child) {
      el.children.push(child);
    },
    addEventListener(type, fn) {
      (listeners[type] ||= []).push(fn);
    },
    trigger(type, extra = {}) {
      let defaultPrevented = false;
      const evt = {
        target: el,
        preventDefault() { defaultPrevented = true; },
        stopPropagation() {},
        ...extra,
      };
      (listeners[type] || []).forEach((fn) => fn(evt));
      return { defaultPrevented };
    },
    querySelectorAll() {
      return [];
    },
  };
  return el;
}

function createSandbox(initialSearch = "", fixtureOpts = {}) {
  const elements = {
    "ctrl-mode": makeMockElement("ctrl-mode", "operational"),
    "ctrl-model": makeMockElement("ctrl-model", "Ensemble (GB + TFT)"),
    "ctrl-period": makeMockElement("ctrl-period", "peak_1_3m"),
    "ctrl-region": makeMockElement("ctrl-region", "Todas"),
    "ctrl-prov": makeMockElement("ctrl-prov", "Todas"),
    "ctrl-canton": makeMockElement("ctrl-canton", "Todos"),
    "ctrl-search": makeMockElement("ctrl-search", ""),
    "canton-datalist": makeMockElement("canton-datalist", ""),
    "btn-copy": makeMockElement("btn-copy", "📋 Copiar resumen"),
    "btn-copy-link": makeMockElement("btn-copy-link", "🔗 Copiar enlace"),
    "btn-pdf": makeMockElement("btn-pdf", "📄 Descargar Guía PDF"),
    "btn-wa": makeMockElement("btn-wa", ""),
    "btn-gps": makeMockElement("btn-gps", ""),
    "btn-reset-filters": makeMockElement("btn-reset-filters", ""),
    "btn-ecu-cont": makeMockElement("btn-ecu-cont", ""),
    "btn-galapagos": makeMockElement("btn-galapagos", ""),
    "btn-back-operational": makeMockElement("btn-back-operational", ""),
    "historical-mode-banner": makeMockElement("historical-mode-banner", ""),
    "historical-mode-banner-text": makeMockElement("historical-mode-banner-text", ""),
    "canton-title": makeMockElement("canton-title", ""),
    "canton-period-meta": makeMockElement("canton-period-meta", ""),
    "semaforo-box": makeMockElement("semaforo-box", ""),
    "l-Verde": makeMockElement("l-Verde", ""),
    "l-Amarillo": makeMockElement("l-Amarillo", ""),
    "l-Naranja": makeMockElement("l-Naranja", ""),
    "l-Rojo": makeMockElement("l-Rojo", ""),
    "sem-title": makeMockElement("sem-title", ""),
    "sem-reason": makeMockElement("sem-reason", ""),
    "canton-disclaimer": makeMockElement("canton-disclaimer", ""),
    "canton-kpis": makeMockElement("canton-kpis", ""),
    "cal-operational-section": makeMockElement("cal-operational-section", ""),
    "cal-historical-section": makeMockElement("cal-historical-section", ""),
    "cal-grid": makeMockElement("cal-grid", ""),
    "hist-cal-title": makeMockElement("hist-cal-title", ""),
    "hist-cal-note": makeMockElement("hist-cal-note", ""),
    "hist-cal-grid": makeMockElement("hist-cal-grid", ""),
    "hist-enso-strip": makeMockElement("hist-enso-strip", ""),
    "checklist-title": makeMockElement("checklist-title", ""),
    "checklist-subtitle": makeMockElement("checklist-subtitle", ""),
    "checklist-hist-note": makeMockElement("checklist-hist-note", ""),
    checklist: makeMockElement("checklist", ""),
    "progress-bar": makeMockElement("progress-bar", ""),
    "progress-lbl": makeMockElement("progress-lbl", ""),
    "comp-title": makeMockElement("comp-title", ""),
    "map-title": makeMockElement("map-title", ""),
    "top-table-title": makeMockElement("top-table-title", ""),
    "top-table-body": makeMockElement("top-table-body", ""),
    "profile-tabs": makeMockElement("profile-tabs", ""),
  };
  elements["historical-mode-banner"].style.display = "none";
  elements["cal-historical-section"].style.display = "none";
  elements["checklist-hist-note"].style.display = "none";

  let cachedHtml = null;
  let cachedCheckboxes = [];
  elements.checklist.querySelectorAll = () => {
    if (elements.checklist.innerHTML !== cachedHtml) {
      cachedHtml = elements.checklist.innerHTML;
      cachedCheckboxes = [];
      const re = /data-idx="(\d+)"\s*(checked)?/g;
      let m;
      while ((m = re.exec(cachedHtml)) !== null) {
        const idx = m[1];
        const isChecked = Boolean(m[2]);
        const listeners = {};
        cachedCheckboxes.push({
          dataset: { idx },
          checked: isChecked,
          addEventListener(type, fn) {
            (listeners[type] ||= []).push(fn);
          },
          dispatchChange(nextChecked) {
            this.checked = nextChecked;
            (listeners.change || []).forEach((fn) => fn());
          },
        });
      }
    }
    return cachedCheckboxes;
  };

  const storage = new Map();
  const openedUrls = [];
  const copiedTexts = [];
  const pdfEvents = [];
  const scrollCalls = [];
  let savedFile = null;

  class MockJsPDF {
    constructor() {
      this.page = 1;
      this.lastAutoTable = { finalY: 0 };
      this._fontSize = 10;
    }
    setFillColor() {}
    setDrawColor() {}
    setTextColor() {}
    setFont() {}
    setFontSize(sz) {
      this._fontSize = sz;
    }
    rect(x, y, w, h) {
      pdfEvents.push({ type: "rect", page: this.page, x, y, w, h });
    }
    roundedRect(x, y, w, h) {
      pdfEvents.push({ type: "roundedRect", page: this.page, x, y, w, h });
    }
    splitTextToSize(text, maxWidth) {
      const avgChar = this._fontSize * 0.52;
      const maxChars = Math.max(12, Math.floor(maxWidth / avgChar));
      const words = String(text).split(/\s+/);
      const lines = [];
      let cur = "";
      for (const w of words) {
        if (!cur) cur = w;
        else if ((cur + " " + w).length <= maxChars) cur += " " + w;
        else {
          lines.push(cur);
          cur = w;
        }
      }
      if (cur) lines.push(cur);
      return lines;
    }
    text(content, x, y, opts = {}) {
      const lines = Array.isArray(content)
        ? content
        : opts.maxWidth
          ? this.splitTextToSize(content, opts.maxWidth)
          : String(content).split("\n");
      const lineH = this._fontSize * 1.2;
      pdfEvents.push({
        type: "text",
        page: this.page,
        text: lines.join(" "),
        x,
        y,
        bottom: y + (lines.length - 1) * lineH + this._fontSize * 0.3,
        fontSize: this._fontSize,
        lines,
      });
    }
    autoTable(cfg) {
      const rowCount = (cfg.head ? cfg.head.length : 0) + (cfg.body ? cfg.body.length : 0);
      const rowH = (cfg.styles?.fontSize || 9) * 2.0 + 4;
      const startY = cfg.startY || 40;
      const endY = startY + rowCount * rowH;
      pdfEvents.push({
        type: "table",
        page: this.page,
        y: startY,
        bottom: endY,
        head: cfg.head,
        body: cfg.body,
      });
      this.lastAutoTable = { finalY: endY };
    }
    addPage() {
      this.page += 1;
      pdfEvents.push({ type: "addPage", page: this.page });
    }
    save(filename) {
      savedFile = filename;
    }
  }

  const locationObj = {
    origin: "https://jordanvt18.github.io",
    pathname: "/alerta-nino-ec/",
    search: initialSearch,
  };

  const bodyEl = makeMockElement("body", "");
  const sandbox = {
    console,
    URL,
    URLSearchParams,
    Option: MockOption,
    Math,
    Number,
    String,
    Array,
    Object,
    Set,
    JSON,
    Promise,
    encodeURIComponent,
    decodeURIComponent,
    requestAnimationFrame: (fn) => fn(),
    setTimeout: () => 0,
    document: {
      body: bodyEl,
      head: makeMockElement("head", ""),
      createElement: (tag) => makeMockElement(tag),
      getElementById(id) {
        if (!elements[id]) elements[id] = makeMockElement(id);
        return elements[id];
      },
      querySelectorAll() {
        return [];
      },
    },
    localStorage: {
      getItem: (k) => (storage.has(k) ? storage.get(k) : null),
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k),
    },
    navigator: {
      clipboard: {
        writeText(t) {
          copiedTexts.push(t);
          return Promise.resolve();
        },
      },
    },
    window: {
      location: locationObj,
      scrollTo(arg) {
        scrollCalls.push(arg);
      },
      matchMedia: fixtureOpts.matchMedia,
      history: {
        replaceState(_s, _t, url) {
          const parsed = new URL(url, "https://jordanvt18.github.io");
          locationObj.pathname = parsed.pathname;
          locationObj.search = parsed.search;
        },
      },
      open(url) {
        openedUrls.push(url);
      },
      jspdf: { jsPDF: MockJsPDF },
    },
    L: fixtureOpts.noHeavyLibs ? undefined : (() => {
      const makeBounds = (sw = [-2.2, -80.0], ne = [-2.0, -79.8]) => {
        const b = {
          sw: [...sw],
          ne: [...ne],
          extended: 0,
          getSouthWest: () => [...b.sw],
          getNorthEast: () => [...b.ne],
          getCenter: () => ({ lat: (b.sw[0] + b.ne[0]) / 2, lng: (b.sw[1] + b.ne[1]) / 2 }),
          contains: () => true,
          extend(other) {
            if (other && other.sw && other.ne) {
              b.sw[0] = Math.min(b.sw[0], other.sw[0]);
              b.sw[1] = Math.min(b.sw[1], other.sw[1]);
              b.ne[0] = Math.max(b.ne[0], other.ne[0]);
              b.ne[1] = Math.max(b.ne[1], other.ne[1]);
            }
            b.extended += 1;
            return b;
          },
        };
        return b;
      };
      const boundsFromGeom = (geom) => {
        const ring = geom && geom.coordinates && geom.coordinates[0];
        if (!Array.isArray(ring) || !ring.length) return makeBounds();
        let minLat = Infinity, maxLat = -Infinity, minLng = Infinity, maxLng = -Infinity;
        ring.forEach(([lng, lat]) => {
          minLat = Math.min(minLat, lat);
          maxLat = Math.max(maxLat, lat);
          minLng = Math.min(minLng, lng);
          maxLng = Math.max(maxLng, lng);
        });
        return makeBounds([minLat, minLng], [maxLat, maxLng]);
      };
      const makeLayer = (kind, extra = {}) => {
        const layerBounds = extra.bounds || makeBounds();
        const layer = {
          kind,
          ...extra,
          _handlers: {},
          addTo(target) {
            if (target && typeof target.addLayer === "function") target.addLayer(layer);
            return layer;
          },
          bindTooltip(html, opts) {
            layer.tooltip = html;
            layer.tooltipOpts = opts;
            return layer;
          },
          on(ev, fn) {
            (layer._handlers[ev] ||= []).push(fn);
            return layer;
          },
          trigger(ev) {
            (layer._handlers[ev] || []).forEach((fn) => fn());
          },
          getBounds: () => layerBounds,
        };
        return layer;
      };
      return {
        latLngBounds: (sw, ne) => makeBounds(sw, ne),
        DomUtil: {
          create: (tag, cls) => {
            const el = makeMockElement(tag);
            el.className = cls || "";
            return el;
          },
        },
        map(id, opts) {
          const activeLayers = new Set();
          const panes = {};
          const mapObj = {
            id,
            opts,
            panes,
            activeLayers,
            _zoom: (opts && opts.zoom) || 7,
            _handlers: {},
            createPane(name) {
              panes[name] = { name, style: {} };
              return panes[name];
            },
            hasLayer: (l) => activeLayers.has(l),
            addLayer(l) {
              activeLayers.add(l);
              return mapObj;
            },
            removeLayer(l) {
              activeLayers.delete(l);
              return mapObj;
            },
            getZoom: () => mapObj._zoom,
            getBounds: () => ({ contains: () => true }),
            fitBounds(b, fo) {
              mapObj.lastFitBounds = { b, fo };
            },
            setView(center, zoom) {
              mapObj.lastView = { center, zoom };
              mapObj._zoom = zoom;
            },
            on(evs, fn) {
              String(evs).split(/\s+/).forEach((ev) => (mapObj._handlers[ev] ||= []).push(fn));
              return mapObj;
            },
          };
          return mapObj;
        },
        tileLayer: (url, opts = {}) => makeLayer("tile", { url, opts }),
        layerGroup: (items = []) => {
          const children = [...items];
          return makeLayer("group", {
            children,
            addLayer(child) {
              children.push(child);
            },
          });
        },
        marker: (latlng, opts = {}) => makeLayer("marker", { latlng, opts }),
        divIcon: (opts = {}) => ({ kind: "divIcon", ...opts }),
        control: (opts = {}) => ({
          opts,
          addTo() {
            if (typeof this.onAdd === "function") this._el = this.onAdd();
            return this;
          },
        }),
        geoJSON(geoData, opts = {}) {
          const featureLayers = ((geoData && geoData.features) || []).map((feat) => {
            const fl = makeLayer("feature", {
              feature: feat,
              bounds: boundsFromGeom(feat.geometry),
              style: typeof opts.style === "function" ? opts.style(feat) : opts.style,
              pane: opts.pane,
              interactive: opts.interactive,
            });
            if (typeof opts.onEachFeature === "function") opts.onEachFeature(feat, fl);
            return fl;
          });
          return makeLayer("geoJSON", {
            opts,
            featureLayers,
            getLayers: () => featureLayers,
          });
        },
      };
    })(),
    Plotly: fixtureOpts.noHeavyLibs ? undefined : { newPlot() {} },
  };

  const html = fs.readFileSync(TEMPLATE_PATH, "utf8");
  const match = html.match(/<script>([\s\S]*?)<\/script>\s*<\/body>/);
  assert.ok(match, "Inline <script> not found in template.html");
  const scriptSrc = match[1].replace(/\ninit\(\);\s*$/, "\n");
  vm.runInNewContext(scriptSrc, sandbox, { filename: "template_inline.js" });

  const fixture = buildSiteFixture(fixtureOpts);
  vm.runInNewContext("SITE = __FIXTURE__; GEO = { type: 'FeatureCollection', features: [] }; MAP = { removeLayer() {} };", Object.assign(sandbox, { __FIXTURE__: fixture }));

  return {
    sandbox,
    elements,
    storage,
    openedUrls,
    copiedTexts,
    pdfEvents,
    scrollCalls,
    getSavedFile: () => savedFile,
    setState(pcode, profile, mode = "operational", period = "peak_1_3m", model = "Ensemble (GB + TFT)") {
      elements["ctrl-mode"].value = mode;
      vm.runInNewContext(
        `SELECTED_PCODE = ${JSON.stringify(pcode)}; ACTIVE_PROFILE = ${JSON.stringify(profile)}; populateModeSelectors(${JSON.stringify(period)}, ${JSON.stringify(model)});`,
        sandbox,
      );
    },
    clearPdfEvents() {
      pdfEvents.length = 0;
      savedFile = null;
    },
  };
}

test("buildShareMessage for Santa Elena (Naranja) and Durán (Rojo) puts disclaimer & INAMHI before advice", () => {
  const ctx = createSandbox();

  for (const [pcode, canton, tier] of [
    ["EC2401", "Santa Elena", "NARANJA"],
    ["EC0907", "Duran", "ROJO"],
  ]) {
    ctx.setState(pcode, "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
    const msg = vm.runInNewContext("buildShareMessage()", ctx.sandbox);
    const expectedUrl = getPythonShareUrl({
      pcode,
      perfil: "hogar",
      mode: "operational",
      horizonte: "peak_1_3m",
      modelo: "Ensemble (GB + TFT)",
    });

    const discIdx = msg.indexOf(EXPECTED_DISCLAIMER);
    const inamhiIdx = msg.indexOf(EXPECTED_INAMHI_URL);
    const adviceIdx = msg.indexOf("Medidas preventivas");

    assert.ok(discIdx >= 0, `${canton}: missing disclaimer`);
    assert.ok(inamhiIdx >= 0, `${canton}: missing INAMHI alerts URL`);
    assert.ok(adviceIdx > discIdx && adviceIdx > inamhiIdx, `${canton}: advice must follow disclaimer and INAMHI`);
    assert.ok(msg.includes(canton), `${canton}: missing canton name`);
    assert.ok(msg.includes(tier), `${canton}: missing tier`);
    assert.ok(msg.includes("Pico próximos 3 meses"), `${canton}: missing horizon`);
    assert.ok(msg.includes("2026-11-01"), `${canton}: missing emission date`);
    assert.ok(msg.includes("ECU 911"), `${canton}: missing ECU 911`);
    assert.ok(msg.includes(expectedUrl), `${canton}: JS/Python share URL mismatch`);

    const lower = msg.toLowerCase();
    for (const phrase of BANNED_PHRASES) {
      assert.ok(!lower.includes(phrase), `${canton}: contains banned phrase ${phrase}`);
    }

    ctx.openedUrls.length = 0;
    ctx.copiedTexts.length = 0;
    vm.runInNewContext("shareWhatsApp(); copySummary(); copyLink();", ctx.sandbox);
    const waUrl = new URL(ctx.openedUrls[0]);
    assert.equal(waUrl.hostname, "wa.me");
    assert.equal(waUrl.searchParams.get("text"), msg);
    assert.equal(ctx.copiedTexts[0], msg);
    assert.equal(ctx.copiedTexts[1], expectedUrl);
  }
});

test("historical scenarios 1997-98, 2015-16, and 2023-24 never show future forecasts or current ENSO", () => {
  const ctx = createSandbox();

  const cases = [
    ["1997-98", "May 1997 – Ago 1998", "+2.37", "+3.96"],
    ["2015-16", "May 2015 – Ago 2016", "+2.59", "+2.48"],
    ["2023-24", "May 2023 – Ago 2024", "+1.99", "+3.30"],
  ];
  for (const [ev, rangeLabel, peakOni, peakN12] of cases) {
    ctx.setState("EC0901", "hogar", "event", ev, "Ensemble (GB + TFT)");
    vm.runInNewContext("renderSelectedCanton();", ctx.sandbox);

    // Operational calendar must be hidden and emptied
    assert.equal(ctx.elements["cal-operational-section"].style.display, "none");
    assert.equal(ctx.elements["cal-grid"].innerHTML, "");
    assert.equal(ctx.elements["cal-historical-section"].style.display, "block");
    assert.equal(ctx.elements["historical-mode-banner"].style.display, "flex");

    const histHtml = ctx.elements["hist-cal-grid"].innerHTML;
    const histEnso = ctx.elements["hist-enso-strip"].textContent;
    const kpis = ctx.elements["canton-kpis"].innerHTML;
    const meta = ctx.elements["canton-period-meta"].textContent;

    assert.ok(histHtml.length > 0, `${ev}: expected historical monthly cards`);
    assert.ok(!histHtml.includes("2026") && !histHtml.includes("2027"), `${ev}: future dates leaked into historical cards`);
    assert.ok(meta.includes(ev) && meta.includes(rangeLabel), `${ev}: missing event period metadata`);
    assert.ok(histEnso.includes(peakOni) && histEnso.includes(peakN12), `${ev}: missing verified historical ENSO peaks`);
    assert.ok(!histEnso.includes("2.73") && !histEnso.includes("5.68"), `${ev}: current operational ENSO leaked`);
    assert.ok(kpis.includes(`Lluvia pico (${ev})`), `${ev}: expected historical KPI label`);
    assert.ok(ctx.elements["checklist-title"].textContent.includes(ev));
    assert.equal(ctx.elements["checklist-hist-note"].style.display, "block");
    assert.equal(ctx.elements["btn-pdf"].textContent, "📄 Descargar Análisis Histórico PDF");

    // Historical share message must match canonical historical URL & exclude future phrasing
    const msg = vm.runInNewContext("buildShareMessage()", ctx.sandbox);
    const expectedUrl = getPythonShareUrl({
      pcode: "EC0901",
      perfil: "hogar",
      mode: "event",
      evento: ev,
      modelo: "Ensemble (GB + TFT)",
    });
    assert.ok(msg.includes("ESCENARIO HISTÓRICO"));
    assert.ok(msg.includes(rangeLabel));
    assert.ok(msg.includes("no corresponde a una alerta actual"));
    assert.ok(!msg.includes("Se esperan"));
    assert.ok(msg.includes(expectedUrl));
    assert.ok(msg.indexOf(EXPECTED_DISCLAIMER) < msg.indexOf("Medidas preventivas"));
    assert.ok(msg.indexOf(EXPECTED_INAMHI_URL) < msg.indexOf("Medidas preventivas"));
  }
});

test("historical fallback message appears when monthly backtest or ENSO series are absent", () => {
  const ctx = createSandbox("", { includeHistoricalEnso: false, includeBacktest: false });
  ctx.setState("EC0901", "hogar", "event", "1997-98", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderSelectedCanton();", ctx.sandbox);

  assert.equal(ctx.elements["cal-operational-section"].style.display, "none");
  assert.equal(ctx.elements["cal-grid"].innerHTML, "");
  assert.equal(ctx.elements["hist-cal-grid"].innerHTML, "");
  assert.ok(ctx.elements["hist-cal-note"].textContent.includes("solo está disponible en modo operativo"));
  assert.ok(ctx.elements["hist-enso-strip"].textContent.includes("no disponibles"));
  assert.ok(!ctx.elements["hist-enso-strip"].textContent.includes("2.73"));
  assert.ok(!ctx.elements["hist-enso-strip"].textContent.includes("5.68"));

  // Historical PDF also omits current operational ENSO values and future calendar months
  ctx.clearPdfEvents();
  vm.runInNewContext("downloadCantonPdf();", ctx.sandbox);
  const p1Text = ctx.pdfEvents
    .filter((e) => e.page === 1 && (e.type === "text" || e.type === "table"))
    .map((e) => (e.type === "text" ? e.text : JSON.stringify(e.body || [])))
    .join(" ");
  const allText = ctx.pdfEvents
    .filter((e) => e.type === "text" || e.type === "table")
    .map((e) => (e.type === "text" ? e.text : JSON.stringify(e.body || [])))
    .join(" ");
  assert.ok(!allText.includes("2.73") && !allText.includes("5.68"));
  assert.ok(!p1Text.includes("2026-12") && !p1Text.includes("Dic 2026"));
  assert.ok(!allText.includes("Dic 2026") && !allText.includes("Ene 2027") && !allText.includes("2027-01"));
  assert.ok(allText.includes("No disponible (se omiten actuales)"));
});

test("URL restoration (setupControls before readUrlState), legacy compatibility, and invalid fallbacks", () => {
  // 1. Historical deep link restores mode, event, model, canton, profile
  const histSearch =
    "?canton=EC2401&perfil=gad&modo=event&evento=2023-24&modelo=Observado+%28CHIRPS+v2%29&horizonte=h%3D3";
  const ctxHist = createSandbox(histSearch);
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctxHist.sandbox);
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctxHist.sandbox), "EC2401");
  assert.equal(vm.runInNewContext("ACTIVE_PROFILE", ctxHist.sandbox), "gad");
  assert.equal(ctxHist.elements["ctrl-mode"].value, "event");
  assert.equal(ctxHist.elements["ctrl-period"].value, "2023-24");
  assert.equal(ctxHist.elements["ctrl-model"].value, "Observado (CHIRPS v2)");
  assert.ok(!ctxHist.sandbox.window.location.search.includes("horizonte="));
  assert.equal(ctxHist.elements["cal-operational-section"].style.display, "none");

  // 2. Operational deep link restores non-default horizon and model
  const opSearch = "?canton=EC0901&perfil=agricultura&modo=operational&horizonte=h%3D3&modelo=Gradient+Boosting&evento=1997-98";
  const ctxOp = createSandbox(opSearch);
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctxOp.sandbox);
  assert.equal(ctxOp.elements["ctrl-mode"].value, "operational");
  assert.equal(ctxOp.elements["ctrl-period"].value, "h=3");
  assert.equal(ctxOp.elements["ctrl-model"].value, "Gradient Boosting");
  assert.ok(!ctxOp.sandbox.window.location.search.includes("evento="));
  assert.equal(ctxOp.elements["cal-operational-section"].style.display, "block");
  assert.ok(ctxOp.elements["cal-grid"].innerHTML.includes("Dic 2026"));

  // 3. Switching model to Climatología falls back period to valid peak_1_3m cleanly
  ctxOp.elements["ctrl-model"].value = "Climatología";
  ctxOp.elements["ctrl-model"].trigger("change");
  assert.equal(ctxOp.elements["ctrl-period"].value, "peak_1_3m");
  assert.ok(ctxOp.sandbox.window.location.search.includes("modelo=Climatolog"));
  assert.ok(ctxOp.elements["cal-grid"].innerHTML.includes("Normal"));

  // 4. Legacy ?canton=...&perfil=... link remains compatible
  const ctxLegacy = createSandbox("?canton=EC2401&perfil=hogar");
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctxLegacy.sandbox);
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctxLegacy.sandbox), "EC2401");
  assert.equal(vm.runInNewContext("ACTIVE_PROFILE", ctxLegacy.sandbox), "hogar");
  assert.equal(ctxLegacy.elements["ctrl-mode"].value, "operational");
  assert.equal(ctxLegacy.elements["ctrl-period"].value, "peak_1_3m");
  assert.equal(ctxLegacy.elements["ctrl-model"].value, "Ensemble (GB + TFT)");

  // 5. Completely invalid params fall back safely
  const ctxBad = createSandbox("?canton=INVALID&perfil=UNKNOWN&modo=weird&evento=1900-01&modelo=fake");
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctxBad.sandbox);
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctxBad.sandbox), "EC0901");
  assert.equal(vm.runInNewContext("ACTIVE_PROFILE", ctxBad.sandbox), "hogar");
  assert.equal(ctxBad.elements["ctrl-mode"].value, "operational");
  assert.equal(ctxBad.elements["ctrl-period"].value, "peak_1_3m");
  assert.equal(ctxBad.elements["ctrl-model"].value, "Ensemble (GB + TFT)");
});

test("localStorage v2 invalidation for hogar Naranja/Rojo and isolation of historical checklists", () => {
  const ctx = createSandbox("?canton=EC2401&perfil=hogar");
  ctx.storage.set("alerta_nino_ec_chk_EC2401_hogar_Naranja", JSON.stringify([0, 1]));
  ctx.storage.set("alerta_nino_ec_chk_EC0907_hogar_Rojo", JSON.stringify([0, 1]));

  ctx.setState("EC2401", "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "0 de 5 medidas listas (0%)");

  let boxes = ctx.elements.checklist.querySelectorAll("input[type='checkbox']");
  boxes[0].dispatchChange(true);
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC2401_hogar_Naranja_v2"), "[0]");
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC2401_hogar_Naranja"), "[0,1]");

  // Historical checklist uses isolated key and does not leak into operational state
  ctx.setState("EC0907", "hogar", "event", "1997-98", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "0 de 5 medidas listas (0%)");
  boxes = ctx.elements.checklist.querySelectorAll("input[type='checkbox']");
  boxes[2].dispatchChange(true);
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_hist_1997-98_EC0907_hogar_Rojo_v2"), "[2]");
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC0907_hogar_Rojo_v2"), undefined);

  // Operational Durán Rojo remains 0/5 and saves under _v2
  ctx.setState("EC0907", "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "0 de 5 medidas listas (0%)");
  assert.equal(
    vm.runInNewContext('getStorageKey("EC0907", "agricultura", "Rojo")', ctx.sandbox),
    "alerta_nino_ec_chk_EC0907_agricultura_Rojo",
  );
  assert.equal(
    vm.runInNewContext('getStorageKey("EC0907", "hogar", "Verde")', ctx.sandbox),
    "alerta_nino_ec_chk_EC0907_hogar_Verde",
  );
});

test("downloadCantonPdf builds 2 non-overlapping pages in BOTH operational and historical modes", () => {
  const ctx = createSandbox();

  // Operational checks
  for (const [pcode, canton] of [
    ["EC2401", "Santa Elena"],
    ["EC0907", "Duran"],
  ]) {
    ctx.clearPdfEvents();
    ctx.setState(pcode, "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
    vm.runInNewContext("downloadCantonPdf();", ctx.sandbox);

    assert.equal(ctx.pdfEvents.filter((e) => e.type === "addPage").length, 1);
    assert.ok(ctx.getSavedFile().startsWith("guia_alerta_nino_"));

    const p1Texts = ctx.pdfEvents.filter((e) => e.type === "text" && e.page === 1);
    const p1Tables = ctx.pdfEvents.filter((e) => e.type === "table" && e.page === 1);
    const p2Events = ctx.pdfEvents.filter((e) => (e.type === "text" || e.type === "table") && e.page === 2);

    const discEvt = p1Texts.find((e) => e.text.includes(EXPECTED_DISCLAIMER));
    const inamhiEvt = p1Texts.find((e) => e.text.includes(EXPECTED_INAMHI_URL));
    const kpiTable = p1Tables[0];
    const planEvt = p1Texts.find((e) => e.text.includes("Plan de acción"));
    assert.ok(discEvt && inamhiEvt && kpiTable && planEvt);
    assert.ok(discEvt.y < kpiTable.y && inamhiEvt.y < kpiTable.y && discEvt.y < planEvt.y);

    const kpiStr = JSON.stringify(kpiTable.body);
    assert.ok(kpiStr.includes("Oct 2026") && kpiStr.includes("2026-11-01"), `${canton}: missing operational reference dates`);

    const expectedUrl = getPythonShareUrl({
      pcode,
      perfil: "hogar",
      mode: "operational",
      horizonte: "peak_1_3m",
      modelo: "Ensemble (GB + TFT)",
    });
    const p2Text = p2Events.filter((e) => e.type === "text").map((e) => e.text).join(" ").replace(/\s+/g, "");
    assert.ok(p2Text.includes(expectedUrl), `${canton}: PDF page 2 missing canonical operational URL`);

    const actionItems = p1Texts.filter((e) => e.y > planEvt.y);
    assert.equal(actionItems.length, 5);
    for (let i = 1; i < actionItems.length; i++) {
      assert.ok(actionItems[i].y >= actionItems[i - 1].bottom);
    }
    assert.ok(actionItems[actionItems.length - 1].bottom <= 756);
    assert.ok(Math.max(...p2Events.map((e) => e.bottom || e.y)) <= 756);
  }

  // Historical checks (1997-98)
  ctx.clearPdfEvents();
  ctx.setState("EC0901", "hogar", "event", "1997-98", "Ensemble (GB + TFT)");
  vm.runInNewContext("downloadCantonPdf();", ctx.sandbox);
  assert.equal(ctx.pdfEvents.filter((e) => e.type === "addPage").length, 1);
  assert.equal(ctx.getSavedFile(), "analisis_historico_el_nino_1997-98_guayaquil.pdf");

  const p1All = ctx.pdfEvents
    .filter((e) => e.page === 1 && (e.type === "text" || e.type === "table"))
    .map((e) => (e.type === "text" ? e.text : JSON.stringify(e.body)))
    .join(" ");
  const p2TextHist = ctx.pdfEvents
    .filter((e) => e.page === 2 && e.type === "text")
    .map((e) => e.text)
    .join(" ")
    .replace(/\s+/g, "");

  assert.ok(p1All.includes("Análisis Histórico"));
  assert.ok(p1All.includes("NO ES UN AVISO VIGENTE"));
  assert.ok(p1All.includes("May 1997 – Ago 1998"));
  assert.ok(p1All.includes("+2.37") && p1All.includes("+3.96"));
  assert.ok(!p1All.includes("2.73") && !p1All.includes("5.68"), "Historical PDF must not leak current ENSO");
  assert.ok(!p1All.includes("Dic 2026") && !p1All.includes("Ene 2027"), "Historical PDF must not leak future calendar");

  const expectedHistUrl = getPythonShareUrl({
    pcode: "EC0901",
    perfil: "hogar",
    mode: "event",
    evento: "1997-98",
    modelo: "Ensemble (GB + TFT)",
  });
  assert.ok(p2TextHist.includes(expectedHistUrl), "Historical PDF missing exact scenario URL");
});

test("locality alias search maps Pechiche and Chanduy to Santa Elena (EC2401) with cantonal caveat", () => {
  const ctx = createSandbox();
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctx.sandbox);

  for (const query of ["Pechiche", "chanduy"]) {
    ctx.elements["ctrl-search"].value = query;
    ctx.elements["ctrl-search"].trigger("change");
    assert.equal(vm.runInNewContext("SELECTED_PCODE", ctx.sandbox), "EC2401");
    assert.equal(ctx.elements["locality-alias-banner"].style.display, "block");
    assert.ok(
      ctx.elements["locality-alias-banner"].textContent.toLowerCase().includes("escala cantonal"),
      `${query}: missing cantonal-scale caveat`,
    );
  }

  // Selecting a canton directly clears the alias banner
  ctx.elements["ctrl-search"].value = "Guayaquil";
  ctx.elements["ctrl-search"].trigger("change");
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctx.sandbox), "EC0901");
  assert.equal(ctx.elements["locality-alias-banner"].style.display, "none");
});

test("Action-First v2 panel renders across Guayaquil, Santa Elena, Cuenca, Tena, Orellana without 'sin peligro'", () => {
  const ctx = createSandbox();
  vm.runInNewContext("setupControls(); readUrlState(); renderOfficialVerificationBar();", ctx.sandbox);

  const cases = [
    ["EC0901", "hogar", "preparacion", "auto", "auto"],
    ["EC2401", "agricultura", "evento", "zona_baja", "rural"],
    ["EC0101", "escuela", "preparacion", "ladera", "urbano"],
    ["EC1501", "gad", "recuperacion", "ladera", "rural"],
    ["EC2201", "hogar", "preparacion", "zona_baja", "rural"],
  ];

  for (const [pcode, prof, stage, exp, env] of cases) {
    ctx.setState(pcode, prof, "operational", "peak_1_3m", "Ensemble (GB + TFT)");
    vm.runInNewContext(
      `ACTIVE_STAGE = ${JSON.stringify(stage)}; ACTIVE_EXPOSURE = ${JSON.stringify(exp)}; ACTIVE_ENV = ${JSON.stringify(env)}; renderSelectedCanton();`,
      ctx.sandbox,
    );
    const prioHtml = ctx.elements["priority-actions-list"].innerHTML;
    assert.equal((prioHtml.match(/<li/g) || []).length, 3, `${pcode}: expected 3 priority actions`);
    assert.ok(ctx.elements["list-win-hoy"].innerHTML.includes("<li"));
    assert.ok(ctx.elements["list-win-semana"].innerHTML.includes("<li"));
    assert.ok(ctx.elements["list-win-emergencia"].innerHTML.includes("<li"));
    assert.ok(ctx.elements["what-to-avoid-list"].innerHTML.includes("<li"));
    assert.ok(ctx.elements["warning-signs-list"].innerHTML.includes("<li"));
    assert.ok(ctx.elements["protocol-sources-strip"].innerHTML.includes("2026-12-31"));
    const tplHtml = fs.readFileSync(TEMPLATE_PATH, "utf8");
    assert.ok(
      tplHtml.includes('id="horizon-boundary-pill"') && tplHtml.includes("24–72"),
    );
    assert.ok(
      ctx.elements["official-status-badge"].textContent.includes("Sin información oficial verificada") ||
        ctx.elements["official-status-badge"].innerHTML.includes("Sin información oficial verificada"),
    );

    const allRendered = [
      ctx.elements["sem-title"].textContent,
      ctx.elements["sem-reason"].textContent,
      prioHtml,
      ctx.elements["what-to-avoid-list"].innerHTML,
      ctx.elements["warning-signs-list"].innerHTML,
      ctx.elements["official-verif-copy"] ? ctx.elements["official-verif-copy"].textContent : "",
      vm.runInNewContext("buildShareMessage()", ctx.sandbox),
    ]
      .join(" ")
      .toLowerCase();
    for (const phrase of [...BANNED_PHRASES, "sin peligro", "sin riesgo"]) {
      assert.ok(!allRendered.includes(phrase), `${pcode}/${prof}/${stage}: banned ${phrase}`);
    }

    // copyChecklist copies local checklist + official status + exact URL
    ctx.copiedTexts.length = 0;
    const chkText = vm.runInNewContext("copyChecklist()", ctx.sandbox);
    assert.ok(chkText.includes("ECU 911"));
    assert.ok(chkText.includes("Sin información oficial verificada"));
    assert.ok(chkText.includes(EXPECTED_INAMHI_URL));
  }
});

test("historical mode disables stage switching and frames Action-First panel retrospectively", () => {
  const ctx = createSandbox();
  ctx.setState("EC0901", "hogar", "event", "1997-98", "Ensemble (GB + TFT)");
  vm.runInNewContext("ACTIVE_STAGE = 'evento'; renderSelectedCanton();", ctx.sandbox);

  assert.equal(ctx.elements["stage-hist-note"].style.display, "block");
  assert.ok(ctx.elements["priority-actions-heading"].textContent.toLowerCase().includes("históric"));
  assert.ok(ctx.elements["avoid-heading"].textContent.toLowerCase().includes("históric"));
  assert.ok(ctx.elements["fresh-validity"].textContent.toLowerCase().includes("no vigente"));
  assert.ok(!ctx.sandbox.window.location.search.includes("etapa="));
});

test("freshness strip differentiates observation/generation/official dates and shows stale/missing badges", () => {
  const ctxFresh = createSandbox();
  ctxFresh.setState("EC0901", "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderSelectedCanton();", ctxFresh.sandbox);
  assert.ok(ctxFresh.elements["fresh-obs"].innerHTML.includes("Oct 2026"));
  assert.ok(ctxFresh.elements["fresh-obs"].innerHTML.includes("Nov 2026"));
  assert.ok(ctxFresh.elements["fresh-gen"].innerHTML.includes("2026-12-24"));
  assert.ok(ctxFresh.elements["fresh-official"].innerHTML.includes("Sin información oficial verificada"));
  assert.ok(ctxFresh.elements["fresh-validity"].textContent.includes("Dic 2026"));

  const ctxStale = createSandbox("", { staleFreshness: true });
  ctxStale.setState("EC0901", "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderSelectedCanton();", ctxStale.sandbox);
  assert.ok(ctxStale.elements["fresh-obs"].innerHTML.includes("Datos atrasados"));

  const ctxMissing = createSandbox("", { missingDates: true });
  ctxMissing.setState("EC0901", "hogar", "operational", "peak_1_3m", "Ensemble (GB + TFT)");
  vm.runInNewContext("renderSelectedCanton();", ctxMissing.sandbox);
  assert.ok(ctxMissing.elements["fresh-obs"].innerHTML.includes("Sin datos"));
});

test("Quick Mode (vista=rapida) works without Leaflet/Plotly and matches Python build_share_url()", () => {
  const initSearch =
    "?canton=EC2401&perfil=agricultura&modo=operational&horizonte=peak_1_3m&modelo=Ensemble+%28GB+%2B+TFT%29&etapa=evento&exposicion=zona_baja&entorno=rural&vista=rapida";
  const ctx = createSandbox(initSearch, { noHeavyLibs: true });
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctx.sandbox);

  assert.equal(ctx.sandbox.document.body.classList.contains("quick-mode"), true);
  assert.equal(ctx.elements["btn-quick-mode"].getAttribute("aria-pressed"), "true");
  assert.ok(ctx.elements["chart-comp-fallback"].innerHTML.includes("Riesgo total"));

  const jsUrl = vm.runInNewContext("buildShareUrl()", ctx.sandbox);
  const pyUrl = getPythonShareUrl({
    pcode: "EC2401",
    perfil: "agricultura",
    mode: "operational",
    horizonte: "peak_1_3m",
    modelo: "Ensemble (GB + TFT)",
    etapa: "evento",
    exposicion: "zona_baja",
    entorno: "rural",
    vista: "rapida",
  });
  assert.equal(jsUrl, pyUrl);
});

test("jsPDF generates 2 non-overlapping pages with v2 actions/sources across 4 regions", () => {
  const ctx = createSandbox();
  const cases = [
    ["EC0901", "hogar", "preparacion", "auto", "auto"],
    ["EC2401", "agricultura", "evento", "zona_baja", "rural"],
    ["EC0101", "escuela", "preparacion", "ladera", "urbano"],
    ["EC1501", "gad", "recuperacion", "ladera", "rural"],
    ["EC2201", "hogar", "preparacion", "zona_baja", "rural"],
  ];

  for (const [pcode, prof, stage, exp, env] of cases) {
    ctx.clearPdfEvents();
    ctx.setState(pcode, prof, "operational", "peak_1_3m", "Ensemble (GB + TFT)");
    vm.runInNewContext(
      `ACTIVE_STAGE = ${JSON.stringify(stage)}; ACTIVE_EXPOSURE = ${JSON.stringify(exp)}; ACTIVE_ENV = ${JSON.stringify(env)}; downloadCantonPdf();`,
      ctx.sandbox,
    );
    assert.equal(ctx.pdfEvents.filter((e) => e.type === "addPage").length, 1);

    const p1All = ctx.pdfEvents
      .filter((e) => e.page === 1 && (e.type === "text" || e.type === "table"))
      .map((e) => (e.type === "text" ? e.text : JSON.stringify(e.body)))
      .join(" ");
    const p2Events = ctx.pdfEvents.filter((e) => e.page === 2 && (e.type === "text" || e.type === "table"));
    const p2All = p2Events
      .map((e) => (e.type === "text" ? e.text : JSON.stringify(e.body)))
      .join(" ");
    const p2UrlStream = p2Events
      .filter((e) => e.type === "text")
      .map((e) => e.text)
      .join(" ")
      .replace(/\s+/g, "");

    assert.ok(p1All.includes("Sin información oficial verificada"), `${pcode}: missing official status`);
    assert.ok(p1All.includes("24–72"), `${pcode}: missing temporal boundary`);
    assert.ok(p2All.includes("evitar") || p2All.includes("Evitar"), `${pcode}: missing Qué evitar`);
    assert.ok(p2All.includes("2026-12-31"), `${pcode}: missing verification date`);
    assert.ok(!p1All.toLowerCase().includes("sin peligro") && !p2All.toLowerCase().includes("sin peligro"));
    assert.ok(Math.max(...p2Events.map((e) => e.bottom || e.y)) <= 756, `${pcode}: P2 overflow`);
    const p1Items = ctx.pdfEvents.filter((e) => e.page === 1 && e.type === "text");
    assert.ok(Math.max(...p1Items.map((e) => e.bottom || e.y)) <= 756, `${pcode}: P1 overflow`);

    const expectedUrl = getPythonShareUrl({
      pcode,
      perfil: prof,
      mode: "operational",
      horizonte: "peak_1_3m",
      modelo: "Ensemble (GB + TFT)",
      etapa: stage,
      exposicion: exp,
      entorno: env,
    });
    assert.ok(p2UrlStream.includes(expectedUrl), `${pcode}: PDF missing canonical URL`);
  }
});

test("initMap configures roads view, custom panes, independent cantons layer fallback, and Quick Mode guard", () => {
  const ctx = createSandbox();
  vm.runInNewContext(
    `GEO = {
      type: "FeatureCollection",
      features: [
        { type: "Feature", properties: { pcode: "EC0901", canton: "Guayaquil", provincia: "Guayas", region: "Costa" }, geometry: { type: "Polygon", coordinates: [[[-80,-2],[-79.8,-2],[-79.8,-2.2],[-80,-2.2],[-80,-2]]] } },
        { type: "Feature", properties: { pcode: "EC0907", canton: "Durán", provincia: "Guayas", region: "Costa" }, geometry: { type: "Polygon", coordinates: [[[-79.9,-2.1],[-79.7,-2.1],[-79.7,-2.3],[-79.9,-2.3],[-79.9,-2.1]]] } }
      ]
    };
    setupControls(); readUrlState(); initMap(); refreshAll(false);`,
    ctx.sandbox,
  );

  const st = vm.runInNewContext(
    `({
      base: MAP_BASE,
      layers: { ...MAP_LAYERS },
      roadsPtr: MAP.panes.roadsPane.style.pointerEvents,
      riskZ: MAP.panes.riskPane.style.zIndex,
      cantonsZ: MAP.panes.cantonsPane.style.zIndex,
      roadsZ: MAP.panes.roadsPane.style.zIndex,
      hasVias: MAP.hasLayer(BASE_TILE_LAYERS.vias),
      hasRoadsOverlay: MAP.hasLayer(ROADS_OVERLAY_LAYER),
      hasRisk: Boolean(GEO_LAYER && MAP.hasLayer(GEO_LAYER)),
      hasCantons: Boolean(CANTON_BOUNDARY_LAYER && MAP.hasLayer(CANTON_BOUNDARY_LAYER)),
      cantonInteractiveWithRisk: CANTON_BOUNDARY_LAYER.opts.interactive,
      hasLabels: Boolean(CANTON_LABEL_LAYER && MAP.hasLayer(CANTON_LABEL_LAYER)),
    })`,
    ctx.sandbox,
  );
  assert.equal(st.base, "vias");
  assert.equal(st.roadsPtr, "none");
  assert.equal(st.riskZ, "410");
  assert.equal(st.cantonsZ, "430");
  assert.equal(st.roadsZ, "450");
  assert.equal(st.hasVias, true);
  assert.equal(st.hasRoadsOverlay, true);
  assert.equal(st.hasRisk, true);
  assert.equal(st.hasCantons, true);
  assert.equal(st.cantonInteractiveWithRisk, false);
  assert.equal(st.hasLabels, true);

  // Switch to OSM (disables redundant roads overlay by default) then Satélite (re-enables roads)
  vm.runInNewContext(`setMapBase("osm");`, ctx.sandbox);
  assert.equal(vm.runInNewContext(`MAP.hasLayer(BASE_TILE_LAYERS.osm)`, ctx.sandbox), true);
  assert.equal(vm.runInNewContext(`MAP.hasLayer(ROADS_OVERLAY_LAYER)`, ctx.sandbox), false);
  assert.equal(ctx.elements["btn-map-osm"].getAttribute("aria-pressed"), "true");
  assert.equal(ctx.elements["btn-layer-roads"].getAttribute("aria-pressed"), "false");

  vm.runInNewContext(`setMapBase("satelite");`, ctx.sandbox);
  assert.equal(vm.runInNewContext(`MAP.hasLayer(BASE_TILE_LAYERS.satelite)`, ctx.sandbox), true);
  assert.equal(vm.runInNewContext(`MAP.hasLayer(ROADS_OVERLAY_LAYER)`, ctx.sandbox), true);
  assert.equal(ctx.elements["btn-map-satelite"].getAttribute("aria-pressed"), "true");

  // Toggle Risk OFF -> canton boundary becomes interactive and clicking Durán selects EC0907
  vm.runInNewContext(`toggleMapLayer("risk");`, ctx.sandbox);
  assert.equal(vm.runInNewContext(`GEO_LAYER`, ctx.sandbox), null);
  assert.equal(vm.runInNewContext(`CANTON_BOUNDARY_LAYER.opts.interactive`, ctx.sandbox), true);
  assert.equal(ctx.elements["btn-layer-risk"].getAttribute("aria-pressed"), "false");
  vm.runInNewContext(
    `CANTON_BOUNDARY_LAYER.getLayers().find(l => l.feature.properties.pcode === "EC0907").trigger("click");`,
    ctx.sandbox,
  );
  assert.equal(vm.runInNewContext(`SELECTED_PCODE`, ctx.sandbox), "EC0907");

  // Toggle Cantons OFF -> removes boundary & labels cleanly
  vm.runInNewContext(`toggleMapLayer("cantons");`, ctx.sandbox);
  assert.equal(vm.runInNewContext(`CANTON_BOUNDARY_LAYER`, ctx.sandbox), null);
  assert.equal(vm.runInNewContext(`CANTON_LABEL_LAYER`, ctx.sandbox), null);
  assert.equal(ctx.elements["btn-layer-cantons"].getAttribute("aria-pressed"), "false");

  // Toggle Roads OFF -> removes road overlay cleanly
  vm.runInNewContext(`toggleMapLayer("roads");`, ctx.sandbox);
  assert.equal(vm.runInNewContext(`MAP.hasLayer(ROADS_OVERLAY_LAYER)`, ctx.sandbox), false);

  // Quick Mode guard: does not initialize or add map layers without Leaflet
  const qCtx = createSandbox("?canton=EC0901&vista=rapida", { noHeavyLibs: true });
  vm.runInNewContext(`MAP = null; setupControls(); readUrlState(); initMap(); refreshAll(false);`, qCtx.sandbox);
  assert.equal(vm.runInNewContext(`MAP`, qCtx.sandbox), null);
});

test("cascading region/province/canton filters, auto-zoom on selection/click, and Reset Filters button", () => {
  const ctx = createSandbox();
  vm.runInNewContext(
    `GEO = {
      type: "FeatureCollection",
      features: [
        { type: "Feature", properties: { pcode: "EC0901", canton: "Guayaquil", provincia: "Guayas", region: "Costa" }, geometry: { type: "Polygon", coordinates: [[[-80.1,-2.3],[-79.8,-2.3],[-79.8,-2.0],[-80.1,-2.0],[-80.1,-2.3]]] } },
        { type: "Feature", properties: { pcode: "EC0907", canton: "Durán", provincia: "Guayas", region: "Costa" }, geometry: { type: "Polygon", coordinates: [[[-79.85,-2.25],[-79.7,-2.25],[-79.7,-2.1],[-79.85,-2.1],[-79.85,-2.25]]] } },
        { type: "Feature", properties: { pcode: "EC0101", canton: "Cuenca", provincia: "Azuay", region: "Sierra" }, geometry: { type: "Polygon", coordinates: [[[-79.1,-3.0],[-78.8,-3.0],[-78.8,-2.7],[-79.1,-2.7],[-79.1,-3.0]]] } }
      ]
    };
    setupControls(); readUrlState(); initMap(); refreshAll(false);`,
    ctx.sandbox,
  );

  // 1. Cascading region -> province -> canton
  ctx.elements["ctrl-region"].value = "Sierra";
  ctx.elements["ctrl-region"].trigger("change");
  const sierraProvs = ctx.elements["ctrl-prov"].options.map((o) => o.value);
  assert.ok(sierraProvs.includes("Azuay"));
  assert.ok(!sierraProvs.includes("Guayas"));
  assert.equal(vm.runInNewContext(`MAP.lastFitBounds.fo.maxZoom`, ctx.sandbox), 10);

  // 2. Selecting province zooms in (maxZoom 10) and narrows canton dropdown
  ctx.elements["ctrl-region"].value = "Todas";
  ctx.elements["ctrl-region"].trigger("change");
  ctx.elements["ctrl-prov"].value = "Guayas";
  ctx.elements["ctrl-prov"].trigger("change");
  const guayasCantons = ctx.elements["ctrl-canton"].options.map((o) => o.value);
  assert.ok(guayasCantons.includes("EC0901"));
  assert.ok(guayasCantons.includes("EC0907"));
  assert.ok(!guayasCantons.includes("EC0101"));
  assert.equal(vm.runInNewContext(`MAP.lastFitBounds.fo.maxZoom`, ctx.sandbox), 10);
  assert.ok(vm.runInNewContext(`MAP.lastFitBounds.b.extended >= 1`, ctx.sandbox));

  // 3. Selecting canton zooms tightly (maxZoom 11), updates SELECTED_PCODE, and filters top table
  ctx.elements["ctrl-canton"].value = "EC0907";
  ctx.elements["ctrl-canton"].trigger("change");
  assert.equal(vm.runInNewContext(`SELECTED_PCODE`, ctx.sandbox), "EC0907");
  assert.equal(vm.runInNewContext(`MAP.lastFitBounds.fo.maxZoom`, ctx.sandbox), 11);
  assert.deepEqual(
    vm.runInNewContext(`MAP.lastFitBounds.b.sw`, ctx.sandbox),
    [-2.25, -79.85],
  );
  const topHtml = ctx.elements["top-table-body"].innerHTML;
  assert.ok(topHtml.includes("EC0907"));
  assert.ok(!topHtml.includes("EC0901"));

  // 4. Clicking a canton directly on the map syncs province + canton filters and zooms in
  vm.runInNewContext(
    `GEO_LAYER.getLayers().find(l => l.feature.properties.pcode === "EC0101").trigger("click");`,
    ctx.sandbox,
  );
  assert.equal(vm.runInNewContext(`SELECTED_PCODE`, ctx.sandbox), "EC0101");
  assert.equal(ctx.elements["ctrl-prov"].value, "Azuay");
  assert.equal(ctx.elements["ctrl-canton"].value, "EC0101");
  assert.equal(vm.runInNewContext(`MAP.lastFitBounds.fo.maxZoom`, ctx.sandbox), 11);
  assert.deepEqual(
    vm.runInNewContext(`MAP.lastFitBounds.b.sw`, ctx.sandbox),
    [-3.0, -79.1],
  );

  // 5. Dirty state + Restablecer filtros resets mode/period/model/geo/layers/view
  ctx.elements["ctrl-mode"].value = "event";
  ctx.elements["ctrl-search"].value = "Cuenca";
  vm.runInNewContext(`setMapBase("satelite"); toggleMapLayer("risk");`, ctx.sandbox);
  ctx.elements["btn-reset-filters"].trigger("click");
  assert.equal(ctx.elements["ctrl-mode"].value, "operational");
  assert.equal(ctx.elements["ctrl-period"].value, "peak_1_3m");
  assert.equal(ctx.elements["ctrl-model"].value, "Ensemble (GB + TFT)");
  assert.equal(ctx.elements["ctrl-region"].value, "Todas");
  assert.equal(ctx.elements["ctrl-prov"].value, "Todas");
  assert.equal(ctx.elements["ctrl-canton"].value, "Todos");
  assert.equal(ctx.elements["ctrl-search"].value, "");
  assert.equal(vm.runInNewContext(`MAP_BASE`, ctx.sandbox), "vias");
  assert.deepEqual(
    JSON.parse(vm.runInNewContext(`JSON.stringify(MAP_LAYERS)`, ctx.sandbox)),
    { risk: true, cantons: true, roads: true },
  );
  assert.deepEqual(
    JSON.parse(vm.runInNewContext(`JSON.stringify(MAP.lastView)`, ctx.sandbox)),
    { center: [-1.65, -78.8], zoom: 7 },
  );
});

test("getSearchSuggestions() ranks empty, accented, alias, and no-match queries; combobox keyboard flow works", () => {
  const ctx = createSandbox();
  ctx.elements["ctrl-search"].setAttribute("list", "canton-datalist");
  vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctx.sandbox);

  // Native datalist detached once ARIA 1.2 listbox listeners are active
  assert.equal(ctx.elements["ctrl-search"].getAttribute("list"), null);

  // Empty query returns featured highest-risk cantons descending
  const emptyRes = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions('', 5))", ctx.sandbox));
  assert.ok(emptyRes.length >= 3);
  assert.equal(emptyRes[0].pcode, "EC0907");
  assert.ok(emptyRes[0].risk >= emptyRes[1].risk);

  // Accented and unaccented queries rank Durán identically
  const duranPlain = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions('duran', 5))", ctx.sandbox));
  const duranAcc = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions('Durán', 5))", ctx.sandbox));
  assert.equal(duranPlain[0].pcode, "EC0907");
  assert.equal(duranAcc[0].pcode, "EC0907");

  // Locality alias Pechiche resolves to Santa Elena (EC2401) with cantonal subtitle
  const pechRes = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions('pechiche', 5))", ctx.sandbox));
  assert.equal(pechRes[0].type, "alias");
  assert.equal(pechRes[0].pcode, "EC2401");
  assert.ok(pechRes[0].subtitle.toLowerCase().includes("escala cantonal"));

  // No-match returns empty array
  const noneRes = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions('zzzxnoexist', 5))", ctx.sandbox));
  assert.equal(noneRes.length, 0);

  // Keyboard flow: open empty list, ArrowDown -> ArrowUp wrap
  const searchEl = ctx.elements["ctrl-search"];
  const listEl = ctx.elements["canton-search-results"];
  const clearBtn = ctx.elements["btn-clear-search"];
  const emptyResDefault = JSON.parse(vm.runInNewContext("JSON.stringify(getSearchSuggestions(''))", ctx.sandbox));
  searchEl.trigger("focus");
  assert.equal(searchEl.getAttribute("aria-expanded"), "true");
  assert.equal(listEl.classList.contains("is-open"), true);
  searchEl.trigger("keydown", { key: "ArrowDown" });
  assert.equal(searchEl.getAttribute("aria-activedescendant"), "canton-opt-0");
  searchEl.trigger("keydown", { key: "ArrowUp" });
  assert.equal(searchEl.getAttribute("aria-activedescendant"), `canton-opt-${emptyResDefault.length - 1}`);

  // Type 'pechiche' -> ArrowDown -> Enter selects EC2401 with alias caveat and closes listbox
  searchEl.value = "pechiche";
  searchEl.trigger("input");
  assert.equal(clearBtn.hidden, false);
  assert.equal(listEl.classList.contains("is-open"), true);
  searchEl.trigger("keydown", { key: "ArrowDown" });
  assert.equal(searchEl.getAttribute("aria-activedescendant"), "canton-opt-0");
  const enterRes = searchEl.trigger("keydown", { key: "Enter" });
  assert.equal(enterRes.defaultPrevented, true);
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctx.sandbox), "EC2401");
  assert.equal(ctx.elements["locality-alias-banner"].style.display, "block");
  assert.ok(ctx.elements["locality-alias-banner"].textContent.toLowerCase().includes("escala cantonal"));
  assert.equal(searchEl.getAttribute("aria-expanded"), "false");
  assert.equal(searchEl.getAttribute("aria-activedescendant"), "");
  assert.equal(listEl.classList.contains("is-open"), false);

  // Escape closes open listbox; clear button empties search input and hides itself
  searchEl.value = "duran";
  searchEl.trigger("input");
  assert.equal(listEl.classList.contains("is-open"), true);
  searchEl.trigger("keydown", { key: "Escape" });
  assert.equal(listEl.classList.contains("is-open"), false);
  assert.equal(searchEl.getAttribute("aria-expanded"), "false");
  clearBtn.trigger("click");
  assert.equal(searchEl.value, "");
  assert.equal(clearBtn.hidden, true);
});

test("prefersReducedMotion() switches scroll behavior from smooth to auto", () => {
  for (const [reduce, expectedBehavior] of [
    [false, "smooth"],
    [true, "auto"],
  ]) {
    const ctx = createSandbox("", {
      matchMedia: (q) => ({ matches: reduce && q === "(prefers-reduced-motion: reduce)" }),
    });
    const scrollIntoViewCalls = [];
    let focusedTitle = false;
    ctx.elements["top-table-title"].scrollIntoView = (opts) => scrollIntoViewCalls.push(opts);
    ctx.elements["top-table-title"].focus = () => { focusedTitle = true; };

    const tableBtn = makeMockElement("tbl-btn-guayaquil");
    tableBtn.dataset = { pcode: "EC0901" };
    ctx.sandbox.document.querySelectorAll = (sel) => (sel === "#top-table-body .tbl-canton-btn" ? [tableBtn] : []);

    vm.runInNewContext("setupControls(); readUrlState(); refreshAll(false);", ctx.sandbox);
    assert.equal(vm.runInNewContext("prefersReducedMotion()", ctx.sandbox), reduce);

    // Table canton click uses window.scrollTo with expected behavior
    tableBtn.trigger("click");
    assert.deepEqual(
      JSON.parse(JSON.stringify(ctx.scrollCalls[0])),
      { top: 120, behavior: expectedBehavior },
    );

    // Jump-to-table pill uses scrollIntoView with expected behavior and focuses #top-table-title
    ctx.elements["btn-jump-to-table"].trigger("click");
    assert.deepEqual(
      JSON.parse(JSON.stringify(scrollIntoViewCalls[0])),
      { behavior: expectedBehavior, block: "start" },
    );
    assert.equal(focusedTitle, true);
  }
});

test("ctx-more-details stays closed on default URL and auto-opens for exposicion/entorno overrides", () => {
  const ctxDefault = createSandbox("");
  vm.runInNewContext("setupControls(); readUrlState();", ctxDefault.sandbox);
  assert.equal(ctxDefault.elements["ctx-more-details"].open, undefined);
  assert.equal(ctxDefault.elements["ctx-more-details"].getAttribute("open"), null);
  assert.equal(ctxDefault.elements["ctx-more-state"].textContent, "Auto · Auto");

  const ctxExp = createSandbox("?exposicion=ladera");
  vm.runInNewContext("setupControls(); readUrlState();", ctxExp.sandbox);
  assert.equal(ctxExp.elements["ctx-more-details"].open, true);
  assert.equal(ctxExp.elements["ctx-more-details"].getAttribute("open"), "");
  assert.equal(ctxExp.elements["ctx-more-state"].textContent, "Auto · Ladera");

  const ctxEnv = createSandbox("?entorno=rural");
  vm.runInNewContext("setupControls(); readUrlState();", ctxEnv.sandbox);
  assert.equal(ctxEnv.elements["ctx-more-details"].open, true);
  assert.equal(ctxEnv.elements["ctx-more-details"].getAttribute("open"), "");
  assert.equal(ctxEnv.elements["ctx-more-state"].textContent, "Rural · Auto");
});




