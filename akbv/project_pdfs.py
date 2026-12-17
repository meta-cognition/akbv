"""Capital project summary PDFs: split once per scenario into project_files/<DATECREATED>/<refnum>.pdf."""

import sys
from pathlib import Path

from . import paths

sys.path.insert(0, str(paths.ROOT / "tools"))
import split_projects  # noqa: E402  (tools/split_projects.py, shared with AKBV.ahk)


def scenario_dir(date_created):
    return paths.PROJECT_FILES / date_created


def count(date_created):
    folder = scenario_dir(date_created)
    return len(list(folder.glob("*.pdf"))) if folder.is_dir() else 0


def split(pdf_path, date_created, check_272=None):
    """Split the PDF for a scenario. Returns a summary dict (and writes split.log like AKBV.ahk)."""
    from pypdf import PdfReader

    out_dir = scenario_dir(date_created)
    out_dir.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(pdf_path)
    groups, missing = split_projects.group_pages(reader)
    split_projects.write_groups(reader, groups, out_dir)
    refnums = [r for r, _ in groups]
    summary = {"pages": len(reader.pages), "projects": len(groups), "missing_pages": missing,
               "repeated": sorted({r for r in refnums if refnums.count(r) > 1})}
    if check_272:
        expected = split_projects.refnums_from_272(check_272)
        found = set(refnums)
        summary["no_pdf"] = sorted(expected - found, key=int)
        summary["not_in_272"] = sorted(found - expected, key=int)
    lines = [f"{summary['pages']} pages, {summary['projects']} projects"]
    if missing:
        lines.append(f"WARNING: no Reference No on pages {missing}; kept with the previous project")
    if summary["repeated"]:
        lines.append(f"WARNING: refnums split by other projects: {summary['repeated']}")
    if check_272:
        lines.append(f"272 check: {len(expected & found)} matched, {len(summary['no_pdf'])} in 272 without a PDF, "
                     f"{len(summary['not_in_272'])} PDFs not in 272")
    Path(out_dir / "split.log").write_text("\n".join(lines) + "\n")
    summary["log"] = "\n".join(lines)
    return summary
