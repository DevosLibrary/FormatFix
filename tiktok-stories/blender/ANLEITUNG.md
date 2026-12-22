# Block-Welt-Baukasten

Eine Szene ist eine kurze JSON-Datei. Beispiele: `szenen/bett.json`, `szenen/haelse.json`, `szenen/parade.json`.

## Windows: per Doppelklick

`RENDERN.bat` doppelklicken. Beim ersten Mal wird alles eingerichtet, danach rendert es jede Szene aus `szenen`,
die noch nicht im Ordner `fertig` liegt, in 1080x1920 auf der Grafikkarte.
Nur eine Szene (auch neu) rendern: die JSON-Datei auf `RENDERN.bat` ziehen.

## Rendern per Kommandozeile

Braucht Python 3.13, `ffmpeg` und einmalig `pip install bpy` (Blender als Python-Modul, gratis).

    python baukasten.py szenen/bett.json --still 2 --out bild.png     # Testbild bei Sekunde 2
    python baukasten.py szenen/bett.json --out bett.mp4               # Vorschau, 540x960, nur CPU
    python baukasten.py szenen/bett.json --gpu --res 100 --samples 48 --out bett.mp4   # Endqualitaet
    python baukasten.py szenen/bett.json --still 0 --out x.png --blend bett.blend       # in Blender oeffnen

`--gpu` und `--engine EEVEE` konnten bisher nur geschrieben, nicht getestet werden (keine Grafikkarte im Container).

Ins Story-Video kommt der Clip ueber das Feld `"clip"` im Skript, danach `render.py` starten.

## Szene

| Feld | Bedeutung |
|---|---|
| `sekunden`, `seed` | Laenge; anderer Seed = andere Stadt und andere Leute |
| `ort` | `platz` (Fussgaengerzone) oder `strasse` |
| `zeit` | `tag`, `abend`, `nacht` (je spaeter, desto mehr Neon) |
| `mond` | Position nachts als [Grad nach rechts, Grad Hoehe], normal [9, 31] |
| `kamera` | `brennweite`, `weg` und `blick` als `[[sek, x, y, z], ...]` |
| `figuren` | Hauptfiguren, siehe unten |
| `passanten` | `anzahl`, `bereich` [y von, bis], `mitte_frei`, `steht` (Anteil), plus jede Figuren-Eigenschaft |

x = links/rechts (Haeuser ab 7), y = Tiefe (Kamera steht bei etwa -5), z = Hoehe. 1 Einheit = 1 Meter.

## Figuren

**Animierbar** heisst: eine Zahl oder ein Verlauf `[[sek, wert], ...]`. Bei Passanten wuerfelt `[min, max]` pro Person.

| Eigenschaft | Bedeutung |
|---|---|
| `bei` [x, y] oder `weg` [[sek, x, y], ...] | stehen oder gehen; der Laufschritt passt sich an |
| `richtung` | Grad, 180 = zur Kamera |
| `hals`, `arme`, `beine`, `kopf` | animierbar, beliebig gross (normal: 0.06 / 0.74 / 0.72 / 1) |
| `schwanken` | wie stark lange Haelse wackeln |
| `groesse` | ganze Figur skalieren, z. B. 0.1 oder 20 |
| `laune` | `neutral`, `happy`, `angry`, `shock`, `sleep` |
| `pose` | `stand`, `panik`, `winken`, `sit` |
| `haut`, `shirt`, `hose`, `haare` | Farbe, z. B. `#ff4fa8` |
| `zahl` | leuchtender Text ueber dem Kopf |

## Dinge mit Leben

`"ding"`: `bett`, `kuehlschrank`, `sofa`, `klo`, `haus`, `auto`, `banane`

| Eigenschaft | Bedeutung |
|---|---|
| `beine` | animierbar: `[[0, 0], [1, 1.1]]` laesst das Ding aufstehen |
| `arme`, `gesicht`, `schild`, `farbe`, `haut`, `schuhe`, `beindicke` | Gesicht = eine `laune`; Haus und Auto haben keins |
| `mitfahrer` | eine Figur mit allen Eigenschaften oben; im Bett schlaeft sie |

Neues Ding: in `baukasten.py` eine kleine Funktion aus `box(...)`-Aufrufen schreiben und in `DINGE` eintragen. Beine, Arme, Gesicht und Mitfahrer funktionieren dann automatisch.

## Ganze Folgen

Eine Folge (`../folgen/*.json`) enthaelt pro Szene den Untertitel-Text (`text`) und das Bild (`szene`, Felder wie oben).
Die Szenenlaenge ergibt sich aus dem Text. `rollen` legt wiederkehrende Figuren fest, `"rolle": "ich"` ruft sie auf.

    python baukasten.py ../folgen/moebel.json --still 0.6 --out storyboard          # ein Bild pro Szene
    python baukasten.py ../folgen/moebel.json --gpu --res 100 --samples 48 --out ../clips/moebel
    python ../render.py ../folgen/moebel.json                                       # Untertitel und Schnitt

Fertige Clips werden uebersprungen, ein Abbruch ist also harmlos. Mit `--nur 5 12` nur einzelne Szenen neu rendern.

Dazu gekommen:

- `ort`: auch `zimmer` und `kueche` (dazu `wand`, `licht`, `fenster`)
- Dinge: `stuhl`, `lampe`, `tisch`, `toaster`, `fernseher`, `schrank`, `matte`, `pfuetze`, `zettel` (mit `text`)
- `spricht`, `zittern`, `hoehe`, `laune: sad` (mit Traenen); beim Kuehlschrank `tuer` in Grad, beim Haus `gesicht`
- `groesse` ist animierbar
- `publikum`: Moebel im Kreis (`anzahl`, `mitte`, `radius`, `reihe`, `winkel`, `dinge`, `laune`)
