import json
import re
import subprocess
import time
import urllib.parse

from tmp_fetch_localidades import CANTONS, CANTON_WIKI, parse_localidades, cabecera

API = "https://es.wikipedia.org/w/api.php"
UA = "ayudas-rstc/1.0"


def curl_json(url):
    for attempt in range(5):
        time.sleep(1.3)
        out = subprocess.check_output(
            ["curl", "-sS", "-H", f"User-Agent: {UA}", url], timeout=120
        )
        try:
            return json.loads(out.decode())
        except json.JSONDecodeError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("json fail")


def canton_links(parent):
    wiki = CANTON_WIKI[parent]
    url = API + "?" + urllib.parse.urlencode(
        {"action": "parse", "page": wiki, "prop": "links", "format": "json"}
    )
    data = curl_json(url)
    if "parse" not in data:
        raise KeyError(f"No parse for {wiki}")
    return sorted({l["*"] for l in data["parse"]["links"]})


def pick_title(distrito, links):
    d = distrito.lower()
    d0 = d.split()[0]
    scored = []
    for link in links:
        ll = link.lower()
        if d not in ll and d0 not in ll:
            continue
        score = 0
        if ll == d:
            score += 100
        if ll.startswith(d + " (") or ll.startswith(d + " de "):
            score += 80
        if "(costa rica)" in ll and d in ll:
            score += 70
        if "distrito" in ll:
            score += 40
        if "cantón" in ll or "canton" in ll:
            score -= 30
        if "iglesia" in ll or "río" in ll or "ruta" in ll:
            score -= 50
        if "plebiscito" in ll or "concejo" in ll:
            score -= 80
        if score > 0:
            scored.append((score, link))
    scored.sort(reverse=True)
    return scored[0][1] if scored else None


def fetch_wt(title):
    url = API + "?" + urllib.parse.urlencode(
        {"action": "parse", "page": title, "prop": "wikitext", "format": "json"}
    )
    data = curl_json(url)
    if "parse" not in data:
        return None
    return data["parse"]["wikitext"]["*"]


def main():
    results = []
    for code, (parent, distritos) in CANTONS.items():
        links = canton_links(parent)
        for d in distritos:
            title = TITLE_FALLBACK.get((d, parent)) or pick_title(d, links)
            try:
                wt = fetch_wt(title) if title else None
            except RuntimeError:
                wt = None
                note_pre = "fetch failed"
            else:
                note_pre = None
            locs, kind = parse_localidades(wt) if wt else ([], "no_page")
            note = None
            if kind == "no_section":
                note = f"no Localidades; cabecera sugerida: {cabecera(wt) or d}"
            elif kind == "empty":
                note = f"Localidades vacía; cabecera sugerida: {cabecera(wt) or d}"
            elif kind == "solo_poblados":
                note = "solo poblados (no Barrios)"
            elif kind == "no_page":
                note = "page not found"
            if note_pre and not locs:
                note = note_pre if not note else f"{note_pre}; {note}"
            results.append(
                {
                    "distrito_key": f"{code}|{d}",
                    "localidades": locs,
                    "source": (
                        "https://es.wikipedia.org/wiki/"
                        + urllib.parse.quote(title.replace(" ", "_"))
                        if title
                        else None
                    ),
                    **({"note": note} if note else {}),
                    **({"wiki_title": title} if title else {}),
                }
            )
            print(f"{code}|{d}: {title} ({len(locs)}) {note or kind}")

    with open(
        "/Volumes/EXTERNO/repos/ayudas-rstc/tmp_localidades_cartago.json",
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


TITLE_FALLBACK = {
    ("Paraíso", "Paraíso"): "Paraíso (Costa Rica)",
    ("Santiago", "Paraíso"): "Santiago de Paraíso",
    ("Orosi", "Paraíso"): "Orosi",
    ("Juan Viñas", "Jiménez"): "Juan Viñas (Costa Rica)",
    ("Pejibaye", "Jiménez"): "Pejibaye de Jiménez",
    ("La Victoria", "Jiménez"): "Victoria de Jiménez",
    ("Tres Ríos", "La Unión"): "Tres Ríos (La Unión)",
    ("San Juan", "La Unión"): "San Juan de La Unión (Costa Rica)",
    ("San Rafael", "La Unión"): "San Rafael (La Unión)",
    ("Concepción", "La Unión"): "Concepción de La Unión",
    ("Dulce Nombre", "La Unión"): "Dulce Nombre de La Unión",
    ("San Ramón", "La Unión"): "San Ramón de La Unión (Costa Rica)",
    ("Turrialba", "Turrialba"): "Turrialba (Costa Rica)",
    ("La Suiza", "Turrialba"): "La Suiza de Turrialba",
    ("Santa Teresita", "Turrialba"): "Santa Teresita (Turrialba)",
    ("Tres Equis", "Turrialba"): "Tres Equis de Turrialba",
    ("La Isabel", "Turrialba"): "La Isabel de Turrialba",
    ("Peralta", "Turrialba"): "Peralta de Turrialba",
    ("Santa Cruz", "Turrialba"): "Santa Cruz (Turrialba)",
    ("Pavones", "Turrialba"): "Pavones de Turrialba",
    ("Santa Rosa", "Turrialba"): "Santa Rosa de Turrialba",
    ("Chirripó", "Turrialba"): "Chirripó (distrito)",
}


if __name__ == "__main__":
    main()
