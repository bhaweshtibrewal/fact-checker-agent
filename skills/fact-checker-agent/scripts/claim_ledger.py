#!/usr/bin/env python3
"""Fact Checker Agent: every claim gets Verified, Unverified or Wrong before a report is merged.

  python3 claim_ledger.py init > ledger.csv                 an empty ledger with the right columns
  python3 claim_ledger.py urls report.md                    every URL in the report, cleaned and de-duplicated
  python3 claim_ledger.py urls report.md --check-urls       also fetch each one (off by default; uses the network)
  python3 claim_ledger.py crosscheck report.md              URLs used in the body but missing from the cited list
  python3 claim_ledger.py check ledger.csv                  exit 1 while weak claims sit in the evidence set
  python3 claim_ledger.py ids report.md --register ledger.csv
                                                            exit 1 when a cited id (S-12, CL-104) is not in the register

Standard library only. Nothing is written except what you redirect yourself.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import urllib.error
import urllib.request

COLUMNS = ["id", "claim", "source", "status", "checked_on", "evidence", "used_as_evidence", "note"]
STATUSES = ("Verified", "Unverified", "Wrong")
CITED_HEADING = re.compile(r"^#{1,6}\s*(works cited|references|sources|bibliography|citations)\b.*$", re.I | re.M)
URL = re.compile(r"https?\\?:(?://|\\/\\/)[^\s<>\"'\]|]+", re.I)
EXT_DIGITS = re.compile(r"(\.(?:html?|pdf|php|aspx?|md))(\d{1,3})$", re.I)


def clean_url(raw: str) -> str:
    """Undo export escapes (https\\://, www\\., \\_), drop trailing punctuation and glued footnote digits."""
    u = raw.replace("\\", "")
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
    m = CITED_HEADING.search(text)
    return (text, "") if not m else (text[:m.start()], text[m.start():])


def crosscheck(text: str) -> dict:
    body, cited = split_cited(text)
    b = {u.rstrip("/").lower(): u for u in extract(body)}
    c = {u.rstrip("/").lower(): u for u in extract(cited)}
    return {"has_cited_list": bool(cited),
            "suspects": [b[k] for k in b if k not in c],
            "cited_unused": [c[k] for k in c if k not in b]}


def fetch_status(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "fact-checker-agent"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return str(r.status)
    except urllib.error.HTTPError as e:
        return str(e.code)
    except Exception as e:  # DNS failure, timeout, TLS error
        return f"error: {type(e).__name__}"


def truthy(v: str) -> bool:
    return (v or "").strip().lower() in {"yes", "y", "true", "1"}


def check_rows(rows: list[dict]) -> tuple[list[str], list[str], dict]:
    problems, blocking = [], []
    tally = {s: 0 for s in STATUSES}
    ids = set()
    for lineno, r in enumerate(rows, start=2):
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
        if truthy(r.get("used_as_evidence", "")) and status != "Verified":
            blocking.append(f"{rid}: {status} but used as evidence")
    return problems, blocking, tally


VOLATILE = re.compile(r"(\bprice|\bpricing|\bcost|\$|\u20ac|\u00a3|\bper month\b|\bplan\b|\blimit|\bcap\b|\bquota|"
                      r"\bfree tier|\ballowance|\blaw\b|\bact\b|\bregulation|\bdirective|\bstatute|\bfine[sd]?\b)", re.I)


def stale_rows(rows: list[dict], max_age_days: int, today=None) -> list[str]:
    """Warn on Verified rows about a price, limit or law whose checked_on is older than max_age_days."""
    import datetime as dt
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
    rx, found = re.compile(pattern), set()
    for path in paths:
        text = open(path, encoding="utf-8").read()
        if str(path).lower().endswith(".csv"):
            for row in csv.DictReader(text.splitlines()):
                found |= set(rx.findall(row.get(column, "") or ""))
            continue
        for line in text.splitlines():
            head = re.match(r"^\s*(?:#{1,6}\s+|\|\s*|[-*]\s+)(.*)", line)
            if head:
                m = rx.match(head.group(1).strip())
                if m:
                    found.add(m.group(0))
    return found


def cited_ids(text: str, pattern: str = DEFAULT_ID) -> dict[str, list[int]]:
    """Every id cited in a document with the line numbers. A written range keeps only its two end points."""
    rx, cited = re.compile(pattern), {}
    for n, line in enumerate(text.splitlines(), 1):
        for m in rx.finditer(line):
            cited.setdefault(m.group(0), []).append(n)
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
            for cid, lines in check_ids(open(report, encoding="utf-8").read(), defined, a.pattern):
                missing += 1
                print(f"MISSING: {report}:{','.join(map(str, lines))} cites {cid}, not in the register", file=out)
        print(f"{missing} missing id(s); register defines {len(defined)}", file=out)
        return 1 if missing else 0
    if a.cmd == "init":
        csv.writer(out, lineterminator="\n").writerow(COLUMNS)
        return 0
    if a.cmd in ("urls", "crosscheck"):
        text = open(a.report, encoding="utf-8").read()
    if a.cmd == "urls":
        for link in extract(text):
            print(f"{link}\t{fetch_status(link)}" if a.check_urls else link, file=out)
        return 0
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
    with open(a.ledger, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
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
