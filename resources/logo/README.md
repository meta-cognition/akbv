# AKBV logo

A small Sankey diagram: four flows in the fund type colors the charts use join into one budget total, with Alaska's North Star in gold above it.

| Color | Hex | Meaning in the charts |
|---|---|---|
| Navy | `#002060` | Unrestricted General Funds (UGF) |
| Gold | `#FFC000` | Designated General Funds (DGF), and the North Star |
| Gray | `#A5A5A5` | Other Funds |
| Blue | `#3F78A7` | Federal Funds |

The text uses the device's own system font, the same as the AKBV app (Segoe UI on Windows, San Francisco on iPad and Mac).

## Files

| File | Use |
|---|---|
| `akbv-logo.svg` / `akbv-logo.png` | Full logo with "AKBV / Alaska Budget Visualizer" |
| `akbv-mark.svg` / `akbv-mark-512.png` | The mark alone |
| `akbv-app-icon.svg` / `-512.png` / `-180.png` | Navy app icon; the SVG is the browser-tab icon |

## Changing or remaking it

All of it comes from `tools/make_logo.py`: shapes, colors and sizes are set at the top of that script. After a change, run it from the repo folder:

```
py -3 tools/make_logo.py
```

That rewrites the SVG files here and the copies of the logo and tab icon in:
- `resources/html_templates/template.html` (chart pages)
- `resources/html_templates/menu-template.html` (menu pages)
- `akbv/templates/base.html` (the AKBV app)

Those copies sit between `<!-- AKBV LOGO -->` and `<!-- AKBV ICON -->` marker comments. The pages carry their own copy, so builds still open offline from any folder. Rebuild a scenario to see the change in its pages.

To remake the PNG files too, run with `--png`. That needs Playwright once: `py -3 -m pip install playwright`, then `py -3 -m playwright install chromium`.
