"""Fund Source Reports from Legislative Finance, for the fund links (legfin_files/<fund code>.pdf).

Each scenario keeps its own sheets in legfin/cache/<date created>/ (the scenario's import time, the
same id budget.db and project_files use). They are downloaded when the scenario is imported, and every
build of it uses them, so a build a year later still has the sheets pulled then. Refresh fund sheets on
the home page downloads them again. A scenario.txt in the folder says which scenario it is.
"""

import shutil
import os
import time
import urllib.request
from pathlib import Path

URL = "https://www.legfin.akleg.gov/ReportsPHP/SelectReport.php?&ReportAbbrev=FUNDSOURCE&LimitFundCodes="


def is_pdf(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"%PDF"
    except OSError:
        return False


def download(fund_code, target, timeout=60):
    request = urllib.request.Request(URL + fund_code, headers={"User-Agent": "AKBV fund sheet download"})
    with urllib.request.urlopen(request, timeout=timeout) as response, open(target, "wb") as f:
        shutil.copyfileobj(response, f)


SCENARIO_NOTE = "scenario.txt"


class DownloadError(Exception):
    pass


def scenario_dir(date_created, cache_dir=None):
    """Where one scenario keeps its fund sheets: legfin/cache/<date created>/."""
    from . import paths
    return Path(cache_dir or paths.LEGFIN_CACHE) / str(date_created)


def saved_info(saved_dir):
    """(number of saved sheets, when they were pulled as a datetime, or None)."""
    from datetime import datetime
    pdfs = list(Path(saved_dir).glob("*.pdf")) if Path(saved_dir).is_dir() else []
    newest = max((p.stat().st_mtime for p in pdfs), default=None)
    return len(pdfs), datetime.fromtimestamp(newest) if newest else None


def write_note(saved_dir, name, date_created, how):
    text = f"{name}\nScenario imported {date_created}\nFund sheets {how}\n"
    (Path(saved_dir) / SCENARIO_NOTE).write_text(text, encoding="utf-8")


def download_all(fund_codes, saved_dir, name, date_created, progress=None, fetch=None, pause=0.3):
    """Download every sheet into saved_dir, replacing what was there. All or nothing: if any download
    fails, DownloadError is raised and saved_dir is left as it was."""
    from datetime import datetime
    fetch = fetch or download
    progress = progress or (lambda message: None)
    saved_dir = Path(saved_dir)
    new_dir = saved_dir.with_name(saved_dir.name + ".downloading")
    shutil.rmtree(new_dir, ignore_errors=True)
    new_dir.mkdir(parents=True)
    failed = []
    try:
        for done, code in enumerate(fund_codes, start=1):
            progress(f"Fund sheets: {code} ({done} of {len(fund_codes)})")
            target = new_dir / f"{code}.pdf"
            try:
                fetch(code, target)
                if not is_pdf(target):
                    raise ValueError("not a pdf")
            except Exception as error:
                target.unlink(missing_ok=True)
                failed.append(code)
                progress(f"  {code} could not be downloaded ({error})")
                if len(failed) >= 3 and done == len(failed):
                    break   # the first few all failed: probably offline, so don't try the rest
            time.sleep(pause)   # go easy on the legfin server
        if failed:
            raise DownloadError(
                f"{len(failed)} fund sheet(s) could not be downloaded ({', '.join(failed[:10])}"
                f"{', ...' if len(failed) > 10 else ''}). Check the internet connection and try again.")
        write_note(new_dir, name, date_created, "downloaded " + datetime.now().strftime("%Y-%m-%d %H:%M"))
        old_dir = saved_dir.with_name(saved_dir.name + ".old")
        shutil.rmtree(old_dir, ignore_errors=True)
        if saved_dir.exists():
            os.replace(saved_dir, old_dir)
        os.replace(new_dir, saved_dir)
        shutil.rmtree(old_dir, ignore_errors=True)
    finally:
        shutil.rmtree(new_dir, ignore_errors=True)
    return len(fund_codes)


def copy_saved(fund_codes, saved_dir, out_dir):
    """Copy a scenario's saved sheets into a build. Returns the codes it has no sheet for."""
    out_dir, saved_dir = Path(out_dir), Path(saved_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    missing = []
    for code in fund_codes:
        saved = saved_dir / f"{code}.pdf"
        if saved.exists():
            shutil.copyfile(saved, out_dir / saved.name)
        else:
            missing.append(code)
    return missing


def seed_from_build(saved_dir, build_dir, name, date_created):
    """Give a scenario imported before sheets were kept per scenario the sheets from its first build.
    Returns how many were copied (0 if it already has sheets or the build has none)."""
    saved_dir, source = Path(saved_dir), Path(build_dir) / "legfin_files"
    if saved_dir.exists() or not source.is_dir():
        return 0
    pdfs = [pdf for pdf in source.glob("*.pdf") if is_pdf(pdf)]
    if not pdfs:
        return 0
    saved_dir.mkdir(parents=True)
    for pdf in pdfs:
        shutil.copy2(pdf, saved_dir / pdf.name)    # copy2 keeps the date they were pulled
    write_note(saved_dir, name, date_created, f"copied from its first build, {Path(build_dir).name}")
    return len(pdfs)
