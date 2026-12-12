# PROTOTYP 2 (Wegwerfcode): Kinder-Oberfläche, echte Prompts, echtes PDF

Lokal starten:

    pip install requests pillow reportlab
    export GEMINI_API_KEY=...        # ohne Key läuft der Fake-Modus (Platzhalterbilder)
    python buch.py models            # verfügbare Modelle prüfen
    python buch.py serve             # http://localhost:8000
    python buch.py demo              # ohne Oberfläche, Demo-Geschichte

Modelle per Umgebungsvariable `TEXT_MODEL` (Standard gemini-2.5-flash) und `IMAGE_MODEL` (Standard gemini-2.5-flash-image). Namen mit `models` prüfen.

Ergebnis pro Buch in `out/<id>/`: `prompts.md` (alle gesendeten Prompts), `storyboard.json`, `figur.png`, `seite_N.png`, `buch.pdf`.

Pipeline: Antworten -> Textmodell (Storyboard als JSON) -> Figurenkarte -> 8 Seiten mit Figurenkarte als Referenzbild -> Linien-Nachbearbeitung (nur Schwarz/Weiss) -> PDF (A4, reportlab).
Hartes Limit: MAX_IMAGE_CALLS (Standard 12).
Nicht enthalten: Figurenfreigabe, Neuwürfeln einzelner Seiten, Speicherung, Schweizerdeutsch-Spracherkennung.
