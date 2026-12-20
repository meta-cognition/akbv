# Plotly

`plotly-latest.min.js` is plotly.js **3.7.0** (MIT license), the `plotly.min.js` file from the npm package
[plotly.js-dist-min](https://www.npmjs.com/package/plotly.js-dist-min). Each build copies it into the build folder.
(The file keeps the name `plotly-latest.min.js` so the pages don't need to change.)

## Why 3.7.0 and not 4.x

Stay on **3.7.0** until a later version passes the check below.

From **4.0.0** on, the Sankey charts lose their "family tree" look. In 3.x the boxes in the right-hand column
sit next to the middle box they come from. In 4.x they are spread up and down the whole chart, far from their parent.

The cause is in the plotly.js 4.0.0 changelog: "Upgrade `plotly/d3-sankey` to 0.12.3" (plotly.js pull request #7830).
d3-sankey is the part that decides where the boxes go, and the new version orders them differently.

What was tested (December 2026, on a full FY2025 build):

| Version | Right-column boxes grouped by parent? |
| ------- | ------------------------------------- |
| 2.9.0 (used before the upgrade) | yes |
| 2.35.3 | yes |
| 3.0.0 | yes |
| 3.7.0 (last 3.x release) | yes |
| 4.0.0 | no, scattered |
| 4.3.1 | no, scattered |

- On Transportation, the right-column boxes form 7 groups with 3.x (one per parent, which is ideal) and 34 with 4.x.
- 3.7.0 puts every box in exactly the same place as 2.9.0 on 140 pages (statewide, capital, budget, every
  department's pages and 40 random pages further down).
- With 3.7.0, clicking boxes, Go Up, tapping a flow on an iPad or a touch screen, the titles and the colors
  were all checked and work.

## Sankey options available in 3.7.0

These work in 3.7.0 and can be set in the chart code if ever needed:

- `node.x` / `node.y`: pin a box to a position (0 to 1). Used with `arrangement: "fixed"` or `"snap"`.
- `arrangement`: `"snap"` (default), `"perpendicular"`, `"freeform"` or `"fixed"`. Controls how boxes can be dragged.
- `node.align`: `"justify"` (default), `"left"`, `"right"` or `"center"`. Which column a box with no children goes in.
- `node.pad`, `node.thickness`: space between boxes and box width.
- `node.groups`: show several boxes as one.
- `link.hovercolor`, `link.arrowlen`: flow color on hover, arrow tips on flows.
- `orientation`: `"h"` (left to right) or `"v"` (top to bottom).

Only in 4.x, so **not** available here:

- `node.sort` / `link.sort` (plotly.js #7873): `"input"` keeps boxes in the order the data lists them.
  Tried with 4.3.1; it still did not group children as well as 3.x does on its own.

Other 4.x changes we don't get (none are needed):

- 4.x reads colors with a stricter library: a color like `rgb(1,2,3` with no closing `)` draws black.
  The builder already writes complete colors, so this is fine on either version.
- 4.x shows an "Upload to Cloud" button by default. The page settings already remove it
  (`sendDataToCloud` in `modeBarButtonsToRemove` in `template.html`).

## Trying a newer version later

1. Download `plotly.min.js` from [plotly.js-dist-min](https://www.npmjs.com/package/plotly.js-dist-min)
   (or https://github.com/plotly/plotly.js/releases) and save it here as `plotly-latest.min.js`.
2. Build a scenario. Open the Transportation department chart and a few others. Check that each box in the
   right-hand column sits next to the middle box it comes from. Compare with a build made on 3.7.0.
3. Check the titles, colors, node clicks, Go Up, and tapping a flow on a touch screen.
4. If boxes are scattered, put 3.7.0 back (it is in git history and on npm) and note the version here.
