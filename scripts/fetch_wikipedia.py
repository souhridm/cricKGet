"""Bowling style, batting hand and listed role from each player's English Wikipedia infobox.

Cricsheet has no bowling style or keeper flag, so these come from Wikipedia.
Players are matched ESPNcricinfo ID -> Wikidata (P2697) -> enwiki sitelink.
Input:  data/ipl.json (for the ESPNcricinfo IDs)
Output: data/wiki_roles.csv  cricinfo,title,batting,bowling,role,bowl_type
        bowl_type is pace / spin / none / unknown, parsed from the bowling field.
Polite: 50 pages per request, a pause between requests, backoff on rate limiting. Raw infobox text is
cached in data/raw/wiki_infobox.json so reruns do not refetch.
"""
import csv, json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "cricket-dash/0.1 (personal research script)"
CACHE = f"{ROOT}/data/raw/wiki_infobox.json"


def get_json(url, data=None, tries=6):
    for i in range(tries):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            body = urllib.request.urlopen(req, timeout=120).read()
            return json.loads(body)
        except Exception as e:  # rate limiting returns HTML or 429
            wait = 10 * (i + 1)
            print(f"  retry in {wait}s ({type(e).__name__})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("gave up on " + url[:80])


def sitelinks(ci_ids):
    out = {}
    ids = sorted(ci_ids)
    for i in range(0, len(ids), 200):
        vals = " ".join(f'"{c}"' for c in ids[i:i + 200])
        q = ("SELECT ?ci ?title WHERE { VALUES ?ci { %s } ?p wdt:P2697 ?ci . "
             "?a schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title }") % vals
        d = get_json("https://query.wikidata.org/sparql",
                     urllib.parse.urlencode({"query": q, "format": "json"}).encode())
        for b in d["results"]["bindings"]:
            out[b["ci"]["value"]] = b["title"]["value"]
    return out


def infobox_fields(text):
    m = re.search(r"\{\{\s*Infobox cricketer", text, re.I)
    if not m:
        return {}
    chunk = text[m.start():m.start() + 20000]
    f = {}
    for key in ("batting", "bowling", "role"):
        mm = re.search(r"^[ \t]*\|[ \t]*" + key + r"[ \t]*=[ \t]*(.*)$", chunk, re.M | re.I)  # never cross a line
        if mm:
            f[key] = clean(mm.group(1))
    return f


def clean(s):
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)       # [[a|b]] -> b
    s = re.sub(r"\{\{(?:nowrap|small|abbr)\|([^}|]*)[^}]*\}\}", r"\1", s, flags=re.I)
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    s = re.sub(r"<br\s*/?>", "; ", s)
    s = re.sub(r"'{2,}", "", s)
    return re.sub(r"\s+", " ", s).strip(" ;,")


SPIN = re.compile(r"off.?break|off.?spin|leg.?break|leg.?spin|googly|orthodox|chinaman|wrist|slow left|left.arm unorthodox", re.I)
PACE = re.compile(r"fast|medium|seam|swing", re.I)


def bowl_type(b):
    if not b:
        return "unknown"
    if re.search(r"^\s*(none|-|–|n/?a)\s*$", b, re.I):
        return "none"
    sp, pc = bool(SPIN.search(b)), bool(PACE.search(b))
    if sp and not pc: return "spin"
    if pc and not sp: return "pace"
    if sp and pc:      # e.g. "Right-arm medium, off break": first-named style is the main one
        return "spin" if SPIN.search(b).start() < PACE.search(b).start() else "pace"
    return "unknown"


def main():
    d = json.load(open(f"{ROOT}/data/ipl.json"))
    ci = {p["cricinfo"] for t in d["teams"] for p in t["players"] if p["cricinfo"]}
    links = sitelinks(ci)
    print(f"{len(ci)} players, {len(links)} with an English Wikipedia page", file=sys.stderr)
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = sorted({t for t in links.values() if t not in cache})
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        q = urllib.parse.urlencode({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                                    "redirects": 1, "format": "json", "formatversion": 2, "maxlag": 5,
                                    "titles": "|".join(batch)})
        r = get_json("https://en.wikipedia.org/w/api.php?" + q)
        norm = {x["to"]: x["from"] for x in r["query"].get("normalized", []) + r["query"].get("redirects", [])}
        for pg in r["query"]["pages"]:
            title = pg["title"]
            while title in norm: title = norm[title]
            text = pg.get("revisions", [{}])[0].get("slots", {}).get("main", {}).get("content", "")
            cache[title] = infobox_fields(text)
        for t in batch: cache.setdefault(t, {})
        json.dump(cache, open(CACHE, "w"))
        print(f"  wikipedia {min(i + 50, len(todo))}/{len(todo)}", file=sys.stderr)
        time.sleep(3)
    manual = {}   # cricsheet_name -> bowl_type, for players Wikipedia leaves blank
    mp = f"{ROOT}/data/bowl_type_overrides.csv"
    if os.path.exists(mp):
        manual = {r["cricsheet_name"]: r["bowl_type"] for r in csv.DictReader(open(mp))}
    by_ci = {p["cricinfo"]: p["id"] for t in d["teams"] for p in t["players"] if p["cricinfo"]}
    with open(f"{ROOT}/data/wiki_roles.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["cricinfo", "title", "batting", "bowling", "role", "bowl_type"])
        for c in sorted(ci):
            t = links.get(c); f = cache.get(t, {}) if t else {}
            w.writerow([c, t or "", f.get("batting", ""), f.get("bowling", ""), f.get("role", ""), manual.get(by_ci[c]) or bowl_type(f.get("bowling"))])
    print("-> data/wiki_roles.csv", file=sys.stderr)


if __name__ == "__main__":
    main()
