// Adversarial harness: runs the REAL worker.js fetch handler against mocked KV + Whop + Yoco APIs.
// Usage: node worker_auth_harness.mjs
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL, fileURLToPath } from "node:url";
import path from "node:path";

const SRC = process.env.WORKER_SRC || "c:/Users/arvin/OneDrive/Desktop/TaxClean - AntiGravity/worker.js";
const tmp = path.join(path.dirname(fileURLToPath(import.meta.url)), "_worker_under_test.mjs");
writeFileSync(tmp, readFileSync(SRC, "utf8"));
const worker = (await import(pathToFileURL(tmp).href + "?t=" + Date.now())).default;

const H = 3600_000, D = 24 * H;
const iso = (ms) => new Date(ms).toISOString();

function makeKV() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.has(k) ? m.get(k) : null; },
    async put(k, v) { m.set(k, String(v)); },
    async delete(k) { m.delete(k); },
    async list({ prefix = "" } = {}) { return { keys: [...m.keys()].filter(k => k.startsWith(prefix)).map(name => ({ name })) }; }
  };
}

let WHOP_PAYMENTS = [], WHOP_MEMBERSHIPS = [], YOCO_CHECKOUTS = {};
globalThis.fetch = async (url) => {
  const u = String(url);
  const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json" } });
  let m;
  if ((m = u.match(/api\.whop\.com\/api\/v1\/payments\/([^?]+)$/))) {
    const p = WHOP_PAYMENTS.find(x => x.id === decodeURIComponent(m[1]));
    return p ? json(p) : json({}, 404);
  }
  if ((m = u.match(/api\.whop\.com\/api\/v1\/memberships\/([^?]+)$/))) {
    const x = WHOP_MEMBERSHIPS.find(y => y.id === decodeURIComponent(m[1]));
    return x ? json(x) : json({}, 404);
  }
  if (u.includes("api.whop.com/api/v1/payments?")) return json({ data: WHOP_PAYMENTS });
  if (u.includes("api.whop.com/api/v1/memberships?")) return json({ data: WHOP_MEMBERSHIPS });
  if ((m = u.match(/payments\.yoco\.com\/api\/checkouts\/([^/?]+)$/))) {
    const c = YOCO_CHECKOUTS[decodeURIComponent(m[1])];
    return c ? json(c) : json({}, 404);
  }
  return json({}, 404);
};

function makeEnv(kv) {
  return {
    WEBHOOK_IDEMPOTENCY_KV: kv,
    LICENSE_SIGNING_KEY: "test-signing-key-0123456789abcdef",
    WHOP_API_KEY: "whop_test",
    YOCO_SECRET_KEY: "sk_test_yoco",
    ASSETS: { fetch: async () => new Response("<html></html>", { status: 200, headers: { "Content-Type": "text/html" } }) }
  };
}
const ctx = { waitUntil() {} };
let ipCounter = 1;
async function call(env, pathName, body) {
  const req = new Request("https://taxcleanza.com" + pathName, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Origin": "https://taxcleanza.com", "CF-Connecting-IP": `10.0.0.${ipCounter++ % 250}` },
    body: JSON.stringify(body)
  });
  const res = await worker.fetch(req, env, ctx);
  let data = null;
  try { data = await res.json(); } catch (e) {}
  return { status: res.status, data };
}

const results = [];
function check(name, cond, detail) {
  results.push({ name, ok: !!cond });
  console.log(`${cond ? "[PASS]" : "[FAIL]"} ${name}${cond ? "" : "  -> " + JSON.stringify(detail).slice(0, 300)}`);
}

const now = Date.now();
const victim = "victim@firm.co.za";

// ---------- 1. Email + junk TC- ref must NOT mint a token (F1) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [{ id: "pay_VICTIM001", status: "paid", paid_at: iso(now - 2 * H), user: { email: victim }, plan: { id: "plan_M6IUF7XNOS6iD" }, metadata: {} }];
  WHOP_MEMBERSHIPS = [{ id: "mem_VICTIM001", status: "active", valid: true, user: { email: victim }, plan: { id: "plan_M6IUF7XNOS6iD" }, metadata: {} }];
  const r = await call(env, "/api/auth/sign-in", { email: victim, orderRef: "TC-AAAAAA" });
  check("F1 email + junk 'TC-AAAAAA' is rejected", r.status === 401 && !r.data?.token, r);
}

// ---------- 2. Attacker-created pending checkout with victim email must NOT claim victim payment (F2) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [{ id: "pay_VICTIM002", status: "paid", paid_at: iso(now - 1 * H), user: { email: victim }, plan: { id: "plan_M6IUF7XNOS6iD" }, metadata: { orderRef: "TC-REALVICTIM" } }];
  WHOP_MEMBERSHIPS = [];
  await kv.put("chk_TC-ATTACKER1", JSON.stringify({ checkoutId: "ch_cfg_att", orderRef: "TC-ATTACKER1", verifySecret: "s3cret", provider: "whop", planId: "plan_M6IUF7XNOS6iD", email: victim, sku: "solo", status: "pending", createdAt: iso(now - 3 * H) }));
  const r1 = await call(env, "/api/auth/sign-in", { email: victim, orderRef: "TC-ATTACKER1" });
  check("F2 sign-in via attacker pending checkout (victim email) rejected", r1.status === 401 && !r1.data?.token, r1);
  const r2 = await call(env, "/api/verify-checkout", { orderRef: "TC-ATTACKER1", verifySecret: "s3cret" });
  check("F2 verify-checkout via attacker pending checkout rejected", !r2.data?.token, r2);
  const r3 = await call(env, "/api/verify-checkout", { orderRef: "TC-ATTACKER1", verifySecret: "s3cret", provider: "yoco" });
  check("F2 provider override in body ignored", !r3.data?.token, r3);
}

// ---------- 3. Legit Whop buyer (exact pay_ ref + email) works, expiry anchored to paid_at ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  const paidAt = now - 2 * H;
  WHOP_PAYMENTS = [{ id: "pay_LEGIT0003", status: "paid", paid_at: iso(paidAt), user: { email: "buyer@x.com" }, plan: { id: "plan_g3vsvdLZhzCch" }, metadata: { orderRef: "TC-LEGIT0003" } }];
  WHOP_MEMBERSHIPS = [];
  const r = await call(env, "/api/auth/sign-in", { email: "buyer@x.com", orderRef: "pay_LEGIT0003" });
  check("Legit Whop single: exact pay_ ref + email signs in", r.status === 200 && r.data?.token && r.data?.sku === "single", r);
  if (r.data?.token) {
    const payload = JSON.parse(Buffer.from(r.data.token.slice(6, r.data.token.indexOf(".")).replace(/-/g, "+").replace(/_/g, "/"), "base64").toString());
    check("Legit Whop single: exp anchored to paid_at + 24h (not now + 24h)", Math.abs(payload.exp - (paidAt + D)) < 5000, payload);
  }
  const wrongEmail = await call(env, "/api/auth/sign-in", { email: "other@x.com", orderRef: "pay_LEGIT0003" });
  check("Exact pay_ ref with WRONG email rejected", wrongEmail.status === 401, wrongEmail);
}

// ---------- 4. Perpetual renewal: single pass paid 3 days ago must be expired (F3) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [{ id: "pay_OLD000004", status: "paid", paid_at: iso(now - 3 * D), user: { email: "old@x.com" }, plan: { id: "plan_g3vsvdLZhzCch" }, metadata: { orderRef: "TC-OLD000004" } }];
  WHOP_MEMBERSHIPS = [];
  const r = await call(env, "/api/auth/sign-in", { email: "old@x.com", orderRef: "pay_OLD000004" });
  check("F3 Whop 24h single bought 3 days ago does NOT renew", r.status === 401 && !r.data?.token, r);

  // Yoco: no gateway timestamp, but original grant marker remembers expiry
  YOCO_CHECKOUTS = { ch_YOCOOLD01: { id: "ch_YOCOOLD01", status: "completed", amount: 4900, metadata: { orderRef: "TC-ZA-OLD01", email: "za@x.co.za", plan: "single" } } };
  await kv.put("grant_CH_YOCOOLD01", String(now - 2 * D));
  const y = await call(env, "/api/auth/sign-in", { email: "za@x.co.za", orderRef: "ch_YOCOOLD01" });
  check("F3 Yoco single with expired grant marker does NOT renew", y.status === 401 && !y.data?.token, y);
}

// ---------- 5. verify-checkout with bare checkoutId and no stored order (F4) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  YOCO_CHECKOUTS = { ch_BARE00005: { id: "ch_BARE00005", status: "completed", amount: 24900, metadata: { orderRef: "TC-ZA-BARE5", email: "bare@x.co.za", plan: "solo" } } };
  const r = await call(env, "/api/verify-checkout", { checkoutId: "ch_BARE00005" });
  check("F4 verify-checkout without stored order -> no token, no PII", !r.data?.token && !r.data?.email && r.status === 404, r);
}

// ---------- 6. Refunded Whop payment never grants (F6) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [{ id: "pay_REFUND006", status: "paid", substatus: "refunded", refunded_amount: 1900, paid_at: iso(now - 1 * H), user: { email: "ref@x.com" }, plan: { id: "plan_M6IUF7XNOS6iD" }, metadata: { orderRef: "TC-REFUND006" } }];
  WHOP_MEMBERSHIPS = [];
  const r = await call(env, "/api/auth/sign-in", { email: "ref@x.com", orderRef: "pay_REFUND006" });
  check("F6 refunded Whop payment rejected", r.status === 401 && !r.data?.token, r);
}

// ---------- 7. Revoked ref (refund webhook marker) blocks completed chk_ record re-grant (F5) ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  await kv.put("chk_TC-REVOKED7", JSON.stringify({ checkoutId: "pay_REV7", orderRef: "TC-REVOKED7", provider: "whop", email: "rev@x.com", sku: "solo", status: "completed", exp: now + 20 * D }));
  await kv.put("revoked_TC-REVOKED7", "refund.created");
  const r = await call(env, "/api/auth/sign-in", { email: "rev@x.com", orderRef: "TC-REVOKED7" });
  check("F5 revoked order cannot sign in via completed checkout record", r.status === 401 && !r.data?.token, r);
}

// ---------- 8. Legit Yoco flow: verify-checkout with stored order + secret works ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  YOCO_CHECKOUTS = { ch_GOOD00008: { id: "ch_GOOD00008", status: "completed", amount: 10000, metadata: { orderRef: "TC-ZA-GOOD8", email: "good@x.co.za", plan: "pass" } } };
  await kv.put("chk_TC-ZA-GOOD8", JSON.stringify({ checkoutId: "ch_GOOD00008", orderRef: "TC-ZA-GOOD8", verifySecret: "vs-good-8", provider: "yoco", email: "good@x.co.za", sku: "pass", amountInCents: 10000, status: "pending", createdAt: iso(now - 5 * 60_000) }));
  const r = await call(env, "/api/verify-checkout", { orderRef: "TC-ZA-GOOD8", verifySecret: "vs-good-8" });
  check("Legit Yoco pass: verify-checkout issues token", r.status === 200 && r.data?.token && r.data?.sku === "pass", r);
  const bad = await call(env, "/api/verify-checkout", { orderRef: "TC-ZA-GOOD8", verifySecret: "wrong" });
  check("Yoco verify-checkout wrong secret rejected", bad.status === 403, bad);
  // Then sign-in later with email + TC ref works (sub record)
  const s = await call(env, "/api/auth/sign-in", { email: "good@x.co.za", orderRef: "TC-ZA-GOOD8" });
  check("Legit Yoco pass: later sign-in with email + TC ref works", s.status === 200 && s.data?.token, s);
  const tok = s.data?.token || r.data?.token;
  if (tok) {
    const vl = await call(env, "/api/verify-license", { token: tok });
    check("verify-license accepts legit token", vl.data?.valid === true, vl);
    await kv.put("revoked_TC-ZA-GOOD8", "refund");
    const vl2 = await call(env, "/api/verify-license", { token: tok });
    check("verify-license rejects token after refund marker", vl2.data?.valid === false, vl2);
  }
}

// ---------- 9. Legit recurring Whop membership (exact mem_ ref) keeps working ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [];
  WHOP_MEMBERSHIPS = [{ id: "mem_RECUR0009", status: "active", valid: true, created_at: iso(now - 90 * D), user: { email: "sub@x.com" }, plan: { id: "plan_M6IUF7XNOS6iD" }, metadata: { orderRef: "TC-RECUR9" } }];
  const r = await call(env, "/api/auth/sign-in", { email: "sub@x.com", orderRef: "mem_RECUR0009" });
  check("Legit active recurring membership (90 days old) still signs in", r.status === 200 && r.data?.token && r.data?.sku === "solo", r);
}

// ---------- 10. Unknown Whop product never upgrades to unlimited ----------
{
  const kv = makeKV(); const env = makeEnv(kv);
  WHOP_PAYMENTS = [{ id: "pay_OTHERPRD10", status: "paid", paid_at: iso(now - H), user: { email: "o@x.com" }, plan: { id: "plan_SOME_OTHER" }, metadata: {} }];
  WHOP_MEMBERSHIPS = [];
  const r = await call(env, "/api/auth/sign-in", { email: "o@x.com", orderRef: "pay_OTHERPRD10" });
  check("Unknown Whop plan id does not grant access", r.status === 401 && !r.data?.token, r);
}

const failed = results.filter(r => !r.ok).length;
console.log(`\nSUMMARY: ${results.length - failed}/${results.length} passed, ${failed} failed.`);
process.exit(failed ? 1 : 0);

