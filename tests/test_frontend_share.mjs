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

function buildSiteFixture() {
  const { action_profiles, emergency_contacts } = loadProfilesFromPython();
  return {
    meta: {
      pages_url: "https://jordanvt18.github.io/alerta-nino-ec/",
      schedule_label: "Lunes y Jueves · 07:00 hora Ecuador (12:00 UTC)",
      generated_at_utc: "2026-12-24 03:16 UTC",
      origin_date: "2026-11-01",
      latest_oni: 2.73,
      latest_roni: 2.15,
      latest_nino12: 5.68,
      disclaimer: EXPECTED_DISCLAIMER,
      inamhi_alerts_url: EXPECTED_INAMHI_URL,
    },
    action_profiles,
    emergency_contacts,
    provinces: {
      EC24: {
        pcode: "EC24",
        provincia: "Santa Elena",
        region: "Costa",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [25, 145, 200, 210, 110, 30],
        fc_ens: [40, 152, 190, 180, 90, 20],
      },
      EC09: {
        pcode: "EC09",
        provincia: "Guayas",
        region: "Costa",
        fc_dates: ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"],
        fc_labels: ["Dic 2026", "Ene 2027", "Feb 2027", "Mar 2027", "Abr 2027", "May 2027"],
        fc_clim: [30, 194, 240, 260, 150, 45],
        fc_ens: [55, 225, 260, 250, 130, 30],
      },
    },
    cantons: {
      EC2401: {
        pcode: "EC2401",
        canton: "Santa Elena",
        prov_pcode: "EC24",
        provincia: "Santa Elena",
        region: "Costa",
        population_2022: 186687,
        elevation_mean_m: 87,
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
        canton_wet_ratio: 1.0,
      },
    },
    risk_operational: {
      "Ensemble (GB + TFT)": {
        peak_1_3m: {
          EC2401: [70.8, "Naranja", 69.3, 152.3, 105.0, 297.4, 145.1, "Pico 1–3m"],
          EC0907: [81.4, "Rojo", 76.6, 225.3, 116.1, 419.4, 194.1, "Pico 1–3m"],
        },
      },
    },
    risk_events: {
      "1997-98": {
        "Ensemble (GB + TFT)": {
          EC2401: [68.2, "Naranja", 66.0, 140.0, 96.5, 285.1, 145.1, "El Niño 1997-98"],
          EC0907: [86.0, "Rojo", 84.0, 280.0, 144.3, 474.1, 194.1, "El Niño 1997-98"],
        },
      },
    },
  };
}

function makeMockElement(id, initialValue = "") {
  const listeners = {};
  const el = {
    id,
    value: initialValue,
    textContent: "",
    innerHTML: "",
    style: {},
    dataset: {},
    checked: false,
    children: [],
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

function createSandbox(initialSearch = "") {
  const elements = {
    "ctrl-mode": makeMockElement("ctrl-mode", "operational"),
    "ctrl-model": makeMockElement("ctrl-model", "Ensemble (GB + TFT)"),
    "ctrl-period": makeMockElement("ctrl-period", "peak_1_3m"),
    "btn-copy": makeMockElement("btn-copy", "📋 Copiar resumen"),
    checklist: makeMockElement("checklist", ""),
    "progress-bar": makeMockElement("progress-bar", ""),
    "progress-lbl": makeMockElement("progress-lbl", ""),
  };

  // Enhance checklist to parse generated checkboxes once per innerHTML render so listeners attach to the same instances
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
    pathname: "/alerta-nino-ec/",
    search: initialSearch,
  };

  const sandbox = {
    console,
    URL,
    URLSearchParams,
    Math,
    Number,
    String,
    Array,
    Object,
    Set,
    JSON,
    encodeURIComponent,
    decodeURIComponent,
    setTimeout: (fn) => {
      // Do not keep event loop open
      return 0;
    },
    document: {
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
    L: {},
    Plotly: { newPlot() {} },
  };

  const html = fs.readFileSync(TEMPLATE_PATH, "utf8");
  const match = html.match(/<script>([\s\S]*?)<\/script>\s*<\/body>/);
  assert.ok(match, "Inline <script> not found in template.html");
  const scriptSrc = match[1].replace(/\ninit\(\);\s*$/, "\n");
  vm.runInNewContext(scriptSrc, sandbox, { filename: "template_inline.js" });

  const fixture = buildSiteFixture();
  vm.runInNewContext("SITE = __FIXTURE__;", Object.assign(sandbox, { __FIXTURE__: fixture }));

  return {
    sandbox,
    elements,
    storage,
    openedUrls,
    copiedTexts,
    pdfEvents,
    getSavedFile: () => savedFile,
    setState(pcode, profile, mode = "operational", period = "peak_1_3m") {
      elements["ctrl-mode"].value = mode;
      elements["ctrl-period"].value = period;
      elements["ctrl-model"].value = "Ensemble (GB + TFT)";
      vm.runInNewContext(`SELECTED_PCODE = ${JSON.stringify(pcode)}; ACTIVE_PROFILE = ${JSON.stringify(profile)};`, sandbox);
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
    ctx.setState(pcode, "hogar", "operational", "peak_1_3m");
    const msg = vm.runInNewContext("buildShareMessage()", ctx.sandbox);

    const discIdx = msg.indexOf(EXPECTED_DISCLAIMER);
    const inamhiIdx = msg.indexOf(EXPECTED_INAMHI_URL);
    const adviceIdx = msg.indexOf("Medidas preventivas");
    const urlStr = `https://jordanvt18.github.io/alerta-nino-ec/?canton=${pcode}&perfil=hogar`;

    assert.ok(discIdx >= 0, `${canton}: missing disclaimer`);
    assert.ok(inamhiIdx >= 0, `${canton}: missing INAMHI alerts URL`);
    assert.ok(adviceIdx > discIdx && adviceIdx > inamhiIdx, `${canton}: advice must follow disclaimer and INAMHI`);
    assert.ok(msg.includes(canton), `${canton}: missing canton name`);
    assert.ok(msg.includes(tier), `${canton}: missing tier`);
    assert.ok(msg.includes("Pico próximos 3 meses"), `${canton}: missing horizon`);
    assert.ok(msg.includes("ECU 911"), `${canton}: missing ECU 911`);
    assert.ok(msg.includes(urlStr), `${canton}: missing personalized URL`);

    // Check URL parses cleanly
    const parsed = new URL(urlStr);
    assert.equal(parsed.searchParams.get("canton"), pcode);
    assert.equal(parsed.searchParams.get("perfil"), "hogar");

    const lower = msg.toLowerCase();
    for (const phrase of BANNED_PHRASES) {
      assert.ok(!lower.includes(phrase), `${canton}: contains banned phrase ${phrase}`);
    }

    // shareWhatsApp and copySummary use identical message without real network sends
    ctx.openedUrls.length = 0;
    ctx.copiedTexts.length = 0;
    vm.runInNewContext("shareWhatsApp(); copySummary();", ctx.sandbox);
    assert.equal(ctx.openedUrls.length, 1);
    const waUrl = new URL(ctx.openedUrls[0]);
    assert.equal(waUrl.hostname, "wa.me");
    assert.equal(waUrl.searchParams.get("text"), msg);
    assert.equal(ctx.copiedTexts.length, 1);
    assert.equal(ctx.copiedTexts[0], msg);
  }
});

test("buildShareMessage distinguishes historical scenario from operational forecast", () => {
  const ctx = createSandbox();
  ctx.setState("EC0907", "hogar", "event", "1997-98");
  const msg = vm.runInNewContext("buildShareMessage()", ctx.sandbox);

  assert.ok(msg.includes("ESCENARIO HISTÓRICO"), "Must label historical scenario explicitly");
  assert.ok(msg.includes("1997-98"), "Must include historical event");
  assert.ok(!msg.includes("Se esperan"), "Historical scenario must not use future operational wording");
  assert.ok(msg.includes("no corresponde a una alerta actual"), "Must clarify not current alert");
  assert.ok(msg.indexOf(EXPECTED_DISCLAIMER) < msg.indexOf("Medidas preventivas"));
  assert.ok(msg.indexOf(EXPECTED_INAMHI_URL) < msg.indexOf("Medidas preventivas"));
});

test("URL round-trip and localStorage v2 invalidation for hogar Naranja/Rojo", () => {
  const ctx = createSandbox("?canton=EC2401&perfil=hogar");
  vm.runInNewContext("readUrlState();", ctx.sandbox);
  assert.equal(vm.runInNewContext("SELECTED_PCODE", ctx.sandbox), "EC2401");
  assert.equal(vm.runInNewContext("ACTIVE_PROFILE", ctx.sandbox), "hogar");

  // Legacy keys pre-populated with [0, 1] must be ignored for hogar Naranja & Rojo
  ctx.storage.set("alerta_nino_ec_chk_EC2401_hogar_Naranja", JSON.stringify([0, 1]));
  ctx.storage.set("alerta_nino_ec_chk_EC0907_hogar_Rojo", JSON.stringify([0, 1]));

  ctx.setState("EC2401", "hogar");
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "0 de 5 medidas listas (0%)");

  // Check persistence under new _v2 key
  let boxes = ctx.elements.checklist.querySelectorAll("input[type='checkbox']");
  boxes[0].dispatchChange(true);
  assert.equal(ctx.elements["progress-lbl"].textContent, "1 de 5 medidas listas (20%)");
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC2401_hogar_Naranja_v2"), "[0]");
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC2401_hogar_Naranja"), "[0,1]");

  // Re-render preserves new checked state
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "1 de 5 medidas listas (20%)");

  // Durán Rojo also ignores legacy key and uses _v2
  ctx.setState("EC0907", "hogar");
  vm.runInNewContext("renderChecklist();", ctx.sandbox);
  assert.equal(ctx.elements["progress-lbl"].textContent, "0 de 5 medidas listas (0%)");
  boxes = ctx.elements.checklist.querySelectorAll("input[type='checkbox']");
  boxes[2].dispatchChange(true);
  assert.equal(ctx.storage.get("alerta_nino_ec_chk_EC0907_hogar_Rojo_v2"), "[2]");

  // Non-hogar profiles retain unversioned storage keys
  assert.equal(
    vm.runInNewContext('getStorageKey("EC0907", "agricultura", "Rojo")', ctx.sandbox),
    "alerta_nino_ec_chk_EC0907_agricultura_Rojo",
  );
  assert.equal(
    vm.runInNewContext('getStorageKey("EC0907", "hogar", "Verde")', ctx.sandbox),
    "alerta_nino_ec_chk_EC0907_hogar_Verde",
  );

  // syncUrlState updates URL search params cleanly
  ctx.setState("EC0907", "agricultura");
  vm.runInNewContext("syncUrlState();", ctx.sandbox);
  const updatedUrl = new URL(
    ctx.sandbox.window.location.pathname + ctx.sandbox.window.location.search,
    "https://jordanvt18.github.io",
  );
  assert.equal(updatedUrl.searchParams.get("canton"), "EC0907");
  assert.equal(updatedUrl.searchParams.get("perfil"), "agricultura");
});

test("downloadCantonPdf builds 2 non-overlapping pages with disclaimer & INAMHI before KPIs/actions", () => {
  const ctx = createSandbox();

  for (const [pcode, canton] of [
    ["EC2401", "Santa Elena"],
    ["EC0907", "Duran"],
  ]) {
    ctx.clearPdfEvents();
    ctx.setState(pcode, "hogar", "operational", "peak_1_3m");
    vm.runInNewContext("downloadCantonPdf();", ctx.sandbox);

    const addPages = ctx.pdfEvents.filter((e) => e.type === "addPage");
    assert.equal(addPages.length, 1, `${canton}: expected exactly 2 pages`);

    const p1Texts = ctx.pdfEvents.filter((e) => e.type === "text" && e.page === 1);
    const p1Tables = ctx.pdfEvents.filter((e) => e.type === "table" && e.page === 1);
    const p2Events = ctx.pdfEvents.filter((e) => (e.type === "text" || e.type === "table") && e.page === 2);

    const discEvt = p1Texts.find((e) => e.text.includes(EXPECTED_DISCLAIMER));
    const inamhiEvt = p1Texts.find((e) => e.text.includes(EXPECTED_INAMHI_URL));
    const kpiTable = p1Tables[0];
    const planEvt = p1Texts.find((e) => e.text.includes("Plan de acción"));

    assert.ok(discEvt, `${canton}: missing disclaimer on page 1`);
    assert.ok(inamhiEvt, `${canton}: missing INAMHI alerts URL on page 1`);
    assert.ok(kpiTable && discEvt.y < kpiTable.y && inamhiEvt.y < kpiTable.y, `${canton}: disclaimer/INAMHI must precede KPI table`);
    assert.ok(planEvt && discEvt.y < planEvt.y, `${canton}: disclaimer must precede actions`);

    // Check checklist items fit inside page 1 (<= 756 pt) without overlapping each other
    const actionItems = p1Texts.filter((e) => e.y > planEvt.y);
    assert.equal(actionItems.length, 5, `${canton}: expected all 5 hogar items`);
    for (let i = 1; i < actionItems.length; i++) {
      assert.ok(
        actionItems[i].y >= actionItems[i - 1].bottom,
        `${canton}: action item overlap (${actionItems[i].y} < ${actionItems[i - 1].bottom})`,
      );
    }
    assert.ok(
      actionItems[actionItems.length - 1].bottom <= 756,
      `${canton}: page 1 overflow (${actionItems[actionItems.length - 1].bottom} > 756)`,
    );

    const p2LastBottom = Math.max(...p2Events.map((e) => e.bottom || e.y));
    assert.ok(p2LastBottom <= 756, `${canton}: page 2 overflow (${p2LastBottom} > 756)`);
  }
});
