"""Tell ABS export files apart by their first line, so a mixed-up file is caught before importing.

The same checks run in the browser as soon as a file is chosen (the script in templates/base.html).
"""

KINDS = {
    "1512": "1512 export (Component Detail)",
    "272": "272 export (Project Information)",
    "pdf": "Capital Project Summaries PDF",
    "fundlist": "fund list (Export 1353 or 1211)",
}


def detect(head):
    """The kind of file whose first bytes are `head`, or None."""
    if head.startswith(b"%PDF"):
        return "pdf"
    first_line = head.decode("latin-1").lstrip("\ufeff\xef\xbb\xbf").splitlines()[0] if head.strip() else ""
    columns = {c.strip().upper() for c in first_line.split("\t")}
    if {"REPORT_SORT", "SCEN1_AMOUNT"} <= columns:
        return "1512"
    if {"SCENARIO_ID", "REFNUM"} <= columns:
        return "272"
    if {"FUND_CODE", "SHORT_NAME"} <= columns:
        return "fundlist"
    return None


def check(path, expected):
    """Raise ValueError unless the file at `path` is the `expected` kind of ABS file."""
    with open(path, "rb") as f:
        found = detect(f.read(8192))
    if found == expected:
        return
    name = getattr(path, "name", str(path))
    if found:
        raise ValueError(f'"{name}" is the {KINDS[found]}, not the {KINDS[expected]}. Check which file went in which box.')
    raise ValueError(f'"{name}" doesn\'t look like the {KINDS[expected]}.')
