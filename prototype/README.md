# PROTOTYP (Wegwerfcode): Ablauf Gespräch → Ausmalbuch-PDF

`ablauf-demo.html` per Doppelklick öffnen. Keine Installation, kein Key, keine Netzwerkaufrufe.

**Frage:** Trägt der Ablauf Gespräch → Storyboard → Figurenkarte → 8 Bilder → Buch? Reicht das Limit von 12 Bildaufrufen?

**Erkenntnisse:**
- Normalfall braucht 9 Aufrufe (1 Figur + 8 Seiten), es bleiben 3 zum Neuwürfeln.
- Figur 4× würfeln + alle Seiten = Limit erreicht, Buch nicht fertigstellbar. Limit oder Würfel-Regel muss angepasst werden.
- Name und Szenentext ändern ist gratis, Aussehen ändern invalidiert alles (bis 9 Aufrufe) und ist mit dem Limit nicht mehr machbar.
- Die Titelseite nutzt die Figurenkarte, kostet also keinen eigenen Aufruf.

Das Modul `Flow` im Skript ist rein (kein DOM) und wird ins echte Backend übernommen. Die HTML-Schale wird nicht übernommen.
