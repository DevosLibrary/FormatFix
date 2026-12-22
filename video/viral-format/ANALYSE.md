# Analyse und Format-Bauplan

Grundlage: drei TikToks (576×1024, 30 fps), Bild für Bild und per Transkript ausgewertet.
Aufrufzahlen, Zuschauerbindung und Kommentare lagen nicht vor. Was hier zur Wirkung steht, ist
also eine Einschätzung anhand des Aufbaus, keine Messung.

## 1. Das Erklärvideo (@denizdeke, 77,6 s + TikTok-Abspann)

| Zeit | Bild | Aufgabe im Skript |
|---|---|---|
| 0–5 s | Sprecher, zweizeiliger Titel über dem Kopf | Hook: Vorhersage plus Belohnung, danach „So geht's“ |
| 5–12 s | Sprecher rutscht tiefer, Profil-Karten stapeln sich darüber | Beweis: warum man ihm zuhören soll |
| 12–18 s | Nur Sprecher | Problem und Zeitdruck |
| 18–25 s | Vollbild: App-Logos ploppen auf, Prompt wird getippt | Schritt 1: Top-Accounts recherchieren |
| 25–29 s | Sprecher tief, Tool-Screenshot darüber | Schritt 2: beste Videos sammeln |
| 29–34 s | Vollbild: Tabelle füllt sich spaltenweise | Schritt 3: Datenbank |
| 34–40 s | Vollbild: Chat schreibt die Antwort | Schritt 4: Skript-Generator |
| 40–43 s | Nur Sprecher | Entlastung: „Alles, was wir machen müssen …“ |
| 43–50 s | Wochenleiste über dem Kopf, farbige Begriffe auf der Brust | Schritt 5: Content-Mix |
| 50–57 s | Vollbild: Raster hakt sich ab, große Zahl | Schritt 6: überall posten |
| 57–69 s | Rechnung baut sich zeilenweise auf, Ergebnis grün | Nutzen in Zahlen |
| 69–77 s | Liste wächst Zeile für Zeile | Bonus-Nutzen |

**Gestaltungsregeln**
- Schwarzer Hintergrund, eine Person, ein Mikrofon. Alles Helle ist Information.
- Das obere Drittel gehört den Einblendungen, der Kopf sitzt darunter.
- Untertitel: 1–3 Wörter, Großbuchstaben, weiß, Montserrat, immer an derselben Stelle (77 % Höhe).
- Einblendungen kommen genau auf das gesprochene Wort.
- Nur etwa ein harter Bildwechsel alle 7–10 s, dafür ständig kleine Bewegung.
- Wechsel zwischen Sprecher und Vollbild mit kurzer orange-roter Lichtblende.
- Grün ist fast ausschließlich für das Ergebnis reserviert.

**Schwächen:** kein Aufruf am Ende. Die Umsatz- und Reichweitenzahlen sind Eigenangaben. Die
Rechnung (0,01 % von 1 Mio. = 100 Kunden) stimmt rechnerisch, die Abschlussquote ist aber angenommen.

## 2. Die zwei Animationsvideos (@babytoni01, @nachtfluestern2)

| | babytoni01 | nachtfluestern2 |
|---|---|---|
| Länge ohne Abspann | ca. 61 s | ca. 61 s |
| Erkannte Schnitte | ca. 60, also rund 1 pro Sekunde | ca. 35, also rund alle 1,7 s |
| Perspektive | „Ich und Memo …“ | „Du …“ |
| Motor | Etwas verstecken, es fliegt fast auf | Zeitdruck, jede Szene absurder |
| Pointe | Omas „Gewürz“ löst alle Fälle | Der mitgeschleppte Schrank ist leer |

Gemeinsam: verbotener erster Satz ohne Einleitung, eine Aktion pro Satz und Einstellung, große
Comic-Wörter im Bild, Pointe greift ein Detail vom Anfang auf.

**Vorsicht:** Beide leben von Drogenhumor, eines davon mit Babyfiguren. Das kann Reichweite
kosten oder zur Sperre führen und passt nicht zu einer Büro-Software. Übernehmen lohnt sich beim Tempo,
nicht beim Thema.

## 3. Übertragung auf FormatFix

| Original | FormatFix-Version |
|---|---|
| Vorhersage-Hook | „Hör auf, deine Dateien online umzuwandeln“ |
| Profil-Karten als Beweis | Vier private Dateien, die Leute hochladen |
| Fenster schließt sich | Datei liegt auf fremdem Server |
| Logos + getippter Prompt | Strg / Alt / K + Format-Wolken |
| Tool-Screenshot | Ordner mit neuer Datei |
| Content-Datenbank | Tabelle der Formate |
| Skript-Generator | Mehrere Formate nacheinander |
| Content-Mix | Büro / Medien / Privat |
| 35 Posts pro Woche | 0 Uploads pro Woche |
| 300.000 € | über 16 Stunden im Jahr (10 × 2 min × 50 Wochen, als Rechenbeispiel markiert) |
| Vorteilsliste | Kostenlos, offen, ohne Internet, Daten bleiben |
| kein Aufruf | Abspann mit Logo und „Kostenlos für Windows“ |

## 4. Leere Vorlage fürs nächste Thema

1. **Hook (5 s):** „[Verbreitete Gewohnheit] ist ein Fehler. So geht's besser.“
2. **Beleg (8 s):** 3–4 Karten, die jeder kennt
3. **Problem (4 s):** ein Satz, keine Einblendung
4. **Schritte 1–4 (je 4–6 s):** abwechselnd Vollbild und Sprecher
5. **Entlastung (3 s):** „Alles, was du machen musst, ist …“
6. **Alltag (8 s):** Wochenleiste mit drei Farben
7. **Große Zahl (5 s)**
8. **Rechnung (10 s):** drei Zeilen, Ergebnis grün
9. **Vorteilsliste (6 s)** und **Aufruf (3 s)**

## Selbst neu rendern

Text und Timing stehen in `skript.txt`, die Szenen in `index.html`, die Figur in `host.js`.

```
npm install                       # dazu ffmpeg und Playwright mit Chromium
pip install piper-tts soundfile
mkdir -p out
python3 sprecher.py <Ordner mit Piper-Stimme de_DE-thorsten-high> out
node render.mjs 2 20 60           # Einzelbilder prüfen
node render.mjs                   # out/video.mp4
```
