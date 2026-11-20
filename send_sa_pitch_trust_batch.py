"""100% South African B2B outreach & warm reminder batch focused on pitching catch up jobs and client trust.

Reuses strict anti-ban circuit breaker, live Google/M365 MX+IPv4 check, live HTTPS 200 publication check,
[Gmail]/Sent Mail (readonly) verification, and per-send INBOX bounce scanning.
"""

from __future__ import annotations

import argparse
import datetime
import os
import random
import re
import smtplib
import ssl
import sys
import time
import urllib.request

from email_support_agent import (
    INBOX_DIR,
    LOG_FILE,
    PRIMARY_ACCOUNT,
    SMTP_HOST,
    SMTP_PORT,
    _connect_imap,
    get_app_password,
    log_event,
)
from send_worldwide_sunday import (
    AI_SLOP_PATTERN,
    CONSECUTIVE_SLOW_LIMIT,
    DASH_CHARS,
    EXISTING_DOMAINS_PATH,
    LEGACY_SUBSTRINGS,
    MAX_JITTER_SEC,
    MIN_JITTER_SEC,
    OPT_OUTS_PATH,
    SAFE_TODAY_VOLUME_CEILING,
    SENT_IDS_PATH,
    SLOW_SMTP_THRESHOLD_SEC,
    _load_json_list,
    _save_json,
    build_plain_message,
    check_circuit_breaker,
    imaplib_internaldate_to_local_date,
    scan_inbox_for_trouble,
    trip_circuit_breaker,
    verify_mx_and_ip,
)

EMAIL_REGEX = re.compile(r"^[a-z0-9._%+]+@[a-z0-9.]+\.[a-z]{2,}$")
SENT_FOLLOWUP_IDS_PATH = os.path.join(INBOX_DIR, "sent_followup_ids.json")
ALLOWED_EVENT_NEW = "SENT_OUTREACH_SA_CUSTOM"
ALLOWED_EVENT_FOLLOWUP = "SENT_FOLLOWUP_SA_PITCH_TRUST"

TARGETS = [
    # --- Group A: 6 Newly Researched South African Practices ---
    {
        "id": 925,
        "is_followup": False,
        "firm": "Chovia Accounting",
        "city": "Cape Town and Somerset West",
        "email": "info@choviaaccounting.com",
        "domain": "choviaaccounting.com",
        "live_path": "/",
        "subject": "Quoting messy catch up jobs at Chovia Accounting",
        "body": (
            "Hi there,\n\n"
            "When a new SME prospect talks to Chovia Accounting in Cape Town or Somerset West about fixing months of late VAT201 filings, "
            "the hardest part is often the 6 to 12 months of FNB, Standard Bank, or Capitec PDFs where live CSV history has already cut off. "
            "Turning that pile into balanced Xero or Sage Pastel imports in seconds on https://taxcleanza.com lets your team quote catch up work profitably without days of manual capture.\n\n"
            "It also helps reassure cautious business owners when onboarding. Every bank PDF stays inside your browser tab on your own machine with zero server uploads for POPIA peace of mind, "
            "and each row checks cleanly against the bank running balance down to R 0.00 variance.\n\n"
            "Your team can click the live FNB sample button on the homepage right away to see it work, or test 2 free conversions with no signup. Single statements are R49 and a 7 day pass is R100 via Yoco.\n\n"
            "Best,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not receive emails like this."
        ),
    },
    {
        "id": 926,
        "is_followup": False,
        "firm": "Booysen Accountants",
        "city": "Midstream and Centurion",
        "email": "info@booysengroup.co.za",
        "domain": "booysengroup.co.za",
        "live_path": "/",
        "subject": "Winning VAT backlog clients at Booysen Accountants",
        "body": (
            "Hi there,\n\n"
            "Business owners walking into Booysen Accountants around Midstream or Centurion with overdue books rarely bring clean bank exports, "
            "especially when Standard Bank Personal or older Nedbank accounts only give them PDFs. Using https://taxcleanza.com lets your staff convert full historical PDFs into Sage or Excel sheets in seconds, "
            "so you can take on backlog VAT and tax clients at clean margins without padding quotes for data typing.\n\n"
            "Clients also trust the numbers and the process faster because nothing leaves your screen. All PDF parsing runs locally inside the browser tab with zero server uploads to stay strictly POPIA safe, "
            "and the tool verifies opening and closing running balances to R 0.00 before export.\n\n"
            "If you want a quick look, there is a one click FNB sample statement right on the front page plus 2 free conversions with no login, with R49 single statements or R100 7 day passes via Yoco.\n\n"
            "Kind regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if this is not relevant for your practice."
        ),
    },
    {
        "id": 927,
        "is_followup": False,
        "firm": "Brendmo Accountants",
        "city": "Midrand and Centurion",
        "email": "help@brendmo.com",
        "domain": "brendmo.com",
        "live_path": "/",
        "subject": "Taking on catch up work at Brendmo Accountants",
        "body": (
            "Hi there,\n\n"
            "A lot of SAIPA and SAICA practices in Midrand and Centurion turn down messy SARS backlog prospects because retyping a year of Capitec or FNB PDFs into Xero or Sage eats too much senior time. "
            "At https://taxcleanza.com your team gets balanced bank CSV, OFX, or Excel sheets out of raw SA PDFs in seconds, making those catch up pitches fast and profitable to say yes to.\n\n"
            "Just as important for client trust, sensitive bank statements stay inside your own browser tab with zero server uploads for full POPIA confidence, "
            "and every line is proved against the statement running balance to R 0.00 variance.\n\n"
            "Your staff can test the live FNB sample right on the site and get 2 free conversions with no signup, while occasional one off statements are R49 or R100 for a 7 day pass through Yoco.\n\n"
            "Cheers,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "If you would prefer no other emails from me, reply opt out."
        ),
    },
    {
        "id": 928,
        "is_followup": False,
        "firm": "Hooper Accountants",
        "city": "Durban and Umhlanga",
        "email": "admin@hooperaccountants.co.za",
        "domain": "hooperaccountants.co.za",
        "live_path": "/",
        "subject": "KZN client bank PDFs for Sage Pastel",
        "body": (
            "Hi there,\n\n"
            "Hello from down the coast in Port Shepstone. When a Durban or Umhlanga business asks Hooper Accountants to sort out months of uncaptured Sage Pastel or payroll records using only PDF bank statements, "
            "you can convert every page at https://taxcleanza.com in seconds instead of spending half a day rekeying.\n\n"
            "That makes it much easier to pitch fixed fee catch up packages, and clients feel safe handing statements over because the PDF never uploads to any cloud server under POPIA. "
            "Every export also reconciles debits, credits, and running balances to R 0.00 before it touches Pastel.\n\n"
            "There is a live FNB sample button right on the page plus 2 free conversions with no account needed, and R49 single statement or R100 7 day options via Yoco when extra jobs arrive.\n\n"
            "Warm regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if this is not helpful for your Durban team."
        ),
    },
    {
        "id": 929,
        "is_followup": False,
        "firm": "CWCA",
        "city": "Bloemfontein",
        "email": "cw@cwca.co.za",
        "domain": "cwca.co.za",
        "live_path": "/",
        "subject": "Free State SME catch up jobs on Xero",
        "body": (
            "Hi there,\n\n"
            "For Free State SMEs coming to CWCA behind on their books, bank CSV downloads often stop at 90 days while tax submissions need a full 12 months of history. "
            "At https://taxcleanza.com your team can turn FNB, Absa, Standard Bank, Nedbank, or Capitec PDFs into clean Xero, Sage, or Excel imports in seconds so backlog onboarding stops slowing down pitches.\n\n"
            "Both your partners and your clients keep complete control over sensitive records because processing stays locally in browser memory with zero server uploads for POPIA compliance, "
            "backed by an exact R 0.00 running balance verification on every page.\n\n"
            "Click the sample statement button on the site to see the Xero and Pastel exports live, or try 2 free conversions with no signup before R49 single statements or R100 7 day passes.\n\n"
            "Best regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if you would rather not receive notes from me."
        ),
    },
    {
        "id": 930,
        "is_followup": False,
        "firm": "Total Accounting Solutions",
        "city": "Cape Town",
        "email": "info@totalaccounting.co.za",
        "domain": "totalaccounting.co.za",
        "live_path": "/",
        "subject": "Faster Pastel and Xero catch ups in Cape Town",
        "body": (
            "Hi there,\n\n"
            "When a prospective client brings Total Accounting Solutions a folder of PDF bank statements for a Sage Pastel or Xero cleanup, "
            "quoting the job without blowing your staff budget is tough. Using https://taxcleanza.com turns multi month SA bank PDFs into balanced import files in seconds so your team wins more cleanup work cleanly.\n\n"
            "Clients also love hearing that their bank statements never get sent to a third party server. Everything converts inside your own browser tab with zero server uploads for strict POPIA privacy, "
            "and each row ties out to R 0.00 against the bank running balance.\n\n"
            "You can press the live sample statement button on the homepage to check an FNB file immediately, test 2 conversions free with no signup, or pay R49 for a single statement or R100 for a 7 day pass.\n\n"
            "Kind regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out anytime if you do not want follow up emails."
        ),
    },
    # --- Group B: 15 Warm Single-Touch South African Reminder Practices (Last Emailed Oct 18-22) ---
    {
        "id": 118,
        "is_followup": True,
        "firm": "DigMe Solutions",
        "city": "Cape Town",
        "email": "info@digme.co.za",
        "domain": "digme.co.za",
        "live_path": "/",
        "subject": "Quick reminder on Xero PDF catch ups for DigMe Solutions",
        "body": (
            "Hi there,\n\n"
            "Quick reminder following my October note for your Cape Town Xero team at DigMe Solutions. We have just added a one click FNB sample statement button right on https://taxcleanza.com "
            "so you can test how fast a messy bank PDF turns into a clean Xero or Excel import without needing a file handy.\n\n"
            "SA practices use it mainly for two things right now: quoting profitable SARS VAT201 catch up jobs when bank CSV history cuts off, "
            "and winning client trust because bank PDFs process locally in browser memory with zero server uploads under POPIA and reconcile to R 0.00.\n\n"
            "You still get 2 free conversions with no signup, plus R49 per single statement or R100 for a 7 day pass via Yoco whenever a one off cleanup lands on your desk.\n\n"
            "Cheers,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "If this is not needed at DigMe, just reply opt out."
        ),
    },
    {
        "id": 328,
        "is_followup": True,
        "firm": "One Percent Accounting",
        "city": "Johannesburg",
        "email": "myhero@onepercentaccounting.co.za",
        "domain": "onepercentaccounting.co.za",
        "live_path": "/",
        "subject": "Following up on fixed fee catch ups at One Percent Accounting",
        "body": (
            "Hi there,\n\n"
            "Brief follow up to my October email for the team at One Percent Accounting. On fixed fee Xero and Sage packages, a new client bringing six months of Capitec or FNB PDFs "
            "can wreck margins fast, which is why we built a live FNB sample statement button onto https://taxcleanza.com so you can preview clean exports in seconds.\n\n"
            "Beyond quoting messy catch ups profitably, firms use it to give clients clear POPIA reassurance because nothing uploads to an external server, "
            "every row checks against the bank running balance to R 0.00, and practice plans even include a co branded client portal link.\n\n"
            "There is no signup to test 2 statements free, and occasional single statements cost R49 or R100 for a 7 day pass in ZAR.\n\n"
            "Best,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not get reminders from me."
        ),
    },
    {
        "id": 94,
        "is_followup": True,
        "firm": "Castelyn & Associates",
        "city": "Garsfontein, Pretoria East",
        "email": "info@castelynacc.co.za",
        "domain": "castelynacc.co.za",
        "live_path": "/",
        "subject": "Following up from Port Shepstone on SA bank PDFs",
        "body": (
            "Hi there,\n\n"
            "Quick follow up on my note from last month to Castelyn & Associates in Pretoria East. I wanted to mention we added a live sample FNB statement loader on https://taxcleanza.com "
            "so your team can see how quickly local SA bank PDFs convert into balanced Xero, Sage Pastel, or Excel files.\n\n"
            "When a small business approaches your practice months behind on VAT, being able to process Standard Bank or Absa PDFs in seconds makes pitching catch up engagements straightforward, "
            "while client trust stays intact since files stay inside your browser tab with zero uploads and a R 0.00 running balance proof.\n\n"
            "You can test 2 statements free with no account needed, and single statements are R49 or R100 for a 7 day pass through Yoco.\n\n"
            "Kind regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out anytime if this is not relevant for your team."
        ),
    },
    {
        "id": 97,
        "is_followup": True,
        "firm": "Yavele Consulting",
        "city": "Carlswald, Midrand",
        "email": "info@yaveleconsulting.co.za",
        "domain": "yaveleconsulting.co.za",
        "live_path": "/",
        "subject": "October follow up for Yavele Consulting on catch up PDFs",
        "body": (
            "Hi there,\n\n"
            "Brief reminder after my October note to Yavele Consulting in Midrand. If your advisory or bookkeeping team still sees prospective SME clients arrive with only PDF bank statements "
            "because bank feeds were never linked, you can now test a live FNB sample statement in one click on https://taxcleanza.com right now.\n\n"
            "Having that ready helps your team pitch backlog tax and Xero or Sage cleanups without eating manual typing hours, and keeps client trust high since banking PDFs process locally "
            "in browser memory with zero server uploads under POPIA and balance strictly to R 0.00.\n\n"
            "Two conversions remain free with no signup, with a R49 single statement option and R100 7 day pass available right in ZAR.\n\n"
            "Warm regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if you prefer no further emails."
        ),
    },
    {
        "id": 113,
        "is_followup": True,
        "firm": "Finleys Outsourced Business Services",
        "city": "Stellenbosch and Somerset West",
        "email": "info@finleys.co.za",
        "domain": "finleys.co.za",
        "live_path": "/contact",
        "subject": "Quick reminder for Finleys on client bank PDF onboarding",
        "body": (
            "Hi there,\n\n"
            "Following up briefly on my October email to Finleys across Stellenbosch and Somerset West. Since then we added an instant FNB sample button on https://taxcleanza.com "
            "so your outsourced accounting team can check our Xero and Sage Pastel export quality in under ten seconds.\n\n"
            "Firms tell us it helps twice during onboarding: first when pitching messy historical cleanups without pricing in manual statement typing, "
            "and second when winning trust from cautious owners because PDFs never upload to a server and every row ties to the running balance down to R 0.00.\n\n"
            "Feel free to run 2 free statements with no signup, and single statements are R49 or R100 for a 7 day pass via Yoco when extra jobs pop up.\n\n"
            "Best regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not hear from me again."
        ),
    },
    {
        "id": 171,
        "is_followup": True,
        "firm": "The Whitecross Group",
        "city": "Bedfordview",
        "email": "info@whitecrossgroup.co.za",
        "domain": "whitecrossgroup.co.za",
        "live_path": "/",
        "subject": "Reminder on PDF bank statements for The Whitecross Group",
        "body": (
            "Hi there,\n\n"
            "Quick reminder following my October note for your Bedfordview team at The Whitecross Group. Whenever an accounting or valuation client only holds old FNB, Nedbank, or Standard Bank PDFs, "
            "you can test our one click sample statement loader at https://taxcleanza.com to see clean Xero, Sage, and Excel sheets produced immediately.\n\n"
            "It lets advisory teams say yes to catch up engagements faster and protect margins, while building client confidence because zero banking files leave your local browser under POPIA "
            "and every line checks against the bank running balance to R 0.00.\n\n"
            "You get 2 free conversions without creating an account, plus R49 single statement and R100 7 day pass options in South African Rand.\n\n"
            "Regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if this is not useful for your team."
        ),
    },
    {
        "id": 58,
        "is_followup": True,
        "firm": "M&J Consultants",
        "city": "Claremont, Cape Town",
        "email": "info@mjconsultants.co.za",
        "domain": "mjconsultants.co.za",
        "live_path": "/",
        "subject": "Follow up on SARS catch up PDFs at M&J Consultants",
        "body": (
            "Hi there,\n\n"
            "Following up briefly on my note last month to M&J Consultants in Claremont. We recently placed a live FNB sample statement button directly on https://taxcleanza.com "
            "so you can inspect balanced Sage Pastel, Xero, and Excel outputs before touching a single client PDF.\n\n"
            "When business owners come in behind on CIPC or SARS VAT submissions with nothing except bank PDFs, your team can pitch the cleanup cleanly without hours of capture "
            "and assure clients their records never touch an external server for POPIA compliance, verified to R 0.00 variance.\n\n"
            "Two conversions are free with no signup required, and one off statements are R49, or R100 for a 7 day pass via Yoco.\n\n"
            "Thanks,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if you prefer no more notes."
        ),
    },
    {
        "id": 72,
        "is_followup": True,
        "firm": "Fenns Incorporated",
        "city": "Mossel Bay and George",
        "email": "office@fenns.co.za",
        "domain": "fenns.co.za",
        "live_path": "/contact",
        "subject": "October follow up for Fenns Inc on audit ready bank PDFs",
        "body": (
            "Hi there,\n\n"
            "Quick reminder after my October note to Fenns Incorporated across Mossel Bay and George. If your audit, tax, or bookkeeping teams get handed historical bank PDFs "
            "for annual financial statements or VAT checks, https://taxcleanza.com now has a one click FNB sample loader right on the front page.\n\n"
            "Practices find it helpful both when quoting backlog cleanup projects accurately and when reassuring clients on confidentiality: every PDF processes locally inside the browser tab "
            "with zero server uploads under POPIA and ties opening to closing running balances at R 0.00.\n\n"
            "You can test 2 statements free with no signup, or run occasional statements at R49 single or R100 for a 7 day pass.\n\n"
            "Kind regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not receive emails like this."
        ),
    },
    {
        "id": 36,
        "is_followup": True,
        "firm": "Treadstone Consulting",
        "city": "East London",
        "email": "dontpanic@treadstone.co.za",
        "domain": "treadstone.co.za",
        "live_path": "/contact",
        "subject": "Quick reminder on Sage Pastel PDFs for Treadstone",
        "body": (
            "Hi there,\n\n"
            "Brief follow up to my October email for your East London team at Treadstone Consulting. Since I wrote last, we added an instant FNB sample button on https://taxcleanza.com "
            "so you can test our balanced Sage Pastel and Xero exports right in your browser.\n\n"
            "For firms onboarding SMEs from old spreadsheets or missing CSV feeds, it makes pitching catch up jobs painless and gives clients real confidence that their banking PDFs "
            "never upload to a cloud server under POPIA, with every row verified to R 0.00 running balance accuracy.\n\n"
            "Two conversions are still free with no account needed, followed by R49 for a single statement or R100 for a 7 day pass via Yoco.\n\n"
            "Cheers,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out anytime if this does not fit your practice."
        ),
    },
    {
        "id": 337,
        "is_followup": True,
        "firm": "Go2 Accounting",
        "city": "Pretoria",
        "email": "info@go2accounting.co.za",
        "domain": "go2accounting.co.za",
        "live_path": "/contact",
        "subject": "Follow up on SA bank PDFs at Go2 Accounting",
        "body": (
            "Hi there,\n\n"
            "Quick reminder following my note last month for your Pretoria team at Go2 Accounting. We just made it easy to preview https://taxcleanza.com without uploading anything first "
            "using a live FNB sample statement button right on the landing page.\n\n"
            "When a Pretoria SME asks you to bring 9 or 12 months of Capitec or Standard Bank books onto Sage, having PDFs convert in seconds helps your team pitch catch up packages confidently, "
            "while POPIA zero upload browser processing and R 0.00 balance checks keep client trust solid.\n\n"
            "Your team gets 2 free conversions with no login, and occasional one off statements are R49 or R100 for a 7 day pass.\n\n"
            "Warm regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if you prefer not to get emails from me."
        ),
    },
    {
        "id": 160,
        "is_followup": True,
        "firm": "Accensis Umhlanga",
        "city": "Umhlanga",
        "email": "info@accensis.co.za",
        "domain": "accensis.co.za",
        "live_path": "/contact",
        "subject": "Reminder from KZN for Accensis on local PDF conversion",
        "body": (
            "Hi there,\n\n"
            "Quick follow up from down in Port Shepstone after my October note to Accensis Umhlanga. If your tax or Sage accounting team wants a fast look before the next deadline rush, "
            "you can load our live FNB sample statement in one click on https://taxcleanza.com before sending a quote.\n\n"
            "It lets staff clear historical bank PDFs during new client onboarding in seconds rather than quoting days of capture, "
            "and protects client trust completely because statements convert inside your local browser memory with zero server uploads and R 0.00 running balance verification.\n\n"
            "Testing 2 conversions is free with no signup, with R49 single statements and R100 7 day passes handled locally via Yoco.\n\n"
            "Best regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if this is not helpful for your Umhlanga office."
        ),
    },
    {
        "id": 77,
        "is_followup": True,
        "firm": "Colenbrander Inc.",
        "city": "Hilton and Pietermaritzburg",
        "email": "info@colenbrander.co.za",
        "domain": "colenbrander.co.za",
        "live_path": "/",
        "subject": "Follow up for Colenbrander Inc on client bank PDFs",
        "body": (
            "Hi there,\n\n"
            "Brief reminder after my October email to Colenbrander Inc. across Hilton and Pietermaritzburg. We added a live sample FNB statement loader directly onto https://taxcleanza.com "
            "so your KZN team can inspect balanced Sage and Excel bank schedules in five seconds.\n\n"
            "When businesses come to your practice behind on SARS VAT or annual accounts with only bank PDFs, faster cleanup turnaround strengthens your pitch, "
            "and client trust stays front and centre since zero banking data touches external servers under POPIA and every line reconciles to R 0.00.\n\n"
            "You can test 2 statements free without registering, and occasional statements cost R49 single or R100 for a 7 day pass.\n\n"
            "Kind regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you prefer no further notes from me."
        ),
    },
    {
        "id": 95,
        "is_followup": True,
        "firm": "Stelios Group",
        "city": "Pretoria",
        "email": "info@steliosgroup.co.za",
        "domain": "steliosgroup.co.za",
        "live_path": "/",
        "subject": "Quick reminder for Stelios Group on bank PDF imports",
        "body": (
            "Hi there,\n\n"
            "Following up briefly on my October note to Stelios Group in Pretoria. We have now put a live FNB sample statement button right on https://taxcleanza.com "
            "so your bookkeeping and tax team can check our Sage Pastel and Excel export quality without hunting for a test file.\n\n"
            "It gives practices a clean way to take on catch up SME clients without burning capture hours, while giving business owners complete POPIA confidence "
            "that statements stay inside your own browser tab with zero server uploads and exact R 0.00 running balance proof.\n\n"
            "Two conversions are free with no signup, and single statements are R49 or R100 for a 7 day pass in ZAR.\n\n"
            "Regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Just reply opt out if this is not relevant at Stelios Group."
        ),
    },
    {
        "id": 116,
        "is_followup": True,
        "firm": "Francis Reed & Co.",
        "city": "Gqeberha",
        "email": "enquiries@frco.co.za",
        "domain": "frco.co.za",
        "live_path": "/",
        "subject": "October reminder for Francis Reed & Co on SA bank PDFs",
        "body": (
            "Hi there,\n\n"
            "Quick reminder following my October note to Francis Reed & Co. in Gqeberha. Since last month we placed a one click FNB sample loader on https://taxcleanza.com "
            "so your chartered accounting and tax team can check balanced Sage and Excel output immediately.\n\n"
            "Whenever a business approaches your firm behind on books or VAT201 filings with only PDF statements, converting months of lines in seconds lets you quote catch ups confidently, "
            "while client trust holds firm because PDFs stay strictly inside your browser with zero cloud uploads and R 0.00 balance verification.\n\n"
            "Testing 2 conversions is free with no account required, with R49 single statement and R100 7 day passes ready in Yoco.\n\n"
            "Warm regards,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would prefer not to receive emails from me."
        ),
    },
    {
        "id": 330,
        "is_followup": True,
        "firm": "Tidy Books Accounting",
        "city": "Gqeberha",
        "email": "info@tidybooks.co.za",
        "domain": "tidybooks.co.za",
        "live_path": "/",
        "subject": "Quick reminder on backlog PDFs at Tidy Books Accounting",
        "body": (
            "Hi there,\n\n"
            "Brief follow up to my October note for your Gqeberha team at Tidy Books Accounting. We just added a live FNB sample statement button onto https://taxcleanza.com "
            "so you can check how cleanly bank PDFs turn into balanced Sage, Xero, or Excel sheets in seconds.\n\n"
            "For busy SME bookkeepers, it helps win messy catch up clients at healthy fixed margins without hours of retyping, "
            "and reassures clients on POPIA privacy because files never leave your browser tab and every row reconciles to R 0.00.\n\n"
            "You still get 2 free conversions with no signup, plus R49 per single statement or R100 for a 7 day pass through Yoco.\n\n"
            "Best,\n"
            "Nikhar Bechan\n"
            "Founder, TaxClean ZA\n"
            "Port Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not hear from me again."
        ),
    },
]


def _load_today_sent_sa_keys() -> set[str]:
    """Loads today's sent SA outreach recipient emails for safe --resume support."""
    sent_today: set[str] = set()
    today_prefix = datetime.date.today().isoformat()
    for ev in _load_json_list(LOG_FILE):
        if not isinstance(ev, dict):
            continue
        if not str(ev.get("timestamp", "")).startswith(today_prefix):
            continue
        ev_type = str(ev.get("type", "")).upper()
        if ev_type not in (ALLOWED_EVENT_NEW, ALLOWED_EVENT_FOLLOWUP):
            continue
        to_val = str((ev.get("details") or {}).get("to", "")).strip().lower()
        if to_val:
            sent_today.add(to_val)
    return sent_today


def _check_no_prior_incoming_activity(targets: list[dict]) -> None:
    """Asserts no target email or @domain appears in recorded INCOMING_EMAIL logs."""
    log_entries = _load_json_list(LOG_FILE)
    incoming_blobs: list[str] = []
    for ev in log_entries:
        if not isinstance(ev, dict):
            continue
        if str(ev.get("type", "")).upper() != "INCOMING_EMAIL":
            continue
        det = ev.get("details") or {}
        blob = " ".join(
            [
                str(det.get("from", "")),
                str(det.get("to", "")),
                str(det.get("subject", "")),
                str(det.get("body", "")),
            ]
        ).lower()
        incoming_blobs.append(blob)

    for t in targets:
        em = t["email"].strip().lower()
        dom = t["domain"].strip().lower()
        for blob in incoming_blobs:
            assert em not in blob, f"Incoming email history found mentioning target email {em}"
            assert f"@{dom}" not in blob, f"Incoming email history found mentioning target domain @{dom}"


def _verify_live_website_publication(domain: str, email_addr: str, live_path: str) -> str:
    """Fetches live HTTPS 200 page on the firm's domain and proves the email is actively published."""
    ctx = ssl.create_default_context()
    candidates = []
    for p in (live_path, "/", "/contact", "/contact-us"):
        norm = p if p.startswith("/") else "/" + p
        if norm not in candidates:
            candidates.append(norm)

    email_low = email_addr.strip().lower()
    last_err = ""
    for path in candidates:
        url = f"https://{domain}{path}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                )
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                status = getattr(resp, "status", 200)
                if status != 200:
                    last_err = f"HTTP {status} on {url}"
                    continue
                html = resp.read(250000).decode("utf-8", errors="ignore").lower()
                if email_low in html:
                    return url
                last_err = f"Email {email_low} not found on live HTML of {url}"
        except Exception as exc:
            last_err = f"{url} -> {exc}"
    raise AssertionError(f"Live website email publication check failed for {email_low}: {last_err}")


def _verify_sent_mail_rules(pw: str, targets: list[dict]) -> int:
    """Checks daily Gmail Sent Mail ceiling + strict 0-ever (new) or 1-total/0-in-14d (follow-up) history."""
    mail = _connect_imap(pw)
    try:
        sel_stat, _ = mail.select('"[Gmail]/Sent Mail"', readonly=True)
        if sel_stat != "OK":
            raise RuntimeError(f"IMAP Sent Mail select failed: {sel_stat}")

        yesterday_imap = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%d-%b-%Y")
        status, data = mail.search(None, "SINCE", yesterday_imap)
        if status != "OK":
            raise RuntimeError(f"IMAP Sent Mail daily search failed: {status}")

        recent_ids = data[0].split() if data and data[0] else []
        today_local = datetime.date.today()
        today_count = 0
        if recent_ids:
            id_range = b",".join(recent_ids)
            fr, fd = mail.fetch(id_range, "(INTERNALDATE)")
            if fr == "OK" and fd:
                for item in fd:
                    raw_line = item[0] if isinstance(item, tuple) else item
                    if isinstance(raw_line, bytes):
                        raw_str = raw_line.decode("utf-8", errors="ignore")
                        m = re.search(r'INTERNALDATE "([^"]+)"', raw_str)
                        if m and imaplib_internaldate_to_local_date(m.group(1)) == today_local:
                            today_count += 1

        if today_count + len(targets) > SAFE_TODAY_VOLUME_CEILING:
            raise RuntimeError(
                f"Aborting: {today_count} sent today + {len(targets)} batch exceeds safe ceiling {SAFE_TODAY_VOLUME_CEILING}"
            )

        since_14d = (datetime.date.today() - datetime.timedelta(days=14)).strftime("%d-%b-%Y")
        for t in targets:
            dom = t["domain"].strip().lower()
            s_all, d_all = mail.search(None, "TO", f"@{dom}")
            if s_all != "OK":
                raise RuntimeError(f"IMAP Sent Mail search failed for @{dom}: {s_all}")
            all_hits = d_all[0].split() if d_all and d_all[0] else []

            if t["is_followup"]:
                assert len(all_hits) == 1, f"Follow-up target @{dom} expected 1 prior email in Sent Mail, got {len(all_hits)}"
                s_rec, d_rec = mail.search(None, "SINCE", since_14d, "TO", f"@{dom}")
                if s_rec != "OK":
                    raise RuntimeError(f"IMAP Sent Mail 14d search failed for @{dom}: {s_rec}")
                rec_hits = d_rec[0].split() if d_rec and d_rec[0] else []
                assert len(rec_hits) == 0, f"Follow-up target @{dom} was emailed within last 14 days ({len(rec_hits)})"
            else:
                assert len(all_hits) == 0, f"New SA target @{dom} already present in Sent Mail ({len(all_hits)} hits)"

        return today_count
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def validate_all(pw: str, dry_run: bool = True, resume: bool = False) -> list[dict]:
    check_circuit_breaker()
    scan_inbox_for_trouble(pw, dry_run=dry_run)

    active_targets = list(TARGETS)
    if resume:
        already_today = _load_today_sent_sa_keys()
        if already_today:
            active_targets = [t for t in active_targets if t["email"].strip().lower() not in already_today]
            print(f"[RESUME] Skipping {len(TARGETS) - len(active_targets)} target(s) already logged today.", flush=True)

    opt_outs = {str(x).strip().lower() for x in _load_json_list(OPT_OUTS_PATH)}
    existing_domains = {str(x).strip().lower() for x in _load_json_list(EXISTING_DOMAINS_PATH)}
    sent_ids = set(_load_json_list(SENT_IDS_PATH))
    sent_followup_ids = set(_load_json_list(SENT_FOLLOWUP_IDS_PATH))

    seen_ids: set[int] = set()
    seen_emails: set[str] = set()
    seen_domains: set[str] = set()

    for t in TARGETS:
        tid = int(t["id"])
        em = t["email"].strip().lower()
        dom = t["domain"].strip().lower()
        subj = t["subject"]
        body = t["body"]

        assert tid not in seen_ids, f"Duplicate target ID in batch: {tid}"
        assert em not in seen_emails, f"Duplicate email in batch: {em}"
        assert dom not in seen_domains, f"Duplicate domain in batch: {dom}"
        seen_ids.add(tid)
        seen_emails.add(em)
        seen_domains.add(dom)

        assert EMAIL_REGEX.match(em), f"Invalid email syntax: {em}"
        assert em.endswith("@" + dom), f"Email/domain mismatch: {em} vs {dom}"
        assert em not in opt_outs, f"Suppressed opt-out email: {em}"

        for field_name, val in (("email", em), ("domain", dom), ("subject", subj), ("body", body)):
            for ch in DASH_CHARS:
                assert ch not in val, f"Forbidden dash character {repr(ch)} in {field_name} for {em}: {val}"

        combined = f"{subj}\n{body}"
        ai_hit = AI_SLOP_PATTERN.search(combined)
        assert ai_hit is None, f"Forbidden AI/slop term {repr(ai_hit.group(0))} in email for {em}"
        combined_low = combined.lower()
        for bad in LEGACY_SUBSTRINGS:
            assert bad not in combined_low, f"Forbidden legacy substring {repr(bad)} in email for {em}"

        urls = re.findall(r"https?://\S+", body)
        assert len(urls) == 1 and urls[0] == "https://taxcleanza.com", f"Body must contain exact single URL https://taxcleanza.com for {em}, got {urls}"
        assert "opt out" in body.lower(), f"Missing plain 'opt out' footer for {em}"
        assert "Nikhar Bechan\nFounder, TaxClean ZA\nPort Shepstone, South Africa" in body, f"Missing expected sign-off for {em}"

    for t in active_targets:
        tid = int(t["id"])
        dom = t["domain"].strip().lower()
        if t["is_followup"]:
            assert tid not in sent_followup_ids, f"Warm target ID already in sent_followup_ids.json: {tid}"
        else:
            assert tid not in sent_ids, f"New target ID already in sent_outreach_ids.json: {tid}"
            assert dom not in existing_domains, f"New target domain already in existing_domains.json: {dom}"

    _check_no_prior_incoming_activity(active_targets)
    today_count = _verify_sent_mail_rules(pw, active_targets)
    print(f"[PREFLIGHT] Today Sent Mail count on {PRIMARY_ACCOUNT}: {today_count} (ceiling: {SAFE_TODAY_VOLUME_CEILING})", flush=True)

    prepared = []
    for t in active_targets:
        mx, ip = verify_mx_and_ip(t["domain"])
        live_url = _verify_live_website_publication(t["domain"], t["email"], t["live_path"])
        prepared.append({**t, "mx": mx, "ip": ip, "live_url": live_url})

    new_cnt = sum(1 for p in prepared if not p["is_followup"])
    warm_cnt = sum(1 for p in prepared if p["is_followup"])
    print(
        f"[PREFLIGHT] {len(prepared)}/{len(active_targets)} SA targets passed ({new_cnt} new + {warm_cnt} warm follow-ups): "
        "0 dashes, 0 AI terms, 1 URL, 100% live website email match, 100% Google/M365 MX+IPv4, Sent Mail rules clean.",
        flush=True,
    )
    return prepared


def main() -> int:
    parser = argparse.ArgumentParser(description="100% South African Pitch & Client Trust B2B outreach batch.")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--dry-run", action="store_true")
    mode_group.add_argument("--send", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Skip targets already logged today under SA custom/follow-up events.")
    args = parser.parse_args()

    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password found.")

    prepared = validate_all(pw, dry_run=args.dry_run, resume=args.resume)

    if args.dry_run:
        for idx, item in enumerate(prepared, 1):
            tag = "WARM" if item["is_followup"] else "NEW "
            print(
                f"[{idx:02d}/{len(prepared)}] [{tag}] {item['firm']} ({item['city']}) -> {item['email']} | "
                f"Live: {item['live_url']} | MX: {item['mx']} ({item['ip']}) | Subj: {item['subject']}",
                flush=True,
            )
        print(f"[DRY RUN COMPLETE] All {len(prepared)}/{len(prepared)} SA emails passed strict verification. Zero emails sent.", flush=True)
        return 0

    if not prepared:
        print("[SEND COMPLETE] No unsent targets remaining for today.", flush=True)
        return 0

    sent_ids = _load_json_list(SENT_IDS_PATH)
    sent_followup_ids = _load_json_list(SENT_FOLLOWUP_IDS_PATH)
    existing_domains = _load_json_list(EXISTING_DOMAINS_PATH)
    tls_ctx = ssl.create_default_context()
    batch_emails: set[str] = set()
    slow_streak = 0
    sent_now = 0

    for i, item in enumerate(prepared):
        check_circuit_breaker()
        if i > 0:
            scan_inbox_for_trouble(pw, batch_emails)

        msg = build_plain_message(item["email"], item["subject"], item["body"])

        t0 = time.monotonic()
        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=tls_ctx, timeout=30) as smtp:
                smtp.login(PRIMARY_ACCOUNT, pw)
                refused = smtp.send_message(msg)
                if refused:
                    trip_circuit_breaker(f"SMTP refused recipient {item['email']}: {refused}")
                    return 2
        except Exception as exc:
            trip_circuit_breaker(f"SMTP failure on {item['email']}: {exc}")
            return 2

        elapsed = time.monotonic() - t0
        sent_now += 1
        batch_emails.add(item["email"])

        if item["is_followup"]:
            if item["id"] not in sent_followup_ids:
                sent_followup_ids.append(item["id"])
            _save_json(SENT_FOLLOWUP_IDS_PATH, sent_followup_ids)
        else:
            if item["id"] not in sent_ids:
                sent_ids.append(item["id"])
            if item["domain"] not in existing_domains:
                existing_domains.append(item["domain"])
            _save_json(SENT_IDS_PATH, sent_ids)
            _save_json(EXISTING_DOMAINS_PATH, sorted(set(existing_domains)))

        ev_name = ALLOWED_EVENT_FOLLOWUP if item["is_followup"] else ALLOWED_EVENT_NEW
        log_event(
            ev_name,
            {
                "id": item["id"],
                "firm": item["firm"],
                "city": item["city"],
                "to": item["email"],
                "subject": item["subject"],
                "is_followup": item["is_followup"],
                "smtp_sec": round(elapsed, 2),
            },
        )
        tag = "WARM" if item["is_followup"] else "NEW "
        print(
            f"[{i+1:02d}/{len(prepared)}] [{tag}] Sent ({elapsed:.1f}s) -> {item['email']} ({item['firm']}) | {item['subject']}",
            flush=True,
        )

        if elapsed > SLOW_SMTP_THRESHOLD_SEC:
            slow_streak += 1
            if slow_streak >= CONSECUTIVE_SLOW_LIMIT:
                trip_circuit_breaker(f"Consecutive slow Gmail SMTP responses (>{SLOW_SMTP_THRESHOLD_SEC}s)")
                return 2
        else:
            slow_streak = 0

        if i < len(prepared) - 1:
            delay = random.uniform(MIN_JITTER_SEC, MAX_JITTER_SEC)
            print(f"    Waiting {delay:.1f}s before next send...", flush=True)
            time.sleep(delay)

    print("Waiting 15s post-batch to verify zero immediate bounces on INBOX...", flush=True)
    time.sleep(15)
    scan_inbox_for_trouble(pw, batch_emails)
    print(f"[SA BATCH COMPLETE] Successfully sent {sent_now}/{len(prepared)} SA emails with 0 bounces.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
