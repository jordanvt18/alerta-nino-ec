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
      "import json; from alerta_nino_ec.pages.build_site import ACTION_PROFILES, EMERGENCY_CONTACTS; print(json.dumps({'action_profiles': ACTION_PROFILES, 'emergency_contacts': EMERGENCY_CONTACTS}, ensure_ascii=False))",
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

function buildSiteFixture({ includeHistoricalEnso = true, includeBacktest = true } = {}) {
  const { action_profiles, emergency_contacts } = loadProfilesFromPython();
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
      origin_date: "2026-11-01",
      latest_enso_date: "2026-10",
      latest_enso_label: "Oct 2026",
      latest_oni: 2.73,
      latest_roni: 2.15,
      latest_nino12: 5.68,
      disclaimer: EXPECTED_DISCLAIMER,
      inamhi_alerts_url: EXPECTED_INAMHI_URL,
    },
    action_profiles,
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
    },
    cantons: {
      EC0901: {
        pcode: "EC0901",
        canton: "Guayaquil",
        prov_pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        population_2022: 2746403,
        elevation_mean_m: 19,
        exposure_score: 84.1,
        density_score: 72.0,
        lowland_score: 94.0,
        canton_wet_ratio: 1.0,
      },
      EC2401: {
        pcode: "EC2401",
        canton: "Santa Elena",
        prov_pcode: "EC24",
        provincia: "Santa Elena",
        region: "Costa",
        population_2022: 186687,
        elevation_mean_m: 87,
        exposure_score: 71.8,
        density_score: 52.0,
        lowland_score: 88.0,
        canton_wet_ratio: 1.0,
      },
      EC0907: {
        pcode: "EC0907",
        canton: "Duran",
        prov_pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        population_2022: 303910,
        elevation_mean_m: 3,
        exposure_score: 88.1,
        density_score: 76.0,
        lowland_score: 98.0,
        canton_wet_ratio: 1.0,
      },
    },
    risk_operational: {
      "Ensemble (GB + TFT)": {
        peak_1_3m: {
          EC0901: [77.7, "Rojo", 72.7, 170.2, 116.1, 316.8, 146.6, "Pico 1–3m"],
          EC2401: [70.8, "Naranja", 69.3, 152.3, 105.0, 297.4, 145.1, "Pico 1–3m"],
          EC0907: [81.4, "Rojo", 76.6, 225.3, 116.1, 419.4, 194.1, "Pico 1–3m"],
        },
        peak_1_6m: {
          EC0901: [79.1, "Rojo", 75.0, 200.0, 120.0, 360.0, 160.0, "Pico 1–6m"],
          EC2401: [72.0, "Naranja", 71.0, 170.0, 110.0, 320.0, 150.0, "Pico 1–6m"],
          EC0907: [82.5, "Rojo", 78.2, 240.0, 122.0, 440.0, 200.0, "Pico 1–6m"],
        },
        "h=3": {
          EC0901: [74.0, "Naranja", 68.0, 145.0, 90.0, 305.0, 160.0, "2027-02"],
          EC2401: [68.0, "Naranja", 64.0, 130.0, 88.0, 280.0, 150.0, "2027-02"],
          EC0907: [78.0, "Rojo", 72.0, 190.0, 95.0, 390.0, 200.0, "2027-02"],
        },
      },
      "Gradient Boosting": {
        peak_1_3m: {
          EC0901: [75.2, "Rojo", 70.0, 160.0, 109.1, 306.6, 146.6, "Pico 1–3m"],
          EC2401: [69.0, "Naranja", 67.0, 140.0, 96.5, 285.1, 145.1, "Pico 1–3m"],
          EC0907: [79.5, "Rojo", 74.0, 210.0, 108.2, 404.1, 194.1, "Pico 1–3m"],
        },
        "h=3": {
          EC0901: [72.0, "Naranja", 65.0, 135.0, 84.0, 295.0, 160.0, "2027-02"],
          EC2401: [66.0, "Naranja", 61.0, 120.0, 80.0, 270.0, 150.0, "2027-02"],
          EC0907: [76.0, "Rojo", 70.0, 180.0, 90.0, 380.0, 200.0, "2027-02"],
        },
      },
      Climatología: {
        peak_1_3m: {
          EC0901: [0.0, "Verde", 0.0, 0.0, 0.0, 146.6, 146.6, "Pico 1–3m"],
          EC2401: [0.0, "Verde", 0.0, 0.0, 0.0, 145.1, 145.1, "Pico 1–3m"],
          EC0907: [0.0, "Verde", 0.0, 0.0, 0.0, 194.1, 194.1, "Pico 1–3m"],
        },
      },
    },
    risk_events: {
      "1997-98": {
        "Ensemble (GB + TFT)": {
          EC0901: [86.3, "Rojo", 83.5, 349.0, 150.0, 581.6, 232.6, "Pico El Niño 1997-98"],
          EC2401: [81.0, "Rojo", 82.6, 313.7, 206.9, 465.3, 151.6, "Pico El Niño 1997-98"],
          EC0907: [86.0, "Rojo", 84.0, 280.0, 144.3, 474.1, 194.1, "Pico El Niño 1997-98"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [98.5, "Rojo", 96.0, 828.1, 340.0, 1060.7, 232.6, "Pico El Niño 1997-98"],
          EC2401: [92.1, "Rojo", 91.0, 636.6, 420.0, 788.2, 151.6, "Pico El Niño 1997-98"],
          EC0907: [96.0, "Rojo", 94.0, 790.0, 320.0, 984.1, 194.1, "Pico El Niño 1997-98"],
        },
        "Gradient Boosting": {
          EC0901: [84.0, "Rojo", 81.0, 330.0, 141.9, 562.6, 232.6, "Pico El Niño 1997-98"],
          EC2401: [79.0, "Rojo", 79.0, 290.0, 191.3, 441.6, 151.6, "Pico El Niño 1997-98"],
          EC0907: [83.5, "Rojo", 81.5, 260.0, 134.0, 454.1, 194.1, "Pico El Niño 1997-98"],
        },
      },
      "2015-16": {
        "Ensemble (GB + TFT)": {
          EC0901: [66.8, "Naranja", 59.5, 118.2, 80.6, 264.8, 146.6, "Pico El Niño 2015-16"],
          EC2401: [60.6, "Naranja", 56.6, 107.4, 74.0, 252.5, 145.1, "Pico El Niño 2015-16"],
          EC0907: [69.0, "Naranja", 62.0, 130.0, 67.0, 324.1, 194.1, "Pico El Niño 2015-16"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [60.9, "Naranja", 53.0, 83.6, 57.0, 230.2, 146.6, "Pico El Niño 2015-16"],
          EC2401: [42.0, "Amarillo", 34.0, 24.0, 16.5, 169.1, 145.1, "Pico El Niño 2015-16"],
          EC0907: [63.0, "Naranja", 56.0, 90.0, 46.4, 284.1, 194.1, "Pico El Niño 2015-16"],
        },
      },
      "2023-24": {
        "Ensemble (GB + TFT)": {
          EC0901: [77.4, "Rojo", 72.3, 115.8, 254.5, 161.3, 45.5, "Pico El Niño 2023-24"],
          EC2401: [45.1, "Amarillo", 38.1, 84.1, 55.5, 235.7, 151.6, "Pico El Niño 2023-24"],
          EC0907: [79.0, "Rojo", 74.0, 140.0, 220.0, 203.6, 63.6, "Pico El Niño 2023-24"],
        },
        "Observado (CHIRPS v2)": {
          EC0901: [95.8, "Rojo", 92.0, 554.3, 310.0, 733.1, 178.8, "Pico El Niño 2023-24"],
          EC2401: [78.0, "Rojo", 75.0, 302.8, 199.7, 454.4, 151.6, "Pico El Niño 2023-24"],
          EC0907: [96.5, "Rojo", 93.0, 580.0, 300.0, 774.1, 194.1, "Pico El Niño 2023-24"],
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
  let _innerHTML = "";
  const el = {
    id,
    value: initialValue,
    textContent: "",
    options: [],
    style: { display: "" },
    dataset: {},
    checked: false,
    children: [],
    className: "",
    classList: {
      toggle() {},
      add() {},
      remove() {},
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
    trigger(type) {
      (listeners[type] || []).forEach((fn) => fn({ target: el }));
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
    "ctrl-search": makeMockElement("ctrl-search", ""),
    "canton-datalist": makeMockElement("canton-datalist", ""),
    "btn-copy": makeMockElement("btn-copy", "📋 Copiar resumen"),
    "btn-copy-link": makeMockElement("btn-copy-link", "🔗 Copiar enlace"),
    "btn-pdf": makeMockElement("btn-pdf", "📄 Descargar Guía PDF"),
    "btn-wa": makeMockElement("btn-wa", ""),
    "btn-gps": makeMockElement("btn-gps", ""),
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
    encodeURIComponent,
    decodeURIComponent,
    setTimeout: () => 0,
    document: {
      createElement: (tag) => makeMockElement(tag),
      getElementById(id) {
        return elements[id] || makeMockElement(id);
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
      scrollTo() {},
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
    L: {
      geoJSON() {
        return { addTo() { return this; } };
      },
    },
    Plotly: { newPlot() {} },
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
