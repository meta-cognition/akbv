"""Fund Source Reports from Legislative Finance, for the fund links (legfin_files/<fund code>.pdf)."""

import shutil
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


def cache_info(cache_dir):
    """(number of saved sheets, newest download time or None)."""
    pdfs = list(Path(cache_dir).glob("*.pdf")) if Path(cache_dir).is_dir() else []
    newest = max((p.stat().st_mtime for p in pdfs), default=None)
    return len(pdfs), newest


def collect(fund_codes, out_dir, cache_dir, refresh=True, progress=None, fetch=None, pause=0.3):
    """Put <code>.pdf for each fund code in out_dir: downloaded if refresh, else (or on failure) from cache_dir."""
    fetch = fetch or download
    progress = progress or (lambda message: None)
    out_dir, cache_dir = Path(out_dir), Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    result = {"downloaded": [], "used_cache": [], "failed": []}
    for done, code in enumerate(fund_codes, start=1):
        target, cached = out_dir / f"{code}.pdf", cache_dir / f"{code}.pdf"
        progress(f"Fund sheets: {code} ({done} of {len(fund_codes)})")
        if refresh:
            try:
                fetch(code, target)
                if not is_pdf(target):
                    raise ValueError("not a pdf")
                shutil.copyfile(target, cached)
                result["downloaded"].append(code)
                time.sleep(pause)   # go easy on the legfin server
                continue
            except Exception:
                target.unlink(missing_ok=True)
        if cached.exists():
            shutil.copyfile(cached, target)
            if refresh:
                result["used_cache"].append(code)
        else:
            result["failed"].append(code)
    return result
