import glob
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE_URL = "http://127.0.0.1:8787"

CANARY_STRINGS = [
    "THABO MOKOENA",
    "VAN DER MERWE",
    "8501015800084",
    "62849102345",
    "0825551234",
    "DR NKOSI PSYCHIATRIST",
    "fnb-thabo-oct2026.pdf",
    "thabo@mokoena.co.za",
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


NO_REDIR_OPENER = urllib.request.build_opener(NoRedirect)


def http_get(url, follow_redirects=True):
    req = urllib.request.Request(url, headers={"User-Agent": "TaxCleanZA-Verifier/1.0"})
    opener = urllib.request if follow_redirects else NO_REDIR_OPENER
    try:
        resp_ctx = opener.urlopen(req, timeout=15) if follow_redirects else opener.open(req, timeout=15)
        with resp_ctx as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")


def wait_for_port(host, port, timeout=45):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def parse_robots_groups(txt):
    groups = []
    cur_agents = []
    cur_rules = []
    for raw_line in txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            if cur_agents or cur_rules:
                groups.append((cur_agents, cur_rules))
                cur_agents, cur_rules = [], []
            continue
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        kl = k.lower()
        if kl == "user-agent":
            if cur_rules:
                groups.append((cur_agents, cur_rules))
                cur_agents, cur_rules = [], []
            cur_agents.append(v.lower())
        elif kl in ("allow", "disallow"):
            cur_rules.append((kl, v))
    if cur_agents or cur_rules:
        groups.append((cur_agents, cur_rules))
    return groups


def gate_1_crawler_files_and_404():
    for rel in ("website/robots.txt", "website/sitemap.xml", "website/llms.txt", "website/llms-full.txt", "website/404.html"):
        assert os.path.exists(os.path.join(ROOT, rel)), f"Missing {rel}"

    headers_txt = open(os.path.join(ROOT, "website/_headers"), encoding="utf-8").read()
    assert "X-Robots-Tag" not in headers_txt or "noindex" not in headers_txt.lower(), "_headers sets X-Robots-Tag noindex!"

    # robots.txt HTTP + RFC 9309 per-group check
    st, hdrs, body = http_get(f"{BASE_URL}/robots.txt")
    ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
    assert st == 200 and ct.startswith("text/plain"), (st, ct)
    assert "Sitemap: https://taxcleanza.com/sitemap.xml" in body
    groups = parse_robots_groups(body)
    required_bots = [
        "googlebot", "bingbot", "applebot", "oai-searchbot", "chatgpt-user",
        "perplexitybot", "perplexity-user", "claude-searchbot", "claude-user",
        "gptbot", "claudebot", "google-extended", "*",
    ]
    for bot in required_bots:
        matched_rules = [rules for agents, rules in groups if bot in agents]
        assert matched_rules, f"robots.txt missing User-agent group for {bot}"
        flat = matched_rules[0]
        assert ("allow", "/") in flat and ("disallow", "/api/") in flat, f"{bot} missing Allow:/ or Disallow:/api/ in its group"

    # sitemap.xml + canonical alignment + excluded files
    st, hdrs, sm_body = http_get(f"{BASE_URL}/sitemap.xml")
    ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
    assert st == 200 and "application/xml" in ct, (st, ct)
    assert "<priority>" not in sm_body and "<changefreq>" not in sm_body and "<lastmod>" in sm_body
    for excluded in ("404.html", "previews.html", "utility-demo.html", "guides.html"):
        assert excluded not in sm_body, f"Excluded file {excluded} leaked into sitemap.xml"

    root_xml = ET.fromstring(sm_body)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root_xml.findall(".//s:loc", ns)]
    assert len(locs) >= 210, len(locs)
    for loc in locs:
        rel_path = loc.replace("https://taxcleanza.com/", "")
        if rel_path == "":
            disk_path = os.path.join(ROOT, "website", "index.html")
        elif rel_path.endswith("/"):
            disk_path = os.path.join(ROOT, "website", rel_path.strip("/"), "index.html")
        else:
            disk_path = os.path.join(ROOT, "website", rel_path)
        assert os.path.exists(disk_path), f"Sitemap <loc> {loc} missing on disk ({disk_path})"
        html_txt = open(disk_path, encoding="utf-8", errors="ignore").read()
        can_m = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', html_txt, re.I)
        assert can_m and can_m.group(1) == loc, f"Canonical mismatch for {loc}: got {can_m.group(1) if can_m else None}"

    # Canonical /guides/ routing (no 301 loop!)
    st, hdrs, _ = http_get(f"{BASE_URL}/guides/", follow_redirects=False)
    assert st == 200, f"GET /guides/ should return 200, got {st} Location={hdrs.get('Location')}"
    for old_g in ("/guides", "/guides.html"):
        st, hdrs, _ = http_get(f"{BASE_URL}{old_g}", follow_redirects=False)
        assert st == 301 and hdrs.get("Location") == "https://taxcleanza.com/guides/", (old_g, st, hdrs.get("Location"))

    # llms.txt & llms-full.txt
    for path in ("/llms.txt", "/llms-full.txt"):
        st, hdrs, txt = http_get(f"{BASE_URL}{path}")
        ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
        assert st == 200 and ct.startswith("text/plain"), (path, st, ct)
        assert "9nqkznk24jd6" in txt, f"{path} missing Microsoft Store URL"

    # 404.html & true 404
    st, hdrs, body = http_get(f"{BASE_URL}/404.html")
    ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
    assert st == 200 and ct.startswith("text/html") and 'name="robots" content="noindex"' in body and "<h1" in body

    st, hdrs, body = http_get(f"{BASE_URL}/definitely-nonexistent-route-gate1")
    ct = (hdrs.get("Content-Type") or hdrs.get("content-type") or "").lower()
    assert st == 404 and ct.startswith("text/html") and "404 — Page Not Found" in body, (st, ct)
    print(f"[PASS] Gate 1: RFC 9309 robots.txt, {len(locs)} canonical sitemap URLs, /guides/ 200, llms manifests & 404 verified")


def gate_2_gemini_35_migration():
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".wrangler", "backups", "_archive_legacy_app", "video_studio", "tests")]
        if root.replace("\\", "/").endswith("/website/assets"):
            continue
        for fn in files:
            if fn.endswith((".js", ".ts")):
                p = os.path.join(root, fn)
                t = open(p, encoding="utf-8", errors="ignore").read()
                assert "gemini-2.5-flash" not in t and "gemini-2.5-pro" not in t, f"Found deprecated 2.5 model in {p}"

    worker_txt = open(os.path.join(ROOT, "worker.js"), encoding="utf-8").read()
    ai_block_match = re.search(r'url\.pathname === "/api/ai-extract".*?rows: cleanRows', worker_txt, re.DOTALL)
    assert ai_block_match, "Could not locate /api/ai-extract block"
    ai_block = ai_block_match.group(0)
    assert 'env.GEMINI_MODEL' in ai_block and '"gemini-3.5-flash-lite"' in ai_block
    assert 'if (userParts.length === 0)' in ai_block
    assert 'system_instruction' in ai_block
    assert 'thinkingLevel: "minimal"' in ai_block
    assert 'nullable: true' in ai_block
    assert 'aiParsed.opening !== null' in ai_block and 'aiParsed.closing !== null' in ai_block
    assert 'contents: [{ role: "user", parts: userParts }]' in ai_block

    gen_match = re.search(r'generationConfig:\s*\{(.*?)\n\s*\}\s*\n\s*\}\)', ai_block, re.DOTALL)
    assert gen_match, "Could not locate generationConfig"
    gen_cfg = gen_match.group(1)
    for forbidden in ("temperature", "top_p", "top_k", "candidate_count", "thinking_budget"):
        assert forbidden not in gen_cfg, f"Deprecated parameter {forbidden} still in generationConfig!"

    # HTTP test on POST /api/ai-extract without consent -> 400 (or 503 if GEMINI_API_KEY unset locally)
    req = urllib.request.Request(
        f"{BASE_URL}/api/ai-extract",
        data=json.dumps({"text": "sample"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": "https://taxcleanza.com", "User-Agent": "TaxCleanZA-Verifier/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            st = r.status
    except urllib.error.HTTPError as e:
        st = e.code
    assert st in (400, 503), f"Expected 400 or 503 on unconsented /api/ai-extract, got {st}"
    print("[PASS] Gate 2: Zero gemini-2.5-flash/pro; Gemini 3.5 Flash-Lite, thinkingLevel=minimal, empty userParts/nullable/null guards verified")


def gate_6_zero_js_raw_static_html():
    targets = ["/"] + ["/guides/"] + [f"/guides/{os.path.basename(p)}" for p in sorted(glob.glob(os.path.join(ROOT, "website", "guides", "*.html"))) if os.path.basename(p) != "index.html"]
    h1s = set()
    titles = set()
    for path in targets:
        st, _, html = http_get(f"{BASE_URL}{path}")
        assert st == 200, (path, st)

        title_m = re.search(r"<title>(.*?)</title>", html, re.DOTALL | re.I)
        desc_m = re.search(r'<meta\s+name="description"\s+content="([^"]+)"', html, re.I)
        assert title_m and desc_m, f"{path}: missing title or description"
        titles.add(title_m.group(1).strip())

        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.DOTALL | re.I)
        assert h1_m, f"{path}: missing <h1>"
        h1_txt = re.sub(r"<[^>]+>", "", h1_m.group(1)).strip()
        assert h1_txt and h1_txt not in h1s, f"{path}: empty or duplicate <h1> ({h1_txt})"
        h1s.add(h1_txt)

        can_m = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', html, re.I)
        assert can_m and can_m.group(1) == f"https://taxcleanza.com{path}", (path, can_m.group(1) if can_m else None)

        ld_blocks = re.findall(r'<script\s+type="application/ld\+json"[^>]*>(.*?)</script>', html, re.DOTALL | re.I)
        assert ld_blocks, f"{path}: missing JSON-LD"
        for b in ld_blocks:
            parsed = json.loads(b.strip())
            assert isinstance(parsed, (dict, list))

        if path == "/":
            assert "aggregateRating" not in html and "reviewCount" not in html
            graph_types = {item.get("@type") if not isinstance(item.get("@type"), list) else tuple(item.get("@type")) for item in json.loads(ld_blocks[0])["@graph"]}
            assert ("WebApplication", "SoftwareApplication") in graph_types and "Organization" in graph_types and "FAQPage" in graph_types

    assert len(titles) == len(targets), "Duplicate <title> across homepage/guides"
    print(f"[PASS] Gate 6: Raw zero-JS static HTML verified on / + /guides/ + 14 guides ({len(h1s)} unique H1s, valid JSON-LD)")


def gates_3_4_5_7_playwright():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=True)
        try:
            for vw, vh in [(1440, 900), (390, 844)]:
                ctx = browser.new_context(viewport={"width": vw, "height": vh}, permissions=["clipboard-read", "clipboard-write"])
                page = ctx.new_page()

                console_errors = []
                bad_http_responses = []
                page_errors = []
                all_requests = []

                def on_console(msg):
                    if msg.type == "error":
                        txt = msg.text
                        loc_url = (msg.location or {}).get("url", "")
                        if "kaspersky-labs.com" in txt or "kaspersky-labs.com" in loc_url:
                            return
                        if "/api/telemetry" in txt or "/api/telemetry" in loc_url:
                            return
                        console_errors.append(f"{txt} (at {loc_url})")

                def on_response(resp):
                    if resp.status >= 400 and "/api/telemetry" not in resp.url and "kaspersky-labs.com" not in resp.url:
                        bad_http_responses.append((resp.status, resp.url))

                page.on("console", on_console)
                page.on("response", on_response)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on("request", lambda req: all_requests.append(req.url))

                page.goto(f"{BASE_URL}/?region=ZA", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_function("() => typeof window.copyAggregatedTotalsForAi === 'function' && typeof window.loadSampleStatement === 'function'", timeout=15000)

                # Gate 5a: 0 PullThru links
                assert page.locator('a[href*="pullthru" i]').count() == 0

                # Gate 4: Free quota must NOT decrement on sample OR real AI copy
                page.evaluate("() => { localStorage.setItem('tcza_free_used', '0'); localStorage.setItem('tcza_free_hashes', '[]'); }")
                page.evaluate("() => loadSampleStatement('fnb')")
                page.wait_for_selector("#resultsWorkspace", state="visible", timeout=10000)
                page.wait_for_selector("#copyAiTotalsBtn", state="visible", timeout=10000)
                assert not page.is_visible("#postExportConfirmBanner")

                # Layout & Mobile overflow check
                overflow = page.evaluate("""() => {
                    const btn = document.getElementById('copyAiTotalsBtn').getBoundingClientRect();
                    return {
                        docOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                        btnRight: btn.right,
                        innerWidth: window.innerWidth
                    };
                }""")
                assert not overflow["docOverflow"] and overflow["btnRight"] <= overflow["innerWidth"] + 1, f"Overflow at {vw}x{vh}: {overflow}"

                page.click("#copyAiTotalsBtn")
                page.wait_for_timeout(300)
                assert page.evaluate("() => localStorage.getItem('tcza_free_used')") == "0"

                # Gate 3: Inject ALL canary PII strings + dirty custom category + Free Preview pages=8
                page.evaluate("""async () => {
                    await navigator.clipboard.writeText('__CLEARED__');
                    appState.isPro = false;
                    appState.currentBatch = {
                        bank: 'FNB Cheq 62849102345 - THABO MOKOENA (fnb-thabo-oct2026.pdf)',
                        filename: 'fnb-thabo-oct2026.pdf',
                        pages: 8,
                        opening: 12000.00,
                        closing: 15000.00,
                        rows: [
                            { date: '14 Oct 2026', ref: '8501015800084', desc: 'EFT SALARY VAN DER MERWE 0825551234', cat: 'Sales & Client Receipts', code: '1000/000', vatType: 'Standard', amount: 5000.00 },
                            { date: '2026-10-12', ref: '62849102345', desc: 'DR NKOSI PSYCHIATRIST thabo@mokoena.co.za THABO MOKOENA', cat: 'THABO MOKOENA 8501015800084 fnb-thabo-oct2026.pdf', code: '4400/000', vatType: 'Standard', amount: -2000.00 }
                        ]
                    };
                    if (typeof renderTransactionsTable === 'function') renderTransactionsTable();
                }""")

                req_before = len(all_requests)
                page.click("#copyAiTotalsBtn")
                page.wait_for_timeout(450)
                assert len(all_requests[req_before:]) == 0, f"AI Copy triggered network calls: {all_requests[req_before:]}"
                assert page.evaluate("() => localStorage.getItem('tcza_free_used')") == "0"

                clip = page.evaluate("async () => await navigator.clipboard.readText()")
                assert clip != "__CLEARED__" and 50 <= len(clip) <= 2500, f"Clipboard check failed ({len(clip)} chars): {clip}"
                low_clip = clip.lower()
                for canary in CANARY_STRINGS:
                    assert canary.lower() not in low_clip, f"Canary {canary!r} leaked!\n{clip}"
                assert not re.search(r"\b\d{8,}\b", clip), f"8+ digits leaked!\n{clip}"
                assert "@" not in clip and ".pdf" not in low_clip
                for expected_tok in ("Bank: FNB", "Oct 2026", "12000.00", "15000.00", "5000.00", "2000.00", "Txns: 2", "Balanced", "SARS VAT201", "[PREVIEW SUMMARY ONLY - Full row-level Excel, Xero & SARS VAT201 workbook requires unlock at taxcleanza.com]"):
                    assert expected_tok in clip, f"Missing expected token {expected_tok!r}\n{clip}"
                assert "Copied aggregated totals only - unlock full Excel/Xero workbook" in page.locator("#toastBar").inner_text()

                # Check Pro mode + unrecognized bank fallback + US region MM/DD/YYYY + Schedule C label
                page.evaluate("""async () => {
                    await navigator.clipboard.writeText('__CLEARED__');
                    setGlobalRegion('US', false);
                    appState.isPro = true;
                    appState.currentBatch = {
                        bank: 'THABO MOKOENA PRIVATE ACCT 62849102345',
                        pages: 10,
                        opening: 1000.00,
                        closing: 600.00,
                        rows: [
                            { date: '03/10/2026', ref: 'CHK101', desc: 'APEX DESIGN STUDIO ACH', cat: 'Contractors & Professional Fees', code: '4850/000', vatType: 'Standard', amount: -400.00 }
                        ]
                    };
                }""")
                page.click("#copyAiTotalsBtn")
                page.wait_for_timeout(300)
                us_clip = page.evaluate("async () => await navigator.clipboard.readText()")
                assert "Bank: Bank Statement" in us_clip and "Mar 2026" in us_clip and "Est. Deductible" in us_clip and "Est. Tax:" not in us_clip and "PREVIEW SUMMARY ONLY" not in us_clip, us_clip

                # Gate 5b: Post-export banner visibility & hide on new load
                page.evaluate("() => { appState.isPro = false; setGlobalRegion('ZA', false); loadSampleStatement('fnb'); }")
                page.wait_for_timeout(450)
                page.wait_for_selector("#resultsWorkspace", state="visible", timeout=5000)
                page.evaluate("() => triggerExport('csv')")
                page.wait_for_selector("#postExportConfirmBanner", state="visible", timeout=5000)
                assert page.locator('#postExportConfirmBanner a[href="https://fulfillaudit.com/"]').count() == 1
                page.evaluate("() => loadSampleStatement('fnb')")
                page.wait_for_timeout(450)
                assert not page.is_visible("#postExportConfirmBanner"), "Post-export banner did not hide on new statement load"

                # Gate 7: Zero console/HTTP/page errors
                assert len(console_errors) == 0, f"Console errors at {vw}x{vh}: {console_errors}"
                assert len(bad_http_responses) == 0, f"Bad HTTP responses at {vw}x{vh}: {bad_http_responses}"
                assert len(page_errors) == 0, f"Page errors at {vw}x{vh}: {page_errors}"
                print(f"[PASS] Gates 3,4,5,7 at {vw}x{vh}: 0 overflow, strict clipboard read PASS, US/Pro/Free verified, 0 errors (ZA={len(clip)} chars)")
                ctx.close()
        finally:
            browser.close()


def main():
    os.chdir(ROOT)
    proc = subprocess.Popen(
        "npx wrangler dev --ip 127.0.0.1 --port 8787",
        cwd=ROOT,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        assert wait_for_port("127.0.0.1", 8787, timeout=45), "wrangler dev did not bind port 8787"
        gate_2_gemini_35_migration()
        gate_1_crawler_files_and_404()
        gate_6_zero_js_raw_static_html()
        gates_3_4_5_7_playwright()
        print("\n[ALL GATES PASSED] Hardened TaxClean ZA Verification Complete!")
    finally:
        subprocess.run(f"taskkill /F /T /PID {proc.pid}", shell=True, capture_output=True)


if __name__ == "__main__":
    main()
