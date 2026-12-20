"""Where AKBV keeps things. These are the same folders AKBV.ahk uses, so both can share them."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = ROOT / "sqlite" / "budget.db"
IMPORT_BASE = ROOT / "sqlite" / "import.base"
BUILDS = ROOT / "builds"
PROJECT_FILES = ROOT / "project_files"
LEGFIN_CACHE = ROOT / "legfin" / "cache"
TEMPLATES = ROOT / "resources" / "html_templates"
PLOTLY_JS = ROOT / "resources" / "js" / "plotly" / "plotly-latest.min.js"
UPLOADS = ROOT / "sqlite" / "uploads"
FUND_LIST = ROOT / "sqlite" / "fund_codes.tsv"   # from ABS Export 1353 (Fund Code Listing) or Export 1211 (Fund Codes)
