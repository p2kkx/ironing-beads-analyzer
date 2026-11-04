# IRB – Ironing Bead Pattern Format, Version 1

Dateiendung: `.irb` · MIME-Vorschlag: `text/x-irb` · Kodierung: UTF-8

Eine `.irb`-Datei beschreibt ein Bügelperlen-Muster vollständig in einer einzigen,
menschenlesbaren Textdatei: Metadaten, Farbpalette und das Raster.
Das Raster ist so kodiert, dass man das Motiv in jedem Texteditor (Monospace-Schrift) sieht.

Die Schlüsselwörter MUSS, DARF, SOLL sind wie in RFC 2119 zu verstehen.

## Beispiel

```
IRB 1

[meta]
title = Pilz
width = 5
height = 4
beads = 14
colors = 3

[palette]
# symbol  hex      count  name
A  #E02020  8  Rot
B  #FFFFFF  2  Weiß
C  #E8C39E  4  Hautfarbe

[grid]
.AAA.
ABABA
..C..
.CCC.
```

## 1. Allgemeine Syntax

- Die Datei ist UTF-8 ohne oder mit BOM. Zeilenenden sind `LF` oder `CRLF`. Leser MÜSSEN beide akzeptieren.
- **Zeile 1** ist die Kennung: `IRB` gefolgt von Leerzeichen und der Hauptversion, hier `IRB 1`.
  Leser MÜSSEN Dateien mit einer anderen Hauptversion ablehnen.
- Danach folgen **Abschnitte**. Ein Abschnitt beginnt mit einer Zeile `[name]`. Namen werden ohne
  Beachtung von Groß- und Kleinschreibung verglichen.
- Die Abschnitte `[palette]` und `[grid]` MÜSSEN vorkommen. `[meta]` SOLL vorkommen. Die Reihenfolge
  ist beliebig, Schreiber SOLLEN aber `meta`, `palette`, `grid` verwenden.
- Leser MÜSSEN unbekannte Abschnitte ignorieren. Darüber lassen sich Erweiterungen einbauen, siehe 6.
- **Kommentare** sind ganze Zeilen, deren erstes Nicht-Leerzeichen ein `#` ist. Kommentare am
  Zeilenende gibt es nicht, denn Hex-Farben beginnen selbst mit `#`. Leerzeilen und Kommentare sind
  in allen Abschnitten außer `[grid]` erlaubt. In `[grid]` siehe 4.
- Führende und abschließende Leerzeichen werden in jeder Zeile entfernt.

## 2. `[meta]`

Zeilen der Form `schlüssel = wert`. Getrennt wird am **ersten** `=`, danach werden Schlüssel und Wert
um Leerzeichen gekürzt. Leser MÜSSEN unbekannte Schlüssel ignorieren. Taucht ein Schlüssel
doppelt auf, gilt der letzte Wert.

| Schlüssel      | Typ                 | Bedeutung |
|----------------|---------------------|-----------|
| `title`        | Text                | Name des Musters |
| `source`       | Text                | Dateiname der Quelle (Bild), aus der das Muster erzeugt wurde |
| `width`        | Ganzzahl ≥ 1        | Anzahl Spalten im Raster |
| `height`       | Ganzzahl ≥ 1        | Anzahl Zeilen im Raster |
| `beads`        | Ganzzahl ≥ 0        | Gesamtzahl der Perlen (alle Felder ungleich `.`) |
| `colors`       | Ganzzahl ≥ 0        | Anzahl der Paletteneinträge |
| `pitch_px`     | Dezimalzahl         | erkannter Rasterabstand im Quellbild in Pixeln |
| `rotation_deg` | Dezimalzahl         | Drehung, mit der das Quellbild vor der Erkennung entdreht wurde (Grad, gegen den Uhrzeigersinn positiv) |
| `created`      | ISO-8601, UTC       | Erstellzeitpunkt, z. B. `2026-11-04T20:09:08Z` |
| `generator`    | Text                | Programm, das die Datei erzeugt hat |

Alle Schlüssel sind optional. `width`, `height`, `beads` und `colors` sind abgeleitete Werte.
Widersprechen sie `[grid]` oder `[palette]`, dann gelten **`[grid]` und `[palette]`**. Leser
SOLLEN in diesem Fall warnen.
Dezimalzahlen verwenden einen Punkt als Dezimaltrennzeichen.

## 3. `[palette]`

Eine Zeile pro Farbe, die Felder sind durch Leerraum (Leerzeichen/Tabs, beliebig viele) getrennt:

```
<symbol>  <hex>  <count>  <name>
```

| Feld     | Regel |
|----------|-------|
| `symbol` | genau **ein** Zeichen aus `A–Z`, `a–z`, `0–9`. Groß-/Kleinschreibung ist relevant (`A` ≠ `a`). Jedes Symbol DARF nur einmal vorkommen. |
| `hex`    | `#RRGGBB`, sechs Hex-Ziffern (sRGB). Leser MÜSSEN Groß- und Kleinbuchstaben akzeptieren. |
| `count`  | Ganzzahl ≥ 0, Anzahl dieses Symbols im Raster. Bei Widerspruch gilt das Raster. |
| `name`   | optionaler, menschenlesbarer Farbname bis zum Zeilenende. DARF Leerzeichen enthalten. Er ist eine **ungefähre** Beschreibung und kein Hersteller-Farbcode. |

- Es gibt höchstens 62 Farben pro Datei.
- `.` und `#` sind nie Symbole.
- Schreiber SOLLEN die Einträge nach `count` absteigend sortieren und die Symbole in der Reihenfolge
  `A…Z a…z 0…9` vergeben.

## 4. `[grid]`

- Das Raster besteht aus genau `height` Zeilen mit je genau `width` Zeichen. Leerzeichen gibt es darin nicht.
- Jedes Zeichen ist ein Feld: ein Palettensymbol (Perle in dieser Farbe) oder `.` (keine Perle, leerer Stift).
- Zeile 1 ist **oben**, Zeichen 1 ist **links**, so wie man auf die Vorlage schaut (Vorderseite).
  Koordinaten (Zeile, Spalte) zählen ab 0 von oben links.
- Das Raster ist quadratisch, also nicht versetzt oder hexagonal. Jedes Feld hat Nachbarn oben, unten, links und rechts.
- Der Abschnitt endet am nächsten `[abschnitt]` oder am Dateiende. Leerzeilen am Ende des Abschnitts
  werden ignoriert. Kommentare und Leerzeilen *zwischen* Rasterzeilen sind **nicht** erlaubt.
- Alle Rasterzeilen MÜSSEN gleich lang sein. Ein Zeichen, das weder `.` noch in der Palette definiert
  ist, ist ein Fehler.

## 5. Validierung (Checkliste für Leser)

1. Zeile 1 ist `IRB 1`.
2. `[palette]` und `[grid]` sind vorhanden.
3. Palette: Symbole sind eindeutig, je ein Zeichen aus `[A-Za-z0-9]`, Hex passt auf `^#[0-9A-Fa-f]{6}$`.
4. Grid: mindestens eine Zeile, alle Zeilen gleich lang, nur `.` oder Palettensymbole.
5. Optional: Meta- und `count`-Angaben gegen das Raster prüfen und bei Abweichung warnen.

## 6. Erweiterungen und Versionierung

- Neue optionale Meta-Schlüssel und neue Abschnitte sind ohne Versionswechsel erlaubt. Alte Leser
  ignorieren sie. Eigene Erweiterungen SOLLEN mit `x-` beginnen (z. B. `[x-hama]`, `x-board = 29x29`).
- Änderungen, die alte Leser falsch interpretieren würden (z. B. mehrzeichige Symbole, versetzte
  Raster), erfordern eine neue Hauptversion (`IRB 2`).

## 7. Verhältnis zu den CSV-Dateien

`beads.py` schreibt neben der `.irb` noch `<bild>_farben.csv` und `<bild>_raster.csv`. Beide lassen
sich verlustfrei aus der `.irb` ableiten. Die Farbnummer `n` in der CSV entspricht dem `n`-ten
Paletteneintrag in der `.irb`. Maßgeblich ist die `.irb`.

## 8. Referenz-Implementierung

`beads.py` enthält `write_irb(...)` und `read_irb(path) -> (meta, palette, grid)`:

```python
from beads import read_irb
meta, palette, grid = read_irb("muster.irb")
# palette = {"A": ("#292A2D", 129, "Anthrazit"), ...}
# grid    = [".....AAAAAAA.....", ...]
farbe_oben_links = palette.get(grid[0][0])   # None, wenn '.'
```
