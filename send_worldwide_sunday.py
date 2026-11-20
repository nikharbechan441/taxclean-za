"""Worldwide Sunday-for-Monday outreach sender with 8 human zero-dash variants and instant self-stop circuit breaker."""

import argparse
import datetime
import email
from email.header import decode_header
import email.message
import email.utils
import json
import os
import random
import re
import smtplib
import socket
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

WAVES = {
    2: [845, 851, 852, 853, 854, 855, 856, 857, 858, 859, 860, 861, 862, 863, 864, 865, 866, 867],
    3: [868, 869, 870, 871, 872, 873, 874, 875, 846, 847, 848, 849, 850, 876, 877, 878, 879, 880],
    4: [881, 882, 883, 884, 885, 886, 887, 888, 889, 890, 891, 844, 892, 893, 894, 842, 895, 896],
    5: [897, 898, 899, 900, 901, 839, 902, 903, 904, 840, 905, 906, 907, 841, 908, 843, 909, 910, 911, 912, 913, 914],
}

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
SAFE_TODAY_VOLUME_CEILING = 90
MIN_JITTER_SEC = 42.0
MAX_JITTER_SEC = 68.0
SLOW_SMTP_THRESHOLD_SEC = 12.0
CONSECUTIVE_SLOW_LIMIT = 2

OPT_OUTS_PATH = os.path.join(INBOX_DIR, "opt_out_emails.json")
EXISTING_DOMAINS_PATH = os.path.join(INBOX_DIR, "existing_domains.json")
SENT_IDS_PATH = os.path.join(INBOX_DIR, "sent_outreach_ids.json")
BREAKER_PATH = os.path.join(INBOX_DIR, "sunday_outreach_circuit_breaker.json")

TRUSTED_MX_MARKERS = ("google.com", "googlemail.com", "protection.outlook.com")
HOSTILE_MX_MARKERS = ("mimecast", "pphosted", "barracuda", "messagelabs", "sophos", "trendmicro", "fireeye", "forcepoint", "proofpoint")
FREE_OR_OWN_DOMAINS = {"gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "icloud.com", "taxcleanza.com"}

GMAIL_LIMIT_PHRASES = (
    "you have reached a limit for sending mail",
    "limit for sending",
    "daily user sending limit",
    "sending limit exceeded",
    "unusual usage",
    "account has been disabled",
    "messages were rejected",
    "message was not sent because you have reached",
    "rate limit",
)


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


def build_sunday_email(idx: int, firm: dict) -> tuple[str, str]:
    """Builds 1 of 8 plain-human, zero-dash, zero-AI emails."""
    greeting = _greeting_for(firm)
    name = _no_dash(firm["name"])
    short = _no_dash(firm.get("short", name))
    erp = _no_dash(firm["erp"])
    erp_primary = _no_dash(firm["erp_primary"])
    city = _no_dash(firm["city"])
    price = _no_dash(firm["price"])
    variant = idx % 8

    if variant == 0:
        subject = f"PDF bank statements for {short}"
        body = (
            f"{greeting}\n\n"
            f"Do clients at {name} still send over PDF bank statements when they fall behind on their books?\n\n"
            f"I built a small web tool called TaxClean (https://taxcleanza.com) that turns PDF bank statements into clean Excel and {erp} files in a few seconds. "
            f"Everything runs inside your browser tab, so client bank PDFs never get uploaded to a server, and it checks every row against the running balance so you catch any missing lines right away.\n\n"
            f"You get 2 free conversions with no signup if you ever want to test a messy PDF on it, and after that single statements are {price} if you do not need a monthly plan.\n\n"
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
            f"I built TaxClean (https://taxcleanza.com) for those jobs. You drop the bank PDF into your browser, it pulls the transactions into an Excel or {erp} sheet, "
            f"and it checks the math row by row against the statement running balance to make sure nothing was skipped. Because it runs locally in your browser tab, client files are never uploaded to a server.\n\n"
            f"There is no signup needed to try 2 statements for free, and single statements are {price}.\n\n"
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
            f"At https://taxcleanza.com you can drop a PDF statement into your browser and export a balanced Excel or {erp} file in seconds. "
            f"The file stays in your browser tab rather than being uploaded to the cloud, and every transaction row is checked against the bank running balance.\n\n"
            f"The first 2 statements are free without creating an account, and single statements are {price} whenever you only need one occasionally.\n\n"
            f"Thanks,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Just reply opt out if this is not useful to your practice."
        )
    elif variant == 4:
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
    elif variant == 5:
        subject = f"Old PDF bank statements at {short}"
        body = (
            f"{greeting}\n\n"
            f"Do many small business clients at {name} still email monthly bank statements as scanned or messy PDFs?\n\n"
            f"I made a straightforward browser converter called TaxClean (https://taxcleanza.com) that turns PDF bank statements into clean Excel and {erp} sheets in a few seconds. "
            f"Everything happens inside your browser tab with zero server uploads, and it checks every row against the running balance so missed figures show up immediately.\n\n"
            f"Your team can run 2 statements free with no signup, and single statements are {price} if a one off job pops up.\n\n"
            f"Best regards,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Reply opt out if you prefer not to hear from me."
        )
    elif variant == 6:
        subject = f"Typing PDF bank statements into {erp_primary}"
        body = (
            f"{greeting}\n\n"
            f"Whenever a business in {city} falls a few months behind on their books and only has PDF bank statements, retyping pages into {erp} takes up half a morning.\n\n"
            f"I built TaxClean (https://taxcleanza.com) to speed that part up. Drop the bank PDF into your browser, export to Excel or {erp}, and check the running balance math down to 0.00 before downloading. "
            f"Nothing leaves your browser tab, so client banking records stay on your own screen.\n\n"
            f"Two statements are free with no account needed, and single statements cost {price} after that.\n\n"
            f"Regards,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"If this is not useful at {short}, reply opt out and I will remove you."
        )
    else:
        subject = f"A quick {erp_primary} tool for {short}"
        body = (
            f"{greeting}\n\n"
            f"Quick note from South Africa for your accounting team at {name}.\n\n"
            f"I created a small browser tool at https://taxcleanza.com that converts multi page PDF bank statements directly into ready to import Excel and {erp} files. "
            f"It runs locally in your browser without sending client files to a server, and checks debit, credit, and balance totals on every line.\n\n"
            f"You can test 2 PDFs free without signing up, or run a single statement for {price} whenever needed.\n\n"
            f"Warm regards,\n"
            f"Nikhar Bechan\n"
            f"Founder, TaxClean\n"
            f"Port Shepstone, South Africa\n\n"
            f"Just reply opt out if you would rather not receive emails like this."
        )

    subject = _no_dash(subject)
    body = "\n".join(_no_dash(line) if line else "" for line in body.splitlines())
    return subject, body


def verify_copy_rules(to_addr: str, subject: str, body: str, firm: dict) -> None:
    """Rejects any dash character, AI slop wording (outside firm name), legacy claims, or extra URLs."""
    for field_name, content in (("to", to_addr), ("subject", subject), ("body", body)):
        for ch in DASH_CHARS:
            assert ch not in content, f"Forbidden dash/hyphen {repr(ch)} found in {field_name}: {content}"

    combined = f"{subject}\n{body}"
    masked = combined
    for literal in (_no_dash(firm.get("name", "")), _no_dash(firm.get("short", ""))):
        if literal:
            masked = re.sub(re.escape(literal), "[FIRM]", masked, flags=re.IGNORECASE)

    ai_match = AI_SLOP_PATTERN.search(masked)
    assert ai_match is None, f"Forbidden AI/slop term {repr(ai_match.group(0))} found in email to {to_addr}"

    combined_low = combined.lower()
    for bad in LEGACY_SUBSTRINGS:
        assert bad not in combined_low, f"Forbidden legacy substring {repr(bad)} found in email to {to_addr}"

    assert body.count("http") == 1, f"Expected exactly 1 URL in body for {to_addr}, got {body.count('http')}"
    assert "https://taxcleanza.com" in body, f"Missing https://taxcleanza.com in body for {to_addr}"


def _load_json_list(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def check_circuit_breaker() -> None:
    if not os.path.exists(BREAKER_PATH):
        return
    try:
        state = json.load(open(BREAKER_PATH, "r", encoding="utf-8"))
        if state.get("tripped"):
            print(f"[CIRCUIT BREAKER ACTIVE] Halting immediately: {state.get('reason', 'unknown')}", flush=True)
            sys.exit(3)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"[CIRCUIT BREAKER ACTIVE] Could not parse breaker file safely ({exc}); halting.", flush=True)
        sys.exit(3)


def trip_circuit_breaker(reason: str) -> None:
    state = {
        "tripped": True,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "reason": str(reason),
    }
    _save_json(BREAKER_PATH, state)
    log_event("OUTREACH_CIRCUIT_BREAKER_TRIPPED", state)
    print(f"[CIRCUIT BREAKER TRIPPED] {reason}", flush=True)


def _add_opt_out(email_addr: str) -> None:
    addr = str(email_addr or "").strip().lower()
    if "@" not in addr:
        return
    opts = _load_json_list(OPT_OUTS_PATH)
    opts_low = {str(x).strip().lower() for x in opts}
    if addr not in opts_low:
        opts.append(addr)
        _save_json(OPT_OUTS_PATH, sorted({str(x).strip().lower() for x in opts}))
        print(f"[OPT-OUT ADDED] Suppressed bounced address {addr} in opt_out_emails.json", flush=True)


def verify_mx_and_ip(domain: str) -> tuple[str, str]:
    req = urllib.request.Request(
        f"https://cloudflare-dns.com/dns-query?name={domain}&type=MX",
        headers={"Accept": "application/dns-json"},
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    answers = []
    for a in data.get("Answer", []):
        if a.get("type") == 15:
            val = str(a.get("data", "")).strip()
            if val and val not in ("0 .", "."):
                answers.append(val)
    assert answers, f"No valid MX record found for {domain}"

    mx_join = " ".join(m.lower() for m in answers)
    for bad in HOSTILE_MX_MARKERS:
        assert bad not in mx_join, f"Hostile security gateway ({bad}) detected on {domain}: {answers}"
    assert any(good in mx_join for good in TRUSTED_MX_MARKERS), f"Untrusted MX for strict anti-bounce batch on {domain}: {answers}"

    parsed = []
    for ans in answers:
        parts = ans.split()
        prio = int(parts[0]) if len(parts) >= 2 and parts[0].isdigit() else 999
        host = parts[-1].rstrip(".")
        parsed.append((prio, host, ans))
    parsed.sort(key=lambda x: x[0])

    resolved_ip = ""
    primary_mx = parsed[0][2]
    for _, host, full_ans in parsed:
        try:
            resolved_ip = socket.gethostbyname(host)
            primary_mx = full_ans
            break
        except socket.gaierror:
            continue
    assert resolved_ip, f"Could not resolve IPv4 address for any MX of {domain}: {answers}"
    return primary_mx, resolved_ip


def _load_logged_sent_history() -> tuple[set[str], set[str], set[str]]:
    """Returns all sent emails, all sent domains, and recent (7d) outreach emails from activity log."""
    all_emails = set()
    all_domains = set()
    recent_emails = set()
    cutoff_date = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    if not os.path.exists(LOG_FILE):
        return all_emails, all_domains, recent_emails
    try:
        entries = _load_json_list(LOG_FILE)
        for ev in entries:
            if not isinstance(ev, dict):
                continue
            ev_type = str(ev.get("type", "")).upper()
            if ev_type.startswith("SENT"):
                to_val = str((ev.get("details") or {}).get("to", "")).strip().lower()
                if "@" in to_val:
                    all_emails.add(to_val)
                    all_domains.add(to_val.split("@", 1)[1])
                    ts_date = str(ev.get("timestamp", ""))[:10]
                    is_outreach = ev_type.startswith("SENT_OUTREACH") or ev_type.startswith("SENT_FOLLOWUP")
                    if is_outreach and ts_date >= cutoff_date and not to_val.endswith("@taxcleanza.com"):
                        recent_emails.add(to_val)
    except Exception:
        pass
    return all_emails, all_domains, recent_emails


def _decode_hdr(raw: str) -> str:
    if not raw:
        return ""
    out = []
    for part, enc in decode_header(raw):
        if isinstance(part, bytes):
            out.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(part))
    return "".join(out)


def _extract_msg_searchable_text(msg: email.message.Message) -> str:
    chunks = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            if ctype in ("text/plain", "text/rfc822-headers", "message/delivery-status"):
                payload = part.get_payload(decode=True)
                if payload:
                    chunks.append(payload.decode("utf-8", errors="replace"))
                else:
                    sub = part.get_payload()
                    if isinstance(sub, list):
                        for child in sub:
                            chunks.append(child.as_string())
                    elif isinstance(sub, str):
                        chunks.append(sub)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            chunks.append(payload.decode("utf-8", errors="replace"))
    chunks.append(msg.as_bytes().decode("utf-8", errors="replace")[:16000])
    return "\n".join(chunks)


def scan_inbox_for_trouble(pw: str, watch_emails: set[str] | None = None, dry_run: bool = False) -> None:
    """Scans recent INBOX (readonly=True) for any TaxClean bounce (last 7d) or Gmail sending limit notice."""
    _, _, recent_logged = _load_logged_sent_history()
    already_suppressed = {str(x).strip().lower() for x in _load_json_list(OPT_OUTS_PATH)}
    watched = set(recent_logged) - already_suppressed
    if watch_emails:
        watched.update(w.strip().lower() for w in watch_emails if w)
    watched_domains = {w.split("@", 1)[1] for w in watched if "@" in w} - FREE_OR_OWN_DOMAINS

    mail = _connect_imap(pw)
    try:
        sel_stat, _ = mail.select("INBOX", readonly=True)
        if sel_stat != "OK":
            raise RuntimeError(f"IMAP INBOX select failed: {sel_stat}")
        since_imap = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%d-%b-%Y")
        st, data = mail.search(None, "SINCE", since_imap)
        if st != "OK" or not data or not data[0]:
            return
        mids = data[0].split()
        for mid in mids:
            hr, hd = mail.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            if hr != "OK" or not hd or not isinstance(hd[0], tuple):
                continue
            hmsg = email.message_from_bytes(hd[0][1])
            frm = _decode_hdr(hmsg.get("From", "")).lower()
            subj = _decode_hdr(hmsg.get("Subject", "")).lower()

            if "noreply-dmarc-support@google.com" in frm or "report domain:" in subj:
                continue

            is_bounce_sender = any(k in frm for k in ("mailer-daemon", "postmaster", "mail delivery"))
            is_google_notice = ("google.com" in frm or "googlemail.com" in frm) and any(
                k in subj for k in ("limit", "suspend", "blocked", "unusual", "warning", "security", "delivery", "failure", "rejected")
            )
            if not (is_bounce_sender or is_google_notice):
                continue

            fr, fd = mail.fetch(mid, "(BODY.PEEK[])")
            if fr != "OK" or not fd or not isinstance(fd[0], tuple):
                continue
            full_msg = email.message_from_bytes(fd[0][1])
            body_low = _extract_msg_searchable_text(full_msg).lower()

            if any(phrase in body_low for phrase in GMAIL_LIMIT_PHRASES):
                reason = f"Gmail sending limit or rejection detected in INBOX (mid={mid.decode()} subj={subj})"
                if not dry_run:
                    trip_circuit_breaker(reason)
                raise RuntimeError(reason)

            matched_bounces = [em for em in watched if em in body_low]
            if not matched_bounces and ("https://taxcleanza.com" in body_low and watched_domains):
                matched_bounces = [dom for dom in watched_domains if f"@{dom}" in body_low]

            if is_bounce_sender and matched_bounces:
                reason = f"Delivery bounce detected for TaxClean outreach recipient(s): {matched_bounces} (mid={mid.decode()})"
                if not dry_run:
                    for item in matched_bounces:
                        if "@" in item:
                            _add_opt_out(item)
                    trip_circuit_breaker(reason)
                raise RuntimeError(reason)
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def check_gmail_sent_volume_and_dupes(domains: list[str]) -> tuple[int, list[str]]:
    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password configured for sales@taxcleanza.com.")
    mail = _connect_imap(pw)
    try:
        sel_stat, _ = mail.select('"[Gmail]/Sent Mail"', readonly=True)
        if sel_stat != "OK":
            raise RuntimeError(f"IMAP Sent Mail select failed: {sel_stat}")
        yesterday_imap = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%d-%b-%Y")
        status, data = mail.search(None, "SINCE", yesterday_imap)
        if status != "OK":
            raise RuntimeError(f"IMAP Sent Mail search failed: {status}")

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
                        if m:
                            tt = imaplib_internaldate_to_local_date(m.group(1))
                            if tt == today_local:
                                today_count += 1

        already_sent = []
        for dom in domains:
            s_stat, s_data = mail.search(None, "TO", f"@{dom}")
            if s_stat == "OK" and s_data and s_data[0] and s_data[0].split():
                already_sent.append(dom)
        return today_count, already_sent
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def imaplib_internaldate_to_local_date(date_str: str) -> datetime.date | None:
    try:
        dt = email.utils.parsedate_to_datetime(date_str)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.date()
    except Exception:
        return None


def _resolve_wave_ids(wave_arg: str) -> list[int]:
    if wave_arg == "all":
        return WAVES[2] + WAVES[3] + WAVES[4] + WAVES[5]
    return list(WAVES[int(wave_arg)])


def run_preflight(wave_arg: str, dry_run: bool = True, resume_unsent: bool = False) -> list[dict]:
    check_circuit_breaker()
    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password found.")
    scan_inbox_for_trouble(pw, dry_run=dry_run)

    sent_ids = set(_load_json_list(SENT_IDS_PATH))
    target_ids = _resolve_wave_ids(wave_arg)
    if resume_unsent:
        target_ids = [fid for fid in target_ids if fid not in sent_ids]
    firms_by_id = {f["id"]: f for f in FIRMS}
    targets = [firms_by_id[fid] for fid in target_ids]

    opt_outs = {str(x).strip().lower() for x in _load_json_list(OPT_OUTS_PATH)}
    existing_domains = {str(x).strip().lower() for x in _load_json_list(EXISTING_DOMAINS_PATH)}
    logged_emails, logged_domains, _ = _load_logged_sent_history()

    domains = [t["email"].strip().lower().split("@", 1)[1] for t in targets]
    today_count, imap_dupes = check_gmail_sent_volume_and_dupes(domains)
    print(f"[PREFLIGHT] Today Sent Mail count on {PRIMARY_ACCOUNT}: {today_count} (ceiling: {SAFE_TODAY_VOLUME_CEILING})", flush=True)
    if today_count + len(targets) > SAFE_TODAY_VOLUME_CEILING:
        raise RuntimeError(f"Aborting: {today_count} sent today + {len(targets)} batch would exceed safe ceiling {SAFE_TODAY_VOLUME_CEILING}")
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
        assert domain not in seen_batch_domains, f"Duplicate domain inside wave: {domain}"
        seen_batch_domains.add(domain)

        mx_primary, resolved_ip = verify_mx_and_ip(domain)
        subject, body = build_sunday_email(idx, firm)
        verify_copy_rules(to_addr, subject, body, firm)
        prepared.append({
            "firm": firm,
            "to": to_addr,
            "domain": domain,
            "mx": mx_primary,
            "ip": resolved_ip,
            "subject": subject,
            "body": body,
        })

    print(f"[PREFLIGHT] {len(prepared)}/{len(targets)} targets passed (wave={wave_arg}): 0 dashes, 0 AI terms, 1 URL, 0 duplicates, 100% live MX+IP.", flush=True)
    return prepared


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


def dispatch_wave(wave_arg: str, dry_run: bool = True, resume_unsent: bool = False) -> int:
    prepared = run_preflight(wave_arg, dry_run=dry_run, resume_unsent=resume_unsent)
    total = len(prepared)

    if dry_run:
        for i, item in enumerate(prepared):
            f = item["firm"]
            print(f"[{i+1:02d}/{total}] id={f['id']} ({f['prov']}, {f['city']}) -> {item['to']} | MX: {item['mx']} ({item['ip']}) | Subj: {item['subject']}", flush=True)
        print("\n=== SAMPLE RENDERED EMAILS (VARIANTS 0 TO 7) ===", flush=True)
        for v in range(min(8, total)):
            sample = prepared[v]
            print(f"\n[Variant {v}] To: {sample['to']}\nSubject: {sample['subject']}\n\n{sample['body']}", flush=True)
        print(f"\n[DRY RUN COMPLETE] All {total}/{total} emails passed validation. Zero emails sent.", flush=True)
        return 0

    pw = get_app_password()
    if not pw:
        raise RuntimeError("No Gmail app password found.")

    sent_ids_list = list(_load_json_list(SENT_IDS_PATH))
    existing_domains_set = {str(x).strip().lower() for x in _load_json_list(EXISTING_DOMAINS_PATH)}
    tls_ctx = ssl.create_default_context()
    sent_now = 0
    slow_streak = 0
    batch_sent_emails = set()

    for i, item in enumerate(prepared):
        check_circuit_breaker()
        if i > 0:
            scan_inbox_for_trouble(pw, batch_sent_emails)

        f = item["firm"]
        msg = build_plain_message(item["to"], item["subject"], item["body"])
        t0 = time.monotonic()
        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=tls_ctx, timeout=20) as server:
                server.login(PRIMARY_ACCOUNT, pw)
                refused = server.send_message(msg)
                if refused:
                    trip_circuit_breaker(f"SMTP refused recipient {item['to']}: {refused}")
                    return 2
        except smtplib.SMTPException as exc:
            trip_circuit_breaker(f"SMTP error after {sent_now}/{total} sent at {item['to']}: {exc}")
            return 2
        except Exception as exc:
            trip_circuit_breaker(f"Transport error after {sent_now}/{total} sent at {item['to']}: {exc}")
            return 2

        elapsed = time.monotonic() - t0
        sent_now += 1
        batch_sent_emails.add(item["to"])
        if f["id"] not in sent_ids_list:
            sent_ids_list.append(f["id"])
        existing_domains_set.add(item["domain"])
        _save_json(SENT_IDS_PATH, sent_ids_list)
        _save_json(EXISTING_DOMAINS_PATH, sorted(existing_domains_set))
        log_event(
            "SENT_OUTREACH_WORLDWIDE",
            {
                "id": f["id"],
                "firm": f["name"],
                "country": f["prov"],
                "city": f["city"],
                "to": item["to"],
                "subject": item["subject"],
                "wave": int(wave_arg),
            },
        )
        print(f"[{sent_now:02d}/{total}] Sent ({elapsed:.1f}s) -> {item['to']} ({f['name']}, {f['city']} {f['prov']}) | {item['subject']}", flush=True)

        if elapsed > SLOW_SMTP_THRESHOLD_SEC:
            slow_streak += 1
            print(f"[HEALTH WARN] Slow Gmail SMTP send ({elapsed:.1f}s, streak={slow_streak}) for {item['to']}", flush=True)
            if slow_streak >= CONSECUTIVE_SLOW_LIMIT:
                trip_circuit_breaker(f"Consecutive slow Gmail SMTP responses (>{SLOW_SMTP_THRESHOLD_SEC}s) indicating throttling")
                return 2
        else:
            slow_streak = 0

        if i < total - 1:
            delay = random.uniform(MIN_JITTER_SEC, MAX_JITTER_SEC)
            print(f"    Waiting {delay:.1f}s before next send...", flush=True)
            time.sleep(delay)

    print("Waiting 15s post-batch to verify zero immediate bounces on INBOX...", flush=True)
    time.sleep(15)
    scan_inbox_for_trouble(pw, batch_sent_emails)
    print(f"[WAVE {wave_arg} COMPLETE] Successfully sent {sent_now}/{total} worldwide emails with 0 bounces.", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Worldwide Sunday-for-Monday zero-dash, zero-AI, circuit-breaker outreach sender.")
    parser.add_argument("--wave", required=True, choices=["2", "3", "4", "5", "all"], help="Which worldwide wave to validate or send.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Validate targets and copy without sending.")
    group.add_argument("--send", action="store_true", help="Send validated wave (single wave only: 2, 3, 4, or 5).")
    parser.add_argument("--resume", action="store_true", help="Skip firm IDs already recorded in sent_outreach_ids.json.")
    args = parser.parse_args()
    if args.send and args.wave == "all":
        parser.error("For anti-ban safety, --send only accepts one spaced wave at a time (2, 3, 4, or 5).")
    return dispatch_wave(args.wave, dry_run=args.dry_run, resume_unsent=args.resume)


if __name__ == "__main__":
    sys.exit(main())
