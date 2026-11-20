import os
import re
import sys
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


def build_test_pdf(pages_lines) -> bytes:
    """Build a valid multi-page %PDF-1.4 parseable by PDF.js."""
    objects = []

    def add_obj(body: str) -> int:
        objects.append(body)
        return len(objects)

    add_obj("")
    add_obj("")
    font_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    info_id = add_obj("<< /Producer (TaxClean Simulation Harness) >>")

    page_ids = []
    for lines in pages_lines:
        cmds = ["BT", "/F1 9 Tf", "36 780 Td", "11 TL"]
        for i, line in enumerate(lines):
            if i == 0:
                cmds.append(f"({pdf_escape(line)}) Tj")
            else:
                cmds.append(f"T* ({pdf_escape(line)}) Tj")
        cmds.append("ET")
        stream_str = "\n".join(cmds)
        stream_bytes = stream_str.encode("latin-1", errors="replace")
        content_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_str}\nendstream")
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
        )
        page_ids.append(page_id)

    objects[0] = "<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [ {' '.join(f'{p} 0 R' for p in page_ids)} ] /Count {len(page_ids)} >>"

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
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info {info_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def parse_zar_ui(txt: str) -> float:
    cleaned = re.sub(r"[^0-9.\-−]", "", str(txt or "").replace("−", "-"))
    return float(cleaned) if cleaned else 0.0


def build_user_fnb_credit_card_pages():
    p1 = [
        "First National Bank",
        "FNB ASPIRE CREDIT ACCOUNT 4901 1555 3018 9004",
        "Copy Tax Invoice Page 1 of 3 Statement No.: 043",
        "Statement Date 05 Oct 2026 Payment Due Date 28 Oct 2026",
        "Account Summary Straight Facility Budget Facility",
        "Limit 5 000.00 0.00",
        "Opening Balance 2 530.84 0.00",
        "Used 13 827.06 0.00",
        "Interest / Fees 93.25 0.00",
        "Payments Received 13 573.05Cr 0.00",
        "Closing Balance 2 878.10 0.00",
        "Available Balance 627.00 0.00",
        "To Be Debited To Your Account 209.00",
    ]
    p2 = [
        "FNB ASPIRE CREDIT ACCOUNT 4901 1555 3018 9004 Page 2 of 3",
        "Items marked # are inclusive of VAT which totals R 11.99.",
        "Tran Date Transaction Details Straight Facility Budget Facility",
        "Opening Balance 2 530.84",
        "Card No. 4038 12** **** 0295",
        "01 Sep Hub Store Shelly Bea Un ZA 229.99",
        "01 Sep South Coast Action Spo Shelly Beach ZA 140.00",
        "07 Sep Arianos Tribal La199715 Phoenix ZA 200.00",
        "07 Sep Pnp Fam Port Shepstone Port Shepsto NZA 200.00",
        "07 Sep Ik *The Barn Owl Florid Durban ZA 37.40",
        "07 Sep Nandos Portshepstone U Kwazulu Nata lZA 120.00",
        "08 Sep Mcd Shelley Beach Shelley Beac hZA 257.20",
        "08 Sep South Coast Action Spo Shelly Beach ZA 42.00",
        "08 Sep South Coast Action Spo Shelly Beach ZA 140.00",
        "11 Sep Engen Bates S Station Port Shepsto nZA 54.90",
        "11 Sep Ray Nkonyeni Local Mun Margate ZA 340.00",
        "14 Sep Arianos Tribal La199715 Phoenix ZA 200.00",
        "14 Sep Xpresso Cafe Oribi Pla Port Shepsto nZA 14.00",
        "15 Sep Hippi Fish Cafe Margate ZA 95.00",
        "15 Sep Spar Ramsgate Kwazulu Nata lZA 71.48",
        "15 Sep Vida E Caffe Wildcoast Port Edward ZA 39.00",
        "16 Sep Xpresso Cafe Oribi Pla Port Shepsto nZA 14.00",
        "17 Sep Mcd Shelley Beach Shelley Beac hZA 119.60",
        "18 Sep Cinnabon Gateway - Si Umhlanga ZA 57.00",
        "18 Sep Green Supreme - Gaap Umhlanga ZA 180.00",
        "18 Sep Seattle Medstone Kwazulu Nata lZA 141.00",
        "19 Sep Nu Metro Gateway Mall Umhlanga ZA 16.50",
        "19 Sep Royal Tobacconist Mac Durban North ZA 80.00",
        "19 Sep Total On Broadway C Kz ZA 39.00",
        "22 Sep Xpresso Cafe Oribi Pla Port Shepsto nZA 14.00",
        "22 Sep Xpresso Cafe Shelly Be Shelly Beach ZA 14.00",
        "23 Sep Kfc Shelly Bea Un ZA 35.70",
        "24 Sep S2s*Bbconfectionery Portshepston ZA 133.50",
        "25 Sep Ok Express Marine Driv Port Shepsto nZA 15.99",
        "25 Sep Pnp Fam Port Shepstone Port Shepsto NZA 17.99",
        "27 Sep Tribal Medical 252200 Margate ZA 100.00",
        "27 Sep The Deli Ramsgate ZA 60.00",
        "28 Sep Arianos Tribal La199715 Phoenix ZA 240.00",
        "28 Sep Port Shepstone Bargain Port Shepsto nZA 517.99",
        "29 Sep South Coast Action Spo Shelly Beach ZA 70.00",
        "29 Sep South Coast Action Spo Shelly Beach ZA 74.00",
        "02 Oct Port Shepstone Bargain Port Shepsto nZA 335.84",
        "02 Oct Xpresso Cafe Oribi Pla Port Shepsto nZA 14.00",
        "Card Total 4 471.08",
        "Card No. 4901 15** **** 9012",
        "05 Sep Dl*Uber Eats Cpt 237.70",
        "05 Sep Dl*Uber Eats Cpt 314.20",
        "08 Sep Apple.Com/Bill Itunes.Com 124.99",
        "10 Sep Cash Adv 00348012 Vods6vrwv 1WQ 300.00",
        "10 Sep Pearson Shared Services London 5 500.00",
        "11 Sep Apple.Com/Bill Itunes.Com 199.99",
        "13 Sep Dl*Uber Eats Cpt 189.99",
        "17 Sep Hotel At Booking.Com Amsterdam 1 325.90",
        "18 Sep Dl*Uber Eats Cpt 170.00",
        "19 Sep Dl*Uber Cpt 35.99",
        "19 Sep Dl*Uber Cpt 38.14",
        "19 Sep Dl*Uber Cpt 50.00",
        "19 Sep Dl*Uber Cpt 58.08",
    ]
    # Simulate vector-outlined #Fee lines (no text description in pdf.js) exactly like real FNB PDF!
    p3 = [
        "FNB ASPIRE CREDIT ACCOUNT 4901 1555 3018 9004 Page 3 of 3",
        "Tran Date Transaction Details Straight Facility Budget Facility",
        "19 Sep Nu Metro Cape Town 240.00",
        "20 Sep Vodacom Bundles Johannesburg 242.00",
        "21 Sep 1sa 026z Vods5jmmx KYQ 100.00",
        "01 Oct Netflix.Com Los Gatos 229.00",
        "Card Total 9 355.98",
        "05 Oct 35.00",
        "05 Oct 30.00",
        "10 Sep 8.40",
        "21 Sep 10.50",
        "03 Oct 8.00",
        "05 Oct Interest On Credit Balance 0.01Cr",
        "05 Oct Interest 1.36",
        "09 Sep 1sa Spending Vodss57n6 VWQ 1 500.00Cr",
        "10 Sep 1sa Spending 0910 Vods95myg 2WQ 10 000.00Cr",
        "05 Oct 1sa Spending Vodszhszl R1Q 2 073.05Cr",
        "Closing Balance 2 878.10 0.00",
    ]
    return [p1, p2, p3]


def build_user_fnb_fusion_pages():
    p1 = [
        "First National Bank",
        "FNB Fusion Aspire Account : 63046857827",
        "Tax Invoice/Statement Number : 43 Statement Date : 30 September 2026",
        "Statement Balances",
        "Opening Balance 96.67 Dr",
        "Closing Balance 628.03 Cr",
        "# Inclusive of VAT @ 15.00% 25.51 Dr",
        "Total VAT (ZAR) 25.51 Dr",
        "Transactions in RAND (ZAR)",
        "Date Description Amount Balance Accrued Bank Charges",
        "01 Sep Schedule Trf To Invest Schedule Transfer 50.00 146.67",
        "09 Sep FNB App Transfer To Spending 1,500.00 1,646.67",
        "10 Sep Payshap Credit 2539A Nikhar Bechan 15,700.00Cr 14,053.33Cr",
        "10 Sep FNB App Transfer To Spending 0910 10,000.00 4,053.33Cr",
        "14 Sep FNB App Payment To Wedding Gift - Nik 5,000.00 946.67",
        "29 Sep FNB App Payment From Praj Gift Voucher 1,800.00Cr 853.33Cr",
        "30 Sep FNB App Prepaid Airtime 0768063638 20.00 833.33Cr 1.60",
        "30 Sep Int On Debit Balance 9.70 823.63Cr",
        "30 Sep 69.00 754.63Cr",
        "30 Sep 125.00 629.63Cr",
        "30 Sep 1.60 628.03Cr",
        "Closing Balance 628.03 Cr",
        "Turnover for Statement Period",
        "No. Credit Transactions 2 17,500.00 Cr",
        "No. Debit Transactions 9 16,775.30 Dr",
        "18 Sep Cr.int.rate 5,40000 0.00 628.03 Cr",
        "On 25 September 2026, the Prime Lending Rate changed to 10.75%. This may impact your facility.",
    ]
    return [p1]


def build_synthetic_suite():
    return [
        {
            "name": "User Regression: FNB Aspire Credit Card (3p, 65 rows)",
            "pages": build_user_fnb_credit_card_pages(),
            "expect_rows": 65,
            "expect_open": -2530.84,
            "expect_close": -2878.10,
            "expect_in": 13573.06,
            "expect_out": 13920.32,
            "expect_balanced": True,
            "assert_no_reconciled_when_unbalanced": False,
        },
        {
            "name": "User Regression: FNB Fusion Aspire Account (11 rows, unsigned Dr bals + #fees + rate traps)",
            "pages": build_user_fnb_fusion_pages(),
            "expect_rows": 11,
            "expect_open": -96.67,
            "expect_close": 628.03,
            "expect_in": 17500.00,
            "expect_out": 16775.30,
            "expect_balanced": True,
        },
        {
            "name": "Capitec Business Global One (brought/carried forward + fee col)",
            "pages": [[
                "Capitec Bank Business Account",
                "Opening Balance R 25,000.00",
                "Date Description Amount Balance",
                "2026-10-02 Balance Brought Forward 25,000.00",
                "2026-10-03 EFT Deposit Acme Logistics Inv-101 +42,000.00 67,000.00",
                "2026-10-05 Engen 1Stop N2 Diesel -1,450.00 65,550.00",
                "2026-10-06 Telkom Business Fibre -899.00 64,651.00",
                "2026-10-08 Monthly Admin Fee -85.00 64,566.00",
                "Closing Balance R 64,566.00",
            ]],
            "expect_rows": 4,
            "expect_open": 25000.00,
            "expect_close": 64566.00,
            "expect_balanced": True,
        },
        {
            "name": "Standard Bank Business (Kt/Dt + ## fees + ## no-date fee)",
            "pages": [[
                "Standard Bank Business Current Account 051001",
                "Opening Balance 10,000.00 Kt",
                "Tran Date Transaction Details Amount Balance",
                "2026-09-04 EFT CREDIT CLIENT ALPHA INV 88 22,500.00 Kt 32,500.00 Kt",
                "2026-09-07 VODACOM BUSINESS FIBRE 1,299.00 Dt 31,201.00 Kt",
                "##Monthly Management Fee 195.00 Dt 31,006.00 Kt",
                "Closing Balance 31,006.00 Kt",
            ]],
            "expect_rows": 3,
            "expect_open": 10000.00,
            "expect_close": 31006.00,
            "expect_balanced": True,
        },
        {
            "name": "Absa Cheque Account (space-grouped Cr/Dr)",
            "pages": [[
                "ABSA Bank Business Cheque Account 632005",
                "Opening Balance R 50 000.00 Cr",
                "Date Description Amount Balance",
                "10 Sep 2026 Settlement Yoco Payouts 18 400.00 Cr 68 400.00 Cr",
                "12 Sep 2026 Makro Commercial Supplies 6 400.00 Dr 62 000.00 Cr",
                "15 Sep 2026 Sasol Fleet Diesel 2 100.00 Dr 59 900.00 Cr",
                "Closing Balance R 59 900.00 Cr",
            ]],
            "expect_rows": 3,
            "expect_open": 50000.00,
            "expect_close": 59900.00,
            "expect_balanced": True,
        },
        {
            "name": "Nedbank, Investec, Discovery & TymeBank Checks",
            "pages": [[
                "TymeBank Everyday Business Account 678910",
                "Opening Balance R 12,000.00",
                "Date Description Amount Balance",
                "2026-10-01 Client Deposit Inv 909 +15,000.00 27,000.00",
                "2026-10-02 Builders Warehouse Hardware -3,250.50 23,749.50",
                "2026-10-04 OutSurance Business -1,499.50 22,250.00",
                "Closing Balance R 22,250.00",
            ]],
            "expect_rows": 3,
            "expect_open": 12000.00,
            "expect_close": 22250.00,
            "expect_balanced": True,
        },
        {
            "name": "Chase Sapphire Reserve Credit Card (US +charge / -payment convention)",
            "pages": [[
                "JPMORGAN CHASE SAPPHIRE RESERVE CARD STATEMENT",
                "Previous Balance $1,250.00",
                "Payments, Credits - $900.00",
                "Purchases + $415.75",
                "New Balance $765.75",
                "Interest Charge Calculation 21.49%",
                "Date Description Amount",
                "04/12/2026 PAYMENT, THANK YOU -900.00",
                "04/15/2026 AMAZON MKTP US*12AB 245.50",
                "04/18/2026 UBER TRIP HELP.UBER.COM 42.25",
                "04/20/2026 DELTA AIR LINES 128.00",
            ]],
            "expect_rows": 4,
            "expect_open": -1250.00,
            "expect_close": -765.75,
            "expect_in": 900.00,
            "expect_out": 415.75,
            "expect_balanced": True,
        },
        {
            "name": "Chase Checking + Multi-Line Wrapped Description",
            "pages": [[
                "JPMorgan Chase Bank, N.A.",
                "Beginning Balance $8,500.00",
                "DATE DESCRIPTION AMOUNT BALANCE",
                "05/02/2026 Stripe Transfer Payout 4,200.00 12,700.00",
                "05/04/2026 Card Purchase 05/03/2026 -320.00 12,380.00",
                "AWS Cloud Hosting US East",
                "05/09/2026 Wire Fee -25.00 12,355.00",
                "Ending Balance $12,355.00",
            ]],
            "expect_rows": 3,
            "expect_open": 8500.00,
            "expect_close": 12355.00,
            "expect_balanced": True,
        },
        {
            "name": "Barclays UK Business Current Account",
            "pages": [[
                "Barclays Bank UK PLC Sort Code 20-00-00",
                "Opening Balance £14,200.00",
                "Date Description Amount Balance",
                "03 Oct 2026 Client Remittance INV-301 £3,600.00 Cr £17,800.00",
                "05 Oct 2026 HMRC VAT Payment -£1,800.00 £16,000.00",
                "07 Oct 2026 Transport for London -£64.50 £15,935.50",
                "Closing Balance £15,935.50",
            ]],
            "expect_rows": 3,
            "expect_open": 14200.00,
            "expect_close": 15935.50,
            "expect_balanced": True,
        },
        {
            "name": "CommBank AU Business Transaction Account",
            "pages": [[
                "Commonwealth Bank of Australia",
                "Opening Balance $6,000.00 Cr",
                "Date Description Amount Balance",
                "02 Oct 2026 Osko Payment Invoice 44 2,400.00 Cr $8,400.00 Cr",
                "04 Oct 2026 Bunnings Warehouse -345.00 $8,055.00 Cr",
                "08 Oct 2026 Telstra Business -110.00 $7,945.00 Cr",
                "Closing Balance $7,945.00 Cr",
            ]],
            "expect_rows": 3,
            "expect_open": 6000.00,
            "expect_close": 7945.00,
            "expect_balanced": True,
        },
        {
            "name": "Sparkasse DE Kontoauszug (Euro dot-thousands & comma-decimal S/H)",
            "pages": [[
                "Sparkasse München Kontoauszug EUR",
                "Anfangssaldo 12.500,00 H",
                "Datum Verwendungszweck Betrag Kontostand",
                "02.10.2026 Gutschrift Rechnung 2026-11 3.450,00 H 15.950,00 H",
                "05.10.2026 Miete Bueroraum 1.250,00 S 14.700,00 H",
                "08.10.2026 Telekom Deutschland 89,50 S 14.610,50 H",
                "Endsaldo 14.610,50 H",
            ]],
            "expect_rows": 3,
            "expect_open": 12500.00,
            "expect_close": 14610.50,
            "expect_balanced": True,
        },
        {
            "name": "Nedbank Business Account (198765)",
            "pages": [[
                "Nedbank Business Current Account 198765",
                "Opening Balance R 18,400.00",
                "Date Description Amount Balance",
                "2026-10-02 EFT Credit Client Inv 55 +14,200.00 32,600.00",
                "2026-10-05 Takealot Business Supplies -2,100.00 30,500.00",
                "2026-10-08 Bank Fee -65.00 30,435.00",
                "Closing Balance R 30,435.00",
            ]],
            "expect_rows": 3,
            "expect_open": 18400.00,
            "expect_close": 30435.00,
            "expect_balanced": True,
        },
        {
            "name": "Investec Private Bank Account (580105 + wrapped narration)",
            "pages": [[
                "Investec Private Bank Account 580105",
                "Opening Balance R 45 000.00",
                "Date Description Amount Balance",
                "2026-10-01 Salary Inflow Partner Draw +35 000.00 80 000.00",
                "2026-10-03 Card Purchase 02/10/2026 -1 450.00 78 550.00",
                "Woolworths Cafe Sandton",
                "Closing Balance R 78 550.00",
            ]],
            "expect_rows": 2,
            "expect_open": 45000.00,
            "expect_close": 78550.00,
            "expect_balanced": True,
        },
        {
            "name": "Discovery Bank Credit Card (679000 + unsigned debt)",
            "pages": [[
                "Discovery Bank Credit Card Statement 679000",
                "CARD NO. 4555 **** 1234",
                "Opening Balance R 4,200.00",
                "Tran Date Transaction Details Amount",
                "03 Oct 2026 Card Repayment Received 2,000.00 Cr",
                "05 Oct 2026 Engen 1Stop Fuel 450.00",
                "07 Oct 2026 Checkers Sixty60 500.00",
                "Closing Balance R 3,150.00",
            ]],
            "expect_rows": 3,
            "expect_open": -4200.00,
            "expect_close": -3150.00,
            "expect_in": 2000.00,
            "expect_out": 950.00,
            "expect_balanced": True,
        },
        {
            "name": "American Express Business Platinum (US +charge / -autopay)",
            "pages": [[
                "AMERICAN EXPRESS BUSINESS PLATINUM STATEMENT",
                "Previous Balance $3,400.00",
                "New Balance $2,195.00",
                "Date Description Amount",
                "10/04/2026 AUTOPAY PAYMENT - THANK YOU -2,000.00",
                "10/06/2026 ADOBE CREATIVE CLOUD $59.99",
                "10/08/2026 DELTA AIR LINES $645.01",
                "10/10/2026 ANNUAL MEMBERSHIP FEE $90.00",
            ]],
            "expect_rows": 4,
            "expect_open": -3400.00,
            "expect_close": -2195.00,
            "expect_in": 2000.00,
            "expect_out": 795.00,
            "expect_balanced": True,
        },
        {
            "name": "Bank of America Business Checking (ignore Ending Daily Balance)",
            "pages": [[
                "BANK OF AMERICA BUSINESS ADVANTAGE",
                "Beginning Balance $15,000.00",
                "Ending Daily Balance Summary 16,500.00",
                "Date Description Amount Balance",
                "10/02/2026 Stripe Transfer Deposit 4,500.00 19,500.00",
                "10/04/2026 Microsoft Office 365 -1,375.00 18,125.00",
                "Ending Balance $18,125.00",
            ]],
            "expect_rows": 2,
            "expect_open": 15000.00,
            "expect_close": 18125.00,
            "expect_balanced": True,
        },
        {
            "name": "Nubank PJ Extrato (Portuguese BRL comma-decimal + Saldo do dia guard)",
            "pages": [[
                "NUBANK PJ EXTRATO CONTA CORRENTE",
                "Saldo inicial R$ 10.000,00",
                "Saldo do dia 05/10/2026 15.000,00",
                "Data Descricao Valor",
                "05/10/2026 PIX Recebido Cliente Alfa +5.000,00",
                "06/10/2026 PIX Enviado Fornecedor Beta -1.249,50",
                "Saldo final R$ 13.750,50",
            ]],
            "expect_rows": 2,
            "expect_open": 10000.00,
            "expect_close": 13750.50,
            "expect_balanced": True,
        },
        {
            "name": "Deliberately Missing-Row Statement (Banner must NOT claim reconciled)",
            "pages": [[
                "First National Bank",
                "Opening Balance R 5,000.00 Cr",
                "Tran Date Transaction Details Amount Balance",
                "2026-09-01 Takealot Order #1 -500.00 4,500.00 Cr",
                "2026-09-02 Vodacom Fibre -400.00 4,100.00 Cr",
                "2026-09-03 Sasol Fuel -300.00 3,800.00 Cr",
                "2026-09-04 Client Payment +2,000.00 5,800.00 Cr",
                "2026-09-05 Eskom Power -600.00 5,200.00 Cr",
                "2026-09-06 Checkers Groceries -200.00 5,000.00 Cr",
                "2026-09-07 City Power -350.00 4,650.00 Cr",
                "2026-09-08 OutSurance Fleet -450.00 4,200.00 Cr",
                "2026-09-09 ADT Security -250.00 3,950.00 Cr",
                "2026-09-10 Woolworths Staff -150.00 3,800.00 Cr",
                "2026-09-11 Telkom Fibre -300.00 3,500.00 Cr",
                "Closing Balance R 3,000.00 Cr",
            ]],
            "expect_rows": 11,
            "expect_open": 5000.00,
            "expect_close": 3000.00,
            "expect_balanced": False,
        },
    ]


REAL_SAMPLES_EXPECT = [
    ("samples/test 2.pdf", {"rows": 90, "open": 1515.84, "close": -2513.28, "in": 12015.00, "out": 16044.12}),
    ("samples/test 3.pdf", {"rows": 49, "open": -2507.76, "close": 1515.84, "in": 20000.79, "out": 15977.19}),
    ("samples/test 4.pdf", {"rows": 32, "open": -25.84, "close": 5.22, "in": 8811.88, "out": 8780.82}),
]


def upload_and_inspect(page, base_url: str, pdf_path: str):
    page.goto(base_url, wait_until="domcontentloaded")
    page.wait_for_selector("#pdfFileInput", state="attached", timeout=15000)
    # Wait for pdf.js CDN/local load
    page.wait_for_function("() => Boolean(window.pdfjsLib && typeof parseSABankText === 'function')", timeout=15000)
    page.locator("#pdfFileInput").set_input_files(pdf_path)
    page.wait_for_selector("#resultsWorkspace", state="visible", timeout=20000)
    return page.evaluate("""() => ({
        bank: document.getElementById('resBankBadge')?.innerText || '',
        info: document.getElementById('resPageInfo')?.innerText || '',
        status: document.getElementById('sumBalanceStatus')?.innerText || '',
        math: document.getElementById('sumBalanceMath')?.innerText || '',
        moneyIn: document.getElementById('sumMoneyIn')?.innerText || '',
        moneyOut: document.getElementById('sumMoneyOut')?.innerText || '',
        inputVat: document.getElementById('sumInputVat')?.innerText || '',
        bannerTitle: document.getElementById('inlinePaywallTitle')?.innerText || '',
        batch: {
            open: appState.currentBatch?.opening,
            close: appState.currentBatch?.closing,
            rowsLen: appState.currentBatch?.rows?.length,
            rows: (appState.currentBatch?.rows || []).map(r => ({
                date: r.date, desc: r.desc, amount: r.amount, cat: r.cat, vatType: r.vatType
            }))
        }
    })""")


def main():
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=WEBSITE_DIR))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    base_url = f"http://127.0.0.1:{port}/index.html"

    failures = []
    with tempfile.TemporaryDirectory() as tmpdir, sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True, args=["--disable-gpu", "--no-sandbox", "--disable-extensions"])
        # Note: use regular context (no bypass_csp) so real CSP headers/scripts are verified!
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()

        def check_case(name, res, exp):
            b = res["batch"]
            ok = True
            msgs = []
            if "expect_rows" in exp and b["rowsLen"] != exp["expect_rows"]:
                ok = False
                msgs.append(f"rows={b['rowsLen']} (expected {exp['expect_rows']})")
            if "rows" in exp and b["rowsLen"] != exp["rows"]:
                ok = False
                msgs.append(f"rows={b['rowsLen']} (expected {exp['rows']})")
            exp_o = exp.get("expect_open", exp.get("open"))
            exp_c = exp.get("expect_close", exp.get("close"))
            if exp_o is not None and abs(b["open"] - exp_o) > 0.02:
                ok = False
                msgs.append(f"open={b['open']} (expected {exp_o})")
            if exp_c is not None and abs(b["close"] - exp_c) > 0.02:
                ok = False
                msgs.append(f"close={b['close']} (expected {exp_c})")
            exp_in = exp.get("expect_in", exp.get("in"))
            exp_out = exp.get("expect_out", exp.get("out"))
            got_in = round(sum(r["amount"] for r in b["rows"] if r["amount"] > 0), 2)
            got_out = round(sum(-r["amount"] for r in b["rows"] if r["amount"] < 0), 2)
            if exp_in is not None and abs(got_in - exp_in) > 0.02:
                ok = False
                msgs.append(f"in={got_in} (expected {exp_in})")
            if exp_out is not None and abs(got_out - exp_out) > 0.02:
                ok = False
                msgs.append(f"out={got_out} (expected {exp_out})")
            if exp.get("expect_balanced") is True and "Balanced" not in res["status"]:
                ok = False
                msgs.append(f"status='{res['status']}' (expected Balanced)")
            if exp.get("expect_balanced") is False:
                if "Variance" not in res["status"]:
                    ok = False
                    msgs.append(f"status='{res['status']}' (expected Variance)")
                if "reconciled" in res["bannerTitle"].lower():
                    ok = False
                    msgs.append(f"bannerTitle='{res['bannerTitle']}' falsely claims reconciled!")

            mark = "[PASS]" if ok else "[FAIL]"
            print(f"{mark} {name} | rows={b['rowsLen']} | open={b['open']} -> close={b['close']} | {res['status']} | VAT={res['inputVat']}")
            if not ok:
                print("   DETAILS:", "; ".join(msgs))
                failures.append((name, msgs))
            return ok

        # 1. Synthetic multi-bank suite (including user's two exact statements)
        for idx, case in enumerate(build_synthetic_suite()):
            pdf_path = os.path.join(tmpdir, f"sim_{idx}.pdf")
            with open(pdf_path, "wb") as f:
                f.write(build_test_pdf(case["pages"]))
            res = upload_and_inspect(page, base_url, pdf_path)
            check_case(case["name"], res, case)
            # Extra tax-accuracy assertions on user's two statements
            if "FNB Aspire Credit Card" in case["name"]:
                repay_bad = [r for r in res["batch"]["rows"] if "1sa Spending" in r["desc"] and r["vatType"] != "Exempt"]
                if repay_bad:
                    failures.append((case["name"], [f"Credit card repayments marked taxable VAT: {repay_bad}"]))
                    print("   [FAIL] 1sa Spending marked VAT:", repay_bad)
            if "FNB Fusion Aspire Account" in case["name"]:
                fake_prime = [r for r in res["batch"]["rows"] if "Prime" in r["desc"] or "Cr.int" in r["desc"]]
                if fake_prime:
                    failures.append((case["name"], [f"Fake rate rows leaked: {fake_prime}"]))
                    print("   [FAIL] Fake rate rows:", fake_prime)
                got_vat = parse_zar_ui(res["inputVat"])
                if abs(got_vat - 28.12) > 0.05:
                    failures.append((case["name"], [f"Input VAT={got_vat}, expected 28.12"]))
                    print(f"   [FAIL] Input VAT={got_vat}, expected 28.12")

        # 2. Real PDFs in samples/
        for rel_path, exp in REAL_SAMPLES_EXPECT:
            full = os.path.join(ROOT_DIR, rel_path)
            if not os.path.exists(full):
                continue
            res = upload_and_inspect(page, base_url, full)
            exp2 = dict(exp, expect_balanced=True)
            check_case(f"Real PDF: {rel_path}", res, exp2)

        browser.close()

    print(f"\nSUMMARY: {len(build_synthetic_suite()) + len(REAL_SAMPLES_EXPECT) - len(failures)}/{len(build_synthetic_suite()) + len(REAL_SAMPLES_EXPECT)} passed, {len(failures)} failed.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
