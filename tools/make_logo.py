"""Make the AKBV logo files and put the logo into the page templates.

    py -3 tools/make_logo.py          (or: python3 tools/make_logo.py)
    py -3 tools/make_logo.py --png    also make PNG copies (needs: pip install playwright,
                                      then: python -m playwright install chromium)

The logo is a small Sankey diagram: four flows in the fund type colors the charts
use (UGF navy, DGF gold, Other gray, Federal blue) join into one budget total,
with Alaska's North Star in gold above it.

Everything about the logo is set by the constants below. Change them and run this
script again: it rewrites the files in resources/logo/ and the copies of the logo
inside the page templates, between the <!-- AKBV LOGO --> and <!-- AKBV ICON -->
marker comments:

    resources/html_templates/template.html        chart pages (logo + tab icon)
    resources/html_templates/menu-template.html   menu pages (logo + tab icon)
    akbv/templates/base.html                      the AKBV app (logo + tab icon)

The pages carry their own copy of the logo, so builds still open on their own,
offline, from any folder level. Rebuild a scenario to see a change in its pages.
"""

import argparse
import base64
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGO_DIR = ROOT / "resources" / "logo"
PAGES = [
    ROOT / "resources" / "html_templates" / "template.html",
    ROOT / "resources" / "html_templates" / "menu-template.html",
    ROOT / "akbv" / "templates" / "base.html",
]

# Fund type colors, the same as the charts' (FIXED_NODE_COLORS in AKBV.ahk).
NAVY = "#002060"   # Unrestricted General Funds (UGF)
GOLD = "#FFC000"   # Designated General Funds (DGF), and the North Star
GRAY = "#A5A5A5"   # Other Funds
BLUE = "#3F78A7"   # Federal Funds
TEXT_GRAY = "#4A5568"
FONT = 'system-ui, -apple-system, &quot;Segoe UI&quot;, Roboto, sans-serif'  # the AKBV app's font

# The mark on a light background, in a 120 x 120 box.
# Each band: (top of its box on the left, height, box color, flow color).
LIGHT_BANDS = [(12, 28, NAVY, NAVY), (48, 12, GOLD, GOLD), (68, 16, GRAY, GRAY), (92, 12, BLUE, BLUE)]
LIGHT = dict(bands=LIGHT_BANDS, left_x=24, right_x=96, right_top=38, box_width=8, total_color=NAVY,
             star=(100, 18), star_radius=11, flow_opacity=0.45)

# The app icon: the mark in light colors on a navy rounded square.
DARK_BANDS = [(26, 22, "#FFFFFF", "#9FB4D6"), (54, 10, GOLD, GOLD), (70, 12, "#D9D9D9", "#C2C8D0"),
              (88, 10, "#7FA7CF", "#7FA7CF")]
DARK = dict(bands=DARK_BANDS, left_x=30, right_x=90, right_top=44, box_width=7, total_color="#FFFFFF",
            star=(93, 25), star_radius=10, flow_opacity=0.85)


def star_points(cx, cy, radius, inner=0.42):
    """A five-pointed star, point up."""
    points = []
    for i in range(10):
        r = radius if i % 2 == 0 else radius * inner
        angle = math.radians(-90 + i * 36)
        points.append(f"{cx + r * math.cos(angle):.2f},{cy + r * math.sin(angle):.2f}")
    return " ".join(points)


def mark(bands, left_x, right_x, right_top, box_width, total_color, star, star_radius, flow_opacity):
    """The Sankey mark: boxes on the left, flows to one stacked total on the right, the star."""
    parts = []
    y = right_top
    middle = (left_x + right_x) / 2
    for top, height, box_color, flow_color in bands:
        bottom = top + height
        to_top, to_bottom = y, y + height
        y += height
        parts.append(f'<path d="M{left_x},{top} C{middle},{top} {middle},{to_top} {right_x},{to_top} '
                     f'L{right_x},{to_bottom} C{middle},{to_bottom} {middle},{bottom} {left_x},{bottom} Z" '
                     f'fill="{flow_color}" fill-opacity="{flow_opacity}"/>')
        parts.append(f'<rect x="{left_x - box_width}" y="{top}" width="{box_width}" height="{height}" rx="1" '
                     f'fill="{box_color}"/>')
    parts.append(f'<rect x="{right_x}" y="{right_top}" width="{box_width}" height="{y - right_top}" rx="1" '
                 f'fill="{total_color}"/>')
    parts.append(f'<polygon points="{star_points(*star, star_radius)}" fill="{GOLD}"/>')
    return "".join(parts)


def svg_mark():
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" '
            f'role="img" aria-label="AKBV logo"><title>AKBV - Alaska Budget Visualizer</title>'
            f'{mark(**LIGHT)}</svg>')


def svg_app_icon():
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" '
            f'role="img" aria-label="AKBV"><title>AKBV</title><rect width="120" height="120" rx="26" '
            f'fill="{NAVY}"/>{mark(**DARK)}</svg>')


def svg_logo():
    """The mark with "AKBV / Alaska Budget Visualizer" beside it, 384 x 120 (resources/logo/akbv-logo.svg).

    The width is cut close to the end of the "Alaska Budget Visualizer" text, so the picture has
    about the same space on its left and right and sits centered when a page centers it.
    """
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 384 120" width="384" height="120" role="img" '
            f'aria-label="AKBV - Alaska Budget Visualizer"><title>AKBV - Alaska Budget Visualizer</title>'
            f'{mark(**LIGHT)}'
            f'<text x="134" y="72" font-family="{FONT}" font-size="54" font-weight="800" fill="{NAVY}" '
            f'letter-spacing="1">AKBV</text>'
            f'<text x="136" y="100" font-family="{FONT}" font-size="19" font-weight="500" fill="{TEXT_GRAY}">'
            f'Alaska Budget Visualizer</text></svg>')


# The part of the 120 x 120 mark box that has something in it (boxes from x 16, star tip at y 7,
# star's right point at x 110.5, boxes end at y 106), with a unit of space around it.
MARK_BOX = (15, 6, 97, 101)


def html_logo(height):
    """The logo as the pages show it: the mark as a picture, the words as page text.

    The browser measures the words itself, so the whole logo is exactly as wide as what is
    drawn and sits centered whatever font the computer has. height is the mark's box height
    in pixels, the same as the 120 box of the files in resources/logo/.
    """
    s = height / 120
    x, y, w, h = MARK_BOX
    px = lambda v: f"{v * s:.1f}px"
    mark_svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w * s:.1f}" '
                f'height="{h * s:.1f}" aria-hidden="true" style="display:block">{mark(**LIGHT)}</svg>')
    return (f'<span class="akbv-logo" role="img" aria-label="AKBV - Alaska Budget Visualizer" '
            f'title="AKBV - Alaska Budget Visualizer" style="display:inline-flex;align-items:center;'
            f'gap:{px(22)};vertical-align:middle;font-family:{FONT};text-align:left;white-space:nowrap">'
            f'{mark_svg}<span aria-hidden="true" style="display:flex;flex-direction:column;padding-top:{px(14)}">'
            f'<span style="font-size:{px(54)};font-weight:800;color:{NAVY};letter-spacing:{px(1)};'
            f'line-height:1">AKBV</span>'
            f'<span style="font-size:{px(19)};font-weight:500;color:{TEXT_GRAY};line-height:1.3;'
            f'padding-left:{px(2)}">Alaska Budget Visualizer</span></span></span>')


def icon_link():
    data = base64.b64encode(svg_app_icon().encode("utf-8")).decode("ascii")
    return f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{data}">'


def replace_between(text, name, content, path):
    pattern = re.compile(rf"(<!-- {name} -->).*?(<!-- /{name} -->)", re.S)
    if not pattern.search(text):
        sys.exit(f"{path}: no <!-- {name} --> ... <!-- /{name} --> markers found.")
    return pattern.sub(lambda m: m.group(1) + content + m.group(2), text)


def update_pages():
    for path in PAGES:
        text = path.read_text(encoding="utf-8")
        height = 64 if path.name == "base.html" else 96
        text = replace_between(text, "AKBV LOGO", html_logo(height), path)
        text = replace_between(text, "AKBV ICON", icon_link(), path)
        path.write_bytes(text.encode("utf-8"))
        print(f"updated {path.relative_to(ROOT)}")


def write_files():
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    files = {"akbv-logo.svg": svg_logo(), "akbv-mark.svg": svg_mark(), "akbv-app-icon.svg": svg_app_icon()}
    for name, svg in files.items():
        (LOGO_DIR / name).write_text(svg + "\n", encoding="utf-8")
        print(f"wrote resources/logo/{name}")
    return files


def write_pngs():
    from playwright.sync_api import sync_playwright  # only needed for --png
    sizes = [("akbv-logo.svg", "akbv-logo.png", 768, 240), ("akbv-mark.svg", "akbv-mark-512.png", 512, 512),
             ("akbv-app-icon.svg", "akbv-app-icon-512.png", 512, 512),
             ("akbv-app-icon.svg", "akbv-app-icon-180.png", 180, 180)]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for svg_name, png_name, width, height in sizes:
            page.set_viewport_size({"width": width, "height": height})
            svg = (LOGO_DIR / svg_name).read_text(encoding="utf-8")
            svg = re.sub(r'width="\d+" height="\d+"', f'width="{width}" height="{height}"', svg, count=1)
            page.set_content(f'<html><body style="margin:0;background:transparent">{svg}</body></html>')
            page.screenshot(path=str(LOGO_DIR / png_name), omit_background=True,
                            clip={"x": 0, "y": 0, "width": width, "height": height})
            print(f"wrote resources/logo/{png_name}")
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--png", action="store_true", help="also make PNG copies (needs Playwright)")
    args = parser.parse_args()
    write_files()
    update_pages()
    if args.png:
        write_pngs()


if __name__ == "__main__":
    main()
