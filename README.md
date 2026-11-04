# Bügelperlen-Analyzer

Liest ein Bild einer Bügelperlen-Vorlage oder ein Foto fertiger Bügelperlen und ermittelt
daraus das Muster: welche Farbe an welcher Stelle sitzt, wie viele Perlen pro Farbe nötig sind
und wie groß das Board sein muss.

![Beispiel-Vorschau](docs/beispiel-vorschau.png)

## Installation

Du brauchst Python 3.9 oder neuer sowie Pillow und NumPy:

```
pip install pillow numpy
```

## Benutzung

```
python3 beads.py BILD [BILD ...] [Optionen]
```

| Option            | Bedeutung |
|-------------------|-----------|
| `--farben N`      | höchstens N Farben, ähnliche werden zusammengefasst. Für **Fotos** fast immer sinnvoll |
| `--pitch PX`      | Abstand zweier Perlen in Pixeln, wenn die automatische Rastererkennung danebenliegt |
| `--board STIFTE`  | Stifte pro Seite einer Stiftplatte für die Board-Berechnung (Standard: 29) |
| `--out ORDNER`    | Ausgabeordner (Standard: neben dem Bild) |
| `--kein-viewer`   | Vorschau am Ende nicht automatisch öffnen |
| `-h`, `--help`    | Hilfe anzeigen. Bei einem falschen Aufruf erscheint sie automatisch mit einer Fehlermeldung |

Beispiele:

```
python3 beads.py vorlage.png                  # Screenshot einer Vorlage
python3 beads.py foto.jpg --farben 5          # Foto, auf 5 Farben reduziert
python3 beads.py *.png --out ergebnisse       # mehrere Bilder auf einmal
```

## Ausgabe

Für jedes Bild entstehen vier Dateien:

| Datei                  | Inhalt |
|------------------------|--------|
| `<bild>.irb`           | **alles in einer Textdatei**: Metadaten, Palette, Raster. Das Format ist in [IRB-FORMAT.md](IRB-FORMAT.md) beschrieben |
| `<bild>_farben.csv`    | Farbliste: Nr, Name, Hex, R, G, B, Anzahl (Trennzeichen `;`, öffnet sich direkt in Excel/LibreOffice) |
| `<bild>_raster.csv`    | das Muster als Tabelle, ein Feld pro Perle mit der Farbnummer, leere Felder bleiben leer |
| `<bild>_vorschau.png`  | Vorschau: Muster mit Koordinaten, Legende mit Farben und Anzahl, Board-Größe |

Am Ende des Laufs öffnet das Skript die Vorschauen im Standard-Bildbetrachter
(`xdg-open` unter Linux, `open` unter macOS, Windows-Standard). Gleichzeitig steht eine
Zusammenfassung im Terminal:

```
vorlage.png: Raster 17x26 (Abstand 21.6px), Drehung 0.0°, 325 Perlen, 4 Farben
  #292A2D  Anthrazit      129
  #D90400  Rot            113
  #ECECEC  Weiß            51
  #1176C8  Blau            32
  Motiv: 17 x 26 Stifte
  ca. 8,5 x 13,0 cm (Midi, 5 mm)
  ca. 4,2 x 6,5 cm (Mini, 2,5 mm)
  passt auf 1 Board 29x29
```

## Welche Bilder funktionieren?

| Art | Status |
|-----|--------|
| Vorlagen mit runden Perlen auf Stiftplatte (leere Stifte als Kringel) | ✅ |
| Vorlagen als Kästchenraster | ✅ |
| Vorlagen mit Perlen „mit Loch“ und Hilfslinien | ✅ |
| Fotos von gebügelten Perlen, auch leicht gedreht (bis ±10°) | ✅ mit `--farben N`. Durchscheinende Randperlen werden manchmal als eigene Mischfarbe erkannt |
| stark schräg fotografiert (perspektivisch verzerrt) | ❌ wird nicht entzerrt |

## So funktioniert es

1. **Ränder abschneiden:** Dunkle Fenster- oder Bildschirmränder werden von außen entfernt.
2. **Drehung:** Das Skript prüft Winkel von −10° bis +10° und nimmt den, bei dem Zeilen und Spalten am deutlichsten periodisch sind. Damit wird das Bild entdreht.
3. **Raster:** Die Autokorrelation der Kanten liefert den Perlenabstand auf Subpixel genau. Die Lage der Feldmitten ergibt sich aus dem Symmetriezentrum des Kantenprofils. Bei Fotos wird zusätzlich zwischen Perlenmitte und Zwischenraum unterschieden: Gewählt wird die Lage, bei der die Farbe innerhalb jeder Perle am gleichmäßigsten ist.
4. **Farbe pro Feld:** Gemessen wird der Median auf einem Ring um die Feldmitte, so stören Perlenlöcher und Stift-Markierungen nicht. Reinweiße Felder zählen nur als Perle, wenn ein Kreis-Umriss zu sehen ist. Sonst sind es leere Stifte.
5. **Hintergrund:** Felder in der Farbe des Bildrands, die zusammenhängend vom Rand aus erreichbar sind, gelten als Hintergrund (Papier, Tisch). Gleichfarbige Perlen mitten im Motiv bleiben erhalten.
6. **Farben zusammenfassen:** Fast gleiche Farben werden vereint. Mit `--farben N` werden so lange die zwei ähnlichsten Farben zusammengelegt, bis höchstens N übrig sind.

## Hinweise

- Die **Farbnamen** sind grobe Annäherungen und **keine** Hersteller-Farbcodes (Hama, Perler, Artkal …). Maßgeblich ist der Hex-Wert.
- Die Board-Berechnung geht von quadratischen Stiftplatten aus (Standard 29×29, änderbar mit `--board`).

## Eigene Programme

Das `.irb`-Format ist für andere Programme und Agenten gedacht. Die Spezifikation steht in
[IRB-FORMAT.md](IRB-FORMAT.md). Zum Einlesen in Python:

```python
from beads import read_irb
meta, palette, grid = read_irb("vorlage.irb")
```
