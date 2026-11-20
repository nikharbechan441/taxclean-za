"""Deeply researched, outcome-first, zero-dash, zero-AI-slop B2B outreach batch.
Reuses anti-ban circuit breaker, live MX+IPv4 check, [Gmail]/Sent Mail dedupe, and INBOX bounce scanner.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import smtplib
import sys
import time
from email.message import EmailMessage

from email_support_agent import PRIMARY_ACCOUNT, get_app_password, log_event
from send_worldwide_sunday import (
    CONSECUTIVE_SLOW_LIMIT,
    DASH_CHARS,
    AI_SLOP_PATTERN,
    EXISTING_DOMAINS_PATH,
    MAX_JITTER_SEC,
    MIN_JITTER_SEC,
    OPT_OUTS_PATH,
    SAFE_TODAY_VOLUME_CEILING,
    SENT_IDS_PATH,
    SLOW_SMTP_THRESHOLD_SEC,
    _load_json_list,
    _save_json,
    check_circuit_breaker,
    check_gmail_sent_volume_and_dupes,
    scan_inbox_for_trouble,
    trip_circuit_breaker,
    verify_mx_and_ip,
)

TARGETS = [
    {
        "id": 915,
        "firm": "Johri CPA",
        "email": "info@johricpa.ca",
        "domain": "johricpa.ca",
        "subject": "Catching up client bank PDFs at Johri CPA",
        "body": (
            "Hi there,\n\n"
            "When a corporate or cross border tax client at Johri CPA only sends over PDF bank statements, "
            "tax prep usually stalls while someone retypes pages or chases the client for CSVs.\n\n"
            "You can turn those PDFs into a balanced Excel or QuickBooks file in under a minute at "
            "https://taxcleanza.com without uploading client files to a server, so your team gets straight to filing.\n\n"
            "You can test 2 statements free with no signup, and single statements are $3 USD after that.\n\n"
            "Best,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not hear from me again."
        ),
    },
    {
        "id": 916,
        "firm": "Blue Cloud CPA",
        "email": "admin@bluecloudcpa.com",
        "domain": "bluecloudcpa.com",
        "subject": "Saving hours on client bank PDFs",
        "body": (
            "Hi there,\n\n"
            "For a virtual firm handling US and Canada bookkeeping at Blue Cloud CPA, nothing slows down a month end close "
            "faster than a remote client sending scanned or PDF bank statements.\n\n"
            "Instead of burning staff hours retyping or chasing bank exports, you can convert those PDFs into balanced "
            "QuickBooks or Excel sheets in your browser at https://taxcleanza.com with zero server uploads.\n\n"
            "The first 2 statements are free with no account needed, and single statements cost $3.\n\n"
            "Cheers,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out anytime if this is not useful for your team."
        ),
    },
    {
        "id": 917,
        "firm": "Maroof HS CPA",
        "email": "canada@maroofhs.com",
        "domain": "maroofhs.com",
        "subject": "Messy corporate bank PDFs at Maroof HS CPA",
        "body": (
            "Hi there,\n\n"
            "When a Toronto corporate tax client hands Maroof HS CPA six months of PDF bank statements right before a deadline, "
            "getting clean numbers into Excel or QuickBooks eats up half a morning.\n\n"
            "At https://taxcleanza.com you can turn those PDFs into a reconciled spreadsheet in seconds right inside your browser "
            "so you never wait on client CSVs or upload their banking files.\n\n"
            "Try 2 statements free with no signup, and single statements are $3 USD whenever a one off job pops up.\n\n"
            "Kind regards,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "If you prefer no further emails, just reply opt out."
        ),
    },
    {
        "id": 918,
        "firm": "Hills Accountants",
        "email": "info@hillsaccountants.co.uk",
        "domain": "hillsaccountants.co.uk",
        "subject": "Year end bank PDFs at Hills Accountants",
        "body": (
            "Hi there,\n\n"
            "When a small business client in Peterborough brings Hills Accountants a bundle of PDF bank statements at year end, "
            "rekeying them into Xero or Sage wastes billable time.\n\n"
            "You can turn those bank PDFs into balanced Xero, Sage, or Excel files in under a minute at "
            "https://taxcleanza.com without uploading client data to an external server.\n\n"
            "Your team can run 2 statements free with no signup, and single statements are £2.50 after that.\n\n"
            "Best regards,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not receive notes like this."
        ),
    },
    {
        "id": 919,
        "firm": "More Than Accountants",
        "email": "info@morethanaccountants.co.uk",
        "domain": "morethanaccountants.co.uk",
        "subject": "Protecting fixed fee margins on bank PDFs",
        "body": (
            "Hi there,\n\n"
            "On fixed fee monthly accounting plans at More Than Accountants, a client sending PDF bank statements instead of "
            "a live feed quickly eats into your margin.\n\n"
            "At https://taxcleanza.com your team can turn any PDF statement into a balanced Xero or Excel import in seconds "
            "inside the browser tab without chasing the client or uploading their records.\n\n"
            "There is no signup to test 2 statements free, and single statements are £2.50.\n\n"
            "Warm regards,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Just reply opt out if this is not relevant to your practice."
        ),
    },
    {
        "id": 920,
        "firm": "Bookkeeper360",
        "email": "sales@bookkeeper360.com",
        "domain": "bookkeeper360.com",
        "subject": "Faster historical catch up at Bookkeeper360",
        "body": (
            "Hi there,\n\n"
            "When a new small business signs on for historical catch up at Bookkeeper360 and only has a year of PDF bank statements, "
            "manual data entry slows down onboarding.\n\n"
            "You can turn those PDFs into clean, balanced QuickBooks or Xero imports in under a minute at "
            "https://taxcleanza.com right in your browser, with zero server uploads.\n\n"
            "You can test 2 statements free with no account needed, and single statements cost $3.\n\n"
            "Best,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out anytime if you do not want further emails."
        ),
    },
    {
        "id": 921,
        "firm": "ABFI Accounting",
        "email": "info@abfiaccounting.com",
        "domain": "abfiaccounting.com",
        "subject": "Catch up files in QuickBooks at ABFI Accounting",
        "body": (
            "Hi there,\n\n"
            "Whenever a client falls behind and hands ABFI Accounting months of PDF bank statements, "
            "getting those lines into QuickBooks Online takes hours of tedious keying.\n\n"
            "At https://taxcleanza.com you can drop the PDF into your browser and export a balanced QuickBooks or Excel file "
            "in seconds so your team skips the manual typing and keeps client files off external servers.\n\n"
            "Two statements are free with no signup, and single statements are $3.\n\n"
            "Regards,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "If this is not useful, reply opt out and I will remove you."
        ),
    },
    {
        "id": 922,
        "firm": "MyQuickAccountant",
        "email": "info@myquickaccountant.com",
        "domain": "myquickaccountant.com",
        "subject": "Backlog reconciliations at MyQuickAccountant",
        "body": (
            "Hi there,\n\n"
            "Backlog reconciliations at MyQuickAccountant get held up fast when clients only have old PDF bank statements "
            "instead of clean QuickBooks feeds.\n\n"
            "You can convert those PDFs into balanced QuickBooks or Excel files in under a minute at "
            "https://taxcleanza.com without uploading client banking records or waiting on bank exports.\n\n"
            "Try 2 statements free with no login, and single statements are $3 whenever a backlog job comes in.\n\n"
            "Thanks,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out if you prefer no other emails from me."
        ),
    },
    {
        "id": 923,
        "firm": "Simple Startup",
        "email": "hello@simplestartup.com",
        "domain": "simplestartup.com",
        "subject": "Messy founder bank PDFs at Simple Startup",
        "body": (
            "Hi there,\n\n"
            "Founders behind on their books often hand Simple Startup a folder of PDF bank statements right when you are trying "
            "to close the month or finish tax prep.\n\n"
            "At https://taxcleanza.com you can turn those PDFs into balanced QuickBooks, Xero, or Excel sheets in seconds "
            "inside your browser tab, with zero server uploads.\n\n"
            "You get 2 free conversions with no signup, and single statements cost $3 after that.\n\n"
            "Warm regards,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Just reply opt out if this is not helpful for your team."
        ),
    },
    {
        "id": 924,
        "firm": "Yield Advisory",
        "email": "info@yieldadvisory.com.au",
        "domain": "yieldadvisory.com.au",
        "subject": "Fixed fee Xero cleanups at Yield Advisory",
        "body": (
            "Hi there,\n\n"
            "When a Brisbane client on a fixed fee package at Yield Advisory only has PDF bank statements for a cleanup job, "
            "retyping transactions into Xero eats straight into your margin.\n\n"
            "You can turn those PDFs into balanced Xero or Excel imports in under a minute at https://taxcleanza.com "
            "inside your browser without uploading client files.\n\n"
            "Your team can test 2 statements free with no signup, and single statements are $3 USD.\n\n"
            "Cheers,\nNikhar Bechan\nFounder, TaxClean\nPort Shepstone, South Africa\n\n"
            "Reply opt out if you would rather not hear from me again."
        ),
    },
]


def validate_all(pw: str, dry_run: bool = True) -> list[dict]:
    check_circuit_breaker()
    scan_inbox_for_trouble(pw, dry_run=dry_run)

    opt_outs = {str(x).strip().lower() for x in _load_json_list(OPT_OUTS_PATH)}
    existing_domains = {str(x).strip().lower() for x in _load_json_list(EXISTING_DOMAINS_PATH)}
    sent_ids = set(_load_json_list(SENT_IDS_PATH))

    today_count, imap_dupes = check_gmail_sent_volume_and_dupes([t["domain"] for t in TARGETS])
    print(f"[PREFLIGHT] Today Sent Mail count on {PRIMARY_ACCOUNT}: {today_count} (ceiling: {SAFE_TODAY_VOLUME_CEILING})", flush=True)
    if today_count + len(TARGETS) > SAFE_TODAY_VOLUME_CEILING:
        raise RuntimeError(f"Aborting: {today_count} + {len(TARGETS)} exceeds safe ceiling {SAFE_TODAY_VOLUME_CEILING}")
    if imap_dupes:
        raise RuntimeError(f"Aborting: domain(s) already in Gmail Sent Mail: {imap_dupes}")

    prepared = []
    for t in TARGETS:
        assert t["id"] not in sent_ids, f"Duplicate ID: {t['id']}"
        assert t["email"] not in opt_outs, f"Opt-out match: {t['email']}"
        assert t["domain"] not in existing_domains, f"Existing domain: {t['domain']}"
        assert not any(c in t["email"] for c in DASH_CHARS), f"Dash in email: {t['email']}"
        assert not any(c in t["subject"] for c in DASH_CHARS), f"Dash in subject: {t['subject']}"
        assert not any(c in t["body"] for c in DASH_CHARS), f"Dash in body: {t['email']}"
        assert not AI_SLOP_PATTERN.search(t["subject"] + "\n" + t["body"]), f"AI slop in {t['email']}"
        assert len(re.findall(r"https?://\S+", t["body"])) == 1, f"Must have 1 URL: {t['email']}"
        assert "opt out" in t["body"].lower(), f"Missing opt out: {t['email']}"
        mx, ip = verify_mx_and_ip(t["domain"])
        prepared.append({**t, "mx": mx, "ip": ip})

    print(f"[PREFLIGHT] {len(prepared)}/{len(TARGETS)} custom targets passed: 0 dashes, 0 AI terms, 1 URL, 0 duplicates, 100% live MX+IP.", flush=True)
    return prepared


def main() -> int:
    parser = argparse.ArgumentParser(description="Outcome-first custom B2B outreach batch.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--send", action="store_true")
    args = parser.parse_args()

    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password found.")
    prepared = validate_all(pw, dry_run=args.dry_run)

    if args.dry_run:
        for idx, item in enumerate(prepared, 1):
            print(f"[{idx:02d}/{len(prepared)}] {item['firm']} -> {item['email']} | MX: {item['mx']} ({item['ip']}) | Subj: {item['subject']}", flush=True)
        print(f"[DRY RUN COMPLETE] All {len(prepared)}/{len(prepared)} custom emails passed validation. Zero emails sent.", flush=True)
        return 0

    sent_ids = _load_json_list(SENT_IDS_PATH)
    existing_domains = _load_json_list(EXISTING_DOMAINS_PATH)
    batch_emails: set[str] = set()
    slow_streak = 0
    sent_now = 0

    for i, item in enumerate(prepared):
        check_circuit_breaker()
        if i > 0:
            scan_inbox_for_trouble(pw, batch_emails)
        msg = EmailMessage()
        msg["From"] = f"Nikhar Bechan <{PRIMARY_ACCOUNT}>"
        msg["To"] = item["email"]
        msg["Subject"] = item["subject"]
        msg["Reply-To"] = PRIMARY_ACCOUNT
        msg.set_content(item["body"])

        t0 = time.monotonic()
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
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
        if item["id"] not in sent_ids:
            sent_ids.append(item["id"])
        if item["domain"] not in existing_domains:
            existing_domains.append(item["domain"])
        _save_json(SENT_IDS_PATH, sent_ids)
        _save_json(EXISTING_DOMAINS_PATH, sorted(set(existing_domains)))
        log_event("SENT_OUTREACH_CUSTOM", {"id": item["id"], "firm": item["firm"], "to": item["email"], "subject": item["subject"], "smtp_sec": round(elapsed, 2)})
        print(f"[{i+1:02d}/{len(prepared)}] Sent ({elapsed:.1f}s) -> {item['email']} ({item['firm']}) | {item['subject']}", flush=True)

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
    print(f"[CUSTOM BATCH COMPLETE] Successfully sent {sent_now}/{len(prepared)} custom emails with 0 bounces.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
