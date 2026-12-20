# akbv
Alaska Budget Visualizer

![akbv_demo](https://user-images.githubusercontent.com/76786173/109428765-04154680-79a5-11eb-891b-57499ea8225d.gif)

## Running AKBV in your browser (Python version)

The Python version does the same import and build as `AKBV.ahk`, from a page in your browser.
It uses the same `sqlite/budget.db`, `builds`, `project_files` and `legfin/cache` folders, so both versions
see the same scenarios and builds.

With [Python 3](https://www.python.org/downloads/) installed (tick **Add python.exe to PATH** when installing),
double-click **`Start AKBV.cmd`**. The first time, it installs what it needs (Flask and pypdf).

Or from a command prompt in this folder:

```
py -3 -m pip install -r requirements.txt   (once)
py -3 -m akbv
```

Your browser opens http://127.0.0.1:8765. The page is only reachable from your own computer. Close the
command window to stop it.

- **Scenarios:** click **Build** to build one. Progress shows while it builds, then links open the operating and
  capital menus. **Refresh fund sheets** downloads the scenario's fund sheets again (see Fund sheets below).
- **Import ABS files:** choose the 1512 and 272 exports and, optionally, the Capital Project Summaries PDF.
  You can check the budget names and fiscal year before importing. The import also downloads the fund sheets.
- **Add project PDF:** split a project summaries PDF for a scenario that doesn't have one yet.
- **Builds:** reopen any earlier build.
- **Fund list:** ABS **Export 1353** (Fund Code Listing) or **Export 1211** (Fund Codes) gives the type
  (UGF, DGF, Other, Federal) and name of every fund; either export works. Builds use it for funds newer than
  AKBV's built-in list, so they don't show up as "(e:Unknown)". Refresh it in the Fund list section of the home page.
  When you build a scenario with a fund AKBV doesn't know, it asks for a new export first (or you can build
  without it). It is kept in `sqlite/fund_codes.tsv` (only the code, names, class and active columns).

The code is in `akbv/`. `akbv/builder.py` follows `AKBV.ahk`'s build step by step and uses the same HTML templates
in `resources/html_templates`.

## Capital project PDFs

Capital department pages link each appropriation and allocation to its project summary PDF (`omb_files/<refnum>.pdf` in the build).

**In AKBV:** when importing ABS files, after the 1512 and 272 exports you are asked for the
**Capital Project Summaries PDF** (optional, Cancel skips it). AKBV splits it into
`project_files/<date created>/<refnum>.pdf` and shows a summary, including a check against the 272 export.
Every build of that scenario copies those PDFs into its `omb_files` folder. Building a scenario that has no
project PDFs offers to select one then, so older imports can be filled in.

AKBV uses `tools\split_projects.exe`, so the PC running it does not need Python. GitHub builds that exe
from `tools/split_projects.py` (see `.github/workflows/build-splitter.yml`) whenever the script changes,
tests it on the FY2025 project PDF, and commits it back to the branch. Pull to get the latest exe.
If the exe is missing, AKBV falls back to Python 3 with pypdf (`py -3 -m pip install -r tools\requirements.txt`).

**By hand:** `tools/split_projects.py` splits the ABS project summary PDF (one `Reference No:` header per page)
into one `<refnum>.pdf` per project, keeping multi-page projects together. It replaces the A-PDF Content Splitter
rule in `resources/content splitter`.

```
py -3 tools\split_projects.py "abs exports\FY2025\Project Summaries.pdf" "project_files\20241202222232" ^
    --check-272 "abs exports\FY2025\FY2025 Final Enacted - scenario 5734 - report 272.txt"
```

`--check-272` reports any project in the 272 export without a PDF (or the reverse); `--dry-run` reports without writing files.

## Fund sheets

Fund nodes link to that fund's Fund Source Report from Legislative Finance (`legfin_files/<fund code>.pdf` in the build).

- **On import:** AKBV downloads the sheet for every fund the scenario uses (about 130, a few minutes) and keeps them
  with the scenario in `legfin/cache/<date created>/`, the scenario's import time (the same id `budget.db` and
  `project_files` use). A `scenario.txt` there says which scenario it is. If any download fails (offline, site down),
  the import stops and the scenario is taken back out, so nothing changes; import again when you're back online.
- **On build:** the scenario's saved sheets are copied into the build. Nothing is downloaded, so a build a year
  later has the same sheets as the first one.
- **Refresh fund sheets** (on the scenario's row): downloads them again and replaces the saved ones. If any download
  fails, the saved ones are kept. Builds you already made keep theirs.
- Scenarios imported before this was added get the sheets from their first build the next time AKBV starts.

The saved sheets are meant to be committed with the rest of the scenario's data: after an import or refresh,
GitHub Desktop lists them under Changes.

## Logo

The logo and the browser-tab icon are made by `tools/make_logo.py`. See [resources/logo/README.md](resources/logo/README.md) to change or remake them.
