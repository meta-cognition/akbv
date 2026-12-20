"""Where AKBV keeps things. These are the same folders AKBV.ahk uses, so both can share them."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = ROOT / "sqlite" / "budget.db"
IMPORT_BASE = ROOT / "sqlite" / "import.base"


def _user_documents():
    """The user's Documents folder (Windows, Mac and Linux all have one), or the home folder if there is none."""
    documents = Path.home() / "Documents"
    return documents if documents.is_dir() else Path.home()


# Builds are kept outside the code folder, so switching branches, pulling or re-cloning never touches them.
BUILDS = _user_documents() / "AKBV builds"
OLD_BUILDS = ROOT / "builds"   # where builds were kept before; moved to BUILDS when the app starts
PROJECT_FILES = ROOT / "project_files"
LEGFIN_CACHE = ROOT / "legfin" / "cache"
TEMPLATES = ROOT / "resources" / "html_templates"
PLOTLY_JS = ROOT / "resources" / "js" / "plotly" / "plotly-latest.min.js"
UPLOADS = ROOT / "sqlite" / "uploads"
FUND_LIST = ROOT / "sqlite" / "fund_codes.tsv"   # from ABS Export 1353 (Fund Code Listing) or Export 1211 (Fund Codes)
