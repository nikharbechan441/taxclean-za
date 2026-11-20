"""YouTube video catalog for TaxClean (taxcleanza.com), v2 scripts.

Scripts follow video_studio/direction/script_sound_direction.md: short lines, concrete outcomes, claims
that match website/index.html, no em-dashes, web-only product, one series voice.
Each script block is split into short VO scenes (one sentence or two) so the picture changes every
~3 to 6 seconds; ui_spotlight scenes add sub-shots (camera/region/callout changes) inside a scene.
Screenshot regions are [center_x, center_y, width] in 1920x1080 css px; hl rects are [x, y, w, h].
"""

from __future__ import annotations

from typing import Any

from .compositor import AMBER, CYAN, EMERALD, EMERALD_GLOW, TEXT_WHITE

VOICE = "en-US-AndrewMultilingualNeural"
RATE = "+2%"

# screenshots
HERO = "site_hero.png"
LEDGER = "site_workspace_ledger.png"
EXPORTS = "site_exports_hub.png"
ZERO = "site_zero_upload_modal.png"
PRICING = "site_pricing_modal.png"
CLIENT = "site_client_link_modal.png"
CUSTOM = "site_custom_cat_modal.png"
VAT = "site_workspace_vat201.png"
AFFORD = "site_workspace_affordability.png"
FORENSIC = "site_workspace_forensic.png"


def sh(region, hl=None, callout=None, cursor=None, check=None, w=1.0, hl_at=0.7) -> dict[str, Any]:
    d: dict[str, Any] = {"region": region, "w": w}
    if hl:
        d["hl"] = hl
        d["hl_at"] = hl_at
    if callout:
        d["callout"] = callout
    if cursor:
        d["cursor"] = cursor
    if check:
        d["check"] = check
    return d


def co(badge, title, body="", key=None, step=None) -> dict[str, Any]:
    d: dict[str, Any] = {"badge": badge, "title": title, "body": body}
    if key:
        d["key"] = key
    if step:
        d["step"] = step
    return d


def cur(frm, to, click=1.5) -> dict[str, Any]:
    return {"from": list(frm), "to": list(to), "click": click}


def ui(pill, title, narration, screenshot, shots, hl_words=None, sfx=None, step=None, **kw) -> dict[str, Any]:
    sc: dict[str, Any] = {
        "template": "ui_spotlight",
        "chapter_pill": pill,
        "narration": narration,
        "payload": {"screenshot": screenshot, "shots": shots},
    }
    if title:
        sc["chapter_title"] = title
    if step:
        sc["payload"]["step"] = step
    if hl_words:
        sc["hl_words"] = hl_words
    if sfx:
        sc["sfx"] = sfx
    sc.update(kw)
    return sc


def hero(pill, title, narration, kicker, lines, sub, chips, visual, badge=None, hl_words=None, **kw) -> dict[str, Any]:
    sc: dict[str, Any] = {
        "template": "hook_hero",
        "chapter_pill": pill,
        "narration": narration,
        "payload": {
            "kicker": kicker,
            "headline_lines": lines,
            "subline": sub,
            "chips": chips,
            "visual": visual,
        },
    }
    if title:
        sc["chapter_title"] = title
    if badge:
        sc["payload"]["badge"] = badge
    if hl_words:
        sc["hl_words"] = hl_words
    sc.update(kw)
    return sc


def cta(pill, title, narration, headline, subline, button="Start free", **kw) -> dict[str, Any]:
    sc: dict[str, Any] = {
        "template": "cta_endcard",
        "chapter_pill": pill,
        "narration": narration,
        "payload": {"headline": headline, "subline": subline, "button": button, "url": "taxcleanza.com"},
        "sfx": [{"kind": "chime", "t": 0.3, "gain": 0.35}],
    }
    if title:
        sc["chapter_title"] = title
    sc.update(kw)
    return sc


def L(text, accent=False, color=None) -> dict[str, Any]:
    d: dict[str, Any] = {"text": text}
    if accent:
        d["accent"] = True
    if color:
        d["color"] = color
    return d


def chips(*items) -> list[dict[str, str]]:
    return [{"label": a, "tone": b} for a, b in items]


VIS_LEDGER = {"screenshot": LEDGER, "region": [1000, 740, 820]}
VIS_RECON = {"screenshot": LEDGER, "region": [720, 330, 800]}
VIS_HERO = {"screenshot": HERO, "region": [960, 500, 1180]}

VIDEOS: list[dict[str, Any]] = [
    # =====================================================================
    # V1: CHANNEL TRAILER
    # =====================================================================
    {
        "id": "intro_01_channel_trailer",
        "category": "intro",
        "voice": VOICE,
        "rate": RATE,
        "thumbnail": {
            "lines": [("PDF", TEXT_WHITE), ("TO", TEXT_WHITE), ("EXCEL", EMERALD_GLOW)],
            "sticker": "FREE",
            "screenshot": LEDGER,
            "region": [510, 300, 300],
            "circle": [480, 297, 100, 26],
            "arrow": [470, 640, 640, 520],
            "ba": True,
        },
        "youtube": {
            "title": "Stop Retyping Bank Statement PDFs Into Excel | TaxClean (In-Browser Converter)",
            "playlist": "TaxClean Introductions & Overviews",
            "description": (
                "Convert South African and global bank statement PDFs (FNB, Capitec, Standard Bank, Absa, Nedbank and more) "
                "into reconciled Excel, Xero, Sage Pastel, QuickBooks and VAT201 working papers, right in your browser.\n\n"
                "Nothing to install. No sign-up for your first 2 free statements."
            ),
            "pinned_comment": (
                "Try your first 2 bank statements free in your browser (no sign-up): https://taxcleanza.com\n\n"
                "Which bank's PDF gives you the biggest headache at month-end?"
            ),
            "tags": [
                "bank statement pdf to excel",
                "fnb pdf to excel",
                "capitec bank statement converter",
                "taxclean za",
                "sars vat201 working paper",
                "sage pastel bank import",
                "xero bank statement converter",
            ],
        },
        "scenes": [
            hero(
                "THE PROBLEM", "Sunday night, retyping",
                "It's Sunday night. You're retyping a bank statement into Excel.",
                "SUNDAY NIGHT, AGAIN",
                [L("Retyping"), L("bank PDFs?", accent=True)],
                "One wrong digit and the month stops balancing.",
                chips(("Manual copy and paste", "alert"), ("Month-end pressure", "alert")),
                VIS_LEDGER,
                badge={"label": "One wrong digit", "text": "R 0.01", "tone": "alert"},
                sfx=[{"kind": "tick", "t": 0.5, "gain": 0.3}, {"kind": "tick", "t": 0.8, "gain": 0.3}],
            ),
            ui(
                "THE PROBLEM", None,
                "One wrong digit, and the whole month doesn't balance.",
                LEDGER,
                [
                    sh([1180, 790, 1000], hl=[1120, 575, 425, 335],
                       callout=co("One wrong digit", "Every balance after it is wrong", "Spot it late, and you retype the month.", step="01")),
                ],
                hl_words=["wrong", "digit", "balance."],
                transition_in="whip",
            ),
            ui(
                "THE PROMISE", "TaxClean turns the PDF into a spreadsheet",
                "TaxClean turns that PDF into a clean spreadsheet.",
                HERO,
                [
                    sh([960, 470, 1150], hl=[800, 405, 340, 58],
                       callout=co("Drop in a statement", "PDF in, clean sheet out", "Digital PDFs, scans and phone photos.", step="02"),
                       cursor=cur((620, 640), (880, 432), 1.9)),
                ],
                hl_words=["clean", "spreadsheet."],
            ),
            ui(
                "THE PROMISE", None,
                "In your browser. The statement stays on your machine.",
                HERO,
                [
                    sh([960, 520, 1100], hl=[540, 488, 840, 42],
                       callout=co("Private by design", "Processed in your browser", "Digital PDFs are read on your own device.", step="03")),
                    sh([960, 640, 900], hl=[550, 616, 820, 46],
                       callout=co("Your output", "Excel, Xero, Pastel and more", "Pick the format your software wants.", step="03")),
                ],
                hl_words=["browser.", "machine."],
            ),
            ui(
                "PROOF", "Checked against the running balance",
                "Every line is checked against the running balance.",
                LEDGER,
                [
                    sh([1090, 800, 1000], hl=[1060, 575, 485, 440],
                       callout=co("Line by line", "Checked against the running balance", "", step="04")),
                ],
                hl_words=["running", "balance."],
            ),
            ui(
                "PROOF", None,
                "It matches to zero rand, or it tells you where it doesn't.",
                LEDGER,
                [
                    sh([516, 300, 560], hl=[375, 243, 282, 117],
                       callout=co("Reconciliation", "Balanced to R 0.00", "Or it points to the gap.", step="05"),
                       check={"at": [612, 306], "t": 1.3}),
                ],
                hl_words=["zero", "rand,"],
                sfx=[{"kind": "chime", "t": 1.5, "gain": 0.3}],
            ),
            ui(
                "EXPORTS", "Exports, VAT201 and payment slips",
                "Then export to Excel, Xero, Sage Pastel or QuickBooks.",
                EXPORTS,
                [
                    sh([960, 850, 1180], hl=[420, 732, 1080, 245],
                       callout=co("Direct exports", "Excel, Xero, Pastel, QuickBooks", "28 export formats in total.", step="06")),
                ],
                hl_words=["Excel,", "Xero,", "QuickBooks."],
            ),
            ui(
                "EXPORTS", None,
                "Build your VAT201 working paper.",
                VAT,
                [
                    sh([960, 640, 1150], hl=[399, 480, 1122, 270],
                       callout=co("VAT201 summary", "Boxes laid out like the return", "A working paper. Review before you file.", step="07")),
                ],
            ),
            ui(
                "EXPORTS", None,
                "Check up to fifty payment slips at once.",
                FORENSIC,
                [
                    sh([960, 790, 1150], hl=[399, 697, 1104, 170],
                       callout=co("Proof of payment", "Match up to 50 slips at once", "Against your statement outflows.", step="08")),
                ],
                hl_words=["fifty"],
            ),
            cta(
                "TRY IT FREE", "Try 2 statements free",
                "Your first two statements are free. Try it at taxcleanza.com.",
                "Try it free in your browser.",
                "2 free statements. No sign-up.",
                transition_in="scale",
            ),
        ],
    },
    # =====================================================================
    # V2: PRIVACY / ZERO UPLOAD
    # =====================================================================
    {
        "id": "intro_02_popia_zero_upload",
        "category": "intro",
        "voice": VOICE,
        "rate": RATE,
        "thumbnail": {
            "lines": [("ZERO", TEXT_WHITE), ("UPLOAD", EMERALD_GLOW)],
            "sticker": "IN-BROWSER",
            "screenshot": ZERO,
            "region": [1140, 468, 420],
            "circle": [1113, 396, 125, 20],
            "arrow": [470, 600, 650, 470],
        },
        "youtube": {
            "title": "Where Does Your Bank Statement PDF Go? Convert It Without Uploading | TaxClean",
            "playlist": "TaxClean Introductions & Overviews",
            "description": (
                "Many online PDF converters upload your client's bank statement to a server you have never seen. "
                "TaxClean reads digital statements inside your own browser, so the PDF does not leave your computer.\n\n"
                "Scanned pages use on-device reading too, and the optional AI help only runs if you choose it. "
                "Try it at https://taxcleanza.com."
            ),
            "pinned_comment": (
                "Test it yourself: open https://taxcleanza.com, switch on Airplane Mode, and convert a digital bank PDF. "
                "It still works. (Scanned pages use on-device reading; AI help is optional.)"
            ),
            "tags": [
                "private bank statement converter",
                "bank statement pdf to excel no upload",
                "offline bank statement converter",
                "accounting software privacy",
                "taxcleanza",
                "zero upload pdf to excel",
            ],
        },
        "scenes": [
            hero(
                "THE UPLOAD QUESTION", "Where did your PDF go?",
                "That bank statement you just uploaded. Where did it go?",
                "THE UPLOAD QUESTION",
                [L("Where did"), L("your PDF go?", accent=True)],
                "Think about what was inside it.",
                chips(("Account numbers", "alert"), ("Salaries", "alert"), ("Supplier payments", "alert")),
                VIS_LEDGER,
                badge={"label": "Uploaded to", "text": "???", "tone": "alert"},
            ),
            ui(
                "THE UPLOAD QUESTION", None,
                "Account numbers, salaries, supplier payments. Sitting on a server you've never seen.",
                LEDGER,
                [
                    sh([800, 800, 1000], hl=[375, 575, 760, 350],
                       callout=co("Inside one statement", "Every payment, in one file", "Names, amounts and balances.", step="01")),
                    sh([1200, 800, 900], hl=[1130, 575, 415, 335],
                       callout=co("On their server", "Sitting there, unseen", "Not a file you control.", step="01")),
                ],
                hl_words=["server"],
                transition_in="whip",
            ),
            {
                "template": "comparison_split",
                "chapter_pill": "THE DIFFERENCE",
                "chapter_title": "TaxClean works differently",
                "narration": "TaxClean works differently. It reads the statement inside your browser, on your own computer, so the PDF never leaves it.",
                "hl_words": ["browser,", "never"],
                "transition_in": "wipe",
                "sfx": [{"kind": "pop", "t": 0.7, "gain": 0.25}, {"kind": "chime", "t": 3.0, "gain": 0.28}],
                "payload": {
                    "title": "Where your statement is read",
                    "left": {
                        "tag": "Typical online converter",
                        "heading": "Uploaded to a server",
                        "items": ["PDF sent over the internet", "Stored on someone else's server", "You trust their retention", "Needs a connection"],
                    },
                    "right": {
                        "tag": "TaxClean",
                        "heading": "Read in your browser",
                        "items": ["PDF stays on your computer", "Digital PDFs read on-device", "Works offline for digital PDFs", "AI help only if you choose it"],
                        "hero": {"count_to": 0, "suffix": " uploads", "label": "of digital PDFs"},
                    },
                },
            },
            ui(
                "PROOF", "Test it in Airplane Mode",
                "Don't take our word for it. Open the page, switch to Airplane Mode, and convert a digital PDF.",
                ZERO,
                [
                    sh([960, 690, 980], hl=[605, 695, 711, 79],
                       callout=co("The offline test", "Open the page, then go offline", "Airplane Mode or Wi-Fi off.", step="02")),
                    sh([1215, 650, 620], hl=[1126, 620, 180, 40],
                       callout=co("On-device status", "Verify it live", "Check the connection yourself.", step="02"),
                       cursor=cur((1000, 760), (1215, 640), 1.2)),
                ],
                hl_words=["Airplane"],
            ),
            ui(
                "PROOF", None,
                "It still works. Scanned pages use on-device reading too, and AI help is optional.",
                ZERO,
                [
                    sh([1142, 480, 760], hl=[968, 370, 348, 215],
                       callout=co("Three stages", "Digital, scanned, optional AI", "AI help runs only with your approval.", step="03"),
                       check={"at": [1292, 398], "t": 0.9}),
                ],
                hl_words=["optional."],
            ),
            ui(
                "PRICING", "Two free, then simple pricing",
                "Two free statements to start. Then a seven-day pass for one hundred rand, with no subscription.",
                PRICING,
                [
                    sh([960, 400, 900], hl=[645, 296, 630, 340],
                       callout=co("Start free", "2 free statements", "Up to 5 pages each, no sign-up.", step="04")),
                    sh([960, 380, 640], hl=[858, 296, 204, 180],
                       callout=co("Seven-day pass", "R 100, once-off", "Up to 50 pages. No subscription.", step="04"),
                       cursor=cur((1100, 640), (960, 390), 1.6)),
                ],
                hl_words=["seven-day", "hundred"],
                transition_in="wipe",
            ),
            ui(
                "PRICING", None,
                "Or choose a monthly plan for firms.",
                PRICING,
                [
                    sh([960, 470, 880], hl=[645, 486, 203, 150],
                       callout=co("For firms", "Practice and Firm", "R 850 a month. 5 seats.", step="05")),
                ],
            ),
            cta(
                "TRY IT FREE", "Start at taxcleanza.com",
                "Keep client statements private. Start at taxcleanza.com.",
                "Keep statements private.",
                "2 free statements. No sign-up.",
                transition_in="scale",
            ),
        ],
    },
    # =====================================================================
    # V3: HOW TO - PDF TO EXCEL / XERO / PASTEL
    # =====================================================================
    {
        "id": "howto_01_pdf_to_excel_xero_pastel",
        "category": "howto",
        "voice": VOICE,
        "rate": RATE,
        "thumbnail": {
            "lines": [("PDF", TEXT_WHITE), ("TO", TEXT_WHITE), ("XERO", EMERALD_GLOW)],
            "sticker": "FREE",
            "screenshot": EXPORTS,
            "region": [1096, 800, 330],
            "circle": [1096, 811, 120, 17],
            "arrow": [470, 640, 650, 560],
            "ba": True,
        },
        "youtube": {
            "title": "How to Convert a Bank Statement PDF to Excel, Xero or Sage Pastel (Step by Step)",
            "playlist": "TaxClean How-To Tutorials",
            "description": (
                "Turn a bank statement PDF into a reconciled import file for Excel, Xero, Sage Pastel or QuickBooks, "
                "directly in your browser at https://taxcleanza.com.\n\n"
                "Works with digital PDFs, scanned pages and password-protected PDFs. Your first 2 statements are free."
            ),
            "pinned_comment": (
                "Follow along with your own statement (the first 2 are free, no sign-up): https://taxcleanza.com\n\n"
                "Tell us which export format you want to see next."
            ),
            "tags": [
                "how to convert bank statement pdf to excel",
                "fnb statement to xero",
                "capitec pdf to sage pastel",
                "password protected bank statement to excel",
                "taxclean tutorial",
            ],
        },
        "scenes": [
            hero(
                "HOW TO", "Bank PDF to Excel, Xero or Pastel",
                "Here's how to turn any bank PDF into a balanced import file for Excel, Xero or Pastel. Start to finish, in about a minute.",
                "STEP BY STEP",
                [L("Bank PDF to"), L("Excel, Xero", accent=True), L("or Pastel")],
                "Four steps. One clean import file.",
                chips(("1  Pick output", "ok"), ("2  Check balance", "ok"), ("3  Export", "ok")),
                VIS_RECON,
                badge={"label": "Reconciliation", "text": "R 0.00", "tone": "ok"},
                hl_words=["balanced", "minute."],
            ),
            ui(
                "STEP 1", "Step 1: Pick your output and drop the PDF",
                "Go to taxcleanza.com. Pick your output, like Xero or Sage Pastel.",
                HERO,
                [
                    sh([960, 560, 1000], hl=[540, 120, 840, 120],
                       callout=co("Step 1", "Go to taxcleanza.com", "Open it in any modern browser.", step="01")),
                    sh([960, 640, 860], hl=[550, 614, 820, 50],
                       callout=co("Pick your output", "Xero, Pastel or Excel", "22 more in the dropdown.", step="01"),
                       cursor=cur((700, 500), (985, 640), 1.2)),
                ],
                hl_words=["taxcleanza.com.", "Xero", "Pastel."],
                transition_in="whip",
            ),
            ui(
                "STEP 1", None,
                "Then drop in your statement. You can add several months at once.",
                HERO,
                [
                    sh([960, 480, 900], hl=[760, 405, 440, 58],
                       callout=co("Drop in the PDF", "Several months at once", "Drag files in, or click to select.", step="01"),
                       cursor=cur((1180, 600), (880, 432), 1.7)),
                ],
                hl_words=["several"],
            ),
            ui(
                "STEP 1", None,
                "Locked PDFs and scans work too.",
                HERO,
                [
                    sh([960, 560, 800], hl=[730, 566, 520, 44],
                       callout=co("Locked or scanned", "Still works", "Password PDFs, scans and photos.", step="01")),
                ],
                hl_words=["Locked", "scans"],
            ),
            ui(
                "STEP 2", "Step 2: Check the green card",
                "Check the green card. Balanced, zero rand, means no missing rows.",
                LEDGER,
                [
                    sh([516, 300, 640], hl=[375, 243, 282, 117],
                       callout=co("Step 2", "Balanced (R 0.00)", "No missing rows.", step="02"),
                       check={"at": [612, 306], "t": 1.4}),
                ],
                hl_words=["green", "zero"],
                sfx=[{"kind": "chime", "t": 1.6, "gain": 0.3}],
            ),
            ui(
                "STEP 2", None,
                "Turn on GL codes if your accounting software needs them.",
                LEDGER,
                [
                    sh([800, 640, 1000], hl=[875, 432, 130, 34],
                       callout=co("GL codes", "Show GL Codes", "For software that needs account codes.", step="02"),
                       cursor=cur((1100, 560), (900, 449), 1.6)),
                ],
                hl_words=["GL"],
            ),
            ui(
                "STEP 3", "Step 3: Add a custom category",
                "Add a custom category once.",
                CUSTOM,
                [
                    sh([960, 480, 760], hl=[715, 440, 490, 70],
                       callout=co("Step 3", "Add a custom category", "Name it once, reuse it.", step="03"),
                       cursor=cur((1120, 700), (950, 475), 1.4)),
                ],
                hl_words=["once."],
            ),
            ui(
                "STEP 3", None,
                "Set the VAT rate and a vendor keyword, and next month's statement sorts itself.",
                CUSTOM,
                [
                    sh([960, 540, 640], hl=[725, 515, 245, 62],
                       callout=co("VAT rate", "Pick the treatment", "15% standard, zero-rated or exempt.", step="03")),
                    sh([960, 620, 640], hl=[725, 598, 470, 82],
                       callout=co("Vendor keyword", "Next month sorts itself", "Matching rows get this category.", step="03"),
                       cursor=cur((1000, 520), (900, 638), 1.2)),
                ],
                hl_words=["VAT", "sorts"],
            ),
            ui(
                "STEP 4", "Step 4: Download the file",
                "Download the file.",
                LEDGER,
                [
                    sh([560, 240, 700], hl=[395, 172, 200, 42],
                       callout=co("Step 4", "Download the file", "One click from the ledger.", step="04"),
                       cursor=cur((900, 420), (500, 194), 1.2)),
                ],
            ),
            ui(
                "STEP 4", None,
                "Excel, Xero, Pastel, QuickBooks and more, with the exact column layout each one expects.",
                EXPORTS,
                [
                    sh([960, 850, 1150], hl=[420, 732, 1080, 245],
                       callout=co("28 export formats", "Built for each package", "The column layout your software expects.", step="04")),
                    sh([1100, 800, 700], hl=[967, 735, 259, 113],
                       callout=co("Xero", "Official bank feed layout", "Six-column CSV import.", step="04")),
                ],
                hl_words=["Excel,", "Xero,", "Pastel,", "QuickBooks"],
            ),
            cta(
                "TRY IT FREE", "Try it on your own statement",
                "Try it on your own statement. Two are free at taxcleanza.com.",
                "Try it on your own statement.",
                "2 free statements. No sign-up.",
                transition_in="scale",
            ),
        ],
    },
    # =====================================================================
    # V4: HOW TO - VAT201 + FORENSIC / POP AUDIT
    # =====================================================================
    {
        "id": "howto_02_sars_vat201_and_forensic_audit",
        "category": "howto",
        "voice": VOICE,
        "rate": RATE,
        "thumbnail": {
            "lines": [("VAT201", EMERALD_GLOW), ("WORKING", TEXT_WHITE), ("PAPER", TEXT_WHITE)],
            "sticker": "FREE",
            "screenshot": VAT,
            "region": [565, 705, 440],
            "circle": [472, 723, 86, 20],
            "arrow": [560, 660, 650, 480],
        },
        "youtube": {
            "title": "How to Build a VAT201 Working Paper and Check Proofs of Payment (In Your Browser)",
            "playlist": "TaxClean How-To Tutorials",
            "description": (
                "Build a VAT201 working paper from a bank statement and check up to 50 proofs of payment, "
                "right in your browser at https://taxcleanza.com.\n\n"
                "This is a working paper, not tax advice. Review before you file. "
                "The Forensic tab is a screening aid that flags signs a PDF was edited. It is not proof of fraud."
            ),
            "pinned_comment": "Build your first VAT201 summary free in your browser (2 statements, no sign-up): https://taxcleanza.com",
            "tags": [
                "vat201 working paper",
                "vat201 bank statement",
                "proof of payment reconciliation",
                "south africa vat201 excel",
                "taxcleanza",
            ],
        },
        "scenes": [
            hero(
                "HOW TO", "VAT201 and proof of payment checks",
                "VAT201 is due, and your working paper is a pile of statements.",
                "VAT201 SEASON",
                [L("VAT201 is due."), L("Now what?", accent=True)],
                "Your working paper is a pile of statements.",
                chips(("Statements everywhere", "alert"), ("Proofs of payment", "alert")),
                VIS_LEDGER,
                badge={"label": "Statements to sort", "count_to": 12, "suffix": "+", "tone": "alert"},
            ),
            ui(
                "HOW TO", None,
                "Here's how to build it, and check your proofs of payment, in under two minutes.",
                VAT,
                [
                    sh([960, 620, 1240], hl=[399, 480, 1122, 270],
                       callout=co("What you'll build", "A VAT201 working paper", "Plus a proof of payment check.")),
                    sh([960, 400, 1240], hl=[399, 172, 1122, 60],
                       callout=co("Under two minutes", "From statement to schedule", "")),
                ],
                transition_in="whip",
            ),
            ui(
                "STEP 1", "Step 1: Automatic VAT tagging",
                "Load a statement. TaxClean tags standard-rated items at fifteen percent.",
                LEDGER,
                [
                    sh([1180, 700, 900], hl=[1072, 574, 125, 440],
                       callout=co("Step 1", "15% standard-rated", "Tagged row by row.", step="01")),
                ],
                hl_words=["fifteen"],
            ),
            ui(
                "STEP 1", None,
                "It marks fuel as zero-rated, and leaves out SARS payments and internal transfers.",
                LEDGER,
                [
                    sh([1180, 640, 780], hl=[1072, 610, 140, 42],
                       callout=co("Fuel", "Zero-rated at 0%", "Engen and Shell rows.", step="01")),
                    sh([1000, 920, 1000], hl=[375, 898, 830, 44],
                       callout=co("Left out", "SARS payments and transfers", "Not claimed as input VAT.", step="01")),
                ],
                hl_words=["zero-rated,"],
            ),
            ui(
                "STEP 2", "Step 2: The VAT201 tab",
                "Open the VAT201 tab. Output tax, input tax, zero-rated totals and net VAT are laid out like the return.",
                VAT,
                [
                    sh([603, 285, 640], hl=[528, 270, 150, 34],
                       callout=co("Step 2", "Open the VAT201 tab", "", step="02"),
                       cursor=cur((900, 420), (603, 287), 1.0)),
                    sh([818, 552, 720], hl=[683, 480, 270, 144],
                       callout=co("Output tax", "Box 4 and 13", "On standard-rated sales.", step="02")),
                    sh([1100, 552, 760], hl=[968, 480, 270, 144],
                       callout=co("Input tax", "Claimable on purchases", "", step="02")),
                    sh([960, 690, 900], hl=[399, 640, 1122, 108],
                       callout=co("Net VAT", "Box 20", "Payable or refundable.", step="02")),
                ],
                hl_words=["VAT201", "net"],
            ),
            ui(
                "STEP 2", None,
                "Download the Excel schedule for your file.",
                VAT,
                [
                    sh([560, 445, 700], hl=[399, 430, 306, 36],
                       callout=co("Excel schedule", "Download for your file", "A working paper for your records.", step="02"),
                       cursor=cur((900, 560), (560, 449), 1.3)),
                ],
                hl_words=["Excel"],
            ),
            ui(
                "STEP 3", "Step 3: Forensic tab and PoP matching",
                "Switch to the Forensic tab. It flags signs a PDF was edited.",
                FORENSIC,
                [
                    sh([957, 285, 640], hl=[895, 270, 140, 34],
                       callout=co("Step 3", "Open the Forensic tab", "", step="03"),
                       cursor=cur((1180, 420), (957, 287), 1.0)),
                    sh([960, 530, 1150], hl=[399, 487, 1122, 100],
                       callout=co("Screening aid", "Flags signs of editing", "Not proof of fraud.", step="03")),
                ],
                hl_words=["Forensic", "edited."],
            ),
            ui(
                "STEP 3", None,
                "Drop in up to fifty proofs of payment and it matches them to the statement.",
                FORENSIC,
                [
                    sh([960, 790, 1150], hl=[417, 768, 1086, 84],
                       callout=co("Proof of payment", "Drop in up to 50", "Matched to statement outflows.", step="03"),
                       cursor=cur((1300, 960), (1436, 733), 1.7)),
                ],
                hl_words=["fifty"],
            ),
            ui(
                "BONUS", "Bonus: Affordability view",
                "Assessing a loan or lease? The three-month view shows monthly surplus and flags bounced debit orders.",
                AFFORD,
                [
                    sh([960, 560, 1150], hl=[399, 442, 1122, 103],
                       callout=co("Bonus", "Three-month affordability", "Monthly surplus at a glance.", step="04")),
                    sh([1380, 500, 760], hl=[1253, 442, 268, 103],
                       callout=co("Debit orders", "Bounces are flagged", "Dishonoured debits show up.", step="04")),
                    sh([960, 620, 1000], hl=[399, 562, 1122, 113],
                       callout=co("Month by month", "Inflow, outflow, net", "", step="04")),
                ],
                hl_words=["surplus", "bounced"],
            ),
            cta(
                "TRY IT FREE", "Build your first VAT201 free",
                "Build your first VAT201 summary free at taxcleanza.com. Review before you file.",
                "Build your VAT201 free.",
                "A working paper. Review before you file.",
                transition_in="scale",
            ),
        ],
    },
    # =====================================================================
    # V5: HOW TO - PRACTICE CLIENT LINK
    # =====================================================================
    {
        "id": "howto_03_practice_client_link",
        "category": "howto",
        "voice": VOICE,
        "rate": RATE,
        "thumbnail": {
            "lines": [("CLIENT", TEXT_WHITE), ("LINK", EMERALD_GLOW)],
            "sticker": "WHATSAPP",
            "screenshot": CLIENT,
            "region": [990, 585, 580],
            "circle": [1228, 579, 62, 20],
            "arrow": [440, 560, 650, 520],
        },
        "youtube": {
            "title": "Stop Chasing Client Bank Statements: Send a Link With Your Firm's Name",
            "playlist": "TaxClean How-To Tutorials",
            "description": (
                "Give clients a link with your firm's name on it. They open it, drop in their statement, and see it balance. "
                "The PDF is read in their browser and is not uploaded to TaxClean. Then they send you a clean Pastel, Xero or Excel file.\n\n"
                "The Practice plan is R 850 a month with 5 seats, unlimited statements and your branding. https://taxcleanza.com"
            ),
            "pinned_comment": "See the client link at https://taxcleanza.com (tap Client Link in the top bar).",
            "tags": [
                "accounting firm client onboarding",
                "collect client bank statements",
                "white label bank statement converter",
                "south african accounting tools",
                "taxcleanza practice plan",
            ],
        },
        "scenes": [
            hero(
                "FOR FIRMS", "Stop chasing client statements",
                "Chasing clients for bank statements, and getting a blurry photo instead? Give them a link with your firm's name on it.",
                "FOR ACCOUNTING FIRMS",
                [L("Stop chasing"), L("statements.", accent=True)],
                "Send a link with your firm's name on it.",
                chips(("Blurry photos", "alert"), ("statement (2).pdf", "alert"), ("Your own link", "ok")),
                {"screenshot": CLIENT, "region": [960, 540, 1100]},
                badge={"label": "Your firm's link", "text": "1 link", "tone": "ok"},
            ),
            ui(
                "STEP 1", "Step 1: Create your link",
                "Click Client Link. Type your firm's name.",
                HERO,
                [
                    sh([1500, 60, 700], hl=[1530, 12, 56, 36],
                       callout=co("Step 1", "Click Client Link", "In the top bar.", step="01"),
                       cursor=cur((1300, 260), (1557, 30), 1.4)),
                ],
                hl_words=["Client", "Link."],
                transition_in="whip",
            ),
            ui(
                "STEP 1", None,
                "TaxClean builds a link with your practice banner on it.",
                CLIENT,
                [
                    sh([960, 500, 760], hl=[645, 482, 630, 38],
                       callout=co("Your firm's name", "Type it once", "", step="01")),
                    sh([960, 570, 760], hl=[645, 543, 630, 54],
                       callout=co("Your link", "Built with your banner", "Ready to copy.", step="01"),
                       cursor=cur((1000, 700), (1228, 579), 1.4)),
                ],
                hl_words=["banner"],
            ),
            ui(
                "STEP 2", "Step 2: Share it",
                "Send it by WhatsApp or email. Your client needs no app and no password.",
                CLIENT,
                [
                    sh([800, 630, 700], hl=[645, 612, 313, 36],
                       callout=co("Step 2", "WhatsApp or email", "One click to share.", step="02"),
                       cursor=cur((1100, 760), (727, 628), 1.4)),
                    sh([960, 700, 720], hl=[645, 662, 630, 82],
                       callout=co("For your client", "No app, no password", "Just a link in their browser.", step="02")),
                ],
                hl_words=["WhatsApp", "email."],
            ),
            {
                "template": "workflow_bento",
                "chapter_pill": "STEP 3",
                "chapter_title": "Step 3: The client's side",
                "narration": "They open the link, drop in their statement, and see it balance.",
                "hl_words": ["balance."],
                "transition_in": "wipe",
                "sfx": [{"kind": "pop", "t": 0.5, "gain": 0.28}, {"kind": "pop", "t": 1.4, "gain": 0.28}, {"kind": "chime", "t": 2.4, "gain": 0.3}],
                "payload": {
                    "title": "What your client does",
                    "subtitle": "Three steps in their own browser",
                    "cards": [
                        {"step": "01", "title": "Open your link", "body": "They see your firm's name and a drop zone.",
                         "shot": {"screenshot": CLIENT, "region": [960, 500, 760]}},
                        {"step": "02", "title": "Drop the statement", "body": "The PDF is read in their browser.", "metric": {"count_to": 0, "suffix": " uploads"}},
                        {"step": "03", "title": "See it balance", "body": "The green card shows R 0.00.", "metric": "R 0.00"},
                    ],
                },
            },
            ui(
                "STEP 3", None,
                "The PDF is read in their browser, not uploaded to us.",
                HERO,
                [
                    sh([960, 520, 1050], hl=[540, 488, 840, 42],
                       callout=co("Private by default", "Read in their browser", "Not uploaded to TaxClean.", step="03")),
                ],
                hl_words=["browser,", "uploaded"],
            ),
            ui(
                "STEP 3", None,
                "Then they send you a clean Pastel, Xero or Excel file.",
                EXPORTS,
                [
                    sh([1100, 800, 880], hl=[967, 735, 259, 113],
                       callout=co("What you receive", "A clean import file", "Pastel, Xero or Excel.", step="03")),
                    sh([700, 910, 700], hl=[420, 861, 260, 113],
                       callout=co("Sage Pastel", "Partner and Business Cloud", "", step="03")),
                ],
                hl_words=["Pastel,", "Xero", "Excel"],
            ),
            ui(
                "PLAN", "The Practice plan",
                "The Practice plan is eight hundred and fifty rand a month. Five seats, unlimited statements, your branding.",
                PRICING,
                [
                    sh([745, 560, 760], hl=[645, 486, 203, 150],
                       callout=co("Practice and Firm", "R 850 a month", "5 seats. Unlimited statements.", step="04"),
                       check={"at": [830, 520], "t": 1.6}),
                    sh([960, 500, 1000], hl=[645, 486, 203, 150],
                       callout=co("Your branding", "White-label client link", "Plus unlimited statements.", step="04")),
                ],
                hl_words=["eight", "fifty", "Five", "seats,"],
                transition_in="wipe",
            ),
            cta(
                "TRY IT FREE", "See the client link",
                "See the client link at taxcleanza.com.",
                "See your client link.",
                "Tap Client Link at taxcleanza.com.",
                button="Open taxcleanza.com",
                transition_in="scale",
            ),
        ],
    },
]



def _auto_transitions(videos: list[dict[str, Any]]) -> None:
    """In-scene transitions: hook->UI whip, UI->UI same page match cut (camera carries over), other UI wipe,
    anything->CTA scale-through. Explicit scene["transition_in"] always wins."""
    for v in videos:
        scenes = v["scenes"]
        for i, sc in enumerate(scenes):
            if i == 0 or sc.get("transition_in"):
                continue
            prev = scenes[i - 1]
            if sc["template"] == "cta_endcard":
                sc["transition_in"] = "scale"
            elif prev["template"] == "hook_hero":
                sc["transition_in"] = "whip"
            elif (
                sc["template"] == "ui_spotlight"
                and prev["template"] == "ui_spotlight"
                and sc["payload"]["screenshot"] == prev["payload"]["screenshot"]
            ):
                sc["transition_in"] = "match"
                sc["payload"]["cam_in"] = list(prev["payload"]["shots"][-1]["region"])
            else:
                sc["transition_in"] = "wipe"


_auto_transitions(VIDEOS)
