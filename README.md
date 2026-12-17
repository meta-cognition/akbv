# akbv
Alaska Budget Visualizer

![akbv_demo](https://user-images.githubusercontent.com/76786173/109428765-04154680-79a5-11eb-891b-57499ea8225d.gif)

## Splitting capital project PDFs

ABS exports capital project summaries as one PDF with a `Reference No:` header on every page.
`tools/split_projects.py` splits it into one `<refnum>.pdf` per project (multi-page projects stay together),
which is the file name the capital Sankey links to. It replaces the A-PDF Content Splitter rule in `resources/content splitter`.

```
pip install -r tools/requirements.txt
python tools/split_projects.py "abs exports/FY2025/Project Summaries.pdf" "abs exports/FY2025/Project Files" ^
    --check-272 "abs exports/FY2025/FY2025 Final Enacted - scenario 5734 - report 272.txt"
```

`--check-272` reports any project in the 272 export without a PDF (or the reverse); `--dry-run` reports without writing files.
