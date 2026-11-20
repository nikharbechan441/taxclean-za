// VAT "must-never" regression harness: extracts the REAL classifier from website/index.html and runs it in Node.
// Usage: node tests/classifier_vat_harness.js [path/to/index.html]
const fs = require("fs");
const vm = require("vm");
const path = require("path");

const htmlPath = process.argv[2] || path.join(__dirname, "..", "website", "index.html");
const html = fs.readFileSync(htmlPath, "utf8");

const start = html.indexOf("const _TC_BL = ");
const wrapperIdx = html.indexOf("function autoClassifyRow(desc, amount, opts = {}) {");
if (start < 0 || wrapperIdx < 0) throw new Error("classifier markers not found");
// end of wrapper function = first "\n}\n" after wrapper start
const endRel = html.slice(wrapperIdx).search(/\r?\n}\r?\n/);
const code = html.slice(start, wrapperIdx + endRel + 3);

const DEFAULT_CATEGORIES_SRC = html.slice(html.indexOf("const DEFAULT_CATEGORIES = ["), html.indexOf("];", html.indexOf("const DEFAULT_CATEGORIES = [")) + 2);

function makeCtx(region, holderTokens) {
  const store = {};
  const ctx = {
    console,
    localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    appState: { region },
    window: { __tcHolderTokens: holderTokens || [] }
  };
  vm.createContext(ctx);
  vm.runInContext(DEFAULT_CATEGORIES_SRC + `
    function getSavedCustomCategories(){ return []; }
    function getAllCategories(){ return DEFAULT_CATEGORIES; }
  ` + code + "\n;this.autoClassifyRow = autoClassifyRow;", ctx);
  return ctx;
}

let pass = 0, fail = 0;
function expect(name, cond, got) {
  if (cond) { pass++; } else { fail++; console.log(`[FAIL] ${name} -> ${JSON.stringify(got)}`); }
}

const za = makeCtx("ZA", ["NIKHAR", "BECHAN"]);
const C = (d, a, o) => za.autoClassifyRow(d, a, o || {});

// ---- MUST NEVER: inflow tagged Standard (false Output VAT) unless explicit sales evidence ----
const nonSaleInflows = [
  ["Payshap Credit 2539A Nikhar Bechan", 15700],
  ["FNB App Transfer From Nikhar", 2000],
  ["Magtape Credit Mom", 500],
  ["Cash Deposit", 1200],
  ["ATM Deposit", 800],
  ["Deposit Mom", 300],
  ["Dividend Satrix", 120],
  ["SASSA Grant", 510],
  ["Rent Received Tenant", 7000],
  ["Payment From Nikhar Bechan", 900],
  ["Capitec Pay Credit John", 450],
  ["Acme (Pty) Ltd", 25000],
  ["Monthly Fee Reversal", 69],
  ["Refund Service Fee", 15],
  ["Uber Refund", 120],
  ["Dl*Uber Cpt", 120],
  ["Refund Takealot", 399],
  ["Discovery Health Payout", 1800],
  ["Santam Claim Payment", 5000],
  ["Hotel At Booking.Com Amsterdam", 3000],
  ["Yoco Refund", 250],
  ["Interest On Credit Balance", 0.01],
  ["FNB App Payment From Praj Gift Voucher", 1800],
  ["Immediate Payment Thandi", 650]
];
for (const [d, a] of nonSaleInflows) {
  const r = C(d, a);
  expect(`inflow not Standard: ${d}`, r.vatType !== "Standard", r);
}
expect("interest income category", C("Interest On Credit Balance", 0.01).cat === "Interest & Dividend Income (Exempt)", C("Interest On Credit Balance", 0.01));
expect("card statement interest credit is income", C("Interest On Credit Balance", 0.01, { isCreditCard: true }).cat === "Interest & Dividend Income (Exempt)", C("Interest On Credit Balance", 0.01, { isCreditCard: true }));
expect("own-name PayShap is a transfer", C("Payshap Credit 2539A Nikhar Bechan", 15700).cat === "Transfers, Drawings & Loans", C("Payshap Credit 2539A Nikhar Bechan", 15700));
expect("own-name PayShap outflow is a transfer", C("Payshap Pmt Nikhar Bechan", -500).cat === "Transfers, Drawings & Loans", C("Payshap Pmt Nikhar Bechan", -500));

// ---- Genuine sales evidence still recognised ----
expect("Yoco settlement is a sale", C("Yoco Settlement 0012", 4500).vatType === "Standard", C("Yoco Settlement 0012", 4500));
expect("explicit invoice receipt is a sale", C("EFT Credit ABC Trading INV 1023", 11500).vatType === "Standard", C("EFT Credit ABC Trading INV 1023", 11500));

// ---- MUST NEVER: claimable Input VAT where SA VAT cannot apply ----
const noInputVat = [
  ["Hotel At Booking.Com Amsterdam", -1325.9],
  ["Marriott London", -2400],
  ["Card Purchase Pret London GBP", -95],
  ["Dl*Uber Cpt", -38.14],
  ["Bolt Ride", -60],
  ["Taxi Fare", -80],
  ["Gautrain", -45],
  ["Discovery Life", -900],
  ["Discovery Health Medical Aid", -3500],
  ["Old Mutual Life Assurance", -450],
  ["Sanlam Funeral Plan", -150],
  ["Rent Flat Sea Point", -9500],
  ["Body Corporate Levy", -1800],
  ["Debit Order Virgin Active", -599],
  ["Debit Order Liberty Life", -700],
  ["POS Purchase Albert Cuyp Amsterdam", -120],
  ["Pearson Shared Services London", -5500],
  ["Cash Adv 00348012 Vods6vrwv 1WQ", -300],
  ["Netflix.Com Los Gatos", -229],
  ["Spotify Premium", -99],
  ["Clicks Pharmacy Margate", -340],
  ["Dis-Chem Dispensary", -520],
  ["Mediclinic Hospital", -1400]
];
for (const [d, a] of noInputVat) {
  const r = C(d, a);
  expect(`no Input VAT: ${d}`, r.vatType !== "Standard", r);
}
expect("Emirates intl flight zero-rated", C("Emirates Airline", -8500).vatType === "Zero-Rated", C("Emirates Airline", -8500));
expect("Rates and taxes zero-rated", C("Rates and Taxes City of Joburg", -1200).vatType === "Zero-Rated", C("Rates and Taxes City of Joburg", -1200));
expect("Discovery Bank card payment not insurance", C("Discovery Bank Card Payment", -2000).cat !== "Insurance & Medical", C("Discovery Bank Card Payment", -2000));

// ---- Legit Standard-rated SA purchases still claimable ----
const stillStandard = [
  ["#Monthly Account Fee", -125],
  ["#Bank Fee (VAT Incl.)", -69],
  ["FNB App Prepaid Airtime 0768063638", -20],
  ["Vodacom Bundles Johannesburg", -242],
  ["Adobe Creative Cloud Dublin", -999],
  ["Apple.Com/Bill Itunes.Com", -124.99],
  ["Santam Insurance Premium", -850],
  ["Office Rent Sandton", -15000],
  ["Builders Warehouse", -650],
  ["Telkom Fibre", -899],
  ["FlySafair", -1450],
  ["Sanral E-Toll", -300]
];
for (const [d, a] of stillStandard) {
  const r = C(d, a);
  expect(`still Standard: ${d}`, r.vatType === "Standard", r);
}

// ---- Labels: groceries / restaurants never claimable ----
expect("groceries not Standard", C("Pnp Fam Port Shepstone", -200).vatType !== "Standard", C("Pnp Fam Port Shepstone", -200));
expect("restaurant not Standard", C("Nandos Portshepstone", -120).vatType !== "Standard", C("Nandos Portshepstone", -120));

console.log(`\nSUMMARY: ${pass}/${pass + fail} passed, ${fail} failed.`);
process.exit(fail ? 1 : 0);
