#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const ROOT = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'website', 'index.html'), 'utf8');
const workerSrc = fs.readFileSync(path.join(ROOT, 'worker.js'), 'utf8');

// Extract main application <script> block (contains parseSABankText & GLOBAL_REGION_CONFIGS)
const scriptMatches = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
const mainScriptMatch = scriptMatches.find(m => m[1].includes('const GLOBAL_REGION_CONFIGS') && m[1].includes('function parseSABankText'));
assert(mainScriptMatch, 'Could not locate main inline <script> in website/index.html');
const mainScript = mainScriptMatch[1];

// Build stateful minimal browser sandbox for running the exact real inline script
function makeMockElement(id) {
  return {
    id,
    value: '',
    innerHTML: '',
    textContent: '',
    innerText: '',
    checked: true,
    disabled: false,
    files: null,
    selectedIndex: 0,
    options: [],
    style: { display: '' },
    dataset: {},
    classList: {
      _set: new Set(),
      add(...xs) { xs.forEach(x => this._set.add(x)); },
      remove(...xs) { xs.forEach(x => this._set.delete(x)); },
      contains(x) { return this._set.has(x); },
      toggle(x, f) { if (f === undefined) { if (this._set.has(x)) this._set.delete(x); else this._set.add(x); } else if (f) this._set.add(x); else this._set.delete(x); }
    },
    attributes: {},
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] || null; },
    addEventListener() {},
    removeEventListener() {},
    appendChild() {},
    remove() {},
    focus() {},
    select() {},
    click() {},
    scrollIntoView() {},
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; }
  };
}

const domMap = Object.create(null);
function getEl(id) {
  if (!domMap[id]) domMap[id] = makeMockElement(id);
  return domMap[id];
}

const lsStore = Object.create(null);
const downloads = [];
const toasts = [];

const sandbox = {
  console,
  Math, Number, String, Boolean, Array, Object, Set, Map, RegExp, Date, JSON, Error,
  parseInt, parseFloat, isNaN, isFinite, encodeURIComponent, decodeURIComponent,
  atob: s => Buffer.from(s, 'base64').toString('binary'),
  btoa: s => Buffer.from(s, 'binary').toString('base64'),
  setTimeout: () => 1,
  clearTimeout: () => {},
  Blob: class MockBlob {
    constructor(parts, opts) { this.parts = parts; this.type = (opts && opts.type) || ''; }
  },
  URL: {
    createObjectURL: () => 'blob:mock',
    revokeObjectURL: () => {}
  },
  localStorage: {
    getItem: k => (Object.prototype.hasOwnProperty.call(lsStore, k) ? lsStore[k] : null),
    setItem: (k, v) => { lsStore[k] = String(v); },
    removeItem: k => { delete lsStore[k]; }
  },
  navigator: {
    userAgent: 'NodeAuditHarness/1.0',
    language: 'en-US',
    onLine: true,
    clipboard: { writeText: async () => {} }
  },
  location: { href: 'https://taxcleanza.com/', hostname: 'taxcleanza.com', pathname: '/', search: '', hash: '' },
  document: {
    documentElement: makeMockElement('html'),
    head: makeMockElement('head'),
    body: makeMockElement('body'),
    getElementById: getEl,
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: tag => makeMockElement(tag),
    addEventListener: () => {}
  },
  fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
  matchMedia: () => ({ matches: false, addEventListener: () => {} })
};
sandbox.window = sandbox;
sandbox.window.location = sandbox.location;
sandbox.window.scrollTo = () => {};
sandbox.window.addEventListener = () => {};
sandbox.window.open = () => ({ document: { write: () => {}, close: () => {} }, focus: () => {}, print: () => {} });

vm.createContext(sandbox);
// Also expose lexical const/let bindings onto globalThis at end of script
const exposeTail = `
;globalThis.__EXPORTS__ = {
  appState,
  GLOBAL_REGION_CONFIGS,
  TOP_30_EXTRA_SPECS,
  EXTRA_REGION_UNITS_PER_USD,
  ZERO_DECIMAL_CURRENCIES,
  CA_PROVINCE_RATES,
  SAMPLE_BATCHES,
  VENDOR_SARS_VAT_REG_NO,
  getEffectiveTaxRate,
  getRegionalTaxAcronym,
  getActiveRegionConfig,
  parseSABankText,
  autoClassifyRow,
  computeRowTaxAmount,
  computeSarsIncomeTaxMetrics,
  renderLiveVat201Boxes,
  renderLiveInvoicePreview,
  emailReceiptCopy,
  exportDATEVBuchungsstapelCSV,
  exportFreeAgentCSV,
  exportMYOBCSV,
  exportQBOWebConnectFile,
  exportOFXBankFeed,
  exportContpaqiCSV,
  exportFreeeJapanCSV,
  toggleVatRegistered,
  setCaProvince,
  getAllCategories
};
`;
vm.runInContext(mainScript + exposeTail, sandbox);

// Override downloadBlob & showToast inside sandbox to capture outputs
vm.runInContext(`
  downloadBlob = function(content, filename, mime) {
    globalThis.__CAPTURED_DOWNLOADS__.push({ content, filename, mime });
  };
  showToast = function(msg) {
    globalThis.__CAPTURED_TOASTS__.push(String(msg || ''));
  };
`, sandbox);
sandbox.__CAPTURED_DOWNLOADS__ = downloads;
sandbox.__CAPTURED_TOASTS__ = toasts;

const E = sandbox.__EXPORTS__;

let passed = 0;
let failed = 0;
function check(name, fn) {
  try {
    fn();
    passed++;
  } catch (err) {
    failed++;
    console.error(`[FAIL] ${name}: ${err.message}`);
  }
}

const ALL_34 = [
  'ZA', 'US', 'GB', 'AU', 'CA', 'EU',
  'BR', 'MX', 'AR', 'CO', 'CL',
  'DE', 'FR', 'NL', 'ES', 'IT', 'CH', 'SE', 'PL', 'NO', 'DK', 'IE', 'PT',
  'NZ', 'IN', 'JP', 'SG', 'HK', 'KR', 'MY', 'AE', 'SA', 'NG', 'KE'
];

// ---------------------------------------------------------------------------
// 1. All 34 regions exist & decoupled CL/DK/PT/KE match frontend + worker.js
// ---------------------------------------------------------------------------
check('All 34 regions present in GLOBAL_REGION_CONFIGS', () => {
  for (const code of ALL_34) {
    assert(E.GLOBAL_REGION_CONFIGS[code], `Missing region ${code}`);
  }
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.CL.currency, 'CLP');
  assert(Math.abs(E.GLOBAL_REGION_CONFIGS.CL.taxRate - 19 / 119) < 1e-6);
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.DK.currency, 'DKK');
  assert(Math.abs(E.GLOBAL_REGION_CONFIGS.DK.taxRate - 25 / 125) < 1e-6);
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.PT.currency, 'EUR');
  assert(Math.abs(E.GLOBAL_REGION_CONFIGS.PT.taxRate - 23 / 123) < 1e-6);
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.KE.currency, 'KES');
  assert(Math.abs(E.GLOBAL_REGION_CONFIGS.KE.taxRate - 16 / 116) < 1e-6);
  assert(E.ZERO_DECIMAL_CURRENCIES.has('CLP'));
  assert(E.ZERO_DECIMAL_CURRENCIES.has('JPY'));
  assert(E.ZERO_DECIMAL_CURRENCIES.has('KRW'));
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.BR.taxRate, 0);
  assert.strictEqual(E.GLOBAL_REGION_CONFIGS.EU.prices.single, 3.00);
  assert(E.GLOBAL_REGION_CONFIGS.AR.taxLabel.includes('ARCA'));
  assert(E.GLOBAL_REGION_CONFIGS.MY.countryName === 'Malaysia');
  assert(E.GLOBAL_REGION_CONFIGS.MY.workingPaperNote.includes('Malaysia') && !E.GLOBAL_REGION_CONFIGS.MY.workingPaperNote.includes('Indonesia'));
});

check('worker.js parity for 34 regions, CLP, ARCA, /download 301 & /api/version', () => {
  for (const code of ALL_34) {
    assert(new RegExp(`\\b${code}:\\s*Object\\.freeze\\(`).test(workerSrc), `Missing ${code} in worker SERVER_PRICING_MATRIX`);
  }
  assert(/CL:\s*"CL"/.test(workerSrc), 'DIRECT_TOP30_MAP missing CL -> CL');
  assert(/DK:\s*"DK"/.test(workerSrc), 'DIRECT_TOP30_MAP missing DK -> DK');
  assert(/PT:\s*"PT"/.test(workerSrc), 'DIRECT_TOP30_MAP missing PT -> PT');
  assert(/KE:\s*"KE"/.test(workerSrc), 'DIRECT_TOP30_MAP missing KE -> KE');
  assert(/SSR_ZERO_DECIMALS = new Set\(\[.*"CLP"/.test(workerSrc), 'SSR_ZERO_DECIMALS missing CLP');
  assert(/Response\.redirect\("https:\/\/taxcleanza\.com\/",\s*301\)/.test(workerSrc), 'Missing 301 redirect for /download*');
  assert(/web_app_url:\s*"https:\/\/taxcleanza\.com\/"/.test(workerSrc), 'Missing web_app_url in /api/version');
  assert(!/TaxCleanInstaller\.exe.*serveR2ObjectWithRange/.test(workerSrc), 'Legacy R2 exe server still active');
});

check('getAllCategories works cleanly across ZA, US, CA, MX without ReferenceError', () => {
  for (const reg of ['ZA', 'US', 'CA', 'MX', 'DE']) {
    E.appState.region = reg;
    const cats = E.getAllCategories();
    assert(Array.isArray(cats) && cats.length >= 20, `getAllCategories failed for ${reg}`);
  }
  E.appState.region = 'ZA';
});

// ---------------------------------------------------------------------------
// 2. Statutory box codes & VAT math across ALL 34 countries
// ---------------------------------------------------------------------------
const EXPECTED_BOX_TOKENS = {
  ZA: ['Box 1', 'Box 4', 'Box 15', 'Box 20'],
  US: ['Schedule C Line 1', 'Line 24b', '1099-NEC', 'Schedule C Line 31'],
  GB: ['HMRC Box 1', 'HMRC Box 4', 'HMRC Box 6', 'HMRC Box 7', 'HMRC Box 5'],
  AU: ['ATO BAS G1', 'Box 1A', 'Box 1B', 'ATO BAS G11'],
  CA: ['CRA GST34 Line 101', 'Line 105', 'Line 108', 'Line 109'],
  EU: ['Art. 196 Intra-EU B2B Reverse-Charge Purchases', 'Net EU VAT Payable'],
  BR: ['Receita Bruta', 'Monofásicos', 'Fluxo de Caixa Operacional Líquido'],
  MX: ['SAT IVA', 'CFDI 4.0', 'IVA Acreditable'],
  AR: ['ARCA (ex AFIP)', 'Factura A', 'Ley 25.413'],
  CO: ['DIAN Formulario 300', 'GMF 4x1000'],
  CL: ['SII Formulario 29', 'DTE Factura Electrónica'],
  DE: ['UStVA Kz. 81', 'UStVA Kz. 66', 'UStVA Kz. 83'],
  FR: ['CA3 Ligne A1', 'CA3 Ligne 20', 'CA3 Ligne 28'],
  NL: ['Rubriek 1a', 'Rubriek 5b', 'Rubriek 5c'],
  ES: ['Modelo 303 Casilla 07', 'Casilla 29', 'Casilla 46'],
  IT: ['LIPE Quadro VP2', 'VP5', 'VP6'],
  CH: ['ESTV Ziff. 200', 'Ziff. 400', 'Ziff. 500'],
  SE: ['Ruta 05', 'Ruta 48', 'Ruta 49'],
  PL: ['JPK_V7M P_19', 'P_43', 'P_51'],
  NO: ['SAF-T MVA-Kode 3', 'MVA-Kode 1'],
  DK: ['Skattestyrelsen', 'Salgsmoms', 'Købsmoms'],
  IE: ['ROS VAT3 Box T1', 'Box T2', 'Box T3'],
  PT: ['Declaração IVA Campos 3/4', 'Campos 20–24', 'Campo 93'],
  NZ: ['IRD GST101A Box 5', 'Box 8', 'Box 12', 'Box 15'],
  IN: ['GSTR-3B Table 3.1(a)', 'GSTR-2B', 'Table 6.1'],
  JP: ['課税売上高', 'インボイス'],
  SG: ['IRAS GST F5 Box 1', 'Box 6', 'Box 7', 'Box 8'],
  HK: ['IRD BIR51 / BIR52', 'Sec 16(1) IRO', 'Sec 17 IRO'],
  KR: ['과세표준 매출액', '매입세액'],
  MY: ['SST-02', 'RM 0.00', 'Box 14'],
  AE: ['FTA VAT 201 Box 1a', 'Box 12', 'Box 13', 'Box 14'],
  SA: ['ZATCA Box 1', 'Box 6', 'Box 7', 'Box 13'],
  NG: ['NRS / FIRS Form 002', 'NTA 2025'],
  KE: ['KRA VAT3', 'eTIMS']
};

for (const code of ALL_34) {
  check(`Statutory boxes & math (${code})`, () => {
    E.appState.region = code;
    E.appState.isVatRegistered = true;
    E.appState.isPro = true;
    E.appState.caProvince = 'ON';
    E.appState.currentBatch = {
      bank: `${code} Test Bank`,
      pages: 2,
      requiresPro: false,
      opening: 10000,
      closing: 11265,
      rows: [
        { date: '2026-10-03', ref: 'INV1', desc: 'CLIENT INVOICE 1001', cat: 'Sales & Client Receipts', code: '1000/000', amount: 2300.55, vatType: 'Standard' },
        { date: '2026-10-05', ref: 'SUP1', desc: 'AMAZON WEB SERVICES CLOUD', cat: 'Software & Subscriptions', code: '4650/000', amount: -480.25, vatType: code === 'EU' ? 'Zero-Rated' : 'Standard', isReverseCharge: code === 'EU' },
        { date: '2026-10-06', ref: 'SUP2', desc: 'LOCAL OFFICE SUPPLIES', cat: 'Office Supplies & Couriers', code: '4600/000', amount: -345.00, vatType: 'Standard' },
        { date: '2026-10-08', ref: 'EXP1', desc: 'ZERO EXPORT OR FOOD ITEM', cat: 'Supplier & Stock Purchases', code: '3100/000', amount: -100.00, vatType: 'Zero-Rated' },
        { date: '2026-10-09', ref: 'TRF1', desc: 'INTERNAL SAVINGS SWEEP', cat: 'Transfers, Drawings & Loans', code: '8000/000', amount: -110.30, vatType: 'Exempt' }
      ]
    };
    E.renderLiveVat201Boxes();
    const out = getEl('vat201BoxesGrid').innerHTML;
    assert(out.length > 100, `Empty VAT box output for ${code}`);
    assert(!/\bNaN\b|\bundefined\b/.test(out), `NaN or undefined leaked in ${code} boxes: ${out}`);
    for (const tok of EXPECTED_BOX_TOKENS[code]) {
      assert(out.includes(tok), `Missing token "${tok}" in ${code} statutory box HTML`);
    }
  });
}

check('GB HMRC Box 6/7 whole-pound Math.floor truncation & Box 5 positive reclaim', () => {
  E.appState.region = 'GB';
  E.appState.isVatRegistered = true;
  E.appState.isPro = true;
  E.appState.currentBatch = {
    bank: 'Barclays UK', pages: 1, requiresPro: false, opening: 0, closing: 0,
    rows: [
      { date: '2026-10-02', ref: '1', desc: 'UK CONSULTING SALE', cat: 'Sales & Client Receipts', code: '1000', amount: 1200.90, vatType: 'Standard' }, // net 1000.75, vat 200.15
      { date: '2026-10-04', ref: '2', desc: 'UK EQUIPMENT PURCHASE', cat: 'Hardware, Parts & Maintenance', code: '4610', amount: -2400.90, vatType: 'Standard' } // net 2000.75, vat 400.15
    ]
  };
  E.renderLiveVat201Boxes();
  const htmlGb = getEl('vat201BoxesGrid').innerHTML;
  assert(htmlGb.includes('£1,000.00'), `GB Box 6 should truncate 1000.75 -> £1,000.00`);
  assert(htmlGb.includes('£2,000.00'), `GB Box 7 should truncate 2000.75 -> £2,000.00`);
  assert(htmlGb.includes('Reclaimable from HMRC'), `GB Box 5 should flag net repayment`);
  assert(htmlGb.includes('£200.00') && !htmlGb.includes('−£200.00'), `GB Box 5 reclaim must show positive £200.00`);
});

check('CA provinces (ON 13%, NS 14%, ATL 15%, GST5 5%, QC 5% + QST note)', () => {
  E.appState.region = 'CA';
  E.appState.isVatRegistered = true;
  const row = { amount: -115.00, vatType: 'Standard', cat: 'Software & Subscriptions', date: '2026-10-05', desc: 'SaaS' };
  const expectProv = {
    ON: +(115 * 13 / 113).toFixed(2),
    NS: +(115 * 14 / 114).toFixed(2),
    ATL: 15.00,
    GST5: +(115 * 5 / 105).toFixed(2),
    QC: +(115 * 5 / 105).toFixed(2)
  };
  for (const [prov, exp] of Object.entries(expectProv)) {
    E.setCaProvince(prov);
    const tax = E.computeRowTaxAmount(row, E.getActiveRegionConfig());
    assert(Math.abs(tax - exp) < 0.015, `CA ${prov}: expected ${exp}, got ${tax}`);
  }
  E.setCaProvince('QC');
  E.renderLiveVat201Boxes();
  assert(getEl('vat201BoxesGrid').innerHTML.includes('9.975% QST'), 'QC province note missing 9.975% QST ref');
  E.setCaProvince('ON');
});

check('EU Art. 196 tracks rcPurch ONLY (ignores rcSales)', () => {
  E.appState.region = 'EU';
  E.appState.isVatRegistered = true;
  E.appState.currentBatch = {
    bank: 'N26 Business', pages: 1, requiresPro: false, opening: 0, closing: 0,
    rows: [
      { date: '2026-10-02', ref: '1', desc: 'FOREIGN B2B SALE', cat: 'Sales & Client Receipts', code: '1000', amount: 500.00, vatType: 'Zero-Rated', isReverseCharge: true },
      { date: '2026-10-03', ref: '2', desc: 'AWS IRELAND B2B', cat: 'Software & Subscriptions', code: '4650', amount: -200.00, vatType: 'Zero-Rated', isReverseCharge: true }
    ]
  };
  E.renderLiveVat201Boxes();
  const h = getEl('vat201BoxesGrid').innerHTML;
  assert(/Cross-Border B2B Services €200[.,]00/.test(h), 'EU Art. 196 should count only rcPurch (€200), not rcSales (€500)');
});

check('BR zero VAT, MY 0 ITC, AR 27% utilities, NG pre-2026 s17 vs 2026+ NTA', () => {
  E.appState.isVatRegistered = true;
  E.appState.region = 'BR';
  assert.strictEqual(E.computeRowTaxAmount({ amount: -1000, vatType: 'Standard', date: '2026-10-01' }, E.getActiveRegionConfig()), 0);
  assert.strictEqual(E.computeRowTaxAmount({ amount: 1000, vatType: 'Standard', date: '2026-10-01' }, E.getActiveRegionConfig()), 0);

  E.appState.region = 'MY';
  assert.strictEqual(E.computeRowTaxAmount({ amount: -108, vatType: 'Standard', date: '2026-10-01' }, E.getActiveRegionConfig()), 0);
  assert(Math.abs(E.computeRowTaxAmount({ amount: 108, vatType: 'Standard', date: '2026-10-01' }, E.getActiveRegionConfig()) - 8.00) < 0.01);

  E.appState.region = 'AR';
  const arUtil = E.computeRowTaxAmount({ amount: -1270, vatType: 'Standard', cat: 'Electricity, Water & Municipal', date: '2026-10-01', desc: 'EDENOR' }, E.getActiveRegionConfig());
  assert(Math.abs(arUtil - 270.00) < 0.02, `AR utility 27% expected 270, got ${arUtil}`);

  E.appState.region = 'NG';
  const ngOldSaas = E.computeRowTaxAmount({ amount: -1075, vatType: 'Standard', cat: 'Software & Subscriptions', date: '2025-11-10', desc: 'SaaS' }, E.getActiveRegionConfig());
  const ngOldStock = E.computeRowTaxAmount({ amount: -1075, vatType: 'Standard', cat: 'Supplier & Stock Purchases', date: '2025-11-10', desc: 'Inventory' }, E.getActiveRegionConfig());
  const ngNewSaas = E.computeRowTaxAmount({ amount: -1075, vatType: 'Standard', cat: 'Software & Subscriptions', date: '2026-02-10', desc: 'SaaS' }, E.getActiveRegionConfig());
  assert.strictEqual(ngOldSaas, 0, 'NG pre-2026 non-stock must yield 0 ITC under VAT Act s17');
  assert(Math.abs(ngOldStock - 75) < 0.02, 'NG pre-2026 stock allows 7.5% ITC');
  assert(Math.abs(ngNewSaas - 75) < 0.02, 'NG 2026+ NTA allows 7.5% ITC on services');
});

check('US 1099-NEC per-payee threshold (2025 $600 vs 2026 $2,000), §6050W card exclusion & §274(n) 50% meals', () => {
  E.appState.region = 'US';
  E.appState.currentBatch = {
    bank: 'Chase Checking', pages: 1, requiresPro: false, opening: 10000, closing: 8000, isCreditCard: false,
    rows: [
      { date: '2026-10-01', ref: 'ACH1', desc: 'ACH PAYMENT ACME STUDIO', cat: 'Contractors & Professional Fees', code: '4850', amount: -1200, vatType: 'Standard' },
      { date: '2026-10-10', ref: 'ACH2', desc: 'ACH PAYMENT ACME STUDIO', cat: 'Contractors & Professional Fees', code: '4850', amount: -1200, vatType: 'Standard' }, // per-payee = 2400 >= 2000
      { date: '2026-10-12', ref: 'POS1', desc: 'POS PURCHASE UPWORK CONTRACTOR', cat: 'Contractors & Professional Fees', code: '4850', amount: -900, vatType: 'Standard' }, // excluded §6050W
      { date: '2026-10-14', ref: 'MEAL', desc: 'PANERA BUSINESS LUNCH', cat: 'Business Meals (50% Deductible)', code: '4200', amount: -100, vatType: 'Zero-Rated' },
      { date: '2026-10-15', ref: 'ENT', desc: 'TOPGOLF CLIENT ENTERTAINMENT', cat: 'Restaurants & Client Entertaining', code: '4200', amount: -300, vatType: 'Exempt' }
    ]
  };
  E.renderLiveVat201Boxes();
  const h26 = getEl('vat201BoxesGrid').innerHTML;
  assert(h26.includes('Payee ≥ $2,000 Threshold') && h26.includes('OBBBA'), 'Same payee >= $2,000 must trigger 2026 1099-NEC alert');
  assert(h26.includes('$50.00'), 'Line 24b 50% IRC §274(n) deduction on $100 meals must be $50.00 (ignoring $300 0% entertainment)');

  // Split across different payees (< $2,000 each) in 2026 must NOT trigger threshold alert
  E.appState.currentBatch.rows[1].desc = 'ACH PAYMENT BETA DESIGN';
  E.renderLiveVat201Boxes();
  const hSplit = getEl('vat201BoxesGrid').innerHTML;
  assert(!hSplit.includes('Payee ≥ $2,000 Threshold'), 'Split payees ($1,200 each) must NOT trigger $2,000 threshold');
  assert(hSplit.includes('Card/TPSO Excluded'), 'POS/Upwork TPSO contractor payment must be flagged excluded §6050W');

  // 2025 statement applies $600 threshold
  E.appState.currentBatch.rows.forEach(r => { r.date = '2025-10-05'; });
  E.renderLiveVat201Boxes();
  const h25 = getEl('vat201BoxesGrid').innerHTML;
  assert(h25.includes('Payee ≥ $600 Threshold') && h25.includes('2025 $600 Limit'), '2025 statement must use $600 1099-NEC threshold');
});

// ---------------------------------------------------------------------------
// 3. isVatRegistered = false gate
// ---------------------------------------------------------------------------
check('isVatRegistered = false zeros VAT math and shows unregistered banner', () => {
  E.appState.region = 'ZA';
  E.toggleVatRegistered(false);
  const stdRow = { amount: -1150, vatType: 'Standard', cat: 'Office Supplies & Couriers', date: '2026-10-01', desc: 'Waltons' };
  assert.strictEqual(E.computeRowTaxAmount(stdRow, E.getActiveRegionConfig()), 0);
  E.appState.currentBatch = {
    bank: 'FNB', pages: 1, requiresPro: false, opening: 0, closing: -1150,
    rows: [{ date: '2026-10-01', ref: '1', desc: 'WALTONS', cat: 'Office Supplies & Couriers', code: '4600/000', amount: -1150, vatType: 'Standard' }]
  };
  E.renderLiveVat201Boxes();
  assert(getEl('vat201BoxesGrid').innerHTML.includes('Non-VAT / Unregistered Vendor Mode Active'), 'Unregistered vendor banner missing');
  E.toggleVatRegistered(true);
});

// ---------------------------------------------------------------------------
// 4. 34-Country classifier safety nets (autoClassifyRow)
// ---------------------------------------------------------------------------
check('Classifier safety nets across ZA, IN, US, GB, DE, AE, SA, JP, HK', () => {
  E.appState.region = 'ZA';
  for (const d of ['CLICKS PHARMACY SANDTON', 'DIS-CHEM PHARMACY', 'MEDICLINIC SANDTON', 'NETFLIX.COM', 'SPOTIFY PREMIUM', 'MULTICHOICE DSTV', 'SHOWMAX SUBSCRIPTION']) {
    const res = E.autoClassifyRow(d, -299.00);
    assert.strictEqual(res.vatType, 'Exempt', `ZA ${d} must be Exempt, got ${res.vatType}`);
  }
  assert.strictEqual(E.autoClassifyRow('FNB MONTHLY ACCOUNT FEE', -125.00).vatType, 'Standard');
  assert.strictEqual(E.autoClassifyRow('ENGEN DIESEL SERVICE STATION', -900.00).vatType, 'Zero-Rated');
  assert.strictEqual(E.autoClassifyRow('ADOBE CREATIVE CLOUD', -999.00).vatType, 'Standard');

  E.appState.region = 'IN';
  assert.strictEqual(E.autoClassifyRow('INDIANOIL PETROL PUMP MUMBAI', -2500.00).vatType, 'Exempt', 'IN petrol must be Exempt (Non-GST Sec 9(2))');
  assert.strictEqual(E.autoClassifyRow('HDFC BANK SMS & ACCOUNT CHARGES', -590.00).vatType, 'Standard', 'IN bank charges must be Standard');

  E.appState.region = 'US';
  assert.strictEqual(E.autoClassifyRow('PAYMENT TO CHASE SAPPHIRE CARD', -1500.00).vatType, 'Exempt', 'US card repayment on checking must be Exempt');
  assert.strictEqual(E.autoClassifyRow('GUSTO PAYROLL RUN', -5200.00).vatType, 'Standard', 'US payroll outflow is Schedule C deductible Standard');
  assert.strictEqual(E.autoClassifyRow('TOPGOLF TEAM ENTERTAINMENT', -400.00).vatType, 'Exempt', 'US entertainment must be Exempt (0% §274(a))');
  assert.strictEqual(E.autoClassifyRow('STARBUCKS CLIENT LUNCH MEETING', -45.00).vatType, 'Zero-Rated', 'US business meal uses Zero-Rated 50% marker');

  E.appState.region = 'DE';
  assert.strictEqual(E.autoClassifyRow('SPARKASSE KONTOFUEHRUNGSGEBUEHR', -19.90).vatType, 'Exempt', 'DE bank fee Exempt');
  assert.strictEqual(E.autoClassifyRow('AMAZON WEB SERVICES EMEA SARL', -150.00).isReverseCharge, true, 'DE cross-border AWS triggers isReverseCharge');

  E.appState.region = 'AE';
  assert.strictEqual(E.autoClassifyRow('ADNOC DISTRIBUTION FUEL', -200.00).vatType, 'Standard', 'AE clean fuel Standard 5%');
  assert.strictEqual(E.autoClassifyRow('SALIK TOLL DUBAI', -50.00).vatType, 'Exempt', 'AE Salik road toll Exempt');
  assert.strictEqual(E.autoClassifyRow('ENBD BANK SERVICE FEE', -52.50).vatType, 'Standard', 'AE bank fee Standard 5%');
});

// ---------------------------------------------------------------------------
// 5. SARS Income Tax metrics
// ---------------------------------------------------------------------------
check('computeSarsIncomeTaxMetrics s11(a) excl. VAT vs s23 non-deductible vs transfers', () => {
  E.appState.region = 'ZA';
  E.appState.isVatRegistered = true;
  const b = {
    rows: [
      { amount: 11500, cat: 'Sales & Client Receipts', vatType: 'Standard', desc: 'CLIENT DEPOSIT' }, // 10000 excl
      { amount: -2300, cat: 'Software & Subscriptions', vatType: 'Standard', desc: 'XERO SUB' }, // 2000 excl s11(a)
      { amount: -500, cat: 'Insurance & Medical', vatType: 'Exempt', desc: 'DIS-CHEM PHARMACY' }, // 500 s23
      { amount: -1000, cat: 'Transfers, Drawings & Loans', vatType: 'Exempt', desc: 'SAVINGS TRF' }
    ]
  };
  const m = E.computeSarsIncomeTaxMetrics(b, E.GLOBAL_REGION_CONFIGS.ZA);
  assert(Math.abs(m.grossTradeIncome - 10000) < 0.02);
  assert(Math.abs(m.deductibleS11aExclVat - 2000) < 0.02);
  assert(Math.abs(m.nonDeductibleS23 - 500) < 0.02);
  assert(Math.abs(m.transfersAndCapital - 1000) < 0.02);
  assert(Math.abs(m.taxableIncomeEstimate - 8000) < 0.02);
});

// ---------------------------------------------------------------------------
// 6. Non-ZA Commercial Invoices & ZA Non-VAT Commercial Receipt
// ---------------------------------------------------------------------------
check('Non-ZA & ZA Non-VAT Commercial Invoices via Whop USD (no fake Tax Invoice claims)', () => {
  assert.strictEqual(E.VENDOR_SARS_VAT_REG_NO, '');
  getEl('invCompany').value = 'Acme Test Ltd';
  getEl('invVatNo').value = 'GB123456789';
  getEl('invAddress').value = '10 Downing St';
  E.appState.invoiceDocType = 'paid';
  E.appState.selectedSkuKey = 'solo';

  for (const rc of ['US', 'GB', 'AU', 'CA', 'EU', 'DE', 'CL']) {
    E.appState.region = rc;
    E.renderLiveInvoicePreview();
    const h = getEl('invoicePreviewContainer').innerHTML;
    assert(h.includes('COMMERCIAL INVOICE &amp; PAYMENT RECEIPT'), `${rc} must render COMMERCIAL INVOICE & PAYMENT RECEIPT`);
    assert(h.includes('Whop Inc.'), `${rc} paid invoice must cite Whop Inc.`);
    assert(h.includes('$19.00 USD'), `${rc} paid solo invoice must show $19.00 USD settlement`);
    assert(!/OFFICIAL TAX INVOICE/i.test(h), `${rc} must NOT claim OFFICIAL TAX INVOICE`);
    assert(!/Yoco South Africa/i.test(h), `${rc} must NOT leak Yoco settlement on USD invoice`);
    E.emailReceiptCopy();
    assert(sandbox.window.location.href.includes('Commercial%20Invoice'), `${rc} emailReceiptCopy must say Commercial Invoice`);
  }

  E.appState.region = 'ZA';
  E.renderLiveInvoicePreview();
  const hZa = getEl('invoicePreviewContainer').innerHTML;
  assert(hZa.includes('COMMERCIAL INVOICE &amp; PAYMENT RECEIPT'), 'ZA Non-VAT Vendor must show COMMERCIAL INVOICE & PAYMENT RECEIPT');
  assert(hZa.includes('Non-VAT Vendor (No VAT Charged)'), 'ZA Non-VAT Vendor notice missing');
  assert(!/TAX INVOICE &amp; PAYMENT RECEIPT/i.test(hZa.replace('COMMERCIAL INVOICE &amp; PAYMENT RECEIPT', '')), 'ZA Non-VAT must not emit TAX INVOICE header');
});

// ---------------------------------------------------------------------------
// 7. ERP Exporters
// ---------------------------------------------------------------------------
check('ERP Exporters: DATEV, FreeAgent, MYOB, QBO, OFX, CONTPAQi, freee', () => {
  const sampleRows = [
    { date: '2026-10-05', ref: 'R1', desc: 'CLIENT PAYMENT, INV#1\nLINE2', cat: 'Sales & Client Receipts', code: '1000/000', amount: 1190.00, vatType: 'Standard' },
    { date: '2026-10-06', ref: 'R2', desc: 'AWS IRELAND CLOUD', cat: 'Software & Subscriptions', code: '4650/000', amount: -200.00, vatType: 'Zero-Rated', isReverseCharge: true },
    { date: '2026-10-07', ref: 'R3', desc: 'OFFICE CHAIR PURCHASE', cat: 'Office Supplies & Couriers', code: '4600/000', amount: -119.00, vatType: 'Standard' }
  ];
  const testBatch = { bank: 'TestBank', opening: 0, closing: 871.00, rows: sampleRows };

  downloads.length = 0;
  E.appState.region = 'DE';
  E.exportDATEVBuchungsstapelCSV(testBatch, 'TestBank');
  const datev = downloads.pop().content;
  const datevLines = datev.replace(/^\uFEFF/, '').split('\r\n');
  assert.strictEqual(datevLines.length, 4);
  assert(datevLines[1].endsWith(';8400;'), 'DATEV Automatikkonto 8400 must leave BU-Schluessel blank');
  assert(datevLines[2].endsWith(';94'), 'DATEV Reverse-Charge row must set BU 94');
  assert(datevLines[3].endsWith(';9'), 'DATEV domestic purchase Standard must set BU 9');

  downloads.length = 0;
  E.appState.region = 'GB';
  E.exportFreeAgentCSV(testBatch, 'TestBank');
  const fa = downloads.pop().content;
  assert(!fa.startsWith('\uFEFF'), 'FreeAgent CSV must NOT have UTF-8 BOM');
  assert(fa.startsWith('05/10/2026,1190.00,'), 'FreeAgent CSV must be headerless DD/MM/YYYY,amount,desc');
  assert(!fa.split('\r\n')[0].includes('\n') && !fa.split('\r\n')[0].includes('CLIENT PAYMENT,'), 'FreeAgent desc must strip commas/newlines');

  downloads.length = 0;
  E.appState.region = 'NZ';
  E.exportMYOBCSV(testBatch, 'TestBank');
  assert(downloads.pop().content.includes(',S15'), 'MYOB NZ must emit S15');
  downloads.length = 0;
  E.appState.region = 'AU';
  E.exportMYOBCSV(testBatch, 'TestBank');
  assert(downloads.pop().content.includes(',GST'), 'MYOB AU must emit GST');

  downloads.length = 0;
  E.appState.region = 'US';
  E.exportQBOWebConnectFile(testBatch, 'TestBank');
  const qbo = downloads.pop().content;
  assert(qbo.includes('OFXHEADER:100') && qbo.includes('<INTU.BID>3000</INTU.BID>') && qbo.includes('<TRNAMT>1190.00</TRNAMT>'), 'QBO WebConnect OFX missing core tags');

  downloads.length = 0;
  E.appState.region = 'KE';
  E.exportOFXBankFeed(testBatch, 'TestBank');
  const ofx = downloads.pop().content;
  assert(ofx.includes('<BANKID>68000001</BANKID>') && ofx.includes('<CURDEF>KES</CURDEF>'), 'OFX missing KE bankId or KES currency');

  downloads.length = 0;
  E.appState.region = 'MX';
  E.exportContpaqiCSV(testBatch, 'TestBank');
  const mxCsv = downloads.pop().content.replace(/^\uFEFF/, '');
  function parseRfc4180Csv(str) {
    const rows = [];
    let row = [], cur = '', inQ = false;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (inQ) {
        if (ch === '"' && str[i + 1] === '"') { cur += '"'; i++; }
        else if (ch === '"') { inQ = false; }
        else { cur += ch; }
      } else {
        if (ch === '"') { inQ = true; }
        else if (ch === ',') { row.push(cur); cur = ''; }
        else if (ch === '\r' && str[i + 1] === '\n') { row.push(cur); rows.push(row); row = []; cur = ''; i++; }
        else if (ch === '\n' || ch === '\r') { row.push(cur); rows.push(row); row = []; cur = ''; }
        else { cur += ch; }
      }
    }
    if (cur.length || row.length) { row.push(cur); rows.push(row); }
    return rows;
  }
  const mxRows = parseRfc4180Csv(mxCsv);
  assert.strictEqual(mxRows[0][mxRows[0].length - 1], 'UUID_CFDI', 'CONTPAQi header must end with UUID_CFDI');
  let cargo = 0, abono = 0;
  for (let i = 1; i < mxRows.length; i++) {
    cargo += parseFloat(mxRows[i][5]);
    abono += parseFloat(mxRows[i][6]);
  }
  assert(Math.abs(cargo - abono) < 0.02 && cargo > 0, `CONTPAQi Pólizas must balance Cargo (${cargo}) === Abono (${abono})`);

  downloads.length = 0;
  E.appState.region = 'JP';
  E.exportFreeeJapanCSV(testBatch, 'TestBank');
  const jpCsv = downloads.pop().content;
  assert(jpCsv.includes('課税売上 10%') && jpCsv.includes('課税仕入 10%'), 'freee CSV missing Japanese 10% tax category');
});

// ---------------------------------------------------------------------------
// 8. Parser Defects A & B
// ---------------------------------------------------------------------------
check('Parser Defect A: page-break column headers never leak into prior description', () => {
  E.appState.region = 'ZA';
  const raw = [
    'FNB Aspire Credit Card Statement',
    'Opening Balance 2,530.84 Dr',
    'Closing Balance 2,880.84 Dr',
    '01 Sep Tribal Medical Margate ZA 350.00 2,880.84 Dr',
    'Tran Straight Budget',
    'Date Facility Facility',
    'Accrued',
    'Charges',
    'Closing Balance 2,880.84 Dr'
  ].join('\n');
  const parsed = E.parseSABankText(raw, 'fnb_cc.pdf');
  assert.strictEqual(parsed.rows.length, 1);
  const desc = parsed.rows[0].desc;
  assert(!/Tran\s+Straight|Date\s+Facility|\bAccrued\b|\bCharges\b/i.test(desc), `Column header leaked into description: "${desc}"`);
});

check('Parser Defect B: Tribal Medical 252200 Margate ZA preserves 252200 intact', () => {
  E.appState.region = 'ZA';
  const raw = [
    'FNB Aspire Credit Card Statement',
    'Opening Balance 2,530.84 Dr',
    'Closing Balance 2,880.84 Dr',
    '01 Sep Tribal Medical 252200 Margate ZA 350.00 2,880.84 Dr',
    'Closing Balance 2,880.84 Dr'
  ].join('\n');
  const parsed = E.parseSABankText(raw, 'fnb_cc.pdf');
  assert.strictEqual(parsed.rows.length, 1);
  assert(parsed.rows[0].desc.includes('252200'), `252200 stripped from description: "${parsed.rows[0].desc}"`);
  assert(Math.abs(parsed.rows[0].amount - (-350.00)) < 0.01, `Expected -350.00, got ${parsed.rows[0].amount}`);
});

// ---------------------------------------------------------------------------
// 9. All SAMPLE_BATCHES opening + sum(rows) === closing math
// ---------------------------------------------------------------------------
check('All SAMPLE_BATCHES reconcile opening + sum(rows) === closing', () => {
  const keys = Object.keys(E.SAMPLE_BATCHES);
  assert(keys.length >= 10, `Expected >= 10 SAMPLE_BATCHES, got ${keys.length}`);
  for (const k of keys) {
    const b = E.SAMPLE_BATCHES[k];
    assert(b && Array.isArray(b.rows) && b.rows.length > 0, `Empty batch ${k}`);
    const sum = b.rows.reduce((s, r) => s + Number(r.amount || 0), 0);
    const diff = Math.abs((b.opening + sum) - b.closing);
    assert(diff < 0.02, `SAMPLE_BATCHES.${k} out of balance: open=${b.opening} + sum=${sum} != close=${b.closing} (diff=${diff})`);
  }
});

console.log(`SUMMARY: ${passed}/${passed + failed} passed, ${failed} failed.`);
process.exit(failed === 0 ? 0 : 1);
