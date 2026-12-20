"""The ABS fund list ("Export Fund Code Listing"): name and type of every fund code.

AKBV.ahk has its fund types and names written into the program, so funds newer
than those lists showed up as "(e:Unknown)". The Python version also reads the
fund list exported from ABS, kept in sqlite/fund_codes.tsv. Only the columns
AKBV needs are kept (code, names, class, active); the export's comments and
user names are left out.
"""

import csv
import io
from datetime import datetime

from . import paths

COLUMNS = ["FUND_CODE", "SHORT_NAME", "LONG_NAME", "CLASS", "ACTIVE"]

# CLASS in the export -> AKBV's fund type key
CLASS_TO_TYPE = {"U": "UGF", "D": "DGF", "O": "Other", "F": "Federal"}


def _read_text(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def parse(raw):
    """Rows of an ABS fund list export (tab separated, header row), as dicts."""
    reader = csv.DictReader(io.StringIO(_read_text(raw), newline=""), delimiter="\t")
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("This doesn't look like the ABS fund code listing export: it has no "
                         + ", ".join(missing) + " column.")
    funds = []
    for row in reader:
        code = (row["FUND_CODE"] or "").strip()
        if len(code) == 4 and code.isdigit():
            funds.append({c: (row[c] or "").strip() for c in COLUMNS})
    if not funds:
        raise ValueError("No fund codes were found in this file.")
    return funds


def save(raw, path=None):
    """Keep a new export (only the columns AKBV uses). Returns the number of funds."""
    path = path or paths.FUND_LIST
    funds = parse(raw)
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, COLUMNS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(sorted(funds, key=lambda f: f["FUND_CODE"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out.getvalue(), encoding="utf-8", newline="")
    return len(funds)


def load(path=None):
    """{code: {SHORT_NAME, LONG_NAME, CLASS, ACTIVE}}, or {} when there is no fund list yet."""
    path = path or paths.FUND_LIST
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}
    return {f["FUND_CODE"]: f for f in parse(raw)}


def info(path=None):
    """(number of funds, when the list was saved) for the home page, or (0, None)."""
    path = path or paths.FUND_LIST
    if not path.exists():
        return 0, None
    return len(load(path)), datetime.fromtimestamp(path.stat().st_mtime)


def type_key(fund):
    """AKBV's fund type key for a fund list entry, or None."""
    return CLASS_TO_TYPE.get(fund.get("CLASS", "").upper()) if fund else None
