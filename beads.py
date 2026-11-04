#!/usr/bin/env python3
"""Bügelperlen-Vorlage (Screenshot) analysieren -> CSV mit Farben.

Erkennt das Raster automatisch (Kreis-Perlen auf Stiftplatte oder Kästchen-Raster),
liest pro Feld die Farbe aus und schreibt zwei CSVs:
  <bild>_farben.csv  Farbe, Hex, Anzahl (sortiert nach Anzahl)
  <bild>_raster.csv  das Muster Zeile für Zeile (Farbnummer pro Feld, leer = keine Perle)

Benutzung:  python3 beads.py bild.png [weitere.png ...] [--pitch 23.5] [--out ordner]
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image

# Grobe Farbnamen, nur damit man in der CSV nicht nur Hex-Codes sieht.
NAMES = {
    "Weiß": (255, 255, 255), "Schwarz": (0, 0, 0), "Grau": (128, 128, 128),
    "Hellgrau": (200, 200, 200), "Dunkelgrau": (90, 90, 90), "Anthrazit": (40, 40, 45),
    "Rot": (220, 20, 20), "Dunkelrot": (130, 0, 0), "Weinrot": (180, 30, 40),
    "Rosa": (240, 170, 170), "Altrosa": (220, 160, 160), "Pink": (240, 100, 160),
    "Lachs": (250, 150, 120), "Hautfarbe": (240, 200, 160), "Apricot": (250, 200, 180),
    "Orange": (250, 140, 30), "Hellorange": (250, 170, 90), "Gelb": (250, 220, 0),
    "Goldgelb": (250, 170, 0), "Ocker": (200, 130, 50), "Braun": (130, 70, 30),
    "Hellbraun": (180, 120, 70), "Beige": (230, 210, 170),
    "Grün": (40, 160, 60), "Hellgrün": (140, 210, 90), "Dunkelgrün": (20, 90, 40),
    "Türkis": (60, 200, 180), "Petrol": (0, 140, 130), "Hellblau": (130, 190, 240),
    "Blau": (30, 90, 200), "Dunkelblau": (20, 30, 110), "Lila": (130, 60, 170),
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
        c = other
    return c / nb * pitch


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


def analyze(path, pitch=None):
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(float)
    rgb = crop_board(rgb)
    gray = rgb.mean(2)
    h, w = gray.shape
    px = pitch or find_pitch(gray, 1)
    py = pitch or find_pitch(gray, 0)
    ox, oy = find_offset(gray, px, 1), find_offset(gray, py, 0)
    xs = np.arange(ox, w, px)
    ys = np.arange(oy, h, py)
    p = min(px, py)
    ang = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    # Farbe auf einem Ring um die Mitte messen (überspringt Perlenlöcher und Stift-Punkte)
    sample = np.concatenate([np.stack([np.sin(ang), np.cos(ang)], 1) * p * rad for rad in (0.24, 0.32)])
    dirs = np.stack([np.sin(ang), np.cos(ang)], 1)
    radii = np.arange(0.36, 0.49, 0.03) * p  # Bereich, in dem der Umriss runder Perlen liegt

    rows, cols = len(ys), len(xs)
    colors = np.zeros((rows, cols, 3))
    beads = np.zeros((rows, cols), bool)
    for i, y in enumerate(ys):
        for j, x in enumerate(xs):
            if not (p * 0.35 <= y < h - p * 0.35 - 1 and p * 0.35 <= x < w - p * 0.35 - 1):
                continue  # Feld liegt nicht ganz im Bild
            pts = np.rint(sample + (y, x)).astype(int)
            c = np.median(rgb[pts[:, 0], pts[:, 1]], 0)
            colors[i, j] = c
            if c.min() > 245:
                # Reinweiß: nur Perle, wenn ein dunkler Kreis-Umriss drumherum ist,
                # sonst leeres Feld / leerer Stift / Hintergrund
                o = np.rint(dirs[:, None, :] * radii[None, :, None] + (y, x)).astype(int)
                o = np.clip(o, 0, (h - 1, w - 1))
                ring_min = gray[o[..., 0], o[..., 1]].min(1)  # dunkelster Punkt je Richtung
                beads[i, j] = (ring_min < 170).mean() > 0.7
            else:
                beads[i, j] = True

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

    # Auf die Bounding-Box der Perlen zuschneiden
    ii, jj = np.nonzero(beads)
    if len(ii):
        labels = labels[ii.min(): ii.max() + 1, jj.min(): jj.max() + 1]
    return labels, pal, (px, py)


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--pitch", type=float, help="Rasterabstand in Pixeln (falls Auto-Erkennung danebenliegt)")
    ap.add_argument("--out", type=Path, help="Ausgabeordner (Standard: neben dem Bild)")
    a = ap.parse_args()
    for img in a.images:
        labels, pal, (px, py) = analyze(img, a.pitch)
        f1, f2, order, counts, hexes = write_csvs(img, labels, pal, a.out or Path(img).parent)
        print(f"{img}: Raster {labels.shape[1]}x{labels.shape[0]} (Abstand {px:.1f}px), "
              f"{sum(counts.values())} Perlen, {len(order)} Farben")
        for k in order:
            print(f"  {hexes[k]}  {color_name(pal[k]):12s} {counts[k]:5d}")
        print(f"  -> {f1}\n  -> {f2}")


if __name__ == "__main__":
    main()
