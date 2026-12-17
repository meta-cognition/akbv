"""Split an ABS capital project summary PDF into one PDF per project.

Each page of the ABS project summary export carries a header such as
"Reference No: 64680" (sometimes "Reference No: AMD 64712"). A new project
starts whenever that number changes, so projects of 1, 2, 3 or more pages are
kept together. Each project is written as <refnum>.pdf, which is the name
AKBV.ahk links capital project nodes to (@@@OMBSOURCE@@@/<refnum>.pdf).

This replaces the A-PDF Content Splitter rule in resources/content splitter.

Usage:
    python tools/split_projects.py "abs exports/FY2025/Project Summaries.pdf" out_dir
    python tools/split_projects.py PDF out_dir --check-272 "abs exports/FY2025/...report 272.txt"
    python tools/split_projects.py PDF out_dir --dry-run

Requires: pip install pypdf
"""

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

from pypdf import PdfReader, PdfWriter

REFERENCE_NO = re.compile(r"Reference No:\s*(?:AMD\s*)?(\d+)")


def group_pages(reader):
    """Return ([(refnum, [page indexes])...], [page numbers with no refnum])."""
    groups = []
    missing = []
    for index, page in enumerate(reader.pages):
        match = REFERENCE_NO.search(page.extract_text() or "")
        if not match:
            # No header found: keep the page with the project before it.
            missing.append(index + 1)
            if groups:
                groups[-1][1].append(index)
            continue
        refnum = match.group(1)
        if groups and groups[-1][0] == refnum:
            groups[-1][1].append(index)
        else:
            groups.append((refnum, [index]))
    return groups, missing


def write_groups(reader, groups, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for refnum, pages in groups:
        writer = PdfWriter()
        for index in pages:
            writer.add_page(reader.pages[index])
        with open(out_dir / f"{refnum}.pdf", "wb") as handle:
            writer.write(handle)


def refnums_from_272(path):
    """Read the refnum column of an ABS report 272 export (tab-delimited)."""
    with open(path, encoding="latin-1", newline="") as handle:
        rows = csv.reader(handle, delimiter="\t")
        header = next(rows)
        column = header.index("refnum")
        return {row[column] for row in rows if len(row) > column and row[column].isdigit()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path, help="ABS project summary PDF")
    parser.add_argument("out_dir", type=Path, help="folder for the <refnum>.pdf files")
    parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    parser.add_argument("--check-272", type=Path, metavar="TXT",
                        help="report 272 export to check refnums against")
    args = parser.parse_args(argv)

    reader = PdfReader(args.pdf)
    groups, missing = group_pages(reader)
    refnums = [refnum for refnum, _ in groups]
    repeated = sorted(r for r, n in Counter(refnums).items() if n > 1)
    sizes = sorted(Counter(len(pages) for _, pages in groups).items())

    print(f"{len(reader.pages)} pages, {len(groups)} projects")
    print("pages per project: " + ", ".join(f"{size}p x {count}" for size, count in sizes))
    if missing:
        print(f"WARNING: no Reference No on pages {missing}; kept with the previous project")
    if repeated:
        print(f"WARNING: refnums split by other projects (later file overwrites earlier): {repeated}")

    if args.check_272:
        expected = refnums_from_272(args.check_272)
        found = set(refnums)
        print(f"272 check: {len(expected & found)} matched, "
              f"{len(expected - found)} in 272 without a PDF, {len(found - expected)} PDFs not in 272")
        for label, values in (("no PDF", expected - found), ("not in 272", found - expected)):
            if values:
                print(f"  {label}: {sorted(values, key=int)}")

    if not args.dry_run:
        write_groups(reader, groups, args.out_dir)
        print(f"wrote {len(groups)} files to {args.out_dir}")
    return 1 if missing or repeated else 0


if __name__ == "__main__":
    sys.exit(main())
