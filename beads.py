#!/usr/bin/env python3
"""Bügelperlen-Vorlage oder -Foto analysieren -> Farbliste, Raster, Vorschau.

Erkennt das Raster automatisch (Kreis-Perlen auf Stiftplatte oder Kästchen-Raster),
liest pro Feld die Farbe aus und schreibt:
  <bild>.irb         alles in einer Textdatei (Format: siehe IRB-FORMAT.md)
  <bild>_farben.csv  Farbe, Hex, Anzahl (sortiert nach Anzahl)
  <bild>_raster.csv  das Muster Zeile für Zeile (Farbnummer pro Feld, leer = keine Perle)
  <bild>_vorschau.png  Vorschau mit Legende (Farben, Anzahl) und Board-Größe

Benutzung:  python3 beads.py bild.png [weitere.png ...] [--farben 5] [--pitch 23.5] [--out ordner]
"""
import argparse
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

# Grobe Farbnamen, nur damit man in der CSV nicht nur Hex-Codes sieht.
NAMES = {
    "Weiß": (255, 255, 255), "Schwarz": (0, 0, 0), "Grau": (128, 128, 128),
    "Hellgrau": (200, 200, 200), "Dunkelgrau": (90, 90, 90), "Anthrazit": (45, 45, 50),
    "Rot": (220, 20, 20), "Dunkelrot": (130, 0, 0), "Weinrot": (180, 30, 40),
    "Rosa": (240, 170, 170), "Altrosa": (220, 160, 160), "Pink": (240, 100, 160),
    "Lachs": (250, 150, 120), "Hautfarbe": (240, 200, 160), "Apricot": (250, 200, 180),
    "Orange": (250, 140, 30), "Hellorange": (250, 170, 90), "Gelb": (250, 220, 0),
    "Goldgelb": (250, 170, 0), "Ocker": (200, 130, 50), "Braun": (130, 70, 30),
    "Hellbraun": (180, 120, 70), "Beige": (230, 210, 170),
    "Grün": (40, 160, 60), "Hellgrün": (140, 210, 90), "Dunkelgrün": (20, 90, 40),
    "Türkis": (60, 200, 180), "Petrol": (0, 140, 130), "Hellblau": (130, 190, 240),
    "Blau": (30, 90, 200), "Dunkelblau": (20, 30, 110), "Lila": (130, 60, 170), "Dunkellila": (75, 25, 80),
    "Flieder": (190, 160, 220),
}
NAME_ARR = np.array(list(NAMES.values()), float)
NAME_KEYS = list(NAMES)


def color_name(rgb):
    return NAME_KEYS[int(np.argmin(((NAME_ARR - rgb) ** 2).sum(1)))]


def find_pitch(gray, axis):
    """Rasterabstand in Pixeln entlang einer Achse (Autokorrelation der Kanten)."""
    sig = np.abs(np.diff(gray, axis=axis)).mean(axis=1 - axis)
    sig = sig - sig.mean()
    ac = np.correlate(sig, sig, "full")[len(sig) - 1:]
    ac /= ac[0]
    lo, hi = 6, min(150, len(ac) // 3)
    peaks = [i for i in range(lo, hi) if ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1]]
    best = max(ac[i] for i in peaks)
    p = next(i for i in peaks if ac[i] > 0.6 * best)  # kleinste starke Periode
    # Subpixel-Verfeinerung: Periode wählen, deren Vielfache k*p alle auf Peaks liegen
    lags = np.arange(len(ac))
    cands = np.arange(p - 1.5, p + 1.5, 0.01)
    scores = [np.interp(np.arange(c, len(ac) * 0.6, c), lags, ac).mean() for c in cands]
    return float(cands[int(np.argmax(scores))])


def find_offset(gray, pitch, axis):
    """Lage der Feldmitten: Symmetriezentrum des über eine Periode gefalteten Kantenprofils.
    Symmetrisch sind Mitte und Feldgrenze; die Mitte ist die kantenärmere der beiden."""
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
    """Dunkle Fenster-/Bildschirmränder außen abschneiden (nur von den Kanten her)."""
    dark = rgb.mean(2) < 80
    rows, cols = dark.mean(1) > 0.6, dark.mean(0) > 0.6
    t, b, l, r = 0, len(rows), 0, len(cols)
    while t < b and rows[t]: t += 1
    while b > t and rows[b - 1]: b -= 1
    while l < r and cols[l]: l += 1
    while r > l and cols[r - 1]: r -= 1
    return rgb[t:b, l:r]


def find_rotation(gray):
    """Drehwinkel (Grad, -10..10), bei dem Zeilen/Spalten am deutlichsten periodisch sind."""
    img = Image.fromarray(gray.astype(np.uint8))
    h, w = gray.shape
    fill = int(np.median(gray))

    def score(a):
        r = np.asarray(img.rotate(a, resample=Image.BILINEAR, fillcolor=fill)).astype(float)
        r = r[h // 6: -h // 6, w // 6: -w // 6]  # Mitte, damit Füllecken nicht stören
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


def analyze(path, pitch=None, max_colors=None):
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
    gray = rgb.mean(2)
    h, w = gray.shape
    px = pitch or find_pitch(gray, 1)
    py = pitch or find_pitch(gray, 0)
    p = min(px, py)
    ang = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    dirs = np.stack([np.sin(ang), np.cos(ang)], 1)
    # Farbe auf einem Ring um die Mitte messen (überspringt Perlenlöcher und Stift-Punkte)
    sample = np.concatenate([dirs * p * rad for rad in (0.24, 0.32)])
    radii = np.arange(0.36, 0.49, 0.03) * p  # Bereich, in dem der Umriss runder Perlen liegt

    def measure(ox, oy):
        xs, ys = np.arange(ox, w, px), np.arange(oy, h, py)
        colors = np.zeros((len(ys), len(xs), 3))
        valid = np.zeros((len(ys), len(xs)), bool)
        spread = []
        for i, y in enumerate(ys):
            for j, x in enumerate(xs):
                if not (p * 0.35 <= y < h - p * 0.35 - 1 and p * 0.35 <= x < w - p * 0.35 - 1):
                    continue  # Feld liegt nicht ganz im Bild
                pts = np.rint(sample + (y, x)).astype(int)
                vals = rgb[pts[:, 0], pts[:, 1]]
                colors[i, j] = np.median(vals, 0)
                valid[i, j] = True
                spread.append(np.abs(vals - colors[i, j]).mean())
        return xs, ys, colors, valid, np.mean(spread)

    # Mitte vs. Zwischenraum: die Phase nehmen, bei der die Messringe am einheitlichsten sind
    cx, cy = find_offset(gray, px, 1), find_offset(gray, py, 0)
    xs, ys, colors, valid, _ = min((measure(ox, oy) for ox in cx for oy in cy), key=lambda m: m[4])

    rows, cols = len(ys), len(xs)
    beads = valid.copy()
    outlined = np.zeros_like(beads)  # weiße Perlen mit sichtbarem Umriss: sicher Perle
    for i, y in enumerate(ys):
        for j, x in enumerate(xs):
            if valid[i, j] and colors[i, j].min() > 245:
                # Reinweiß: nur Perle, wenn ein dunkler Kreis-Umriss drumherum ist,
                # sonst leeres Feld / leerer Stift / Hintergrund
                o = np.rint(dirs[:, None, :] * radii[None, :, None] + (y, x)).astype(int)
                o = np.clip(o, 0, (h - 1, w - 1))
                ring_min = gray[o[..., 0], o[..., 1]].min(1)  # dunkelster Punkt je Richtung
                beads[i, j] = outlined[i, j] = (ring_min < 170).mean() > 0.7

    # Hintergrund (Papier, Tisch, ...): Felder in Randfarbe, die zusammenhängend vom Rand
    # erreichbar sind. Gleichfarbige Perlen mitten im Motiv bleiben so erhalten.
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
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < rows and 0 <= b < cols and near_bg[a, b] and not seen[a, b]:
                stack.append((a, b))

    # Ähnliche Farben zusammenfassen (Antialiasing / Kompressionsrauschen)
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

    # Optional auf höchstens max_colors Farben reduzieren: immer die zwei ähnlichsten mischen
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

    # Auf die Bounding-Box der Perlen zuschneiden
    ii, jj = np.nonzero(beads)
    if len(ii):
        labels = labels[ii.min(): ii.max() + 1, jj.min(): jj.max() + 1]
    return labels, pal, (px, py, angle)


def write_csvs(path, labels, pal, out_dir):
    stem = Path(path).stem
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {k: int((labels == k).sum()) for k in range(len(pal))}
    order = sorted((k for k in counts if counts[k]), key=lambda k: -counts[k])
    num = {k: n + 1 for n, k in enumerate(order)}  # Farbnummern 1..N nach Häufigkeit

    hexes = {k: "#%02X%02X%02X" % tuple(int(v) for v in pal[k]) for k in order}
    f1 = out_dir / f"{stem}_farben.csv"
    with open(f1, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter=";")
        wr.writerow(["Nr", "Farbe", "Hex", "R", "G", "B", "Anzahl"])
        for k in order:
            rr, gg, bb = (int(v) for v in pal[k])
            wr.writerow([num[k], color_name(pal[k]), hexes[k], rr, gg, bb, counts[k]])
        wr.writerow(["", "Summe", "", "", "", "", sum(counts.values())])

    f2 = out_dir / f"{stem}_raster.csv"
    with open(f2, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter=";")
        for row in labels:
            wr.writerow([num[k] if k >= 0 else "" for k in row])
    return f1, f2, order, counts, hexes


IRB_SYMBOLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def write_irb(path, labels, pal, order, counts, meta):
    """Schreibt das Muster als .irb (Spezifikation: IRB-FORMAT.md)."""
    if len(order) > len(IRB_SYMBOLS):
        raise SystemExit(f"{len(order)} Farben passen nicht ins .irb-Format (max. {len(IRB_SYMBOLS)}); "
                         "--farben benutzen")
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
    """Liest eine .irb-Datei -> (meta: dict, palette: {symbol: (hex, count, name)}, grid: [str])."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].split()[:1] != ["IRB"] or lines[0].split()[1:2] != ["1"]:
        raise ValueError("keine IRB-1-Datei")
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
    # Validierung nach IRB-FORMAT.md, Abschnitt 5
    if not grid:
        raise ValueError("[grid] fehlt oder ist leer")
    for s_, (hx, _, _) in palette.items():
        if len(s_) != 1 or s_ not in IRB_SYMBOLS or not re.fullmatch(r"#[0-9A-F]{6}", hx):
            raise ValueError(f"ungültiger Paletteneintrag: {s_} {hx}")
    if len({len(r) for r in grid}) != 1:
        raise ValueError("Rasterzeilen sind unterschiedlich lang")
    bad = set("".join(grid)) - set(palette) - {"."}
    if bad:
        raise ValueError(f"unbekannte Symbole im Raster: {''.join(sorted(bad))}")
    return meta, palette, grid


def board_info(w, h, board):
    """Text zur benötigten Stiftplatte."""
    nx, ny = -(-w // board), -(-h // board)
    cm = lambda v: f"{v:.1f}".replace(".", ",")
    lines = [f"Motiv: {w} x {h} Stifte",
             f"ca. {cm(w * 0.5)} x {cm(h * 0.5)} cm (Midi, 5 mm)",
             f"ca. {cm(w * 0.25)} x {cm(h * 0.25)} cm (Mini, 2,5 mm)"]
    if nx * ny == 1:
        lines.append(f"passt auf 1 Board {board}x{board}")
    else:
        lines.append(f"braucht {nx} x {ny} = {nx * ny} Boards {board}x{board}")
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


def render_preview(path, title, labels, pal, order, counts, board):
    """Vorschaubild: Muster links, Legende (Farben, Anzahl, Board-Größe) rechts."""
    from PIL import ImageDraw
    rows, cols = labels.shape
    S, M = 22, 34                      # Feldgröße, Rand für Koordinaten
    f_small, f, f_bold, f_title = _font(11), _font(15), _font(15, True), _font(20, True)
    sym = {k: IRB_SYMBOLS[n] if n < len(IRB_SYMBOLS) else "?" for n, k in enumerate(order)}

    info = board_info(cols, rows, board)
    legend_w = 330
    legend_h = 60 + 30 * len(order) + 40 + 24 * len(info) + 20
    W = M + cols * S + 20 + legend_w
    H = max(M + rows * S + 20, legend_h, 200)
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)

    # Raster mit Koordinaten (jede 5. Spalte/Zeile)
    for j in range(cols):
        if (j + 1) % 5 == 0 or j == 0:
            d.text((M + j * S + S / 2, M - 6), str(j + 1), fill="#888", font=f_small, anchor="ms")
    for i in range(rows):
        if (i + 1) % 5 == 0 or i == 0:
            d.text((M - 6, M + i * S + S / 2), str(i + 1), fill="#888", font=f_small, anchor="rm")
    d.rectangle([M - 2, M - 2, M + cols * S + 1, M + rows * S + 1], outline="#ccc")
    for i in range(rows):
        for j in range(cols):
            x, y, k = M + j * S, M + i * S, labels[i, j]
            if k < 0:
                d.ellipse([x + S / 2 - 2, y + S / 2 - 2, x + S / 2 + 2, y + S / 2 + 2], fill="#d4d4d4")
                continue
            c = tuple(int(v) for v in pal[k])
            d.ellipse([x + 1, y + 1, x + S - 2, y + S - 2], fill=c, outline="#555")
            d.ellipse([x + S / 2 - 3, y + S / 2 - 3, x + S / 2 + 3, y + S / 2 + 3],
                      fill=tuple(min(255, int(v * 0.6 + 255 * 0.4)) for v in c))  # Loch

    # Legende
    lx, ly = M + cols * S + 30, M - 10
    while len(title) > 4 and d.textlength(title, font=f_title) > legend_w - 40:
        title = title[:-2] + "…"
        title = title[:-2] + "…" if d.textlength(title, font=f_title) > legend_w - 40 else title
    d.text((lx, ly), title, fill="black", font=f_title)
    ly += 38
    d.text((lx, ly), "Farbe", fill="#555", font=f_bold)
    d.text((lx + legend_w - 40, ly), "Anzahl", fill="#555", font=f_bold, anchor="ra")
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
    d.text((lx, ly + 10), "Summe", fill="black", font=f_bold)
    d.text((lx + legend_w - 40, ly + 10), str(sum(counts.values())), fill="black", font=f_bold, anchor="ra")
    ly += 50
    d.text((lx, ly), "Board", fill="#555", font=f_bold)
    ly += 24
    for line in info:
        d.text((lx, ly), line, fill="black", font=f)
        ly += 24
    im.save(path)


def open_viewer(paths):
    """Bilder im Standard-Bildbetrachter des Systems öffnen."""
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
            print(f"Konnte keinen Bildbetrachter starten, Vorschau liegt hier: {p}")


EXAMPLES = """
Beispiele:
  python3 beads.py vorlage.png                     Screenshot einer Vorlage analysieren
  python3 beads.py foto.jpg --farben 5             Foto, auf 5 Farben zusammenfassen
  python3 beads.py *.png --out ergebnisse          mehrere Bilder, Ausgabe in einen Ordner
  python3 beads.py bild.png --kein-viewer          nur Dateien schreiben, nichts öffnen

Ausgabe pro Bild (neben dem Bild oder in --out):
  <bild>.irb           alles in einer Textdatei (Spezifikation: IRB-FORMAT.md)
  <bild>_farben.csv    Farbliste mit Anzahl
  <bild>_raster.csv    Muster als Tabelle (Farbnummer pro Feld)
  <bild>_vorschau.png  Vorschau mit Legende und Board-Größe (wird am Ende geöffnet)

Tipps:
  - Zu viele ähnliche Farben?   --farben N
  - Raster sitzt daneben?        --pitch <Abstand zweier Perlen in Pixeln>
"""


class GermanHelpFormatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix or "Aufruf: ")


class HelpfulParser(argparse.ArgumentParser):
    """Bei falschem Aufruf die komplette Hilfe statt nur einer Fehlerzeile zeigen."""

    MESSAGES = (
        ("the following arguments are required", "Bitte mindestens ein Bild angeben."),
        ("unrecognized arguments:", "Unbekannte Option(en):"),
        ("invalid int value:", "keine ganze Zahl:"),
        ("invalid float value:", "keine Zahl:"),
        ("expected one argument", "hier fehlt ein Wert"),
        ("argument ", "Option "),
    )

    def error(self, message):
        import sys
        for en, de in self.MESSAGES:
            if en in message:
                message = de if en.startswith("the following") else message.replace(en, de)
        self.print_help(sys.stderr)
        self.exit(2, f"\nFehler: {message}\n")


def main():
    ap = HelpfulParser(prog="beads.py", description=__doc__.split("Benutzung:")[0],
                       epilog=EXAMPLES, formatter_class=GermanHelpFormatter, add_help=False)
    ap._positionals.title = "Argumente"
    ap._optionals.title = "Optionen"
    ap.add_argument("-h", "--help", action="help", help="diese Hilfe anzeigen")
    ap.add_argument("images", nargs="+", metavar="BILD", help="ein oder mehrere Bilder (PNG, JPG, ...)")
    ap.add_argument("--farben", type=int, metavar="N",
                    help="höchstens N Farben (fasst ähnliche zusammen, gut für Fotos)")
    ap.add_argument("--pitch", type=float, metavar="PX",
                    help="Rasterabstand in Pixeln, falls die automatische Erkennung danebenliegt")
    ap.add_argument("--board", type=int, default=29, metavar="STIFTE",
                    help="Stifte pro Seite einer Stiftplatte (Standard: 29)")
    ap.add_argument("--out", type=Path, metavar="ORDNER", help="Ausgabeordner (Standard: neben dem Bild)")
    ap.add_argument("--kein-viewer", action="store_true", help="Vorschau nicht automatisch öffnen")
    a = ap.parse_args()

    if a.farben is not None and a.farben < 1:
        ap.error("--farben muss mindestens 1 sein")
    if a.pitch is not None and a.pitch < 4:
        ap.error("--pitch muss mindestens 4 Pixel sein")
    if a.board < 1:
        ap.error("--board muss mindestens 1 sein")
    missing = [i for i in a.images if not Path(i).is_file()]
    if missing:
        ap.error("Datei nicht gefunden: " + ", ".join(missing))

    previews, failed = [], 0
    for img in a.images:
        try:
            labels, pal, (px, py, angle) = analyze(img, a.pitch, a.farben)
        except Exception as e:  # kaputtes Bild, kein Raster erkennbar, ...
            print(f"{img}: konnte nicht analysiert werden ({type(e).__name__}: {e})")
            failed += 1
            continue
        out_dir = a.out or Path(img).parent
        f1, f2, order, counts, hexes = write_csvs(img, labels, pal, out_dir)
        f3 = out_dir / f"{Path(img).stem}.irb"
        write_irb(f3, labels, pal, order, counts, {
            "title": Path(img).stem,
            "source": Path(img).name,
            "width": labels.shape[1],
            "height": labels.shape[0],
            "beads": sum(counts.values()),
            "colors": len(order),
            "pitch_px": round(float(px), 2),
            "rotation_deg": round(angle, 2),
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generator": "beads.py",
        })
        f4 = out_dir / f"{Path(img).stem}_vorschau.png"
        render_preview(f4, Path(img).stem, labels, pal, order, counts, a.board)
        previews.append(f4)
        print(f"{img}: Raster {labels.shape[1]}x{labels.shape[0]} (Abstand {px:.1f}px), "
              f"Drehung {angle:.1f}°, {sum(counts.values())} Perlen, {len(order)} Farben")
        for k in order:
            print(f"  {hexes[k]}  {color_name(pal[k]):12s} {counts[k]:5d}")
        for line in board_info(labels.shape[1], labels.shape[0], a.board):
            print(f"  {line}")
        print(f"  -> {f3}\n  -> {f1}\n  -> {f2}\n  -> {f4}")

    if previews and not a.kein_viewer:
        open_viewer(previews)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
