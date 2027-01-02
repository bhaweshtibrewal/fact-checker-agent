#!/usr/bin/env python3
"""Fact Checker Agent: every claim gets Verified, Unverified or Wrong before a report is merged.

  python3 claim_ledger.py init > ledger.csv                 an empty ledger with the right columns
  python3 claim_ledger.py urls report.md                    every URL in the report, cleaned and de-duplicated
  python3 claim_ledger.py urls report.md --check-urls       also fetch each one (off by default; uses the network). Exit 1 when
                                                            one does not answer with 2xx. Addresses inside your own network
                                                            are skipped and named, also when a page sends you on to one
  python3 claim_ledger.py crosscheck report.md              URLs used in the body but missing from the cited list
  python3 claim_ledger.py check ledger.csv                  exit 1 while weak claims sit in the evidence set
  python3 claim_ledger.py ids report.md --register ledger.csv
                                                            exit 1 when a cited id (S-12, CL-104) is not in the register.
                                                            A written range (CL-1 to CL-5) counts every id inside it

Standard library only. Nothing is written except what you redirect yourself.
Exit codes: 0 clean, 1 something to fix, 2 nothing was checked (a missing file, no rows, no links, an unknown column).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import ipaddress
import re
import socket
import sys
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import urlsplit

COLUMNS = ["id", "claim", "source", "status", "checked_on", "evidence", "used_as_evidence", "note"]
STATUSES = ("Verified", "Unverified", "Wrong")
NEEDED = ["id", "claim", "source", "status", "used_as_evidence"]
_LIST = r"(?:works cited|references|sources|bibliography|citations)"
# The whole heading must name the list: "Sources of traffic" is a chapter, not a list of sources.
CITED_HEADING = re.compile(rf"^(#{{1,6}})[ \t]*(?:\d+[.)]?[ \t]+)?[*_]*{_LIST}(?:[ \t]+(?:and|&)[ \t]+(?:{_LIST}|notes)|[ \t]+(?:cited|used|consulted))?"
                           r"[ \t]*(?:\([^)\n]*\))?[ \t]*:?[*_]*:?[ \t]*#*[ \t]*$", re.I | re.M)
URL = re.compile(r"https?\\?:(?://|\\/\\/)[^\s<>\"'\]|]+", re.I)
EXT_DIGITS = re.compile(r"(\.(?:html?|pdf|php|aspx?|md))(\d{1,3})$", re.I)


class Stop(Exception):
    """Nothing could be checked: the run ends with exit 2 and one line that says why."""


def read_text(path) -> str:
    """UTF-8 with or without a byte order mark (Excel writes one), or UTF-16 with one."""
    with open(path, "rb") as fh:
        raw = fh.read()
    return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")


def read_table(path, needed) -> list[dict]:
    """CSV rows with the header in lower case. Commas, semicolons or tabs. A missing column stops the run."""
    text = read_text(path)
    first = text.lstrip().split("\n", 1)[0]
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=first.count))
    head = [re.sub(r"[\s-]+", "_", h.strip().lower()) for h in next(reader, [])]
    missing = [c for c in needed if c not in head]
    if missing:
        raise Stop(f"{path}: no column {', '.join(missing)} (found: {', '.join(h for h in head if h) or 'nothing'})")
    return [dict(zip(head, row + [""] * (len(head) - len(row)))) for row in reader]


def clean_url(raw: str) -> str:
    """Undo export escapes (https\\://, www\\., \\_), drop trailing punctuation and glued footnote digits."""
    u = "".join(c for c in raw.replace("\\", "") if unicodedata.category(c) not in ("Cc", "Cf"))
    while True:
        before = u
        u = u.rstrip(".,;:!?*>")
        if u.endswith(")") and u.count("(") < u.count(")"):
            u = u[:-1]  # a closing bracket from the prose, not part of the link
        if u == before:
            break
    u = EXT_DIGITS.sub(r"\1", u)
    return u


def extract(text: str) -> list[str]:
    seen, out = set(), []
    for m in URL.finditer(text):
        u = clean_url(m.group(0))
        key = u.rstrip("/").lower()
        if key not in seen:
            seen.add(key)
            out.append(u)
    return out


def split_cited(text: str) -> tuple[str, str]:
    """(everything else, the source list). The list is the last heading that names one, up to the next heading of its level."""
    found = list(CITED_HEADING.finditer(text))
    if not found:
        return text, ""
    m = found[-1]
    nxt = re.compile(rf"^#{{1,{len(m.group(1))}}}[ \t]+\S", re.M).search(text, m.end())
    end = nxt.start() if nxt else len(text)
    return text[:m.start()] + text[end:], text[m.start():end]


def crosscheck(text: str) -> dict:
    body, cited = split_cited(text)
    b = {u.rstrip("/").lower(): u for u in extract(body)}
    c = {u.rstrip("/").lower(): u for u in extract(cited)}
    return {"has_cited_list": bool(cited),
            "suspects": [b[k] for k in b if k not in c],
            "cited_unused": [c[k] for k in c if k not in b]}


def is_private(url):
    """True when the name leads to an address inside a machine or a network. No address at all: the fetch will say so."""
    try:
        found = {i[4][0] for i in socket.getaddrinfo(urlsplit(url).hostname, None)}
        return any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in found)
    except (OSError, UnicodeError, ValueError):
        return False


class NoPrivate(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if is_private(newurl):
            raise PrivateAddress
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class PrivateAddress(Exception):
    """A page sent us on to an address inside the network."""


def fetch_status(url: str, timeout: float = 10.0) -> str:
    if is_private(url):
        return "skipped: private address"
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "fact-checker-agent"})
        with urllib.request.build_opener(NoPrivate).open(req, timeout=timeout) as r:
            return str(r.status)
    except urllib.error.HTTPError as e:
        return str(e.code)
    except PrivateAddress:
        return "skipped: it leads to a private address"
    except Exception as e:  # DNS failure, timeout, TLS error
        return f"error: {type(e).__name__}"


YES = {"yes", "y", "true", "1", "x", "used", chr(0x2713), chr(0x2714)}
NO = {"", "no", "n", "false", "0", "none", "na", "n/a", "-", "unused", chr(0x2717), chr(0x2718)}


def truthy(v: str) -> bool:
    """Used as evidence? Only a blank or a clear no is a no, so an unclear answer can never hide a weak claim."""
    return used_word(v) not in NO


def used_word(v: str) -> str:
    words = (v or "").strip().lower().split()
    return (words[0].rstrip(".,;:!") or words[0]) if words else ""


def blank(row: dict) -> bool:
    return not any(v.strip() for v in row.values() if isinstance(v, str))


def check_rows(rows: list[dict], today=None) -> tuple[list[str], list[str], dict]:
    today = today or dt.date.today()
    problems, blocking = [], []
    tally = {s: 0 for s in STATUSES}
    ids = set()
    for lineno, r in enumerate(rows, start=2):
        if blank(r):
            continue  # Excel leaves lines with only commas
        rid = (r.get("id") or "").strip() or f"row {lineno}"
        if rid in ids:
            problems.append(f"{rid}: duplicate id")
        ids.add(rid)
        status = (r.get("status") or "").strip().capitalize()
        if status not in STATUSES:
            problems.append(f"{rid}: status {r.get('status')!r} must be one of {', '.join(STATUSES)}")
            status = "Unverified"
        tally[status] += 1
        if not (r.get("claim") or "").strip():
            problems.append(f"{rid}: empty claim")
        if not (r.get("source") or "").strip():
            problems.append(f"{rid}: no source")
        if status != "Unverified" and not (r.get("checked_on") or "").strip():
            problems.append(f"{rid}: {status} needs a checked_on date")
        if status == "Verified" and not (r.get("evidence") or "").strip():
            problems.append(f"{rid}: Verified needs evidence (the exact place on the source page)")
        if status == "Wrong" and not (r.get("note") or "").strip():
            problems.append(f"{rid}: Wrong needs a note saying what is wrong")
        when = (r.get("checked_on") or "").strip()
        try:
            if dt.date.fromisoformat(when[:10]) > today:
                problems.append(f"{rid}: checked_on {when} is in the future")
        except ValueError:
            if when and status != "Unverified":  # "day 1" cannot be rechecked or aged: a Verified or Wrong row needs the day
                problems.append(f"{rid}: checked_on {when!r} is not a date (write YYYY-MM-DD)")
        if used_word(r.get("used_as_evidence", "")) not in YES | NO:
            problems.append(f"{rid}: used_as_evidence {r['used_as_evidence'].strip()!r} is not yes or no, counted as yes")
        if truthy(r.get("used_as_evidence", "")) and status != "Verified":
            blocking.append(f"{rid}: {status} but used as evidence")
    return problems, blocking, tally


VOLATILE = re.compile(r"(\bprice|\bpricing|\bcost|\$|\u20ac|\u00a3|\bper month\b|\bplan\b|\blimit|\bcap\b|\bquota|"
                      r"\bfree tier|\ballowance|\blaw\b|\bact\b|\bregulation|\bdirective|\bstatute|\bfine[sd]?\b)", re.I)


def stale_rows(rows: list[dict], max_age_days: int, today=None) -> list[str]:
    """Warn on Verified rows about a price, limit or law whose checked_on is older than max_age_days."""
    today = today or dt.date.today()
    warns = []
    for lineno, r in enumerate(rows, start=2):
        if (r.get("status") or "").strip().capitalize() != "Verified" or not VOLATILE.search(r.get("claim") or ""):
            continue
        rid = (r.get("id") or "").strip() or f"row {lineno}"
        try:
            checked = dt.date.fromisoformat((r.get("checked_on") or "").strip()[:10])
        except ValueError:
            warns.append(f"{rid}: price, limit or law claim with an unreadable checked_on date")
            continue
        age = (today - checked).days
        if age > max_age_days:
            warns.append(f"{rid}: price, limit or law claim last checked {age} days ago (limit {max_age_days}); recheck the official page")
    return warns


DEFAULT_ID = r"\b[A-Z]{1,5}-\d{1,5}\b"


def register_ids(paths, pattern: str = DEFAULT_ID, column: str = "id") -> set[str]:
    """Ids a register defines. A CSV gives its id column. Any other file gives ids that start a heading or a table row."""
    rx, found, empty = re.compile(pattern), set(), []
    for path in paths:
        before = len(found)
        if str(path).lower().endswith(".csv"):
            key = re.sub(r"[\s-]+", "_", column.strip().lower())
            for row in read_table(path, [key]):
                found |= {m.group(0) for m in rx.finditer(row[key])}
            if len(found) == before:
                empty.append(str(path))
            continue
        text = read_text(path)
        for line in text.splitlines():
            head = re.match(r"^\s*(?:#{1,6}\s+|\|\s*|[-*]\s+)(.*)", line)
            if head:
                m = rx.match(head.group(1).strip())
                if m:
                    found.add(m.group(0))
        if len(found) == before:
            empty.append(str(path))
    if found and empty:
        print(f"note: no new ids read from {', '.join(empty)}", file=sys.stderr)
    return found


RANGE_SPAN = 200  # ids at most; a wider written range is taken as a typo: only its two end points count
RANGE_JOIN = re.compile(r"\s*(?:\bto\b|\bthrough\b|\.\.|[-\u2013\u2014])\s*$", re.I)


def cited_ids(text: str, pattern: str = DEFAULT_ID) -> dict[str, list[int]]:
    """Every id cited in a document with the line numbers. A written range (CL-1 to CL-5, CL-1..CL-5, CL-1 - CL-5) counts
    every id inside it, when both ends share a prefix and it spans at most RANGE_SPAN ids."""
    rx, cited = re.compile(pattern), {}
    for n, line in enumerate(text.splitlines(), 1):
        found = list(rx.finditer(line))
        for m in found:
            cited.setdefault(m.group(0), []).append(n)
        for a, b in zip(found, found[1:]):
            ends = [re.fullmatch(r"(.*?)(\d+)", x.group(0)) for x in (a, b)]
            if not all(ends) or not RANGE_JOIN.fullmatch(line[a.end():b.start()]):
                continue
            (pa, lo), (pb, hi) = (e.groups() for e in ends)
            lo, hi = int(lo), int(hi)
            if pa != pb or not 0 < hi - lo < RANGE_SPAN or len(str(lo)) != len(ends[0].group(2)):
                continue  # other prefixes, a backwards or huge range or zero-padded ids (CL-001): left as two ids
            for k in range(lo + 1, hi):
                lines = cited.setdefault(f"{pa}{k}", [])
                if n not in lines:
                    lines.append(n)
    return cited


def check_ids(text: str, defined: set[str], pattern: str = DEFAULT_ID) -> list[tuple[str, list[int]]]:
    """Cited ids missing from the register, sorted.

    With the default pattern only ids whose prefix the register uses are checked, so terms such as UTF-8 or
    SHA-256 never count as citations. A custom pattern checks every match."""
    cited = cited_ids(text, pattern)
    if pattern == DEFAULT_ID:
        prefixes = {d.rsplit("-", 1)[0] for d in defined}
        cited = {i: lines for i, lines in cited.items() if i.rsplit("-", 1)[0] in prefixes}
    return sorted((i, lines) for i, lines in cited.items() if i not in defined)


def main(argv=None, out=sys.stdout) -> int:
    try:
        return run(argv, out)
    except (Stop, OSError, UnicodeError, csv.Error, re.error) as e:
        print(f"claim_ledger: nothing was checked: {e}", file=out)
        return 2


def run(argv=None, out=sys.stdout) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    u = sub.add_parser("urls")
    u.add_argument("report")
    u.add_argument("--check-urls", action="store_true", help="fetch every URL (network)")
    x = sub.add_parser("crosscheck")
    x.add_argument("report")
    c = sub.add_parser("check")
    c.add_argument("ledger")
    c.add_argument("--max-age", type=int, metavar="DAYS",
                   help="warn when a Verified price, limit or law claim was checked more than DAYS ago")
    i = sub.add_parser("ids")
    i.add_argument("report", nargs="+")
    i.add_argument("--register", action="append", required=True,
                   help="a CSV ledger (its id column) or a Markdown file whose headings or table rows define ids; repeatable")
    i.add_argument("--pattern", default=DEFAULT_ID, help="regular expression for one id (default: letters, dash, digits)")
    i.add_argument("--column", default="id", help="id column in a CSV register")
    a = p.parse_args(argv)
    if a.cmd == "ids":
        defined = register_ids(a.register, a.pattern, a.column)
        if not defined:
            print("the register defines no ids: check --register, --column and --pattern", file=out)
            return 2
        missing = 0
        for report in a.report:
            text = read_text(report)
            cited = cited_ids(text, a.pattern)
            if not cited:
                raise Stop(f"{report} cites no id of this shape (see --pattern)")
            if a.pattern == DEFAULT_ID:
                known = {d.rsplit("-", 1)[0] for d in defined}
                other = sorted(c for c in cited if c.rsplit("-", 1)[0] not in known)
                if other:
                    print(f"NOT CHECKED: {report} has {', '.join(other)}: the register has no id with this prefix", file=out)
                if len(other) == len(cited):
                    raise Stop(f"{report} cites no id with a prefix the register uses")
            for cid, lines in check_ids(text, defined, a.pattern):
                missing += 1
                print(f"MISSING: {report}:{','.join(map(str, lines))} cites {cid}, not in the register", file=out)
        print(f"{missing} missing id(s); register defines {len(defined)}", file=out)
        return 1 if missing else 0
    if a.cmd == "init":
        csv.writer(out, lineterminator="\n").writerow(COLUMNS)
        return 0
    if a.cmd in ("urls", "crosscheck"):
        text = read_text(a.report)
        if not extract(text):
            raise Stop(f"{a.report} has no links")
    if a.cmd == "urls":
        bad = 0
        for link in extract(text):
            status = fetch_status(link) if a.check_urls else ""
            bad += a.check_urls and not status.startswith("2")
            print(f"{link}\t{status}" if a.check_urls else link, file=out)
        return 1 if bad else 0
    if a.cmd == "crosscheck":
        r = crosscheck(text)
        if not r["has_cited_list"]:
            print("no works-cited heading found: every URL is unchecked against a list", file=out)
        for s in r["suspects"]:
            print(f"SUSPECT (used, not cited): {s}", file=out)
        for s in r["cited_unused"]:
            print(f"cited, never used: {s}", file=out)
        print(f"{len(r['suspects'])} suspect(s)", file=out)
        return 1 if r["suspects"] else 0
    rows = read_table(a.ledger, NEEDED)
    if all(blank(r) for r in rows):
        raise Stop(f"{a.ledger} has no rows")
    problems, blocking, tally = check_rows(rows)
    print(" / ".join(f"{name}: {count}" for name, count in tally.items()), file=out)
    for line in problems:
        print(f"problem: {line}", file=out)
    for line in blocking:
        print(f"BLOCKING: {line}", file=out)
    if a.max_age is not None:
        for line in stale_rows(rows, a.max_age):
            print(f"WARN: {line}", file=out)
    return 1 if problems or blocking else 0


if __name__ == "__main__":
    sys.exit(main())
