# Ironing Bead Analyzer

Reads an image of an ironing-bead (fuse bead, Perler, Hama) template or a photo of finished beads
and works out the pattern: which color sits where, how many beads of each color you need,
and how large the board has to be.

Try it in the browser: <https://p2kkx.github.io/ironing-beads-analyzer/>

![Example preview](docs/example-preview.png)

## Installation

You need Python 3.9 or newer, plus Pillow and NumPy:

```
pip install pillow numpy
```

## Usage

```
python3 beads.py IMAGE [IMAGE ...] [options]
```

| Option            | Meaning |
|-------------------|---------|
| `--colors N`      | at most N colors, similar ones are merged. Almost always useful for **photos** |
| `--pitch PX`      | distance between two beads in pixels, if the automatic grid detection is off |
| `--hexagonal`     | every second row is shifted by half a bead (hexagonal pegboards); the `.irb` gets `layout = hexagonal` |
| `--board W[xH]`   | size of your pegboard in pegs, width x height (one number = square, e.g. `29` or `20x15`). The preview then shows the motif in the board's top-left corner and how many boards you need. Default: auto, the size is taken from the motif |
| `--out FOLDER`    | output folder (default: next to the image) |
| `--no-viewer`     | do not open the preview automatically at the end |
| `-h`, `--help`    | show help. On an invalid invocation it is shown automatically together with an error message |

Examples:

```
python3 beads.py template.png                 # screenshot of a template
python3 beads.py photo.jpg --colors 5         # photo, reduced to 5 colors
python3 beads.py *.png --out results          # several images at once
```

## Web version

A browser version lives in `site/` and is published with GitHub Pages
(<https://p2kkx.github.io/ironing-beads-analyzer/>, see `.github/workflows/pages.yml`).
It runs the same `beads.py` in WebAssembly (Pyodide), so images never leave your computer.
Drop an image, see the preview and download the PNG, `.irb` and CSV files.
The result is an editor: paint beads, erase beads, pick a color from the pattern, change a color
everywhere, add new colors, undo/redo (`P`, `E`, `I`, `Ctrl+Z`, `Ctrl+Y`). The downloads always reflect
your edits (PNG, `.irb`, CSVs are re-rendered with the same code as the command line). You can add or remove rows and columns at any edge. "Melt" (`M`) shows how the beads look after ironing,
when they touch and fuse; "Download melted PNG" saves that image.
"View original" opens your input image in a zoomable window (mouse wheel, drag, double-click, `+`/`-`/`0` keys, `Esc` to close).
To try it locally: copy `beads.py` into `site/` and run `python3 -m http.server` there.

## Output

Four files are created for each image:

| File                   | Content |
|------------------------|---------|
| `<image>.irb`          | **everything in one text file**: metadata, palette, grid. The format is described in [IRB-FORMAT.md](IRB-FORMAT.md) |
| `<image>_colors.csv`   | color list: No, Color, Hex, R, G, B, Count (separator `;`, opens directly in Excel/LibreOffice) |
| `<image>_grid.csv`     | the pattern as a table, one cell per bead holding the color number, empty cells stay empty |
| `<image>_preview.png`  | preview: pattern with coordinates, legend with colors and counts, board size |

At the end of a run the script opens the previews in the default image viewer
(`xdg-open` on Linux, `open` on macOS, the Windows default). A summary is also printed
to the terminal:

```
template.png: grid 17x26 (spacing 21.6px), rotation 0.0°, 325 beads, 4 colors
  #292A2D  Anthracite     129
  #D90400  Red            113
  #ECECEC  White           51
  #1176C8  Blue            32
  Motif: 17 x 26 pegs
  approx. 8.5 x 13.0 cm (Midi, 5 mm)
  approx. 4.2 x 6.5 cm (Mini, 2.5 mm)
```

## Which images work?

| Kind | Status |
|------|--------|
| Templates with round beads on a pegboard (empty pegs shown as rings) | ✅ |
| Templates as a square-cell grid | ✅ |
| Templates with beads "with a hole" and guide lines | ✅ |
| Photos of ironed beads, also slightly rotated (up to ±10°) | ✅ with `--colors N`. Translucent edge beads are sometimes detected as their own blended color |
| Photographed at a steep angle (perspective distortion) | ❌ not corrected |

## How it works

1. **Crop borders:** Dark window or screen borders are removed from the outside.
2. **Rotation:** The script tries angles from −10° to +10° and picks the one where rows and columns are most clearly periodic. The image is then straightened.
3. **Grid:** The autocorrelation of the edges gives the bead spacing to sub-pixel accuracy. The position of the cell centers comes from the symmetry center of the edge profile. For photos it additionally distinguishes bead center from gap: it picks the position where the color inside each bead is most uniform.
4. **Color per cell:** The median on a ring around the cell center is measured, so bead holes and peg markings do not interfere. Pure-white cells only count as a bead if a circular outline is visible. Otherwise they are empty pegs.
5. **Background:** Cells in the color of the image border that are connected to the border count as background (paper, table). Same-colored beads in the middle of the motif are kept.
6. **Merge colors:** Nearly identical colors are united. With `--colors N` the two most similar colors are merged repeatedly until at most N remain.

## Notes

- The **color names** are rough approximations and **not** manufacturer color codes (Hama, Perler, Artkal …). The hex value is what counts.
- The board calculation assumes square pegboards (default 29×29, adjustable with `--board`).

## Your own programs

The `.irb` format is meant for other programs and agents. The specification is in
[IRB-FORMAT.md](IRB-FORMAT.md). To read a file in Python:

```python
from beads import read_irb
meta, palette, grid = read_irb("template.irb")
```

## Licence and credits

Licensed under the [MIT licence](LICENSE).

- **Libraries:** [Pillow](https://python-pillow.org/) and [NumPy](https://numpy.org/) (BSD-3-Clause); the browser version runs [Pyodide](https://pyodide.org/) (MPL-2.0), loaded from a CDN.
- **Fonts:** DejaVu Sans in `site/fonts/` under the DejaVu licence (see `site/fonts/LICENSE-DejaVu.txt`).
- "Perler", "Hama" and other names of bead brands are trademarks of their owners; this project is not affiliated with them.
- The example screenshots that showed third-party characters were removed from the repository; try the tool with your own templates.
