import json
import re
import subprocess
import time
import urllib.parse

# Distritos from DB (Supabase ayudas_rstc)
CANTONS = {
    "CA-02": ("Paraíso", ["Paraíso", "Santiago", "Orosi", "Cachí", "Llanos de Santa Lucía", "Birrisito"]),
    "CA-03": (
        "La Unión",
        [
            "Tres Ríos",
            "San Diego",
            "San Juan",
            "San Rafael",
            "Concepción",
            "Dulce Nombre",
            "San Ramón",
            "Río Azul",
        ],
    ),
    "CA-04": ("Jiménez", ["Juan Viñas", "Tucurrique", "Pejibaye", "La Victoria"]),
    "CA-05": (
        "Turrialba",
        [
            "Turrialba",
            "La Suiza",
            "Peralta",
            "Santa Cruz",
            "Santa Teresita",
            "Pavones",
            "Tuis",
            "Tayutic",
            "Santa Rosa",
            "Tres Equis",
            "La Isabel",
            "Chirripó",
        ],
    ),
    "CA-06": ("Alvarado", ["Pacayas", "Cervantes", "Capellades"]),
    "CA-07": (
        "Oreamuno",
        ["San Rafael", "Cot", "Potrero Cerrado", "Cipreses", "Santa Rosa"],
    ),
    "CA-08": ("El Guarco", ["El Tejar", "San Isidro", "Tobosi", "Patio de Agua"]),
}

CANTON_WIKI = {
    "Paraíso": "Cantón_de_Paraíso",
    "La Unión": "Cantón_de_La_Unión",
    "Jiménez": "Cantón_de_Jiménez",
    "Turrialba": "Cantón_de_Turrialba",
    "Alvarado": "Cantón_de_Alvarado",
    "Oreamuno": "Cantón_de_Oreamuno",
    "El Guarco": "Cantón_de_El_Guarco",
}

TITLE_OVERRIDES = {
    ("Paraíso", "Paraíso"): "Paraíso (Paraíso)",
    ("Santiago", "Paraíso"): "Santiago (Paraíso)",
    ("Orosi", "Paraíso"): "Orosi (Cartago)",
    ("Cachí", "Paraíso"): "Cachí (Paraíso)",
    ("Llanos de Santa Lucía", "Paraíso"): "Llanos de Santa Lucía (Paraíso)",
    ("Birrisito", "Paraíso"): "Birrisito",
    ("Tres Ríos", "La Unión"): "Tres Ríos (Cartago)",
    ("San Diego", "La Unión"): "San Diego (La Unión)",
    ("San Juan", "La Unión"): "San Juan (La Unión)",
    ("San Rafael", "La Unión"): "San Rafael (La Unión)",
    ("Concepción", "La Unión"): "Concepción (La Unión)",
    ("Dulce Nombre", "La Unión"): "Dulce Nombre (La Unión)",
    ("San Ramón", "La Unión"): "San Ramón (La Unión)",
    ("Río Azul", "La Unión"): "Río Azul (La Unión)",
    ("Juan Viñas", "Jiménez"): "Juan Viñas (Costa Rica)",
    ("Tucurrique", "Jiménez"): "Tucurrique",
    ("Pejibaye", "Jiménez"): "Pejibaye de Jiménez",
    ("La Victoria", "Jiménez"): "La Victoria (Jiménez)",
    ("Turrialba", "Turrialba"): "Turrialba (Cartago)",
    ("La Suiza", "Turrialba"): "La Suiza (Turrialba)",
    ("Peralta", "Turrialba"): "Peralta (Turrialba)",
    ("Santa Cruz", "Turrialba"): "Santa Cruz (Turrialba)",
    ("Santa Teresita", "Turrialba"): "Santa Teresita (Turrialba)",
    ("Pavones", "Turrialba"): "Pavones (Turrialba)",
    ("Tuis", "Turrialba"): "Tuis (Turrialba)",
    ("Tayutic", "Turrialba"): "Tayutic (Turrialba)",
    ("Santa Rosa", "Turrialba"): "Santa Rosa (Turrialba)",
    ("Santa Rosa", "Oreamuno"): "Santa Rosa (Oreamuno)",
    ("Tres Equis", "Turrialba"): "Tres Equis (Turrialba)",
    ("La Isabel", "Turrialba"): "La Isabel (Turrialba)",
    ("Chirripó", "Turrialba"): "Chirripó (Turrialba)",
    ("Pacayas", "Alvarado"): "Pacayas (Cartago)",
    ("Cervantes", "Alvarado"): "Cervantes (Cartago)",
    ("Capellades", "Alvarado"): "Capellades (Cartago)",
    ("San Rafael", "Oreamuno"): "San Rafael (Oreamuno)",
    ("Cot", "Oreamuno"): "Cot (Oreamuno)",
    ("Potrero Cerrado", "Oreamuno"): "Potrero Cerrado (Oreamuno)",
    ("Cipreses", "Oreamuno"): "Cipreses (Oreamuno)",
    ("El Tejar", "El Guarco"): "El Tejar (Cartago)",
    ("San Isidro", "El Guarco"): "San Isidro (El Guarco)",
    ("Tobosi", "El Guarco"): "Tobosi (El Guarco)",
    ("Patio de Agua", "El Guarco"): "Patio de Agua (El Guarco)",
}

API = "https://es.wikipedia.org/w/api.php"


def curl_json(url):
    for attempt in range(6):
        out = subprocess.check_output(
            [
                "curl",
                "-sS",
                "-w",
                "\n%{http_code}",
                "-H",
                "User-Agent: ayudas-rstc-localidades/1.0",
                url,
            ],
            timeout=120,
        )
        body, code = out.decode().rsplit("\n", 1)
        if code == "429":
            time.sleep(4 * (attempt + 1))
            continue
        if body.strip().startswith("{"):
            return json.loads(body)
        time.sleep(2)
    raise RuntimeError(f"curl failed: {url[:120]}")


def batch_wikitext(titles):
    """Fetch wikitext for up to 50 titles."""
    if not titles:
        return {}
    result = {}
    for i in range(0, len(titles), 20):
        chunk = titles[i : i + 50]
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "format": "json",
            }
        )
        time.sleep(1.5)
        data = curl_json(f"{API}?{params}")
        for pid, page in data["query"]["pages"].items():
            if pid == "-1" or "revisions" not in page:
                continue
            t = page["title"]
            wt = page["revisions"][0]["slots"]["main"]["*"]
            result[t] = wt
    return result


def guess_titles(distrito, parent):
    if (distrito, parent) in TITLE_OVERRIDES:
        yield TITLE_OVERRIDES[(distrito, parent)]
    yield f"{distrito} ({parent})"
    yield f"{distrito} (Cartago)"
    if parent == "Jiménez" and distrito == "Pejibaye":
        yield "Pejibaye de Jiménez"
    if distrito == "Juan Viñas":
        yield "Juan Viñas (Costa Rica)"
    yield distrito


def strip_parte(name):
    return re.sub(r"\s*\(parte\)\s*$", "", name, flags=re.I).strip()


def parse_list_block(block):
    items = []
    for line in block.splitlines():
        line = line.strip()
        if not (line.startswith("*") or line.startswith("#")):
            continue
        item = re.sub(r"^[\*#]+\s*", "", line)
        item = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", r"\1", item)
        item = re.sub(r"<[^>]+>", "", item)
        item = re.sub(r"\{\{[^}]+\}\}", "", item)
        item = item.strip().rstrip(".")
        if item:
            items.append(strip_parte(item))
    return items


def split_comma_names(text):
    text = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    parts = re.split(r",\s*", text)
    return [strip_parte(p.strip().rstrip(".")) for p in parts if p.strip()]


def parse_localidades(wikitext):
    if not wikitext:
        return [], "no_page"
    m = re.search(r"==\s*Localidades\s*==(.+?)(?=\n==[^=]|\Z)", wikitext, re.S | re.I)
    if not m:
        return [], "no_section"
    section = m.group(1)
    barrios = []
    poblados = []
    bm = re.search(r"===\s*Barrios\s*===(.+?)(?=\n===|\Z)", section, re.S | re.I)
    if bm:
        barrios = parse_list_block(bm.group(1))
    pm = re.search(r"===\s*Poblados\s*===(.+?)(?=\n===|\Z)", section, re.S | re.I)
    if pm:
        poblados = parse_list_block(pm.group(1))
    # Inline bullet format: "* Barrios: A, B, C."
    for line in section.splitlines():
        line = line.strip().lstrip("*").strip()
        line = re.sub(r"[''']+", "", line)
        if re.match(r"Barrios\s*:", line, re.I):
            barrios = split_comma_names(re.sub(r"^Barrios\s*:\s*", "", line, flags=re.I))
        elif re.match(r"Poblados\s*:", line, re.I):
            poblados = split_comma_names(re.sub(r"^Poblados\s*:\s*", "", line, flags=re.I))
        elif re.match(r"Caser[ií]os\s*:", line, re.I):
            poblados = split_comma_names(
                re.sub(r"^Caser[ií]os\s*:\s*", "", line, flags=re.I)
            )
        elif re.match(r"Cabecera\s*:", line, re.I):
            continue
    if not barrios and not poblados:
        barrios = parse_list_block(section)
    if barrios:
        return barrios, "barrios"
    if poblados:
        return poblados, "solo_poblados"
    return [], "empty"


def cabecera(wikitext):
    for pat in [r"\|\s*Cabecera\s*=\s*([^\n|]+)", r"\|\s*Capital\s*=\s*([^\n|]+)"]:
        m = re.search(pat, wikitext or "", re.I)
        if m:
            v = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", r"\1", m.group(1)).strip()
            return v
    return None


def main():
    candidates = {}
    for code, (parent, distritos) in CANTONS.items():
        for d in distritos:
            candidates[(code, d)] = list(dict.fromkeys(guess_titles(d, parent)))

    all_titles = sorted({t for ts in candidates.values() for t in ts})
    wikitexts = batch_wikitext(all_titles)

    results = []
    for code, (parent, distritos) in CANTONS.items():
        for d in distritos:
            wt = None
            used_title = None
            for t in candidates[(code, d)]:
                if t in wikitexts and len(wikitexts[t]) > 150:
                    if re.search(r"distrito|{{Infobox", wikitexts[t], re.I):
                        wt = wikitexts[t]
                        used_title = t
                        break
            if not wt:
                for t in candidates[(code, d)]:
                    if t in wikitexts:
                        wt = wikitexts[t]
                        used_title = t
                        break
            locs, kind = parse_localidades(wt) if wt else ([], "no_page")
            note = None
            if kind == "no_page":
                note = "page not found"
            elif kind == "no_section":
                note = f"no Localidades; cabecera sugerida: {cabecera(wt) or d}"
            elif kind == "empty":
                note = f"Localidades vacía; cabecera sugerida: {cabecera(wt) or d}"
            elif kind == "solo_poblados":
                note = "solo poblados (no Barrios)"
            url = (
                f"https://es.wikipedia.org/wiki/{urllib.parse.quote(used_title.replace(' ', '_'))}"
                if used_title
                else None
            )
            results.append(
                {
                    "distrito_key": f"{code}|{d}",
                    "localidades": locs,
                    "source": url,
                    **({"note": note} if note else {}),
                    **({"wiki_title": used_title} if used_title else {}),
                }
            )

    path = "/Volumes/EXTERNO/repos/ayudas-rstc/tmp_localidades_cartago.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
