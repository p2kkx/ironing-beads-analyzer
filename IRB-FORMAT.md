# IRB – Ironing Bead Pattern Format, Version 1

File extension: `.irb` · Proposed MIME type: `text/x-irb` · Encoding: UTF-8

An `.irb` file describes an ironing-bead pattern completely in a single, human-readable text file:
metadata, color palette and the grid.
The grid is encoded so that the motif is visible in any text editor (monospace font).

The keywords MUST, MAY, SHOULD are to be read as in RFC 2119.

## Example

```
IRB 1

[meta]
title = Mushroom
width = 5
height = 4
beads = 14
colors = 3

[palette]
# symbol  hex      count  name
A  #E02020  8  Red
B  #FFFFFF  2  White
C  #E8C39E  4  Skin

[grid]
.AAA.
ABABA
..C..
.CCC.
```

## 1. General syntax

- The file is UTF-8 with or without BOM. Line endings are `LF` or `CRLF`. Readers MUST accept both.
- **Line 1** is the identifier: `IRB` followed by a space and the major version, here `IRB 1`.
  Readers MUST reject files with a different major version.
- **Sections** follow. A section starts with a line `[name]`. Names are compared
  case-insensitively.
- The sections `[palette]` and `[grid]` MUST be present. `[meta]` SHOULD be present. The order
  is arbitrary, but writers SHOULD use `meta`, `palette`, `grid`.
- Readers MUST ignore unknown sections. This allows extensions, see 6.
- **Comments** are whole lines whose first non-space character is `#`. There are no end-of-line
  comments, because hex colors themselves start with `#`. Blank lines and comments are
  allowed in all sections except `[grid]`. For `[grid]` see 4.
- Leading and trailing spaces are stripped from every line.

## 2. `[meta]`

Lines of the form `key = value`. The line is split at the **first** `=`, then key and value
are trimmed of spaces. Readers MUST ignore unknown keys. If a key appears twice, the last value wins.

| Key            | Type                | Meaning |
|----------------|---------------------|---------|
| `title`        | text                | name of the pattern |
| `source`       | text                | file name of the source (image) the pattern was generated from |
| `width`        | integer ≥ 1         | number of columns in the grid |
| `height`       | integer ≥ 1         | number of rows in the grid |
| `layout`       | `square` or `offset` | grid geometry, default `square`. With `offset` every second row sits half a bead to the right (hexagonal pegboards), see 4 |
| `shifted_rows` | `odd` or `even`     | only with `layout = offset`: which rows, counted from 1, are shifted right. Default `odd` |
| `beads`        | integer ≥ 0         | total number of beads (all cells other than `.`) |
| `colors`       | integer ≥ 0         | number of palette entries |
| `pitch_px`     | decimal number      | detected grid spacing in the source image, in pixels |
| `rotation_deg` | decimal number      | rotation used to straighten the source image before detection (degrees, counterclockwise positive) |
| `created`      | ISO 8601, UTC       | creation time, e.g. `2026-11-04T20:09:08Z` |
| `generator`    | text                | program that created the file |

All keys are optional. `width`, `height`, `beads` and `colors` are derived values.
If they contradict `[grid]` or `[palette]`, then **`[grid]` and `[palette]`** win. Readers
SHOULD warn in that case.
Decimal numbers use a period as the decimal separator.

## 3. `[palette]`

One line per color, fields separated by whitespace (spaces/tabs, any number):

```
<symbol>  <hex>  <count>  <name>
```

| Field    | Rule |
|----------|------|
| `symbol` | exactly **one** character from `A–Z`, `a–z`, `0–9`. Case matters (`A` ≠ `a`). Each symbol MAY appear only once. |
| `hex`    | `#RRGGBB`, six hex digits (sRGB). Readers MUST accept upper and lower case. |
| `count`  | integer ≥ 0, number of times this symbol occurs in the grid. On a contradiction the grid wins. |
| `name`   | optional, human-readable color name up to the end of the line. MAY contain spaces. It is an **approximate** description, not a manufacturer color code. |

- There are at most 62 colors per file.
- `.` and `#` are never symbols.
- Writers SHOULD sort the entries by `count` descending and assign symbols in the order
  `A…Z a…z 0…9`.

## 4. `[grid]`

- The grid consists of exactly `height` lines of exactly `width` characters each. It contains no spaces.
- Each character is one cell: a palette symbol (bead in that color) or `.` (no bead, empty peg).
- Line 1 is the **top**, character 1 is the **left**, as you look at the template (front side).
  Coordinates (row, column) count from 0 at the top left.
- With `layout = square` (the default) the grid is square: every cell has neighbors above, below, left and right.
- With `layout = offset` the text is the same, but the rows listed in `shifted_rows` are drawn half a cell
  further right, and the row spacing is √3/2 of the cell width. Each bead then has up to six neighbors. The text
  alone still shows the motif, only squeezed; readers that do not know `layout` show a square grid.
- The section ends at the next `[section]` or at the end of the file. Blank lines at the end of the
  section are ignored. Comments and blank lines *between* grid lines are **not** allowed.
- All grid lines MUST have the same length. A character that is neither `.` nor defined in the
  palette is an error.

## 5. Validation (checklist for readers)

1. Line 1 is `IRB 1`.
2. `[palette]` and `[grid]` are present.
3. Palette: symbols are unique, one character each from `[A-Za-z0-9]`, hex matches `^#[0-9A-Fa-f]{6}$`.
4. Grid: at least one line, all lines the same length, only `.` or palette symbols.
5. Optional: check meta and `count` values against the grid and warn on a mismatch.

## 6. Extensions and versioning

- New optional meta keys and new sections are allowed without a version change. Old readers
  ignore them. Custom extensions SHOULD start with `x-` (e.g. `[x-hama]`, `x-board = 29x29`).

## 7. Relationship to the CSV files

Besides the `.irb`, `beads.py` writes `<image>_colors.csv` and `<image>_grid.csv`. Both
can be derived losslessly from the `.irb`. Color number `n` in the CSV corresponds to the `n`-th
palette entry in the `.irb`. The `.irb` is authoritative.

## 8. Reference implementation

`beads.py` contains `write_irb(...)` and `read_irb(path) -> (meta, palette, grid)`:

```python
from beads import read_irb
meta, palette, grid = read_irb("pattern.irb")
# palette = {"A": ("#292A2D", 129, "Anthracite"), ...}
# grid    = [".....AAAAAAA.....", ...]
top_left_color = palette.get(grid[0][0])   # None if '.'
```
