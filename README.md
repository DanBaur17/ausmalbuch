# Ausmalbuch

Zwei Kinder wählen abwechselnd Figuren, Orte und Wendungen aus Bildkacheln. Die KI schreibt die Geschichte Stück für Stück, malt Figuren und 8 Seiten als Strichzeichnungen und erzeugt ein druckbares A4-PDF.

## Starten

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    export GEMINI_API_KEY=...          # ohne Key läuft der Fake-Modus (Platzhalter, keine Kosten)
    python -m ausmalbuch models        # verfügbare Gemini-Modelle prüfen
    python -m ausmalbuch               # http://127.0.0.1:8000
    python -m ausmalbuch --fake        # erzwingt den Fake-Modus

Konfiguration per Umgebungsvariable: `GEMINI_API_KEY`, `TEXT_MODEL` (Standard gemini-2.5-flash), `IMAGE_MODEL` (Standard gemini-2.5-flash-image), `MAX_IMAGE_CALLS` (16), `REROLL_PER_PAGE` (1), `BOOKS_DIR` (data/books).
Die Modellnamen sind geraten: vor dem ersten Lauf mit `models` prüfen.

## Deployment (Railway)

`Procfile` startet `python -m ausmalbuch`. Railway setzt `PORT`, dann lauscht der Server auf 0.0.0.0.
Variablen: `APP_PASSWORD` (Passwortschutz, Benutzername egal; mit echtem Key Pflicht), `GEMINI_API_KEY`, `BOOKS_DIR=/data/books` mit einem Volume auf `/data`, damit die Bücher einen Neustart überleben.
Ohne `GEMINI_API_KEY` läuft der Fake-Modus.

## Ablauf

1. Alter wählen (3–10, Standard 5, per Link `?alter=7` vorbelegbar). Es bestimmt Linienstärke, Details und Textlänge.
   Kacheln: 1–2 Figuren (Art, Name, Merkmal), Thema, zwei Orte, Wetter, Begleiter, Fortbewegung, Lieblingsding. Bei jedem Schritt «Eigene Idee».
2. Geschichte in 5 Stufen: das Textmodell schreibt Szenen und schlägt 3 Artefakte für die nächste Wendung vor (Szenen 3, 5, 6, 7), die Kinder wählen. Eltern können die Texte und die Beschreibung der Hauptfiguren danach ändern.
3. Figurenkarten malen, nach Wunsch die Beschreibung anpassen und genau nach Text malen oder anders würfeln, dann freigeben. Danach sind sie fest.
4. 8 Seiten malen (mit den Figurenkarten als Referenzbild). Jede Seite lässt sich einmal neu würfeln.
5. PDF erstellen: Titelseite, 8 Seiten mit Bild und Text, «Ende».

## Regeln im Code

- Hartes Limit an Bildaufrufen pro Buch (Standard 16). Beim Würfeln der Figuren bleiben immer 8 Aufrufe für die Seiten reserviert.
- Jede Figur steht im Seitenprompt mit Name und Beschreibung. Dieselbe Bezeichnung («Image 1 = Foxy») steht direkt vor ihrem Referenzbild.
- Qualitätsprüfung pro Bild (zu grau, zu schwarz, leer): einmal automatische Wiederholung, wenn das Limit Platz lässt. Sonst erscheint eine Warnung bei der Seite. Jedes Bild wird zusätzlich auf reines Schwarz/Weiss gezwungen.
- Bücher liegen als Ordner in `data/books/<id>/` (`book.json`, Bilder pro Version, `buch.pdf`). Nach einem Neustart lassen sie sich über «Unsere Bücher» öffnen.
- Fehler der KI erscheinen in der Oberfläche, ohne den Server zu stoppen.

## Aufbau

    ausmalbuch/
      config.py     Konfiguration und Konstanten
      catalog.py    Kacheln
      prompts.py    alle Prompts (Stil, System-Prompt, Stufen, Bilder)
      provider.py   Gemini-Anbindung (Text und Bild)
      fake.py       kostenloser Ersatz für Tests und Demo
      story.py      Geschichte in Stufen
      images.py     Schwarz/Weiss-Nachbearbeitung und Qualitätsprüfung
      pdf.py        PDF-Export
      books.py      Buch-Ablauf, Limits, Speicherung
      server.py     FastAPI und Oberfläche (static/index.html)
    tests/          Tests, laufen ohne Netzwerk

Tests: `pip install -r requirements-dev.txt && pytest`

## Noch nicht enthalten

Spracheingabe auf Schweizerdeutsch, Konten, Deployment. Der Wegwerf-Prototyp liegt auf dem Branch `claude/prototype-ablauf`.
