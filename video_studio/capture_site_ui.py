"""Capture crisp 1920x1080 CSS-px (3840x2160 @2x DPR) real browser UI screenshots from website/index.html via Playwright."""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

from . import CACHE_DIR, WEBSITE_DIR

SITE_SHOTS_DIR = CACHE_DIR / "site_shots"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


_SYNTHETIC_ZA_SCRIPT = """
(() => {
  if (typeof setGlobalRegion === 'function') setGlobalRegion('ZA', false);
  // Hide any cookie/consent banner cleanly for studio captures
  document.querySelectorAll('[id*="cookie" i], [id*="consent" i], .toast, #toastBox').forEach(el => {
    el.style.display = 'none';
  });

  const rawRows = [
    { date: '2026-08-03', ref: 'EFT01', desc: 'EFT DEPOSIT - ACME LOGISTICS INV-4092', amount: 68400.00 },
    { date: '2026-08-05', ref: 'POS02', desc: 'ENGEN FOURWAYS SERVICE STATION DIESEL', amount: -1840.00 },
    { date: '2026-08-07', ref: 'DEB03', desc: 'TELKOM SA SOC LTD FIBRE DEBIT ORDER', amount: -1499.00 },
    { date: '2026-08-10', ref: 'FEE04', desc: 'FNB MONTHLY ACCOUNT & CASH HANDLING FEE', amount: -485.00 },
    { date: '2026-08-14', ref: 'POS05', desc: 'WOOLWORTHS CAFE SANDTON STAFF LUNCH', amount: -945.00 },
    { date: '2026-08-18', ref: 'INV06', desc: 'MAKRO CROWN MINES OFFICE EQUIPMENT TAX INV', amount: -14950.00 },
    { date: '2026-08-21', ref: 'EFT07', desc: 'EFT DEPOSIT - CAPE RETAIL GROUP INV-4108', amount: 115000.00 },
    { date: '2026-08-25', ref: 'TAX08', desc: 'SARS PAYE / UIF / SDL EMP201 EFILING', amount: -38450.00 },
    { date: '2026-09-02', ref: 'EFT09', desc: 'EFT DEPOSIT - NATAL FREIGHT CONTRACTORS', amount: 74200.00 },
    { date: '2026-09-06', ref: 'POS10', desc: 'SHELL ULTRA CITY N3 COMMERCIAL DIESEL', amount: -3620.00 },
    { date: '2026-09-12', ref: 'DEB11', desc: 'VODACOM BUSINESS LTE & MOBILE DATA', amount: -2350.00 },
    { date: '2026-09-19', ref: 'DEB12', desc: 'OUTSURANCE COMMERCIAL FLEET INSURANCE', amount: -4890.00 },
    { date: '2026-09-25', ref: 'TAX13', desc: 'SARS PAYE / UIF / SDL EMP201 EFILING', amount: -38450.00 },
    { date: '2026-10-04', ref: 'EFT14', desc: 'EFT DEPOSIT - GAUTENG ENGINEERING PROJECTS', amount: 89500.00 },
    { date: '2026-10-09', ref: 'POS15', desc: 'ENGEN COMMERCIAL FLEET CARD DIESEL', amount: -4120.00 },
    { date: '2026-10-15', ref: 'INV16', desc: 'TAKEALOT BUSINESS IT HARDWARE SUPPLIES', amount: -8750.00 },
    { date: '2026-10-20', ref: 'DEB17', desc: 'CITY POWER JOHANNESBURG ELECTRICITY', amount: -4280.00 },
    { date: '2026-10-25', ref: 'TAX18', desc: 'SARS PAYE / UIF / SDL EMP201 EFILING', amount: -38450.00 }
  ];

  const rows = rawRows.map((r, i) => {
    const cls = (typeof autoClassifyRow === 'function')
      ? autoClassifyRow(r.desc, r.amount)
      : { cat: 'General', code: '9999/000', vatType: 'Standard 15%' };
    return {
      date: r.date,
      ref: r.ref,
      desc: r.desc,
      cat: cls.cat,
      code: cls.code,
      amount: r.amount,
      vatType: cls.vatType
    };
  });

  const opening = 142850.00;
  const net = rows.reduce((s, r) => s + r.amount, 0);
  const closing = +(opening + net).toFixed(2);

  appState.isPro = true;
  finishParsingAndRender({
    bank: 'FNB Business Cheque Account (3 Months)',
    pages: 4,
    isOcrScan: false,
    engineStage: 'stage1_digital',
    requiresPro: false,
    opening: opening,
    closing: closing,
    forensics: [{
      fileName: 'FNB_Business_Aug_Oct_2026.pdf',
      producer: 'FNB Statement Engine v4.2',
      creator: 'FirstRand Document Services',
      eofCount: 1,
      tier: 'ok',
      label: 'Consistent',
      signals: [
        'Clean native bank PDF metadata (FNB Statement Engine v4.2)',
        '1 %%EOF marker (zero incremental post-save edits)',
        'Creation & modification timestamps verified'
      ]
    }],
    rows: rows
  });

  const chk = document.getElementById('glToggleCheck');
  if (chk && !chk.checked) {
    chk.checked = true;
    chk.dispatchEvent(new Event('change'));
  }
  const forBadge = document.getElementById('forPdfStatusBadge');
  if (forBadge) forBadge.textContent = 'Consistent';
  const forSub = document.getElementById('forPdfProducerSub');
  if (forSub) forSub.textContent = 'Producer: FNB Statement Engine · 1 %%EOF marker';
  const forBox = document.getElementById('forensicFindingsBox');
  if (forBox) {
    forBox.innerHTML = '<strong>FNB_Business_Aug_Oct_2026.pdf · Consistent</strong> · Producer: FirstRand Document Services · %%EOF markers: <strong>1</strong> · Mathematical Continuity: <strong style="color:#059669">R 0.00 variance (100% Balanced)</strong> · Date &amp; Sequence Anomalies: <strong>0</strong>.';
  }
})();
"""


def capture_all_site_screenshots(force: bool = False) -> dict[str, Path]:
    """Spin up local server for website/, capture real interactive UI states at 1920x1080 @2x DPR."""
    SITE_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    expected = [
        "site_hero.png",
        "site_hero_global.png",
        "site_banks.png",
        "site_exports_hub.png",
        "site_zero_upload_modal.png",
        "site_pricing_modal.png",
        "site_client_link_modal.png",
        "site_custom_cat_modal.png",
        "site_workspace_ledger.png",
        "site_workspace_vat201.png",
        "site_workspace_affordability.png",
        "site_workspace_forensic.png",
    ]
    if not force and all((SITE_SHOTS_DIR / name).exists() for name in expected):
        return {name: SITE_SHOTS_DIR / name for name in expected}

    handler = functools.partial(_QuietHandler, directory=str(WEBSITE_DIR))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=True)
            except Exception:
                browser = p.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
            ctx.add_init_script(
                """
                try { localStorage.setItem('tcza_cookie_consent', 'accepted'); } catch (e) {}
                const _hideConsent = () => {
                  document.querySelectorAll('div, section, aside').forEach(el => {
                    const tx = el.innerText || '';
                    if (/Privacy & Cookie Choice/i.test(tx) && tx.length < 400) el.style.setProperty('display', 'none', 'important');
                  });
                  // brand rule: no em-dashes in anything we put on screen
                  const tw = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
                  let n;
                  while ((n = tw.nextNode())) {
                    if (n.nodeValue && n.nodeValue.indexOf('\\u2014') >= 0) n.nodeValue = n.nodeValue.replace(/\\s*\\u2014\\s*/g, ' \\u00b7 ');
                  }
                };
                new MutationObserver(_hideConsent).observe(document.documentElement, {childList: true, subtree: true});
                setInterval(_hideConsent, 200);
                """
            )
            page = ctx.new_page()
            try:
                page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle", timeout=20000)
            except Exception:
                page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="load", timeout=60000)
            page.wait_for_timeout(900)

            # Dismiss cookie/telemetry popup once so screenshots stay clean
            page.evaluate("""
                localStorage.setItem('tcza_cookie_consent', 'accepted');
                const st = document.createElement('style');
                st.textContent = '#cookieConsentBanner, #cookieBanner, #privacyToast, .cookie-banner, .consent-banner { display: none !important; }';
                document.head.appendChild(st);
                document.querySelectorAll('div, section, aside').forEach(el => {
                    if (/Privacy & Cookie Choice/i.test(el.innerText || '') && el.innerText.length < 400) {
                        el.style.display = 'none';
                    }
                });
            """)

            # Capture Global US Hero before switching to ZA
            page.evaluate("if (typeof setGlobalRegion === 'function') setGlobalRegion('US', false); window.scrollTo(0, 0);")
            page.wait_for_timeout(250)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_hero_global.png"))

            # Switch to ZA (South Africa) for ZA Hero, Banks, Exports, Modals
            page.evaluate("if (typeof setGlobalRegion === 'function') setGlobalRegion('ZA', false); window.scrollTo(0, 0);")
            page.wait_for_timeout(300)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_hero.png"))

            # Supported SA Banks grid
            page.evaluate("document.getElementById('supportedBanksGrid').scrollIntoView({behavior:'instant', block:'center'})")
            page.wait_for_timeout(250)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_banks.png"))

            # Direct Cashbook & Tax Exports Hub
            page.evaluate("const el = document.querySelector('.format-hub-grid'); if(el) el.scrollIntoView({behavior:'instant', block:'center'});")
            page.wait_for_timeout(250)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_exports_hub.png"))

            # Zero-Upload Proof Modal
            # This modal is taller than 1080 css px: shoot it in a taller viewport, clip back to 1920x1080
            page.set_viewport_size({"width": 1920, "height": 1500})
            page.evaluate("window.scrollTo(0, 0); if(typeof openZeroUploadProofModal==='function') openZeroUploadProofModal();")
            page.wait_for_timeout(500)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_zero_upload_modal.png"), clip={"x": 0, "y": 210, "width": 1920, "height": 1080})
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'))")

            # Pricing Modal
            page.evaluate("if(typeof openPaywallModal==='function') openPaywallModal('Plans & Pricing');")
            page.wait_for_timeout(300)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_pricing_modal.png"))
            page.evaluate("document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'))")

            # Practice Client-Link Modal
            page.evaluate("""
                if(typeof openPracticeClientLinkModal==='function') openPracticeClientLinkModal();
                const firmInp = document.querySelector('#practiceClientLinkModal input[type="text"], #practiceFirmNameInput');
                if (firmInp) {
                    firmInp.value = 'Smith & Associates Chartered Accountants';
                    firmInp.dispatchEvent(new Event('input', { bubbles: true }));
                }
                const linkInp = document.getElementById('generatedPracticeLinkInput');
                if (linkInp) {
                    linkInp.value = 'https://taxcleanza.com/?firm=Smith+%26+Associates';
                }
            """)
            page.wait_for_timeout(300)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_client_link_modal.png"))
            page.evaluate("document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'))")

            # Populate clean balanced synthetic ZA B2B ledger
            page.evaluate(_SYNTHETIC_ZA_SCRIPT)
            page.wait_for_timeout(400)
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_workspace_ledger.png"))

            # Custom Category & Vendor Rule Modal over populated ledger
            page.evaluate("if(typeof openCustomCategoryModal==='function') openCustomCategoryModal();")
            page.wait_for_timeout(300)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_custom_cat_modal.png"))
            page.evaluate("document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'))")

            # SARS VAT201 Summary tab
            page.evaluate("if(typeof switchWorkspaceTab==='function') switchWorkspaceTab('vat201'); window.scrollTo(0, 120);")
            page.wait_for_timeout(350)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_workspace_vat201.png"))

            # 3-Month Affordability & Risk tab
            page.evaluate("if(typeof switchWorkspaceTab==='function') switchWorkspaceTab('affordability'); window.scrollTo(0, 120);")
            page.wait_for_timeout(350)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_workspace_affordability.png"))

            # Forensic & PoP Audit tab
            page.evaluate("if(typeof switchWorkspaceTab==='function') switchWorkspaceTab('forensic'); window.scrollTo(0, 120);")
            page.wait_for_timeout(350)
            page.screenshot(path=str(SITE_SHOTS_DIR / "site_workspace_forensic.png"))

            browser.close()
    finally:
        srv.shutdown()

    return {name: SITE_SHOTS_DIR / name for name in expected}


if __name__ == "__main__":
    res = capture_all_site_screenshots(force=True)
    for k, v in res.items():
        print(f"Captured {k}: {v.stat().st_size} bytes")

