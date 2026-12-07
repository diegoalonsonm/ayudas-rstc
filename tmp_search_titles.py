import json
import subprocess
import time
import urllib.parse

from tmp_fetch_localidades import CANTONS, parse_localidades, cabecera

API = "https://es.wikipedia.org/w/api.php"
UA = "ayudas-rstc/1.0"


def curl_json(url):
    time.sleep(1.4)
    out = subprocess.check_output(
        ["curl", "-sS", "-H", f"User-Agent: {UA}", url], timeout=120
    )
    return json.loads(out.decode())


def search_title(distrito, parent):
    queries = [
        f'"{distrito}" distrito {parent}',
        f"{distrito} distrito Cartago {parent}",
        f"{distrito} cantón {parent}",
    ]
    seen = []
    for q in queries:
        url = API + "?" + urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": q,
                "srlimit": 8,
                "format": "json",
            }
        )
        data = curl_json(url)
        for hit in data["query"]["search"]:
            t = hit["title"]
            sn = hit["snippet"].lower()
            if t in seen:
                continue
            seen.append(t)
            if "cantón de" in sn and parent.lower() not in sn:
                continue
            if distrito.lower() in t.lower() or distrito.lower() in sn:
                if "distrito" in sn or "cantón de" in sn or parent.lower() in sn:
                    return t
    return seen[0] if seen else None


def fetch_wt(title):
    url = API + "?" + urllib.parse.urlencode(
        {
            "action": "parse",
            "page": title,
            "prop": "wikitext",
            "format": "json",
        }
    )
    data = curl_json(url)
    if "parse" not in data:
        return None
    return data["parse"]["wikitext"]["*"]


def main():
    results = []
    for code, (parent, distritos) in CANTONS.items():
        for d in distritos:
            title = search_title(d, parent)
            wt = fetch_wt(title) if title else None
            locs, kind = parse_localidades(wt) if wt else ([], "no_page")
            note = None
            if kind == "no_section":
                note = f"no Localidades; cabecera: {cabecera(wt) or d}"
            elif kind == "empty":
                note = f"empty; cabecera: {cabecera(wt) or d}"
            elif kind == "solo_poblados":
                note = "solo poblados"
            elif kind == "no_page":
                note = "page not found"
            results.append(
                {
                    "distrito_key": f"{code}|{d}",
                    "wiki_title": title,
                    "localidades": locs,
                    "source": (
                        "https://es.wikipedia.org/wiki/"
                        + urllib.parse.quote(title.replace(" ", "_"))
                        if title
                        else None
                    ),
                    **({"note": note} if note else {}),
                }
            )
            print(f"{code}|{d}: {title} -> {len(locs)} {note or kind}")

    with open("/Volumes/EXTERNO/repos/ayudas-rstc/tmp_localidades_cartago.json", "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
