#!/usr/bin/env python3
"""Analyze an ironing-bead template or photo -> color list, grid, preview.

Detects the grid automatically (round beads on a pegboard, or a square-cell grid),
reads the color of each cell and writes:
  <image>.irb           everything in one text file (format: see IRB-FORMAT.md)
  <image>_colors.csv    color, hex, count (sorted by count)
  <image>_grid.csv      the pattern row by row (color number per cell, empty = no bead)
  <image>_preview.png   preview with legend (colors, counts) and board size

Usage:  python3 beads.py image.png [more.png ...] [--colors 5] [--pitch 23.5] [--out folder]
"""
import argparse
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

# Rough color names, just so the CSV shows more than hex codes.
NAMES = {
    "White": (255, 255, 255), "Black": (0, 0, 0), "Gray": (128, 128, 128),
    "Light gray": (200, 200, 200), "Dark gray": (90, 90, 90), "Anthracite": (45, 45, 50),
    "Red": (220, 20, 20), "Dark red": (130, 0, 0), "Burgundy": (180, 30, 40),
    "Pink": (240, 170, 170), "Dusty pink": (220, 160, 160), "Magenta": (240, 100, 160),
    "Salmon": (250, 150, 120), "Skin": (240, 200, 160), "Apricot": (250, 200, 180),
    "Orange": (250, 140, 30), "Light orange": (250, 170, 90), "Yellow": (250, 220, 0),
    "Golden yellow": (250, 170, 0), "Ochre": (200, 130, 50), "Brown": (130, 70, 30),
    "Light brown": (180, 120, 70), "Beige": (230, 210, 170),
    "Green": (40, 160, 60), "Light green": (140, 210, 90), "Dark green": (20, 90, 40),
    "Turquoise": (60, 200, 180), "Teal": (0, 140, 130), "Light blue": (130, 190, 240),
    "Blue": (30, 90, 200), "Dark blue": (20, 30, 110), "Purple": (130, 60, 170), "Dark purple": (75, 25, 80),
    "Lilac": (190, 160, 220),
}
NAME_ARR = np.array(list(NAMES.values()), float)
NAME_KEYS = list(NAMES)


def color_name(rgb):
    return NAME_KEYS[int(np.argmin(((NAME_ARR - rgb) ** 2).sum(1)))]


def find_pitch(gray, axis):
    """Grid spacing in pixels along one axis (autocorrelation of the edges)."""
    sig = np.abs(np.diff(gray, axis=axis)).mean(axis=1 - axis)
    sig = sig - sig.mean()
    ac = np.correlate(sig, sig, "full")[len(sig) - 1:]
    ac /= ac[0]
    lo, hi = 6, min(150, len(ac) // 3)
    peaks = [i for i in range(lo, hi) if ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1]]
    lags = np.arange(len(ac))

    def refine(p):  # subpixel: the period whose multiples k*p all land on peaks, with its score
        cands = np.arange(p - 1.5 - 0.03 * p, p + 1.5 + 0.03 * p, 0.05)
        scores = [np.interp(np.arange(c, len(ac) * 0.6, c), lags, ac).mean() for c in cands]
        i = int(np.argmax(scores))
        return float(cands[i]), float(scores[i])

    refined = [refine(p) for p in peaks]
    best = max(s for _, s in refined)
    # Smallest period whose multiples are also strong. Sub-periods (bead holes, ring edges) have
    # strong peaks of their own but their multiples miss the real peaks, so they score low.
    return next(p for p, s in refined if s >= 0.6 * best)


def find_offset(gray, pitch, axis):
    """Position of the cell centers: symmetry center of the edge profile folded over one period.
    Both the center and the cell boundary are symmetric; the center is the one with fewer edges."""
    edge = np.abs(np.diff(gray, axis=axis)).mean(axis=1 - axis)
    nb = int(round(pitch * 4))
    pos = (np.arange(len(edge)) + 0.5) % pitch / pitch * nb
    prof = np.bincount(pos.astype(int) % nb, edge, nb) / np.maximum(np.bincount(pos.astype(int) % nb, minlength=nb), 1)
    prof = np.convolve(np.r_[prof[-3:], prof, prof[:3]], np.ones(5) / 5, "same")[3:-3]
    t = np.arange(1, nb // 2)
    sym = [-np.abs(prof[(c + t) % nb] - prof[(c - t) % nb]).sum() for c in range(nb)]
    c = int(np.argmax(sym))
    other = (c + nb // 2) % nb
    w = max(1, nb // 10)
    near = lambda k: prof[np.arange(k - w, k + w + 1) % nb].mean()
    if near(other) < near(c):
        c, other = other, c
    return c / nb * pitch, other / nb * pitch


def crop_board(rgb):
    """Cut off dark window/screen borders on the outside (from the edges inward only)."""
    dark = rgb.mean(2) < 80
    # Only (almost) completely dark lines are a border; an edge line with a few beads on black ground is not.
    rows, cols = dark.mean(1) > 0.97, dark.mean(0) > 0.97
    t, b, l, r = 0, len(rows), 0, len(cols)
    while t < b and rows[t]: t += 1
    while b > t and rows[b - 1]: b -= 1
    while l < r and cols[l]: l += 1
    while r > l and cols[r - 1]: r -= 1
    if t >= b or l >= r:  # everything is dark: nothing sensible to crop
        return rgb
    return rgb[t:b, l:r]


def find_rotation(gray):
    """Rotation angle (degrees, -10..10) at which rows/columns are most clearly periodic."""
    img = Image.fromarray(gray.astype(np.uint8))
    h, w = gray.shape
    fill = int(np.median(gray))

    def score(a):
        r = np.asarray(img.rotate(a, resample=Image.BILINEAR, fillcolor=fill)).astype(float)
        r = r[h // 6: -h // 6, w // 6: -w // 6]  # center only, so filled corners do not interfere
        sc = 0.0
        for ax in (0, 1):
            e = np.abs(np.diff(r, axis=ax)).mean(axis=1 - ax)
            sc += e.std() / e.mean()
        return sc

    coarse = max(np.arange(-10, 10.01, 0.5), key=score)
    return float(max(np.arange(coarse - 0.5, coarse + 0.51, 0.1), key=score))


def border_color(rgb):
    b = np.concatenate([rgb[:3].reshape(-1, 3), rgb[-3:].reshape(-1, 3),
                        rgb[:, :3].reshape(-1, 3), rgb[:, -3:].reshape(-1, 3)])
    return np.median(b, 0)


def prepare(path):
    """Load the image, cut off dark borders and straighten it -> (rgb, border color, rotation in degrees)."""
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(float)
    rgb = crop_board(rgb)
    bg = border_color(rgb)
    angle = find_rotation(rgb.mean(2))
    if abs(angle) >= 0.3:
        im = Image.fromarray(rgb.astype(np.uint8)).rotate(
            angle, resample=Image.BICUBIC, fillcolor=tuple(int(v) for v in bg))
        rgb = np.asarray(im).astype(float)
    else:
        angle = 0.0
    return rgb, bg, angle


def _sampling(p):
    ang = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    dirs = np.stack([np.sin(ang), np.cos(ang)], 1)
    # Measure color on a ring around the center (skips bead holes and peg dots)
    sample = np.concatenate([dirs * p * rad for rad in (0.24, 0.32)])
    radii = np.arange(0.36, 0.49, 0.03) * p  # range where the outline of round beads lies
    return dirs, sample, radii


def _measure(rgb, grid, hexagonal):
    """Color of every grid cell. grid = px, py (spacing), ox, oy (center of the first bead) and
    par (hexagonal: rows with i % 2 == par are shifted by half a bead)."""
    px, py, ox, oy, par = grid["px"], grid["py"], grid["ox"], grid["oy"], grid["par"]
    h, w = rgb.shape[:2]
    p = px if hexagonal else min(px, py)
    _, sample, _ = _sampling(p)
    # One cell before the first one: a bead cut by the image edge has its center outside of it.
    ys = np.arange(oy - py, h, py)
    xs = np.arange(ox - px, w, px)[None, :] + np.where((np.arange(len(ys)) + 1) % 2 == par, px / 2 if hexagonal else 0, 0)[:, None]
    colors = np.zeros((len(ys), xs.shape[1], 3))
    valid = np.zeros((len(ys), xs.shape[1]), bool)
    spread = []
    for i, y in enumerate(ys):
        for j, x in enumerate(xs[i]):
            if not (-p * 0.2 <= y < h + p * 0.2 - 1 and -p * 0.2 <= x < w + p * 0.2 - 1):
                continue  # the center of the cell must be (almost) inside the image
            # beads cut off by the image edge are still read (points outside are clamped to the edge)
            pts = np.clip(np.rint(sample + (y, x)).astype(int), 0, (h - 1, w - 1))
            vals = rgb[pts[:, 0], pts[:, 1]]
            colors[i, j] = np.median(vals, 0)
            valid[i, j] = True
            spread.append(np.abs(vals - colors[i, j]).mean())
    return xs, ys, colors, valid, np.mean(spread) if spread else 1e9


def detect_grid(rgb, pitch=None, hexagonal=False, spacing_only=False):
    """Find the grid: dict with px, py, ox, oy, par (see _measure)."""
    gray = rgb.mean(2)
    h, w = gray.shape

    def detect(axis):
        try:
            return find_pitch(gray, axis)
        except (ValueError, StopIteration):  # no periodic structure found
            return None
    if hexagonal:
        # Along x all rows together repeat every half bead; the row spacing is ROW * bead spacing.
        if pitch:
            px = pitch
        else:
            dx, dy = detect(1), detect(0)
            px = 2 * dx if dx else None
            if px and dy and abs(dy / ROW - px) > 0.15 * px:  # inconsistent: trust the vertical period
                px = dy / ROW
            px = px or (dy / ROW if dy else max(h, w) / 50)
        py = px * ROW
    else:
        px, py = (pitch, pitch) if pitch else (detect(1), detect(0))
        # No grid detected: assume 50 cells along the longer side (shortcut: fixed guess, user can set --pitch)
        px = py = px or py or max(h, w) / 50
    # Center vs. gap: take the phase where the measuring rings are most uniform
    cx, cy = find_offset(gray, px / 2 if hexagonal else px, 1), find_offset(gray, py, 0)
    best = min(((_measure(rgb, dict(px=px, py=py, ox=ox, oy=oy, par=q), hexagonal)[4], ox, oy, q)
                for ox in cx for oy in cy for q in ((0, 1) if hexagonal else (0,))))
    return dict(px=float(px), py=float(py), ox=float(best[1]), oy=float(best[2]), par=best[3])


def grid_preview(path, png_out, pitch=None, hexagonal=False):
    """Prepare the image, find the grid and save the prepared image -> grid dict (plus w, h)."""
    rgb, _, _ = prepare(path)
    Image.fromarray(rgb.astype(np.uint8)).save(png_out)
    return dict(detect_grid(rgb, pitch, hexagonal), w=rgb.shape[1], h=rgb.shape[0])


def analyze(path, pitch=None, max_colors=None, hexagonal=False, grid=None):
    """hexagonal=True: every second row is shifted by half a bead (hexagonal pegboards).
    grid: a dict like detect_grid returns (e.g. adjusted by the user); skips the detection."""
    rgb, bg, angle = prepare(path)
    return analyze_rgb(rgb, bg, angle, pitch, max_colors, hexagonal, grid)


def preview_cells(png_path, grid, hexagonal=False, max_colors=None):
    """Fast analysis of an already prepared image (see grid_preview) for live previews -> JSON-able dict."""
    rgb = np.asarray(Image.open(png_path).convert("RGB")).astype(float)
    labels, pal, (_, _, _, shifted) = analyze_rgb(rgb, border_color(rgb), 0.0, None, max_colors, hexagonal, grid)
    return dict(labels=labels.tolist(), shifted=shifted,
                pal=["#%02x%02x%02x" % tuple(int(v) for v in c) for c in pal])


def analyze_rgb(rgb, bg, angle, pitch=None, max_colors=None, hexagonal=False, grid=None):
    gray = rgb.mean(2)
    h, w = gray.shape
    grid = grid or detect_grid(rgb, pitch, hexagonal)
    px, py, par = grid["px"], grid["py"], grid["par"]
    p = px if hexagonal else min(px, py)
    dirs, _, radii = _sampling(p)
    xs, ys, colors, valid, _ = _measure(rgb, grid, hexagonal)
    par = (par + 1) % 2  # _measure starts one cell early: row parity in terms of the rows below

    rows, cols = xs.shape
    beads = valid.copy()
    outlined = np.zeros_like(beads)  # white beads with a visible outline: definitely a bead
    for i, y in enumerate(ys):
        for j, x in enumerate(xs[i]):
            if valid[i, j] and colors[i, j].min() > 245:
                # Pure white: only a bead if a dark circular outline surrounds it,
                # otherwise empty cell / empty peg / background
                o = np.rint(dirs[:, None, :] * radii[None, :, None] + (y, x)).astype(int)
                o = np.clip(o, 0, (h - 1, w - 1))
                ring_min = gray[o[..., 0], o[..., 1]].min(1)  # darkest point per direction
                beads[i, j] = outlined[i, j] = (ring_min < 170).mean() > 0.7

    # Background (paper, table, ...): cells in the border color that are connected to the
    # border. Same-colored beads in the middle of the motif are kept this way.
    near_bg = (~beads | (np.sqrt(((colors - bg) ** 2).sum(2)) < 45)) & ~outlined
    seen = np.zeros_like(beads)
    stack = [(i, j) for i in range(rows) for j in range(cols)
             if (i in (0, rows - 1) or j in (0, cols - 1)) and near_bg[i, j]]
    while stack:
        i, j = stack.pop()
        if seen[i, j]:
            continue
        seen[i, j] = True
        beads[i, j] = False
        if hexagonal:  # six neighbors: a shifted row touches columns j and j+1 above/below, a normal row j-1 and j
            d = (0, 1) if i % 2 == par else (-1, 0)
            nbrs = [(i, j + 1), (i, j - 1)] + [(i + v, j + e) for v in (1, -1) for e in d]
        else:
            nbrs = [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
        for a, b in nbrs:
            if 0 <= a < rows and 0 <= b < cols and near_bg[a, b] and not seen[a, b]:
                stack.append((a, b))

    # Merge similar colors (antialiasing / compression noise)
    palette, labels = [], -np.ones((rows, cols), int)
    for i in range(rows):
        for j in range(cols):
            if not beads[i, j]:
                continue
            c = colors[i, j]
            for k, (pc, members) in enumerate(palette):
                if np.abs(pc - c).max() < 30:
                    members.append(c)
                    labels[i, j] = k
                    break
            else:
                palette.append((c, [c]))
                labels[i, j] = len(palette) - 1
    pal = [np.median(m, 0) for _, m in palette]

    # Optionally reduce to at most max_colors colors: always merge the two most similar
    if max_colors:
        groups = {k: list(m) for k, (_, m) in enumerate(palette)}
        while len(groups) > max_colors:
            med = {g: np.median(groups[g], 0) for g in groups}
            a, b = min(((a, b) for a in groups for b in groups if a < b),
                       key=lambda ab: ((med[ab[0]] - med[ab[1]]) ** 2).sum())
            if len(groups[a]) < len(groups[b]):
                a, b = b, a
            groups[a] += groups.pop(b)
            labels[labels == b] = a
        pal = [np.median(groups[k], 0) if k in groups else np.zeros(3) for k in range(len(palette))]

    # Crop to the bounding box of the beads
    def crop(lab, q):
        ii, jj = np.nonzero(lab >= 0)
        if not len(ii):
            return lab, q
        return lab[ii.min(): ii.max() + 1, jj.min(): jj.max() + 1], (q - ii.min()) % 2

    best = crop(labels, par)
    if hexagonal:
        # The same picture has two descriptions (the other row parity is shifted, some columns move by one):
        # take the narrower one, on a tie the one whose first row is not shifted.
        alt = np.full((rows, cols + 1), -1)
        for i in range(rows):
            alt[i, int(i % 2 == par):][:cols] = labels[i]
        other = crop(alt, 1 - par)
        key = lambda c: (c[0].shape[1], c[1] == 0)
        best = min(best, other, key=key)
    labels, par = best
    # shifted_rows: "odd"/"even" = which rows (counted from 1) sit half a bead to the right, None = square grid
    return labels, pal, (px, py, angle, (("odd", "even")[par] if hexagonal else None))


def write_csvs(path, labels, pal, out_dir):
    stem = Path(path).stem
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {k: int((labels == k).sum()) for k in range(len(pal))}
    order = sorted((k for k in counts if counts[k]), key=lambda k: -counts[k])
    num = {k: n + 1 for n, k in enumerate(order)}  # color numbers 1..N by frequency

    hexes = {k: "#%02X%02X%02X" % tuple(int(v) for v in pal[k]) for k in order}
    f1 = out_dir / f"{stem}_colors.csv"
    with open(f1, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter=";")
        wr.writerow(["No", "Color", "Hex", "R", "G", "B", "Count"])
        for k in order:
            rr, gg, bb = (int(v) for v in pal[k])
            wr.writerow([num[k], color_name(pal[k]), hexes[k], rr, gg, bb, counts[k]])
        wr.writerow(["", "Total", "", "", "", "", sum(counts.values())])

    f2 = out_dir / f"{stem}_grid.csv"
    with open(f2, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter=";")
        for row in labels:
            wr.writerow([num[k] if k >= 0 else "" for k in row])
    return f1, f2, order, counts, hexes


ROW = 3 ** 0.5 / 2  # row spacing / bead spacing on hexagonal boards


IRB_SYMBOLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def write_irb(path, labels, pal, order, counts, meta):
    """Write the pattern as .irb (specification: IRB-FORMAT.md)."""
    if len(order) > len(IRB_SYMBOLS):
        raise SystemExit(f"{len(order)} colors do not fit the .irb format (max. {len(IRB_SYMBOLS)}); "
                         "use --colors")
    sym = {k: IRB_SYMBOLS[n] for n, k in enumerate(order)}
    lines = ["IRB 1", "", "[meta]"]
    lines += [f"{k} = {v}" for k, v in meta.items()]
    lines += ["", "[palette]", "# symbol  hex      count  name"]
    for k in order:
        lines.append(f"{sym[k]}  #%02X%02X%02X  {counts[k]}  {color_name(pal[k])}" % tuple(int(v) for v in pal[k]))
    lines += ["", "[grid]"]
    lines += ["".join(sym[k] if k >= 0 else "." for k in row) for row in labels]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_irb(path):
    """Reads an .irb file -> (meta: dict, palette: {symbol: (hex, count, name)}, grid: [str])."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].split()[:1] != ["IRB"] or lines[0].split()[1:2] != ["1"]:
        raise ValueError("not an IRB 1 file")
    meta, palette, grid, section = {}, {}, [], None
    for line in lines[1:]:
        t = line.strip()
        if section != "grid" and (not t or t.startswith("#")):
            continue
        if t.startswith("[") and t.endswith("]"):
            section = t[1:-1].strip().lower()
            continue
        if section == "meta":
            k, _, v = t.partition("=")
            meta[k.strip()] = v.strip()
        elif section == "palette":
            parts = t.split(None, 3)
            palette[parts[0]] = (parts[1].upper(), int(parts[2]), parts[3] if len(parts) > 3 else "")
        elif section == "grid" and t:
            grid.append(t)
    # Validation per IRB-FORMAT.md, section 5
    if not grid:
        raise ValueError("[grid] is missing or empty")
    for s_, (hx, _, _) in palette.items():
        if len(s_) != 1 or s_ not in IRB_SYMBOLS or not re.fullmatch(r"#[0-9A-F]{6}", hx):
            raise ValueError(f"invalid palette entry: {s_} {hx}")
    if len({len(r) for r in grid}) != 1:
        raise ValueError("grid rows have different lengths")
    meta_shifted(meta)  # validates layout / shifted_rows
    bad = set("".join(grid)) - set(palette) - {"."}
    if bad:
        raise ValueError(f"unknown symbols in grid: {''.join(sorted(bad))}")
    return meta, palette, grid


def meta_shifted(meta):
    """'odd' / 'even' (rows counted from 1 that sit half a bead to the right) for layout = hexagonal, else None."""
    if meta.get("layout", "square").lower() != "hexagonal":
        return None
    v = meta.get("shifted_rows", "odd").lower()
    if v not in ("odd", "even"):
        raise ValueError(f"shifted_rows must be odd or even, not '{v}'")
    return v


def norm_board(board):
    """Board size as (width, height) in pegs, or None. Accepts None, N (square) or (W, H)."""
    if not board:
        return None
    if isinstance(board, (int, float)):
        board = (board, board)
    bw, bh = (int(v) for v in board)
    if bw < 1 or bh < 1:
        raise ValueError("board size must be at least 1")
    return bw, bh


def parse_board(text):
    """Command-line value 'N' or 'WxH' -> (W, H)."""
    try:
        parts = [int(v) for v in text.lower().replace("*", "x").split("x")]
        if len(parts) not in (1, 2) or min(parts) < 1:
            raise ValueError
        parts = parts * 2 if len(parts) == 1 else parts
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid board size '{text}' (use N or WxH, e.g. 29 or 29x15)")
    return norm_board(parts)


def board_info(w, h, board=None):
    """Text about the size of the motif and, if a board size is given, the boards it needs.

    board is None (auto): only the motif size, no pegboard format is assumed.
    Otherwise (width, height) in pegs, or a single number for a square board."""
    cm = lambda v: f"{v:.1f}"
    lines = [f"Motif: {w} x {h} pegs",
             f"approx. {cm(w * 0.5)} x {cm(h * 0.5)} cm (Midi, 5 mm)",
             f"approx. {cm(w * 0.25)} x {cm(h * 0.25)} cm (Mini, 2.5 mm)"]
    board = norm_board(board)
    if board:
        bw, bh = board
        nx, ny = -(-w // bw), -(-h // bh)
        if nx * ny == 1:
            lines.append(f"fits on 1 board {bw}x{bh}")
        else:
            lines.append(f"needs {nx} x {ny} = {nx * ny} boards {bw}x{bh}")
    return lines


def _font(size, bold=False):
    from PIL import ImageFont
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for p in (f"/usr/share/fonts/truetype/dejavu/{name}", name, "Arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def render_preview(path, title, labels, pal, order, counts, board=None, pitch=None, shifted=None):
    """Preview image: pattern on the left, legend (colors, counts, size) on the right.

    With a board size, the motif is placed in the top-left corner of the needed boards
    and the board edges are drawn. Without one, only the motif is shown."""
    from PIL import ImageDraw
    rows, cols = labels.shape
    info = board_info(cols, rows, board)
    if pitch:
        info = info + [f"Grid spacing: {float(pitch):.1f} px"]
    board = norm_board(board)
    if board:
        bw, bh = board
        ny, nx = -(-rows // bh), -(-cols // bw)
        padded = -np.ones((ny * bh, nx * bw), int)
        padded[:rows, :cols] = labels
        labels, (rows, cols) = padded, padded.shape
    S, M = 22, 34                      # cell size, margin for coordinates
    R = ROW if shifted else 1          # row spacing in cells
    par = ("odd", "even").index(shifted) if shifted else None  # 0-based rows with i % 2 == par are shifted
    sh = lambda i: S / 2 if par is not None and i % 2 == par else 0
    gw = cols * S + (S // 2 if shifted else 0)             # grid width / height in pixels
    gh = int((rows - 1) * R * S + S)
    f_small, f, f_bold, f_title = _font(11), _font(15), _font(15, True), _font(20, True)
    sym = {k: IRB_SYMBOLS[n] if n < len(IRB_SYMBOLS) else "?" for n, k in enumerate(order)}

    legend_w = 330
    legend_h = 60 + 30 * len(order) + 40 + 24 * len(info) + 20
    W = M + gw + 20 + legend_w
    H = max(M + gh + 20, legend_h, 200)
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)

    # Grid with coordinates (every 5th column/row)
    for j in range(cols):
        if (j + 1) % 5 == 0 or j == 0:
            d.text((M + j * S + S / 2, M - 6), str(j + 1), fill="#888", font=f_small, anchor="ms")
    for i in range(rows):
        if (i + 1) % 5 == 0 or i == 0:
            d.text((M - 6, M + i * R * S + S / 2), str(i + 1), fill="#888", font=f_small, anchor="rm")
    d.rectangle([M - 2, M - 2, M + gw + 1, M + gh + 1], outline="#ccc")
    if board:  # board edges
        for t in range(0, cols + 1, bw):
            d.line([M + t * S, M - 2, M + t * S, M + gh + 1], fill="#555", width=2)
        for t in range(0, rows + 1, bh):
            d.line([M - 2, M + t * R * S, M + gw + 1, M + t * R * S], fill="#555", width=2)
    for i in range(rows):
        for j in range(cols):
            x, y, k = M + j * S + sh(i), M + i * R * S, labels[i, j]
            if k < 0:
                d.ellipse([x + S / 2 - 2, y + S / 2 - 2, x + S / 2 + 2, y + S / 2 + 2], fill="#d4d4d4")
                continue
            c = tuple(int(v) for v in pal[k])
            d.ellipse([x + 1, y + 1, x + S - 2, y + S - 2], fill=c, outline="#555")
            d.ellipse([x + S / 2 - 3, y + S / 2 - 3, x + S / 2 + 3, y + S / 2 + 3],
                      fill=tuple(min(255, int(v * 0.6 + 255 * 0.4)) for v in c))  # hole

    # Legend
    lx, ly = M + gw + 30, M - 10
    while len(title) > 4 and d.textlength(title, font=f_title) > legend_w - 40:
        title = title[:-2] + "…"
        title = title[:-2] + "…" if d.textlength(title, font=f_title) > legend_w - 40 else title
    d.text((lx, ly), title, fill="black", font=f_title)
    ly += 38
    d.text((lx, ly), "Color", fill="#555", font=f_bold)
    d.text((lx + legend_w - 40, ly), "Count", fill="#555", font=f_bold, anchor="ra")
    ly += 26
    for k in order:
        c = tuple(int(v) for v in pal[k])
        d.ellipse([lx, ly, lx + 20, ly + 20], fill=c, outline="#555")
        hx = "#%02X%02X%02X" % c
        d.text((lx + 30, ly + 2), f"{sym[k]}  {color_name(pal[k])}", fill="black", font=f)
        d.text((lx + 175, ly + 3), hx, fill="#888", font=f_small)
        d.text((lx + legend_w - 40, ly + 2), str(counts[k]), fill="black", font=f_bold, anchor="ra")
        ly += 30
    d.line([lx, ly + 2, lx + legend_w - 40, ly + 2], fill="#ccc")
    d.text((lx, ly + 10), "Total", fill="black", font=f_bold)
    d.text((lx + legend_w - 40, ly + 10), str(sum(counts.values())), fill="black", font=f_bold, anchor="ra")
    ly += 50
    d.text((lx, ly), "Board", fill="#555", font=f_bold)
    ly += 24
    for line in info:
        d.text((lx, ly), line, fill="black", font=f)
        ly += 24
    im.save(path)


def render_pdf(path, labels, pal, bead_mm=5.0, board=None, shifted=None):
    """PDF in true size (one bead = bead_mm), to lay behind a transparent pegboard.

    The motif starts in the top-left corner like on the board; with a board size the page covers
    whole boards. Lossless: palette image at 254 dpi (10 px per mm)."""
    from PIL import ImageDraw
    rows, cols = labels.shape
    board = norm_board(board)
    if board:
        cols, rows = -(-cols // board[0]) * board[0], -(-rows // board[1]) * board[1]
    B = max(8, round(bead_mm * 10))                 # bead pitch in pixels
    R = ROW if shifted else 1
    par = ("odd", "even").index(shifted) if shifted else None
    W, H = int((cols + (0.5 if shifted else 0)) * B), int(((rows - 1) * R + 1) * B)
    used = sorted({int(k) for k in np.unique(labels) if k >= 0})
    idx = {k: n + 2 for n, k in enumerate(used)}    # palette index 0 = paper, 1 = outline
    flat = [255, 255, 255, 90, 90, 90]
    for k in used:
        flat += [int(v) for v in pal[k]]
    im = Image.new("P", (W, H), 0)
    im.putpalette(flat + [0] * (768 - len(flat)))
    d = ImageDraw.Draw(im)
    r = B * 0.46
    for i in range(labels.shape[0]):
        for j in range(labels.shape[1]):
            if labels[i, j] < 0:
                continue
            x = (j + 0.5 + (0.5 if par is not None and i % 2 == par else 0)) * B
            y = (i * R + 0.5) * B
            d.ellipse([x - r, y - r, x + r, y + r], fill=idx[int(labels[i, j])], outline=1)
            h = B * 0.1                              # the hole
            d.ellipse([x - h, y - h, x + h, y + h], fill=0)
    _write_pdf(path, im, flat, 254.0)


def _write_pdf(path, im, palette, dpi):
    """One-page PDF with a palette image, Flate-compressed (Pillow's PDF writer would hex-encode it)."""
    import zlib
    wpt, hpt = im.width / dpi * 72, im.height / dpi * 72
    n = len(palette) // 3
    data = zlib.compress(im.tobytes(), 9)
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {wpt:.4f} {hpt:.4f}] /Contents 4 0 R "
        f"/Resources << /XObject << /Im0 5 0 R >> >> >>".encode(),
    ]
    page = f"q {wpt:.4f} 0 0 {hpt:.4f} 0 0 cm /Im0 Do Q".encode()
    objs.append(b"<< /Length %d >>\nstream\n" % len(page) + page + b"\nendstream")
    pal = bytes(palette).hex()
    objs.append(f"<< /Type /XObject /Subtype /Image /Width {im.width} /Height {im.height} "
                f"/ColorSpace [/Indexed /DeviceRGB {n - 1} <{pal}>] /BitsPerComponent 8 "
                f"/Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))


def export_pdf(irb_path, out_path, bead_mm=5.0, board=None):
    """True-size PDF of an .irb file (see render_pdf)."""
    meta, palette, grid = read_irb(irb_path)
    idx = {sym: i for i, sym in enumerate(palette)}
    labels = np.array([[idx.get(c, -1) for c in row] for row in grid])
    pal = [np.array([int(hx[i:i + 2], 16) for i in (1, 3, 5)], float) for hx, _, _ in palette.values()]
    render_pdf(out_path, labels, pal, bead_mm, board, meta_shifted(meta))


def open_viewer(paths):
    """Open images in the system's default image viewer."""
    import os
    import subprocess
    import sys
    for p in paths:
        try:
            if sys.platform.startswith("win"):
                os.startfile(p)  # noqa: S606
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            print(f"Could not start an image viewer, preview is here: {p}")


EXAMPLES = """
Examples:
  python3 beads.py template.png                    analyze a screenshot of a template
  python3 beads.py photo.jpg --colors 5            photo, merged down to 5 colors
  python3 beads.py *.png --out results             several images, output into a folder
  python3 beads.py image.png --no-viewer           only write files, open nothing

Output per image (next to the image or in --out):
  <image>.irb            everything in one text file (specification: IRB-FORMAT.md)
  <image>_colors.csv     color list with counts
  <image>_grid.csv       pattern as a table (color number per cell)
  <image>_preview.png    preview with legend and board size (opened at the end)

Tips:
  - Too many similar colors?   --colors N
  - Grid is misaligned?        --pitch <distance between two beads in pixels>
"""


class HelpfulParser(argparse.ArgumentParser):
    """On a bad invocation show the full help instead of just an error line."""

    def error(self, message):
        import sys
        self.print_help(sys.stderr)
        self.exit(2, f"\nError: {message}\n")


def process(img, out_dir, pitch=None, max_colors=None, board=None, hexagonal=False, grid=None):
    """Analyze one image and write all output files into out_dir.

    Returns (summary_lines, files) where files maps "irb", "colors", "grid", "preview" to paths."""
    out_dir = Path(out_dir)
    labels, pal, (px, py, angle, shifted) = analyze(img, pitch, max_colors, hexagonal, grid)
    f1, f2, order, counts, hexes = write_csvs(img, labels, pal, out_dir)
    f3 = out_dir / f"{Path(img).stem}.irb"
    write_irb(f3, labels, pal, order, counts, {
        "title": Path(img).stem,
        "source": Path(img).name,
        "width": labels.shape[1],
        "height": labels.shape[0],
        **({"layout": "hexagonal", "shifted_rows": shifted} if shifted else {}),
        "beads": sum(counts.values()),
        "colors": len(order),
        "pitch_px": round(float(px), 2),
        "rotation_deg": round(angle, 2),
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "beads.py",
    })
    f4 = out_dir / f"{Path(img).stem}_preview.png"
    render_preview(f4, Path(img).stem, labels, pal, order, counts, board, px, shifted)
    summary = [f"{img}: grid {labels.shape[1]}x{labels.shape[0]} (spacing {px:.1f}px), "
               f"{'hexagonal, ' if shifted else ''}rotation {angle:.1f}°, {sum(counts.values())} beads, {len(order)} colors"]
    summary += [f"  {hexes[k]}  {color_name(pal[k]):12s} {counts[k]:5d}" for k in order]
    summary += [f"  {line}" for line in board_info(labels.shape[1], labels.shape[0], board)]
    return summary, {"irb": f3, "colors": f1, "grid": f2, "preview": f4}


def export_irb(irb_path, out_dir, board=None):
    """Re-create all output files from a (possibly hand-edited) .irb file.

    Colors that no bead uses are dropped and the symbols are reassigned by frequency.
    Returns a dict mapping "irb", "colors", "grid", "preview" to paths."""
    out_dir = Path(out_dir)
    meta, palette, grid = read_irb(irb_path)
    idx = {sym: i for i, sym in enumerate(palette)}
    labels = np.array([[idx.get(c, -1) for c in row] for row in grid])
    pal = [np.array([int(hx[i:i + 2], 16) for i in (1, 3, 5)], float) for hx, _, _ in palette.values()]
    f1, f2, order, counts, _ = write_csvs(irb_path, labels, pal, out_dir)
    meta.update({
        "width": labels.shape[1], "height": labels.shape[0],
        "beads": sum(counts.values()), "colors": len(order),
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "beads.py (edited)",
    })
    stem = Path(irb_path).stem
    f3 = out_dir / f"{stem}.irb"
    write_irb(f3, labels, pal, order, counts, meta)
    f4 = out_dir / f"{stem}_preview.png"
    render_preview(f4, meta.get("title", stem), labels, pal, order, counts, board, meta.get("pitch_px"), meta_shifted(meta))
    return {"irb": f3, "colors": f1, "grid": f2, "preview": f4}


def main():
    ap = HelpfulParser(prog="beads.py", description=__doc__.split("Usage:")[0],
                       epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+", metavar="IMAGE", help="one or more images (PNG, JPG, ...)")
    ap.add_argument("--colors", type=int, metavar="N",
                    help="at most N colors (merges similar ones, good for photos)")
    ap.add_argument("--pitch", type=float, metavar="PX",
                    help="grid spacing in pixels, if the automatic detection is off")
    ap.add_argument("--board", type=parse_board, metavar="W[xH]",
                    help="size of your pegboard in pegs, width x height (one number = square); "
                         "the motif is placed in its top-left corner (default: auto, size taken from the motif)")
    ap.add_argument("--hexagonal", action="store_true",
                    help="every second row is shifted by half a bead (hexagonal pegboards)")
    ap.add_argument("--out", type=Path, metavar="FOLDER", help="output folder (default: next to the image)")
    ap.add_argument("--no-viewer", action="store_true", help="do not open the preview automatically")
    a = ap.parse_args()

    if a.colors is not None and a.colors < 1:
        ap.error("--colors must be at least 1")
    if a.pitch is not None and a.pitch < 4:
        ap.error("--pitch must be at least 4 pixels")
    missing = [i for i in a.images if not Path(i).is_file()]
    if missing:
        ap.error("File not found: " + ", ".join(missing))

    previews, failed = [], 0
    for img in a.images:
        try:
            summary, files = process(img, a.out or Path(img).parent, a.pitch, a.colors, a.board, a.hexagonal)
        except Exception as e:  # broken image, no grid detected, ...
            print(f"{img}: could not be analyzed ({type(e).__name__}: {e})")
            failed += 1
            continue
        previews.append(files["preview"])
        print("\n".join(summary))
        print("\n".join(f"  -> {files[k]}" for k in ("irb", "colors", "grid", "preview")))

    if previews and not a.no_viewer:
        open_viewer(previews)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
