"""The budget database (sqlite/budget.db), shared with AKBV.ahk.

Values come back as text, the way the AutoHotkey SQLite class returns them, so
numbers print in the pages exactly as they did before. Imports run
sqlite/import.base, the same script AKBV.ahk feeds to sqlite3.exe.
"""

import csv
import io
import re
import shlex
import sqlite3
from functools import lru_cache

from . import paths


def _decode(raw):
    # sqlite3.exe stored the ABS exports' bytes as they were (Windows-1252), so
    # older tables can hold text that is not UTF-8.
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def connect(db_path=None):
    conn = sqlite3.connect(db_path or paths.DB_PATH, isolation_level=None, check_same_thread=False)
    conn.text_factory = _decode
    return conn


@lru_cache(maxsize=None)
def real_to_text(value):
    """A REAL as text, the way the sqlite3.dll AKBV ships with (3.42) does it:
    printf("%!.15g"), so 90984.6 stays "90984.6" and 94806 becomes "94806.0".
    Newer SQLite versions print up to 17 digits (90984.599999999991)."""
    if value != value or value in (float("inf"), float("-inf")):
        return _special_real_text(value)
    text = f"{value:.15g}"
    mantissa, e, exponent = text.partition("e")
    if "." not in mantissa:
        mantissa += ".0"
    return mantissa + e + exponent


def _special_real_text(value):
    if value != value:
        return ""  # NaN is stored as NULL by SQLite
    return "Inf" if value > 0 else "-Inf"


class Database:
    def __init__(self, db_path=None):
        self.conn = connect(db_path)

        self._real_to_text = real_to_text

    def close(self):
        self.conn.close()

    def _text(self, value):
        if value is None:
            return ""
        if isinstance(value, float):
            return self._real_to_text(value)
        if isinstance(value, bytes):
            return _decode(value)
        return str(value)

    def rows(self, sql, params=()):
        """All rows, every value as text ("" for NULL)."""
        cursor = self.conn.execute(sql, params)
        return [[self._text(v) for v in row] for row in cursor.fetchall()]

    def rows_with_names(self, sql):
        cursor = self.conn.execute(sql)
        names = [d[0] for d in cursor.description]
        return names, [[self._text(v) for v in row] for row in cursor.fetchall()]

    def execute(self, sql, params=()):
        self.conn.execute(sql, params)

    # --- scenarios -------------------------------------------------------

    def scenarios(self):
        """[{date_created, fiscal_year, operating:{alias, scenario}, capital:{...}}], newest first."""
        if not self.rows("SELECT name FROM sqlite_master WHERE type='table' AND name='BUDGETS'"):
            return []
        found = {}
        for date_created, alias, kind, report, scenario, fiscal_year in self.rows(
                'SELECT DATECREATED, ALIAS, TYPE, REPORT, SCENARIO, FISCALYEAR FROM "BUDGETS" ORDER BY rowid'):
            entry = found.setdefault(date_created, {"date_created": date_created, "fiscal_year": fiscal_year})
            entry[kind] = {"alias": alias, "scenario": scenario, "report": report}
        return sorted(found.values(), key=lambda s: s["date_created"], reverse=True)

    def scenario(self, date_created):
        for entry in self.scenarios():
            if entry["date_created"] == date_created:
                return entry
        return None

    def tables(self):
        return {r[0] for r in self.rows("SELECT name FROM sqlite_master WHERE type='table'")}


# --- import --------------------------------------------------------------------

def _read_export(path):
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _import_file(conn, path, table, skip=0):
    """sqlite3 shell ".import" in tab mode: a new table takes its columns from the first row."""
    rows = list(csv.reader(io.StringIO(_read_export(path), newline=""), delimiter="\t"))
    rows = rows[skip:]
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    quoted = '"' + table.replace('"', '""') + '"'
    if not exists:
        header, rows = rows[0], rows[1:]
        columns = ", ".join('"' + (c or f"column{i + 1}").replace('"', '""') + '" TEXT' for i, c in enumerate(header))
        conn.execute(f"CREATE TABLE {quoted} ({columns})")
    width = len(conn.execute(f"SELECT * FROM {quoted} LIMIT 0").description)
    marks = ", ".join("?" * width)
    fixed = []
    for row in rows:
        if row == [] or row == [""]:
            continue
        row = (row + [None] * width)[:width]
        fixed.append(row)
    conn.executemany(f"INSERT INTO {quoted} VALUES ({marks})", fixed)
    return len(fixed)


def run_import_script(script_text, db_path=None):
    """Run an import.base script: SQL plus the shell commands it uses (.mode, .open, .import, .quit)."""
    conn = sqlite3.connect(db_path or paths.DB_PATH, isolation_level=None)
    try:
        conn.execute("BEGIN")
        sql_buffer = []
        for line in script_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("."):
                parts = shlex.split(stripped, posix=True)
                command = parts[0]
                if command == ".import":
                    args = parts[1:]
                    skip = 0
                    if args[0] == "--skip":
                        skip = int(args[1])
                        args = args[2:]
                    _import_file(conn, args[0], args[1], skip)
                elif command == ".quit":
                    break
                # .mode tabs and .open budget.db need nothing here.
                continue
            sql_buffer.append(line)
            statement = "\n".join(sql_buffer)
            if sqlite3.complete_statement(statement):
                conn.execute(statement)
                sql_buffer = []
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def read_scenario_info(file_1512, file_272):
    """What AKBV.ahk reads from the exports: suggested names and scenario numbers."""
    with open(file_1512, encoding="latin-1", newline="") as f:
        f.readline()
        line = f.readline().rstrip("\r\n")
    field = line.split("\t")[10]                     # SCEN1_AMOUNT=FY2025 Authorized (21873)
    op_name = field.split("=", 1)[1] if "=" in field else field
    op_name = re.sub(r"\(\d+\)", "", op_name).strip()
    op_number = line.split("(")[1].split(")")[0]

    rows = csv.reader(io.StringIO(_read_export(file_272), newline=""), delimiter="\t")
    next(rows)
    first = next(rows)
    return {
        "op_name": op_name, "op_scenario": op_number,
        "cap_name": first[1].strip(), "cap_scenario": first[0],
    }


def remove_scenario(date_created, db_path=None):
    """Take a scenario back out of the database: its BUDGETS rows and its 1512 and 272 tables."""
    date_created = str(date_created)
    if not date_created.isdigit():
        raise ValueError(f"Not a scenario id: {date_created}")
    conn = sqlite3.connect(db_path or paths.DB_PATH, isolation_level=None)
    try:
        conn.execute("BEGIN")
        tables = [name for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?", (date_created + "%",))
            if name.startswith(date_created + "_")]
        for name in tables:
            conn.execute('DROP TABLE "' + name.replace('"', '""') + '"')
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='BUDGETS'").fetchone():
            conn.execute('DELETE FROM "BUDGETS" WHERE DATECREATED = ?', (date_created,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return tables


def import_scenario(date_created, file_1512, file_272, op_name, cap_name, fiscal_year, db_path=None):
    """import_files_to_database(): fill in sqlite/import.base and run it."""
    info = read_scenario_info(file_1512, file_272)
    script = open(paths.IMPORT_BASE, encoding="utf-8-sig").read()

    def sql_text(value):
        return str(value).replace("'", "''")

    fiscal_year = re.sub(r"(?i)fy", "", str(fiscal_year)).strip()
    if not fiscal_year.isdigit():
        raise ValueError("Fiscal year must be a number, like 2026.")
    for key, value in {
        "%date_created%": date_created,
        "%budget_fiscal_year%": fiscal_year,
        "%op_budget_name%": sql_text(op_name),
        "%cap_budget_name%": sql_text(cap_name),
        "%operating_scenario_1512%": info["op_scenario"],
        "%1512_file%": str(file_1512).replace("'", "''"),
        "%capital_scenario_272%": info["cap_scenario"],
        "%272_file%": str(file_272).replace("'", "''"),
    }.items():
        script = script.replace(key, value)
    run_import_script(script, db_path)
    return info
