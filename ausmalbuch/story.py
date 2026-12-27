"""Geschichte in Stufen: validiert und fügt die Antwort des Textmodells zusammen."""
from .errors import DomainError
from .prompts import NEXT_OPT, STAGES
from .provider import Provider


def new_state(setup: dict) -> dict:
    return {"setup": setup, "artefakte": [], "szenen": [], "figuren": [], "nebenfiguren": [], "gegenstaende": []}


def match_figures(setup: dict, got: list[dict]) -> list[dict]:
    """Beschreibungen den Figuren der Kinder zuordnen: zuerst nach Name, der Rest nach Reihenfolge. Name und Reihenfolge bestimmt das Setup."""
    key = lambda f: str(f.get("name", "")).strip().lower()
    rest = [f for f in got if str(f.get("beschreibung_en") or "").strip()]
    hits: list = []
    for want in setup["figuren"]:
        hit = next((f for f in rest if key(f) == key(want)), None)
        if hit:
            rest.remove(hit)
        hits.append(hit)
    out = []
    for want, hit in zip(setup["figuren"], hits):
        if hit is None:
            if not rest:
                raise DomainError(f"Das Textmodell lieferte keine Beschreibung für {want['name']}. Bitte nochmal versuchen.")
            hit = rest.pop(0)
        out.append({**hit, "name": want["name"]})
    return out


def story_step(provider: Provider, state: dict) -> dict:
    """state in -> {state, optionen, fertig}. Der Aufrufer fügt das gewählte Artefakt in state['artefakte'] ein."""
    s = len(state["artefakte"])
    if s >= len(STAGES):
        raise DomainError("Es sind schon alle vier Artefakte gewählt.")
    a, b = STAGES[s]
    if len(state["szenen"]) != a - 1:
        raise DomainError(f"Stufe {s} erwartet {a - 1} bisherige Szenen, bekam {len(state['szenen'])}.")
    r = provider.write_stage(state)
    used = getattr(provider, "pop_usage", lambda: None)() or {}
    if len(r.get("szenen", [])) != b - a + 1:
        raise DomainError(f"Stufe {s}: {len(r.get('szenen', []))} statt {b - a + 1} Szenen erhalten.")
    new = dict(state)
    new.pop("abgelehnt", None)
    new["szenen"] = state["szenen"] + r["szenen"]
    new["figuren"] = state["figuren"] or match_figures(state["setup"], r.get("figuren") or [])     # nach Stufe 0 fest
    for k in ("nebenfiguren", "gegenstaende"):
        new[k] = r.get(k, state.get(k, []))
    if r.get("titel"):
        new["titel"] = r["titel"]
    fertig = NEXT_OPT[s] is None
    if fertig and "titel" not in new:
        raise DomainError("Das Textmodell lieferte keinen Titel.")
    return {"state": new, "optionen": [] if fertig else r.get("optionen", [])[:3], "fertig": fertig,
            "usage": {"in": int(used.get("in", 0)), "out": int(used.get("out", 0))}}
