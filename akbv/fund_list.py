"""The ABS fund list: name and type of every fund code.

ABS has two exports with the same contents, either works:
Export 1353 (Fund Code Listing) and Export 1211 (Fund Codes).

AKBV.ahk has its fund types and names written into the program, so funds newer
than those lists showed up as "(e:Unknown)". The Python version also reads the
fund list exported from ABS, kept in sqlite/fund_codes.tsv. Only the columns
AKBV needs are kept (code, names, class, active); the export's comments and
user names are left out.
"""

import csv
import io
from datetime import datetime

from . import ahk, paths
from . import reference_data as ref

EXPORTS = "Export 1353 (Fund Code Listing) or Export 1211 (Fund Codes)"
FIRST_CAPITAL_FUND_COLUMN = 46  # "1002 Fed Rcpts" in the 272 export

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
        raise ValueError(f"This doesn't look like ABS {EXPORTS}: it has no " + ", ".join(missing) + " column.")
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


def known_codes(funds):
    """Fund codes whose type AKBV knows: the built-in lists plus the fund list."""
    built_in = set(ref.UGF_FUND_CODES + ref.DGF_FUND_CODES + ref.OTHER_FUND_CODES + ref.FEDERAL_FUND_CODES)
    return built_in | {code for code, fund in funds.items() if type_key(fund)}


def scenario_funds(db, date_created):
    """{code: name} for every fund a scenario's operating or capital budget uses."""
    scenario = db.scenario(date_created) or {}
    used = {}
    if "operating" in scenario:
        table = f"{date_created}_{scenario['operating']['scenario']}_1512"
        for (report_line,) in db.rows(f'SELECT DISTINCT REPORT_LINE FROM "{table}" WHERE LINE_TYPE=\'Revenue\''):
            if ahk.is_integer(report_line[:4]):
                used.setdefault(report_line[:4], report_line)
    if "capital" in scenario:
        table = f"{date_created}_{scenario['capital']['scenario']}_272"
        names, rows = db.rows_with_names(f'SELECT * FROM "{table}"')
        for index in range(FIRST_CAPITAL_FUND_COLUMN - 1, len(names)):
            code = names[index][:4]
            if ahk.is_integer(code) and code not in used and any(
                    ahk.greater_than_zero(row[index]) for row in rows):
                used[code] = names[index]
    return used


def unknown_funds(db, date_created, path=None):
    """[(code, name)] of a scenario's funds that AKBV can't type yet."""
    known = known_codes(load(path))
    return sorted((code, name) for code, name in scenario_funds(db, date_created).items() if code not in known)
