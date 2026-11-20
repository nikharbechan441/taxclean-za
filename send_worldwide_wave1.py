"""Worldwide Wave 1 plain-text outreach sender with strict zero-dash, zero-AI, and anti-ban guardrails."""

import argparse
import datetime
import email.message
import email.utils
import json
import os
import random
import re
import smtplib
import ssl
import sys
import time
import urllib.request

from email_support_agent import (
    FIRMS,
    FROM_ALIAS,
    INBOX_DIR,
    LOG_FILE,
    PRIMARY_ACCOUNT,
    SMTP_HOST,
    SMTP_PORT,
    _connect_imap,
    get_app_password,
    log_event,
)

WAVE1_IDS = list(range(819, 839))
DASH_CHARS = ("-", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015", "\u2212", "\ufe58", "\ufe63", "\uff0d")
AI_SLOP_PATTERN = re.compile(
    r"\b("
    r"ai|artificial intelligence|machine learning|streamline|streamlined|streamlining|"
    r"seamless|seamlessly|leverage|leveraging|revolutionize|delve|empower|unlock|"
    r"cutting edge|elevate|transform|synergy|robust|frictionless|"
    r"hope this finds you|reaching out|excited|thrilled|workflow|workflows|"
    r"automate|automated|bespoke|tailored|landscape|moreover|furthermore"
    r")\b",
    re.IGNORECASE,
)
LEGACY_SUBSTRINGS = ("desktop", "offline", "/demo", "pc or mac", "5 statements", "5 conversions")
SAFE_TODAY_VOLUME_CEILING = 40
MIN_JITTER_SEC = 32.0
MAX_JITTER_SEC = 48.0


def _no_dash(text: str) -> str:
    s = str(text or "")
    for ch in DASH_CHARS:
        s = s.replace(ch, " ")
    return re.sub(r" {2,}", " ", s).strip()


def _greeting_for(firm: dict) -> str:
    contact = _no_dash(firm.get("contact", ""))
    if contact and contact.lower() != "team":
        first = contact.split()[0]
        if len(first) > 1 and first.isalpha():
            return f"Hi {first},"
    return "Hi there,"


def build_wave1_email(idx: int, firm: dict) -> tuple[str, str]:
    greeting = _greeting_for(firm)
    name = _no_dash(firm["name"])
    short = _no_dash(firm.get("short", name))
    erp = _no_dash(firm["erp"])
    erp_primary = _no_dash(firm["erp_primary"])
    city = _no_dash(firm["city"])
    price = _no_dash(firm["price"])
    variant = idx % 5

    if variant == 0:
        subject = f"PDF bank statements for {short}"
        body = (
            f"{greeting}\n\n"
            f"Do clients at {name} still send over PDF bank statements when they fall behind on their books?\n\n"
            f"I built a small web tool called TaxClean (https://taxcleanza.com) that turns PDF bank statements into clean {erp} and Excel files in a few seconds. "
            f"Everything runs inside your browser tab, so client bank PDFs never get uploaded to a server, and it checks every row against the running balance so you catch any missing lines right away.\n\n"
            f"You get 2 free conversions with no sign up if you ever want to test a messy PDF on it, and after that single statements are {price} if you do not need a monthly plan.\n\n"
            f"Best,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"If this is not relevant for your firm, just reply opt out and I will not write again."
        )
    elif variant == 1:
        subject = f"Quick question for {short}"
        body = (
            f"{greeting}\n\n"
            f"When a client hands {name} a stack of PDF bank statements instead of a bank feed, how does your team usually get them into {erp}?\n\n"
            f"I built TaxClean (https://taxcleanza.com) for those jobs. You drop the bank PDF into your browser, it pulls the transactions into a {erp} or Excel sheet, "
            f"and it checks the math row by row against the statement running balance to make sure nothing was skipped. Because it runs locally in your browser tab, client files are never stored on our servers.\n\n"
            f"There is no sign up needed to try 2 statements for free, and single statements start at {price}.\n\n"
            f"Cheers,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Reply opt out anytime if you prefer no further emails."
        )
    elif variant == 2:
        subject = f"Bank PDFs to {erp_primary} at {short}"
        body = (
            f"{greeting}\n\n"
            f"I saw {name} works with {erp} clients in {city} and wanted to share a simple browser tool I built for catch up bookkeeping.\n\n"
            f"It is called TaxClean (https://taxcleanza.com). It converts PDF bank statements straight into {erp} CSV, OFX, or Excel files right inside your browser without uploading client PDFs to an external server. "
            f"It also reconciles each line against the statement running balance to 0.00 before you export.\n\n"
            f"You can run 2 bank PDFs free with no account required, and occasional single statements cost {price} instead of another monthly software bill.\n\n"
            f"Kind regards,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"If you would rather not hear from me again, reply opt out."
        )
    elif variant == 3:
        subject = f"Catch up bank statements at {short}"
        body = (
            f"{greeting}\n\n"
            f"If your team at {name} ever gets stuck typing up old PDF bank statements during tax season or cleanup jobs, I made a lightweight web tool that might save you an hour.\n\n"
            f"At https://taxcleanza.com you can drop a PDF statement into your browser and export a balanced {erp} or Excel file in seconds. "
            f"The file stays in your browser tab rather than uploading to the cloud, and every transaction row is checked against the bank running balance.\n\n"
            f"The first 2 statements are free without creating an account, and single statements are {price} when you only need it occasionally.\n\n"
            f"Thanks,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Just reply opt out if this is not useful to your practice."
        )
    else:
        subject = f"{erp_primary} imports from PDF bank statements"
        body = (
            f"{greeting}\n\n"
            f"Most {city} firms using {erp} still run into the odd client who only has PDF bank statements from six months ago.\n\n"
            f"I built TaxClean (https://taxcleanza.com) as a plain browser converter for those cases. It extracts the statement into Excel or {erp} format right inside your browser "
            f"so client banking data never leaves your computer, and it verifies the running balance on every row before you download.\n\n"
            f"You can try 2 conversions free with no login, and pay {price} for a single statement whenever one comes up.\n\n"
            f"Warm regards,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Reply opt out if you do not want any other notes from me."
        )

    subject = _no_dash(subject)
    body = "\n".join(_no_dash(line) if line else "" for line in body.splitlines())
    return subject, body


def verify_copy_rules(to_addr: str, subject: str, body: str) -> None:
    for field_name, content in (("to", to_addr), ("subject", subject), ("body", body)):
        for ch in DASH_CHARS:
            assert ch not in content, f"Forbidden dash/hyphen {repr(ch)} found in {field_name}: {content}"

    combined = f"{subject}\n{body}"
    ai_match = AI_SLOP_PATTERN.search(combined)
    assert ai_match is None, f"Forbidden AI/slop term {repr(ai_match.group(0))} found in email to {to_addr}"

    combined_low = combined.lower()
    for bad in LEGACY_SUBSTRINGS:
        assert bad not in combined_low, f"Forbidden legacy substring {repr(bad)} found in email to {to_addr}"

    assert body.count("http") == 1, f"Expected exactly 1 URL in body for {to_addr}, got {body.count('http')}"
    assert "https://taxcleanza.com" in body, f"Missing https://taxcleanza.com in body for {to_addr}"


def verify_mx_live(domain: str) -> list[str]:
    req = urllib.request.Request(
        f"https://cloudflare-dns.com/dns-query?name={domain}&type=MX",
        headers={"Accept": "application/dns-json"},
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    answers = [
        str(a.get("data", "")).strip()
        for a in data.get("Answer", [])
        if a.get("type") == 15 and str(a.get("data", "")).strip() not in ("0 .", ".", "")
    ]
    assert answers, f"No valid MX record found for {domain}"
    return answers


def _load_json_list(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _load_logged_emails_and_domains() -> tuple[set[str], set[str]]:
    emails = set()
    domains = set()
    if not os.path.exists(LOG_FILE):
        return emails, domains
    try:
        entries = _load_json_list(LOG_FILE)
        for ev in entries:
            if not isinstance(ev, dict):
                continue
            ev_type = str(ev.get("type", "")).upper()
            if ev_type.startswith("SENT"):
                to_val = str((ev.get("details") or {}).get("to", "")).strip().lower()
                if "@" in to_val:
                    emails.add(to_val)
                    domains.add(to_val.split("@", 1)[1])
    except Exception:
        pass
    return emails, domains


def check_gmail_sent_volume_and_dupes(domains: list[str]) -> tuple[int, list[str]]:
    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password configured for sales@taxcleanza.com.")
    mail = _connect_imap(pw)
    try:
        mail.select('"[Gmail]/Sent Mail"', readonly=True)
        today_imap = datetime.date.today().strftime("%d-%b-%Y")
        status, data = mail.search(None, "SINCE", today_imap)
        if status != "OK":
            raise RuntimeError(f"IMAP Sent Mail search failed: {status}")
        today_ids = data[0].split() if data and data[0] else []
        today_count = len(today_ids)

        already_sent = []
        for dom in domains:
            s_stat, s_data = mail.search(None, "TO", dom)
            if s_stat == "OK" and s_data and s_data[0] and s_data[0].split():
                already_sent.append(dom)
        return today_count, already_sent
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def run_preflight():
    firms_by_id = {f["id"]: f for f in FIRMS}
    targets = [firms_by_id[fid] for fid in WAVE1_IDS]
    assert len(targets) == 20, f"Expected 20 Wave 1 targets, found {len(targets)}"

    opt_outs_path = os.path.join(INBOX_DIR, "opt_out_emails.json")
    existing_domains_path = os.path.join(INBOX_DIR, "existing_domains.json")
    sent_ids_path = os.path.join(INBOX_DIR, "sent_outreach_ids.json")

    opt_outs = {str(x).strip().lower() for x in _load_json_list(opt_outs_path)}
    existing_domains = {str(x).strip().lower() for x in _load_json_list(existing_domains_path)}
    sent_ids = set(_load_json_list(sent_ids_path))
    logged_emails, logged_domains = _load_logged_emails_and_domains()

    domains = [t["email"].split("@", 1)[1].lower() for t in targets]
    today_count, imap_dupes = check_gmail_sent_volume_and_dupes(domains)
    print(f"[PREFLIGHT] Today Sent Mail count on {PRIMARY_ACCOUNT}: {today_count} (ceiling: {SAFE_TODAY_VOLUME_CEILING})", flush=True)
    if today_count > SAFE_TODAY_VOLUME_CEILING:
        raise RuntimeError(f"Aborting: 24h volume {today_count} exceeds safety ceiling {SAFE_TODAY_VOLUME_CEILING}")
    if imap_dupes:
        raise RuntimeError(f"Aborting: domain(s) already in Gmail Sent Mail: {imap_dupes}")

    prepared = []
    seen_batch_domains = set()
    for idx, firm in enumerate(targets):
        to_addr = firm["email"].strip().lower()
        domain = to_addr.split("@", 1)[1]
        assert firm["id"] not in sent_ids, f"ID {firm['id']} already in sent_outreach_ids.json"
        assert to_addr not in opt_outs, f"Opt-out match: {to_addr}"
        assert domain not in existing_domains, f"Domain overlap in existing_domains.json: {domain}"
        assert to_addr not in logged_emails and domain not in logged_domains, f"Overlap in email_activity_log.json: {to_addr}"
        assert domain not in seen_batch_domains, f"Duplicate domain inside Wave 1: {domain}"
        seen_batch_domains.add(domain)

        mx_records = verify_mx_live(domain)
        subject, body = build_wave1_email(idx, firm)
        verify_copy_rules(to_addr, subject, body)
        prepared.append({
            "firm": firm,
            "to": to_addr,
            "domain": domain,
            "mx": mx_records[0],
            "subject": subject,
            "body": body,
        })

    print(f"[PREFLIGHT] {len(prepared)}/20 targets passed: 0 dashes, 0 AI terms, 1 URL, 0 duplicates, 100% live MX.", flush=True)
    return prepared, existing_domains_path, sent_ids_path


def build_plain_message(to_addr: str, subject: str, body: str) -> email.message.EmailMessage:
    msg = email.message.EmailMessage()
    msg["From"] = FROM_ALIAS
    msg["To"] = to_addr
    msg["Reply-To"] = PRIMARY_ACCOUNT
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain="taxcleanza.com")
    msg.set_content(body, subtype="plain", charset="utf-8")
    return msg


def send_wave1(dry_run: bool = True) -> int:
    prepared, existing_domains_path, sent_ids_path = run_preflight()

    if dry_run:
        for i, item in enumerate(prepared):
            f = item["firm"]
            print(f"[{i+1:02d}/20] id={f['id']} ({f['prov']}, {f['city']}) -> {item['to']} | MX: {item['mx']} | Subj: {item['subject']}", flush=True)
        print("\n=== SAMPLE RENDERED EMAILS (VARIANTS 0 TO 4) ===", flush=True)
        for v in range(5):
            sample = prepared[v]
            print(f"\n[Variant {v}] To: {sample['to']}\nSubject: {sample['subject']}\n\n{sample['body']}", flush=True)
        print("\n[DRY RUN COMPLETE] All 20/20 emails passed validation. Zero emails sent.", flush=True)
        return 0

    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password found.")

    sent_ids_list = list(_load_json_list(sent_ids_path))
    existing_domains_set = {str(x).strip().lower() for x in _load_json_list(existing_domains_path)}
    tls_ctx = ssl.create_default_context()
    sent_now = 0

    for i, item in enumerate(prepared):
        f = item["firm"]
        msg = build_plain_message(item["to"], item["subject"], item["body"])
        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=tls_ctx, timeout=20) as server:
                server.login(PRIMARY_ACCOUNT, pw)
                server.send_message(msg)
        except smtplib.SMTPException as exc:
            print(f"[CIRCUIT BREAKER] SMTP error after {sent_now}/20 sent at {item['to']}: {exc}", flush=True)
            return 2
        except Exception as exc:
            print(f"[CIRCUIT BREAKER] Transport error after {sent_now}/20 sent at {item['to']}: {exc}", flush=True)
            return 2

        sent_now += 1
        if f["id"] not in sent_ids_list:
            sent_ids_list.append(f["id"])
        existing_domains_set.add(item["domain"])
        _save_json(sent_ids_path, sent_ids_list)
        _save_json(existing_domains_path, sorted(existing_domains_set))
        log_event(
            "SENT_OUTREACH_WORLDWIDE",
            {
                "id": f["id"],
                "firm": f["name"],
                "country": f["prov"],
                "city": f["city"],
                "to": item["to"],
                "subject": item["subject"],
            },
        )
        print(f"[{sent_now:02d}/20] Sent to {item['to']} ({f['name']}, {f['city']} {f['prov']}) | {item['subject']}", flush=True)

        if i < len(prepared) - 1:
            delay = random.uniform(MIN_JITTER_SEC, MAX_JITTER_SEC)
            print(f"    Waiting {delay:.1f}s before next send...", flush=True)
            time.sleep(delay)

    print(f"[WAVE 1 COMPLETE] Successfully sent {sent_now}/20 worldwide emails.", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Worldwide Wave 1 zero-dash, zero-AI, anti-ban outreach sender.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Validate all 20 targets and copy without sending.")
    group.add_argument("--send", action="store_true", help="Send all 20 validated emails with human jitter.")
    args = parser.parse_args()
    return send_wave1(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
