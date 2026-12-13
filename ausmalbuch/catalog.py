"""Kacheln, aus denen die Kinder wählen: je emoji (e) und text (t)."""


def _t(*pairs):
    return [{"e": e, "t": t} for e, t in pairs]


CATALOG = {
    "darsteller": _t(("🦊", "Fuchs"), ("🐰", "Hase"), ("🐻", "Bär"), ("🐱", "Katze"), ("🐶", "Hund"), ("🐿️", "Eichhörnchen"),
                     ("🦉", "Eule"), ("🐸", "Frosch"), ("🐲", "Drache"), ("🐘", "Elefant"), ("🐧", "Pinguin"), ("🐭", "Maus"),
                     ("👧", "Mädchen"), ("👦", "Junge"), ("🛡️", "Ritter"), ("🧙", "Zauberer")),
    "merkmal": _t(("🎩", "einen Hut"), ("🧣", "einen Schal"), ("👓", "eine Brille"), ("🦋", "Flügel"), ("👑", "eine Krone"), ("🎒", "einen Rucksack")),
    "thema": _t(("🔍", "etwas suchen und finden"), ("🗺️", "eine grosse Reise"), ("🤝", "einen Freund finden"),
                ("🏁", "ein Wettrennen"), ("✨", "etwas Magisches erleben"), ("🆘", "jemanden retten")),
    "ort": _t(("🌲", "im Wald"), ("🌊", "am Meer"), ("⛰️", "in den Bergen"), ("🚜", "auf dem Bauernhof"),
              ("🚀", "im Weltall"), ("🏰", "im Schloss"), ("🌴", "im Dschungel"), ("🏙️", "in der Stadt")),
    "wetter": _t(("☀️", "sonniger Morgen"), ("🌧️", "Regen"), ("❄️", "Schnee"), ("🌙", "Mondnacht"), ("🌅", "Sonnenuntergang")),
    "begleiter": _t(("🦋", "ein Schmetterling"), ("🐞", "ein Marienkäfer"), ("🐟", "ein Fisch"), ("🐥", "ein Küken"), ("➖", "kein Begleiter")),
    "fort": _t(("🥾", "zu Fuss"), ("⛵", "mit dem Boot"), ("🎈", "mit dem Ballon"), ("🚲", "mit dem Fahrrad"), ("🚂", "mit dem Zug")),
    "lieb": _t(("🏮", "eine Laterne"), ("🔭", "ein Fernrohr"), ("🍰", "ein Kuchen"), ("⚽", "ein Ball"), ("🪄", "ein Zauberstab")),
}
