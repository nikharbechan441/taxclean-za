import base64
import json
import os
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
WEBSITE_DIR = os.path.join(ROOT_DIR, "website")


def pdf_escape(s: str) -> str:
    return (
        str(s)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def build_test_pdf(
    pages_lines,
    producer="FNB Core Banking Engine",
    creator="First National Bank",
    creation_date="D:20261015090000+02'00'",
    mod_date="D:20261015090000+02'00'",
    extra_eof=0,
) -> bytes:
    """Builds a real, spec-compliant multi-page %PDF-1.4 file parseable by PDF.js."""
    objects = []

    def add_obj(body: str) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages, 3: Helvetica Font, 4: Info
    add_obj("")  # placeholder 1
    add_obj("")  # placeholder 2
    font_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    info_parts = []
    if producer is not None:
        info_parts.append(f"/Producer ({pdf_escape(producer)})")
    if creator is not None:
        info_parts.append(f"/Creator ({pdf_escape(creator)})")
    if creation_date is not None:
        info_parts.append(f"/CreationDate ({pdf_escape(creation_date)})")
    if mod_date is not None:
        info_parts.append(f"/ModDate ({pdf_escape(mod_date)})")
    info_id = add_obj("<< " + " ".join(info_parts) + " >>")

    page_ids = []
    for lines in pages_lines:
        stream_cmds = ["BT", "/F1 10 Tf", "40 760 Td", "14 TL"]
        for i, line in enumerate(lines):
            if i == 0:
                stream_cmds.append(f"({pdf_escape(line)}) Tj")
            else:
                stream_cmds.append(f"T* ({pdf_escape(line)}) Tj")
        stream_cmds.append("ET")
        stream_str = "\n".join(stream_cmds)
        stream_bytes = stream_str.encode("latin-1", errors="replace")
        content_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_str}\nendstream")
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
        )
        page_ids.append(page_id)

    objects[0] = "<< /Type /Catalog /Pages 2 0 R >>"
    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_ids)} >>"

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n{body}\nendobj\n".encode("latin-1"))

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    for _ in range(extra_eof):
        out.extend(b"% incremental comment\n%%EOF\n")
    return bytes(out)


def make_b64url_token(payload_dict: dict) -> str:
    raw = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"tcpro_{b64}.{'a' * 64}"


def run_suite():
    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    handler = partial(QuietHandler, directory=WEBSITE_DIR)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base_url = f"http://127.0.0.1:{port}/index.html"

    with tempfile.TemporaryDirectory() as tmpdir:
        stmt_clean_path = os.path.join(tmpdir, "fnb_clean_3p.pdf")
        stmt_canva_path = os.path.join(tmpdir, "canva_tampered_stmt.pdf")
        pop_vodacom_path = os.path.join(tmpdir, "pop_vodacom_clean.pdf")
        pop_makro_path = os.path.join(tmpdir, "pop_makro_mismatch_canva.pdf")
        pop_unmatched_path = os.path.join(tmpdir, "pop_unmatched.pdf")
        pop_extra4_path = os.path.join(tmpdir, "pop_extra4.pdf")

        stmt_rows_p1 = [
            "First National Bank - Business Cheque Statement",
            "Opening Balance: R 10,000.00",
            "2026-10-02 Client Payment Acme Invoice 5,000.00 15,000.00",
            "2026-10-05 EFT Payment Vodacom Fibre -1,200.00 13,800.00",
        ]
        stmt_rows_p2 = [
            "2026-10-06 EFT Payment Makro Wholesale -250.00 13,550.00",
        ]
        stmt_rows_p3 = [
            "2026-10-08 EFT Payment Takealot Stationery -450.00 13,100.00",
            "Closing Balance: R 13,100.00",
        ]

        with open(stmt_clean_path, "wb") as f:
            f.write(build_test_pdf([stmt_rows_p1, stmt_rows_p2, stmt_rows_p3]))

        with open(stmt_canva_path, "wb") as f:
            f.write(
                build_test_pdf(
                    [stmt_rows_p1 + stmt_rows_p2 + stmt_rows_p3],
                    producer="Canva PDF",
                    creator="Canva",
                    creation_date="D:20261015090000+02'00'",
                    mod_date="D:20261015113000+02'00'",
                    extra_eof=2,
                )
            )

        with open(pop_vodacom_path, "wb") as f:
            f.write(
                build_test_pdf(
                    [[
                        "FNB Proof of Payment Notification",
                        "Date: 2026-10-05",
                        "Beneficiary: Vodacom Fibre",
                        "Reference: Vodacom Fibre",
                        "Amount: R 1,200.00",
                    ]],
                    producer="FNB Core Banking Engine",
                )
            )

        with open(pop_makro_path, "wb") as f:
            f.write(
                build_test_pdf(
                    [[
                        "Proof of Payment Confirmation",
                        "Date: 2026-10-06",
                        "Beneficiary: Makro Wholesale",
                        "Reference: Makro",
                        "Amount: R 295.00",
                    ]],
                    producer="Canva PDF",
                    creator="Canva",
                )
            )

        with open(pop_unmatched_path, "wb") as f:
            f.write(
                build_test_pdf(
                    [[
                        "Proof of Payment",
                        "Date: 2026-10-09",
                        "Beneficiary: Unknown Vendor ZZZ",
                        "Amount: R 999.00",
                    ]],
                    producer="Nedbank Banking Portal",
                )
            )

        with open(pop_extra4_path, "wb") as f:
            f.write(
                build_test_pdf(
                    [["Proof of Payment", "Date: 2026-10-08", "Beneficiary: Takealot", "Amount: R 450.00"]]
                )
            )

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 860}, accept_downloads=True)
            page = context.new_page()

            # Stub telemetry & license verification so local run never hits external network
            page.route(
                "**/api/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({"ok": True, "valid": True}),
                ),
            )

            console_errors = []
            page_errors = []
            page.on(
                "console",
                lambda m: console_errors.append(m.text)
                if m.type == "error" and "Failed to load resource" not in m.text
                else None,
            )
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(base_url, wait_until="domcontentloaded")
            page.wait_for_function("() => typeof window.appState === 'object'")

            # -----------------------------------------------------------------
            # GATE A: Canonical SEO, Zero AdSense/Ad Slots, Crawl Hub Visible
            # -----------------------------------------------------------------
            gate_a = page.evaluate("""() => {
                const hub = document.getElementById('staticInternalCrawlHub');
                const details = Array.from(hub.querySelectorAll('details[data-hub-group]'));
                const anyNone = details.some(d => getComputedStyle(d).display === 'none');
                const openGroups = details.filter(d => d.hasAttribute('open')).map(d => d.getAttribute('data-hub-group'));
                return {
                    lang: document.documentElement.lang,
                    title: document.title,
                    desc: document.querySelector('meta[name="description"]')?.content || '',
                    adsenseMeta: !!document.querySelector('meta[name="google-adsense-account"]'),
                    heroAd: !!document.getElementById('heroNativeAd'),
                    wsAd: !!document.getElementById('workspaceNativeAd'),
                    insCount: document.querySelectorAll('ins.adsbygoogle').length,
                    detailCount: details.length,
                    anyNone,
                    openGroups: details.filter(d => d.hasAttribute('open')).map(d => d.getAttribute('data-hub-group')),
                    activeRegion: window.appState.region
                };
            }""")
            assert gate_a["lang"] in ("en", "en-ZA"), f"Unexpected html lang: {gate_a['lang']}"
            assert ("QuickBooks" in gate_a["title"] or "Excel" in gate_a["title"]) and "TaxClean" in gate_a["title"], gate_a["title"]
            assert ("30+ countries" in gate_a["desc"] or "balanced Excel" in gate_a["desc"]), gate_a["desc"]
            assert not gate_a["adsenseMeta"] and not gate_a["heroAd"] and not gate_a["wsAd"] and gate_a["insCount"] == 0, gate_a
            assert gate_a["detailCount"] >= 6 and not gate_a["anyNone"], gate_a
            assert len(gate_a["openGroups"]) == 1, gate_a

            page.evaluate("() => setGlobalRegion('ZA', false)")
            open_after_za = page.evaluate("""() => {
                const details = Array.from(document.querySelectorAll('#staticInternalCrawlHub details[data-hub-group]'));
                return {
                    anyNone: details.some(d => getComputedStyle(d).display === 'none'),
                    openGroups: details.filter(d => d.hasAttribute('open')).map(d => d.getAttribute('data-hub-group'))
                };
            }""")
            assert not open_after_za["anyNone"] and open_after_za["openGroups"] == ["ZA"], open_after_za

            page.evaluate("() => setGlobalRegion('US', false)")
            open_after_us = page.evaluate("""() => {
                const details = Array.from(document.querySelectorAll('#staticInternalCrawlHub details[data-hub-group]'));
                return {
                    anyNone: details.some(d => getComputedStyle(d).display === 'none'),
                    openGroups: details.filter(d => d.hasAttribute('open')).map(d => d.getAttribute('data-hub-group'))
                };
            }""")
            assert not open_after_us["anyNone"] and open_after_us["openGroups"] == ["US"], open_after_us
            page.evaluate("() => setGlobalRegion('ZA', false)")
            print("[PASS] Gate A: Unified canonical SEO, zero ad slots, all crawl hub <details> visible")

            # -----------------------------------------------------------------
            # GATE B: Region Switch (isSampleDemo swaps vs Real PDF preserved)
            # -----------------------------------------------------------------
            page.evaluate("() => loadSampleStatement('fnb')")
            page.wait_for_function("() => window.appState.currentBatch && window.appState.currentBatch.isSampleDemo === true")
            page.evaluate("() => setGlobalRegion('US', false)")
            sample_us_bank = page.evaluate("() => window.appState.currentBatch.bank")
            assert "USD" in sample_us_bank or "Chase" in sample_us_bank, f"Sample did not adapt to US: {sample_us_bank}"

            page.evaluate("() => setGlobalRegion('ZA', false)")
            page.evaluate("() => resetToDropzone()")
            page.set_input_files("#pdfFileInput", stmt_clean_path)
            page.wait_for_function("() => window.appState.currentBatch && !window.appState.currentBatch.isSampleDemo && window.appState.currentBatch.rows.length >= 4")
            stmt_info = page.evaluate("() => ({ bank: window.appState.currentBatch.bank, rows: window.appState.currentBatch.rows.length, pages: window.appState.currentBatch.pages })")
            assert "FNB" in stmt_info["bank"] and stmt_info["pages"] == 3, stmt_info

            page.evaluate("() => setGlobalRegion('US', false)")
            page.evaluate("() => setGlobalRegion('GB', false)")
            after_switch = page.evaluate("() => ({ bank: window.appState.currentBatch.bank, rows: window.appState.currentBatch.rows.length, sample: !!window.appState.currentBatch.isSampleDemo })")
            assert after_switch["bank"] == stmt_info["bank"] and after_switch["rows"] == stmt_info["rows"] and not after_switch["sample"], after_switch
            page.evaluate("() => setGlobalRegion('ZA', false)")
            print("[PASS] Gate B: Region switch rebuilds samples & preserves real uploaded PDF across regions")

            # -----------------------------------------------------------------
            # GATE C: 50-Page Pass Quota, Deduplication, Solo Escalation & Grandfathering
            # -----------------------------------------------------------------
            pass_tok = make_b64url_token({
                "email": "pass50@example.com",
                "plan": "pass",
                "sku": "pass",
                "orderRef": "TC-PASS50-TEST",
                "maxPages": 50,
                "maxStatements": None,
            })
            page.evaluate("""(tok) => {
                localStorage.clear();
                activateVerifiedProSession('pass50@example.com', 'Audit Firm', tok, 'pass', 'TC-PASS50-TEST', { maxPages: 50, maxStatements: null });
                window.appState.currentBatch = {
                    bank: 'Standard Bank Cheque #1001',
                    pages: 35,
                    isOcrScan: false,
                    requiresPro: false,
                    opening: 1000,
                    closing: 1500,
                    rows: [{ date: '2026-10-01', ref: 'R1', desc: 'Deposit', cat: 'Sales & Client Receipts', code: '1000/000', vatType: 'Standard', amount: 500 }]
                };
            }""", pass_tok)
            with page.expect_download() as dl1:
                page.evaluate("() => triggerExport('csv')")
            assert dl1.value.suggested_filename.endswith(".csv")
            # Re-export SAME statement in xero & forensic -> should deduplicate (stay 15/50p left)
            with page.expect_download():
                page.evaluate("() => triggerExport('xero')")
            with page.expect_download():
                page.evaluate("() => triggerExport('forensic')")
            meter_text = page.locator("#navUsageLabel").inner_text()
            assert "15/50p left" in meter_text, f"Expected 15/50p left after deduplicated exports, got: {meter_text}"

            # Load distinct 20p statement -> 35 + 20 = 55 > 50 -> paywall opens on 'solo'
            page.evaluate("""() => {
                window.appState.currentBatch = {
                    bank: 'Absa Cheque #2002',
                    pages: 20,
                    isOcrScan: false,
                    requiresPro: false,
                    opening: 2000,
                    closing: 2100,
                    rows: [{ date: '2026-10-02', ref: 'R2', desc: 'Deposit', cat: 'Sales & Client Receipts', code: '1000/000', vatType: 'Standard', amount: 100 }]
                };
                triggerExport('csv');
            }""")
            page.wait_for_function("() => document.getElementById('paywallModal').classList.contains('open')")
            pw_state = page.evaluate("() => ({ sku: window.appState.selectedSkuKey, exhausted: window.appState.passQuotaExhausted })")
            assert pw_state["sku"] == "solo" and pw_state["exhausted"] is True, pw_state
            page.evaluate("() => closeModal('paywallModal')")

            # Legacy token without maxPages property -> grandfathered unlimited
            legacy_tok = make_b64url_token({
                "email": "legacy@example.com",
                "plan": "pass",
                "sku": "pass",
                "orderRef": "TC-LEGACY-1",
            })
            page.evaluate("""(tok) => {
                activateVerifiedProSession('legacy@example.com', 'Legacy Corp', tok, 'pass', 'TC-LEGACY-1', null);
                window.appState.currentBatch = {
                    bank: 'FNB Mega Statement',
                    pages: 60,
                    isOcrScan: false,
                    requiresPro: false,
                    opening: 5000,
                    closing: 5200,
                    rows: [{ date: '2026-10-03', ref: 'R3', desc: 'Inflow', cat: 'Sales & Client Receipts', code: '1000/000', vatType: 'Standard', amount: 200 }]
                };
            }""", legacy_tok)
            leg_quota = page.evaluate("() => ({ maxP: window.appState.planMaxPages, exhausted: window.appState.passQuotaExhausted })")
            assert leg_quota["maxP"] is None and not leg_quota["exhausted"], leg_quota
            with page.expect_download() as dl_leg:
                page.evaluate("() => triggerExport('csv')")
            assert dl_leg.value.suggested_filename.endswith(".csv")
            print("[PASS] Gate C: 50-Page Pass allowance, deduplication, solo upgrade & legacy grandfathering verified")

            # -----------------------------------------------------------------
            # GATE D: Forensic PDF Screening (Clean vs Canva Editor)
            # -----------------------------------------------------------------
            page.evaluate("() => { signOutUser(true); localStorage.clear(); resetToDropzone(); }")
            page.set_input_files("#pdfFileInput", stmt_clean_path)
            page.wait_for_function("() => window.appState.currentBatch && window.appState.currentBatch.forensics && window.appState.currentBatch.forensics.length === 1")
            page.click("#wsTabForensic")
            clean_ui = page.evaluate("""() => ({
                pdfStatus: document.getElementById('forPdfStatusBadge').innerText.trim(),
                mathStatus: document.getElementById('forMathStatusBadge').innerText.trim(),
                anoms: document.getElementById('forAnomalyBadge').innerText.trim(),
                tabVisible: document.getElementById('forensicTabWrapper').style.display === 'block'
            })""")
            assert clean_ui["tabVisible"] and clean_ui["pdfStatus"] == "Consistent" and "Balanced" in clean_ui["mathStatus"] and clean_ui["anoms"] == "0", clean_ui

            page.evaluate("() => resetToDropzone()")
            page.set_input_files("#pdfFileInput", stmt_canva_path)
            page.wait_for_function("() => window.appState.currentBatch && window.appState.currentBatch.forensics && window.appState.currentBatch.forensics[0].tier === 'danger'")
            page.click("#wsTabForensic")
            canva_ui = page.evaluate("""() => ({
                pdfStatus: document.getElementById('forPdfStatusBadge').innerText.trim(),
                findings: document.getElementById('forensicFindingsBox').innerText
            })""")
            assert canva_ui["pdfStatus"] == "Attention Required" and "Canva" in canva_ui["findings"], canva_ui
            print("[PASS] Gate D: Forensic PDF metadata screening separates Clean Generator vs Canva Editor")

            # -----------------------------------------------------------------
            # GATE E: 1-50 Batch PoP Matcher, Drop Isolation & Forensic .xlsx Export
            # -----------------------------------------------------------------
            page.evaluate("() => resetToDropzone()")
            page.set_input_files("#pdfFileInput", stmt_clean_path)
            page.wait_for_function("() => window.appState.currentBatch && !window.appState.currentBatch.isSampleDemo")
            page.click("#wsTabForensic")

            # Check window dragenter suppression on Tab 4 (curtain must stay inactive)
            curtain_active = page.evaluate("""() => {
                const dt = new DataTransfer();
                dt.items.add(new File([new Uint8Array([37,80,68,70,45])], 'fake.pdf', { type: 'application/pdf' }));
                const ev = new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt });
                window.dispatchEvent(ev);
                return document.getElementById('globalDropCurtain').classList.contains('active');
            }""")
            assert curtain_active is False, "Global drop curtain activated while Tab 4 was open!"

            # Free tier: 4 PoPs should hit paywall pre-selecting 'pass'
            page.set_input_files("#popFileInput", [pop_vodacom_path, pop_makro_path, pop_unmatched_path, pop_extra4_path])
            page.wait_for_function("() => document.getElementById('paywallModal').classList.contains('open')")
            assert page.evaluate("() => window.appState.selectedSkuKey") == "pass"
            page.evaluate("() => closeModal('paywallModal')")

            # Free tier: 3 PoPs run 100% locally and reconcile accurately
            page.set_input_files("#popFileInput", [pop_vodacom_path, pop_makro_path, pop_unmatched_path])
            page.wait_for_function("() => window.appState.popAuditItems && window.appState.popAuditItems.length === 3 && document.getElementById('popResultsContainer').style.display === 'block'")
            pop_ui = page.evaluate("""() => ({
                badge: document.getElementById('forPopStatusBadge').innerText.trim(),
                matched: document.getElementById('popMatchedBody').innerText,
                flagged: document.getElementById('popFlaggedBody').innerText,
                unvouched: document.getElementById('popUnvouchedBody').innerText
            })""")
            assert pop_ui["badge"].startswith("1 /"), pop_ui
            assert "pop_vodacom_clean.pdf" in pop_ui["matched"] and "Vodacom" in pop_ui["matched"], pop_ui
            assert "Amount Mismatch" in pop_ui["flagged"] and "Canva" in pop_ui["flagged"] and "Unmatched PoP" in pop_ui["flagged"], pop_ui
            assert "Takealot" in pop_ui["unvouched"], pop_ui

            # Verify Forensic export gates when free, then exports sanitized .xlsx when Pro
            page.click("#exportForensicBtn")
            page.wait_for_function("() => document.getElementById('paywallModal').classList.contains('open')")
            assert page.evaluate("() => window.appState.selectedSkuKey") == "pass"
            page.evaluate("""(tok) => activateVerifiedProSession('audit@firm.co.za', 'Firm', tok, 'pass', 'TC-FOR-1', { maxPages: 50, maxStatements: null })""", pass_tok)
            with page.expect_download() as dl_for:
                page.click("#exportForensicBtn")
            xlsx_path = dl_for.value.path()
            assert dl_for.value.suggested_filename.endswith("_Forensic_PoP_Audit.xlsx"), dl_for.value.suggested_filename
            with open(xlsx_path, "rb") as xf:
                sig = xf.read(4)
                assert sig == b"PK\x03\x04", f"Invalid XLSX zip header: {sig}"
            print("[PASS] Gate E: Batch PoP matcher, Tab 4 dropzone isolation, 3-PoP free gate & .xlsx export verified")

            assert not console_errors, f"Console errors: {console_errors}"
            assert not page_errors, f"Page errors: {page_errors}"
            print("[PASS] 0 console errors & 0 page errors across all 5 gates!")
            browser.close()

    server.shutdown()


if __name__ == "__main__":
    run_suite()
