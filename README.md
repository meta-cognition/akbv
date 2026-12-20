# akbv
Alaska Budget Visualizer

![akbv_demo](https://user-images.githubusercontent.com/76786173/109428765-04154680-79a5-11eb-891b-57499ea8225d.gif)

## Running AKBV

AKBV runs in your browser. It keeps its data in `sqlite/budget.db` and the `project_files` and
`legfin/cache` folders. Builds are kept outside the code, in an **AKBV builds** folder in your Documents folder
(for example `C:\Users\<you>\Documents\AKBV builds`; your home folder if there is no Documents folder), so
switching branches, pulling or cloning again never touches them. The home page shows the folder. Builds from the
old `builds` folder are moved there the first time AKBV starts.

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
  capital menus. Each row's **More** menu has **Refresh fund sheets** (see Fund sheets below), **Add project PDF**
  and **Delete scenario**, which removes it from the database with its saved fund sheets and project PDFs
  (its builds are kept).
- **Import ABS files:** choose the 1512 and 272 exports and, optionally, the Capital Project Summaries PDF.
  You can check the budget names and fiscal year before importing. The import also downloads the fund sheets.
- **Builds:** open a build's **Operating + Capital** page (`plot-budget.html`, the top page: fund groups into the
  operating and capital budgets; click Operating or Capital for that statewide page), or its operating or capital
  index. Or reopen any earlier build, or **Delete** one (removes its folder from AKBV builds).
- **Fund list:** ABS **Export 1353** (Fund Code Listing) or **Export 1211** (Fund Codes) gives the type
  (UGF, DGF, Other, Federal) and name of every fund; either export works. Builds use it for funds newer than
  AKBV's built-in list, so they don't show up as "(e:Unknown)". Refresh it in the Fund list section of the home page.
  When you build a scenario with a fund AKBV doesn't know, it asks for a new export first (or you can build
  without it). It is kept in `sqlite/fund_codes.tsv` (only the code, names, class and active columns).

The code is in `akbv/`. `akbv/builder.py` builds the pages from the HTML templates in `resources/html_templates`.
It is a port of the AutoHotkey version's build and makes the same pages.

## Capital project PDFs

Capital department pages link each appropriation and allocation to its project summary PDF (`omb_files/<refnum>.pdf` in the build).

**In AKBV:** when importing ABS files, you can also choose the **Capital Project Summaries PDF** (optional).
AKBV splits it into `project_files/<date created>/<refnum>.pdf` and checks it against the 272 export.
Every build of that scenario copies those PDFs into its `omb_files` folder. For a scenario that has no
project PDFs, use **More → Add project PDF** on its row of the home page.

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
- **Refresh fund sheets** (in the scenario's **More** menu): downloads them again and replaces the saved ones. If any download
  fails, the saved ones are kept. Builds you already made keep theirs.
- Scenarios imported before this was added get the sheets from their first build the next time AKBV starts.

The saved sheets are meant to be committed with the rest of the scenario's data: after an import or refresh,
GitHub Desktop lists them under Changes.

## Old versions

The AutoHotkey version (`AKBV.ahk`, its `includes`, `sqlite3.dll` and `get_fund_sheets.ahk`) is kept in `_OLD v3`,
next to the earlier `_OLD v1` and `_OLD v2`. It is no longer used and won't run from there.

## Logo

The logo and the browser-tab icon are made by `tools/make_logo.py`. See [resources/logo/README.md](resources/logo/README.md) to change or remake them.
