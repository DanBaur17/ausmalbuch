# PROTOTYP 2 (Wegwerfcode): Kinder-Oberfläche, echte Prompts, echtes PDF

Lokal starten:

    pip install requests pillow reportlab
    export GEMINI_API_KEY=...        # ohne Key läuft der Fake-Modus (Platzhalterbilder)
    python buch.py models            # verfügbare Modelle prüfen
    python buch.py serve             # http://localhost:8000
    python buch.py demo              # ohne Oberfläche, Demo-Geschichte

Modelle per Umgebungsvariable `TEXT_MODEL` (Standard gemini-2.5-flash) und `IMAGE_MODEL` (Standard gemini-2.5-flash-image). Namen mit `models` prüfen.

Ergebnis pro Buch in `out/<id>/`: `prompts.md` (alle gesendeten Prompts), `storyboard.json`, `figur.png`, `seite_N.png`, `buch.pdf`.

Ablauf: Kacheln (Darsteller, Merkmal, Thema, 2 Orte, Wetter, Begleiter, Fortbewegung, Lieblingsding) -> Geschichte in 5 Stufen: das Textmodell schreibt Szenen und schlägt 3 Artefakte für die nächste Wendung vor (Szenen 3, 5, 6, 7), die Kinder wählen -> Figurenkarte(n) (1-2, pro Buch neu erzeugt) -> 8 Seiten mit den Figurenkarten als Referenzbilder -> Linien-Nachbearbeitung (nur Schwarz/Weiss) -> PDF (A4, reportlab).
Hartes Limit: MAX_IMAGE_CALLS (Standard 12; 1-2 Figuren + 8 Seiten).
Nicht enthalten: Figurenfreigabe, Neuwürfeln einzelner Seiten, Speicherung, Schweizerdeutsch-Spracherkennung.
