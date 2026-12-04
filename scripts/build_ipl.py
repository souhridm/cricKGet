"""Build per-season player stats and co-appearance edges for every IPL franchise.

Input:  data/raw/ipl/*.json, data/raw/people.csv (Cricsheet)
        data/nationality.csv (scripts/build_nationality.py, from Cricsheet internationals;
        Cricsheet has no Afghanistan matches, so Afghans fall back to Wikidata)
        Wikidata, matched on ESPNcricinfo player ID (P2697): birth date, full name, and country
        for players with no international caps. Cached in data/wikidata_cache.json.
        data/overrides.csv: hand fixes, columns cricsheet_name,dob,name,country (blank = keep, dob 'unknown' = drop).
Output: data/ipl.json, consumed by dashboard/template.html via scripts/render.py

Stats count only matches a player played FOR that franchise.
Season = calendar year of the match's first date (IPL 2020 was played Sep-Nov 2020).
"""
import csv, glob, json, os, sys, urllib.parse, urllib.request
from collections import defaultdict
from itertools import combinations

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# franchise -> (slug, Cricsheet team names, still playing)
FRANCHISES = {
    "Kolkata Knight Riders": ("kkr", ["Kolkata Knight Riders"], True),
    "Chennai Super Kings": ("csk", ["Chennai Super Kings"], True),
    "Mumbai Indians": ("mi", ["Mumbai Indians"], True),
    "Royal Challengers Bengaluru": ("rcb", ["Royal Challengers Bangalore", "Royal Challengers Bengaluru"], True),
    "Delhi Capitals": ("dc", ["Delhi Daredevils", "Delhi Capitals"], True),
    "Punjab Kings": ("pbks", ["Kings XI Punjab", "Punjab Kings"], True),
    "Rajasthan Royals": ("rr", ["Rajasthan Royals"], True),
    "Sunrisers Hyderabad": ("srh", ["Sunrisers Hyderabad"], True),
    "Gujarat Titans": ("gt", ["Gujarat Titans"], True),
    "Lucknow Super Giants": ("lsg", ["Lucknow Super Giants"], True),
    "Deccan Chargers": ("dec", ["Deccan Chargers"], False),
    "Pune Warriors": ("pwi", ["Pune Warriors"], False),
    "Kochi Tuskers Kerala": ("ktk", ["Kochi Tuskers Kerala"], False),
    "Rising Pune Supergiant": ("rps", ["Rising Pune Supergiants", "Rising Pune Supergiant"], False),
    "Gujarat Lions": ("gl", ["Gujarat Lions"], False),
}
ALIAS = {n: f for f, (_, names, _) in FRANCHISES.items() for n in names}

NOT_OUT_KINDS = {"retired hurt", "retired not out"}            # not an out for batting average
NON_BOWLER_KINDS = {"run out", "retired hurt", "retired not out", "retired out", "obstructing the field"}
# Wikidata citizenship -> cricket board (only used for uncapped players)
CRICKET_NATION = {"Barbados": "West Indies", "Jamaica": "West Indies", "Trinidad and Tobago": "West Indies",
                  "Guyana": "West Indies", "Antigua and Barbuda": "West Indies", "Saint Lucia": "West Indies",
                  "Grenada": "West Indies", "Saint Vincent and the Grenadines": "West Indies",
                  "Saint Kitts and Nevis": "West Indies", "Dominica": "West Indies",
                  "United Kingdom": "England", "Wales": "England"}


FULL_MEMBERS = {"India", "Australia", "England", "South Africa", "New Zealand", "West Indies", "Pakistan",
                "Sri Lanka", "Bangladesh", "Zimbabwe", "Afghanistan", "Ireland"}


def blank():
    return dict(m=0, inn=0, r=0, bf=0, out=0, f4=0, s6=0, hs=0, fifty=0, hund=0,
                bb=0, rc=0, w=0, dots=0, ct=0, st=0)


def wikidata(ci_ids, cache_path):
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    todo = sorted(set(ci_ids) - set(cache))
    for i in range(0, len(todo), 200):
        chunk = todo[i:i + 200]
        vals = " ".join(f'"{c}"' for c in chunk)
        # each label sits inside its own OPTIONAL; an unbound label variable cross-joins all of Wikidata
        q = ("SELECT ?ci ?dob ?label ?cit WHERE { VALUES ?ci { %s } ?p wdt:P2697 ?ci . "
             "OPTIONAL { ?p wdt:P569 ?dob } OPTIONAL { ?p rdfs:label ?label FILTER(lang(?label)='en') } "
             "OPTIONAL { ?p wdt:P27 ?c2 . ?c2 rdfs:label ?cit FILTER(lang(?cit)='en') } }") % vals
        req = urllib.request.Request("https://query.wikidata.org/sparql",
                                     data=urllib.parse.urlencode({"query": q}).encode(),
                                     headers={"Accept": "application/sparql-results+json",
                                              "User-Agent": "cricket-dash/0.1"})
        for c in chunk:
            cache[c] = {}
        for b in json.load(urllib.request.urlopen(req, timeout=180))["results"]["bindings"]:
            d = cache[b["ci"]["value"]]
            if "dob" in b: d.setdefault("dob", b["dob"]["value"][:10])
            if "label" in b: d["name"] = b["label"]["value"]
            if "cit" in b: d.setdefault("country", b["cit"]["value"])
        print(f"  wikidata {min(i + 200, len(todo))}/{len(todo)}", file=sys.stderr)
    json.dump(cache, open(cache_path, "w"), indent=0)
    return cache


def main():
    people = {r["identifier"]: r for r in csv.DictReader(open(f"{ROOT}/data/raw/people.csv"))}
    nat = {r["identifier"]: r["team"] for r in csv.DictReader(open(f"{ROOT}/data/nationality.csv"))}

    stats = defaultdict(lambda: defaultdict(lambda: defaultdict(blank)))  # fr -> player -> season -> stats
    pairs = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))   # fr -> (p,q) -> season -> n
    dates = defaultdict(lambda: defaultdict(list))
    n_matches = defaultdict(lambda: defaultdict(int))
    reg = {}                                                              # cricsheet name -> registry id

    for f in sorted(glob.glob(f"{ROOT}/data/raw/ipl/*.json")):
        m = json.load(open(f)); info = m["info"]; season = info["dates"][0][:4]
        for team in info["teams"]:
            fr = ALIAS[team]; S = stats[fr]
            n_matches[fr][season] += 1
            xi = info["players"][team]; squad = set(xi)
            for p in xi:
                reg[p] = info["registry"]["people"][p]
                S[p][season]["m"] += 1
                dates[fr][p].append(info["dates"][0])
            for p, q in combinations(sorted(xi), 2):
                pairs[fr][(p, q)][season] += 1
            bat_runs = defaultdict(int); batted = set()
            for inn in m.get("innings", []):
                if inn.get("super_over"):   # super overs are not part of a player's match stats
                    continue
                batting = inn["team"] == team
                for over in inn["overs"]:
                    for d in over["deliveries"]:
                        ex = d.get("extras", {})
                        if batting:
                            b = d["batter"]; s = S[b][season]; batted.add(b)
                            s["r"] += d["runs"]["batter"]; bat_runs[b] += d["runs"]["batter"]
                            if "wides" not in ex: s["bf"] += 1
                            if d["runs"]["batter"] == 4 and not d["runs"].get("non_boundary"): s["f4"] += 1
                            if d["runs"]["batter"] == 6: s["s6"] += 1
                            for w in d.get("wickets", []):
                                batted.add(w["player_out"])
                                if w["kind"] not in NOT_OUT_KINDS:
                                    S[w["player_out"]][season]["out"] += 1
                        else:
                            bw = d["bowler"]
                            if bw not in squad:
                                continue
                            s = S[bw][season]
                            legal = "wides" not in ex and "noballs" not in ex
                            if legal: s["bb"] += 1
                            s["rc"] += d["runs"]["batter"] + ex.get("wides", 0) + ex.get("noballs", 0)
                            if legal and d["runs"]["total"] == 0: s["dots"] += 1
                            for w in d.get("wickets", []):
                                if w["kind"] not in NON_BOWLER_KINDS: s["w"] += 1
                                for fl in w.get("fielders", []):
                                    fn = fl.get("name")
                                    if fn in squad and not fl.get("substitute"):
                                        S[fn][season]["st" if w["kind"] == "stumped" else "ct"] += 1
            for b in batted:
                s = S[b][season]; s["inn"] += 1; r = bat_runs[b]
                s["hs"] = max(s["hs"], r)
                if r >= 100: s["hund"] += 1
                elif r >= 50: s["fifty"] += 1

    ci = {p: people[i]["key_cricinfo"] for p, i in reg.items() if people.get(i, {}).get("key_cricinfo")}
    wd = wikidata(ci.values(), f"{ROOT}/data/wikidata_cache.json")
    over = {}
    if os.path.exists(f"{ROOT}/data/overrides.csv"):
        for r in csv.DictReader(open(f"{ROOT}/data/overrides.csv")):
            over[r["cricsheet_name"]] = {k: v for k, v in r.items() if k != "cricsheet_name" and v}

    meta = {}
    for p, pid in reg.items():
        w = wd.get(ci.get(p, ""), {})
        country, src = nat.get(pid), "international caps"
        wc = CRICKET_NATION.get(w.get("country"), w.get("country"))
        if country and country not in FULL_MEMBERS and wc:
            # associate caps often come after an IPL career elsewhere (Sohal for USA, Theron for USA)
            country, src = wc, "Wikidata (associate caps)"
        if not country:
            country, src = CRICKET_NATION.get(w.get("country"), w.get("country")), "Wikidata"
        if not country:  # uncapped with no Wikidata country: in every case checked, an Indian domestic player
            country, src = "India", "assumed (uncapped, no record)"
        m = dict(name=w.get("name", p), cricinfo=ci.get(p), dob=w.get("dob"), country=country,
                 capped=pid in nat, country_src=src)
        if p in over:
            m.update(over[p]); m["country_src"] = "manual" if "country" in over[p] else m["country_src"]
            if m["dob"] == "unknown":   # Wikidata date known to be wrong, true one not known
                m["dob"] = None
        meta[p] = m

    teams = []
    for fr, (slug, names, active) in FRANCHISES.items():
        S = stats[fr]
        players = [dict(id=p, **meta[p], dates=sorted(dates[fr][p]),
                        seasons={s: v for s, v in sorted(S[p].items()) if v["m"] > 0})
                   for p in sorted(S) if p in meta]
        edges = [dict(a=p, b=q, s=dict(sorted(v.items()))) for (p, q), v in pairs[fr].items()]
        mps = dict(sorted(n_matches[fr].items()))
        teams.append(dict(slug=slug, name=fr, names=names, active=active,
                          matches_per_season=mps, players=players, edges=edges))
        print(f"{slug:5} {fr:28} {min(mps)}-{max(mps)} {sum(mps.values()):4} matches "
              f"{len(players):4} players {len(edges):5} edges")

    out = dict(source="Cricsheet (cricsheet.org) ball-by-ball; birth dates from Wikidata", teams=teams)
    json.dump(out, open(f"{ROOT}/data/ipl.json", "w"), separators=(",", ":"))
    allp = {p for t in teams for p in (x["id"] for x in t["players"])}
    print(f"{len(allp)} distinct players; no birth date: {sorted(p for p in allp if not meta[p]['dob'])}")
    unc = sorted((p, meta[p]["country"]) for p in allp if not meta[p]["capped"] and meta[p]["country"] != "India"
                 and meta[p]["country_src"] not in ("manual", "assumed (uncapped, no record)"))
    print(f"uncapped and not marked India ({len(unc)}): {unc}")


if __name__ == "__main__":
    main()
