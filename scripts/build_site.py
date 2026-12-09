"""Build the website into site/: home page with search, data page, the dashboard as explore.html, assets and downloads.

Run after render.py. site/ is generated (gitignored); scripts/publish_site.sh pushes it to GitHub Pages.
Input:  site_src/ (pages, css, js, assets), dashboard/index.html, data/*
Output: site/index.html, data.html, explore.html, theme.css, site.css, site.js, assets/, data/ (downloads + search.json)
"""
import csv, datetime, json, os, shutil, zipfile
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = f"{ROOT}/site_src", f"{ROOT}/site"

# downloads, grouped; (file, one row is, description)
FILES = [
    ("Matches and players", [
        ("ipl.json", "a franchise", "Every player who played for each franchise with batting, bowling and fielding totals per season, and teammate links (matches played together, per season). The dashboard is drawn from this."),
        ("nationality.csv", "a player and a national side", "Internationals played for each side, from Cricsheet's T20I, ODI and Test records."),
        ("overrides.csv", "a player", "Hand fixes to birth dates, names and nationality where Wikidata was wrong."),
        ("wiki_roles.csv", "a player", "Batting hand, bowling style and listed role from Wikipedia infoboxes."),
    ]),
    ("Roles and squads", [
        ("roles.json", "a player, season and franchise", "Roles held that season, each with its score against the league."),
        ("xi_slots.csv", "a match, team and seat", "Who held each of the 14 slots in every XI (openers and phase bowlers have two seats, one row each), with the holder's score and whether the slot was filled, weak or blank."),
        ("team_seasons.csv", "a team and season", "Matches, wins, slots filled (coverage), role quality, top-three players and gaps."),
        ("completeness.json", "a team and season", "The same with a per-slot breakdown and the rules used."),
    ]),
    ("Auctions and moves", [
        ("auctions.csv", "an auction sale", "Player, buyer, winning bid and base price, and the price's rank within that auction."),
        ("squad_moves.csv", "a retention, trade or signing", "Retentions, trades (with the team traded from), replacement and other signings, with salary where listed."),
        ("acquisitions.csv", "a player, team and season", "How each player came to the team, his roles in his last earlier IPL season, whether they matched a gap, and what he played afterwards."),
        ("auction_gaps.csv", "a team, season and gap slot", "How short the team was in the slot before and after, and who held it next season, split by how they joined."),
    ]),
]


def size(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} kB"


def rows(path):
    if path.endswith(".csv"):
        with open(path) as fh: return sum(1 for _ in fh) - 1
    d = json.load(open(path))
    if isinstance(d, list): return len(d)
    return len(d.get("teams") or d.get("team_seasons") or [])


def search_index(ipl, ts):
    players, teams = {}, []
    wins = defaultdict(int)
    for r in ts: wins[r["team"]] += int(r["wins"])
    for t in ipl["teams"]:
        ys = sorted(t["matches_per_season"])
        names = {p["id"]: p["name"] for p in t["players"]}
        mates = defaultdict(lambda: defaultdict(int))
        for e in t["edges"]:
            g = sum(e["s"].values()); mates[e["a"]][e["b"]] += g; mates[e["b"]][e["a"]] += g
        tm = []
        for p in t["players"]:
            s = p["seasons"]; m = sum(v["m"] for v in s.values())
            if not m: continue
            tm.append((p["name"], m))
            q = players.setdefault(p["id"], dict(id=p["id"], name=p["name"], country=p.get("country") or "", dob=p.get("dob") or "",
                                                 teams=[], m=0, r=0, w=0, ct=0, _mates=defaultdict(int)))
            yrs = sorted(y for y, v in s.items() if v["m"])
            q["teams"].append(dict(t=t["slug"], y0=int(yrs[0]), y1=int(yrs[-1]), m=m))
            for k in ("r", "w", "ct"): q[k] += sum(v[k] for v in s.values())
            q["m"] += m
            for b, g in mates[p["id"]].items(): q["_mates"][names.get(b, b)] += g
        teams.append(dict(slug=t["slug"], name=t["name"], names=t["names"], active=t["active"], y0=int(ys[0]), y1=int(ys[-1]),
                          seasons=len(ys), m=sum(t["matches_per_season"].values()), n=len(tm), wins=wins[t["slug"]],
                          top=sorted(tm, key=lambda x: -x[1])[:8]))
    out = []
    for q in players.values():
        q["teams"].sort(key=lambda t: t["y0"])
        q["y0"], q["y1"] = min(t["y0"] for t in q["teams"]), max(t["y1"] for t in q["teams"])
        q["mates"] = sorted(q.pop("_mates").items(), key=lambda x: -x[1])[:8]
        out.append(q)
    return dict(players=sorted(out, key=lambda p: -p["m"]), teams=teams)


def main():
    if os.path.exists(OUT): shutil.rmtree(OUT)
    os.makedirs(f"{OUT}/data"); shutil.copytree(f"{SRC}/assets", f"{OUT}/assets", ignore=shutil.ignore_patterns("logo-original.*"))
    for f in ("theme.css", "site.css", "site.js"): shutil.copy(f"{SRC}/{f}", OUT)
    shutil.copy(f"{ROOT}/dashboard/index.html", f"{OUT}/explore.html")

    ipl = json.load(open(f"{ROOT}/data/ipl.json"))
    ts = list(csv.DictReader(open(f"{ROOT}/data/team_seasons.csv")))
    comp = json.load(open(f"{ROOT}/data/completeness.json"))
    idx = search_index(ipl, ts)
    json.dump(idx, open(f"{OUT}/data/search.json", "w"), separators=(",", ":"))

    # downloads + zip of them all
    zpath = f"{OUT}/data/cricket-data.zip"
    blocks = []
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for group, items in FILES:
            trs = []
            for name, unit, desc in items:
                src = f"{ROOT}/data/{name}"; shutil.copy(src, f"{OUT}/data/{name}"); z.write(src, name)
                trs.append(f'<tr><td><a href="data/{name}" download><code>{name}</code></a></td><td>{desc}</td>'
                           f'<td>{unit}</td><td class="n">{rows(src):,}</td><td class="n">{size(os.path.getsize(src))}</td></tr>')
            blocks.append(f'<h3>{group}</h3><div class="tbl"><table><thead><tr><th>File</th><th>What it holds</th><th>One row is</th>'
                          f'<th class="n">Rows</th><th class="n">Size</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>')

    dates = sorted(d for t in ipl["teams"] for p in t["players"] for d in p.get("dates", []))
    years = sorted({y for t in ipl["teams"] for y in t["matches_per_season"]})
    n_moves = rows(f"{ROOT}/data/squad_moves.csv")
    vals = {
        "N_PLAYERS": f"{len(idx['players']):,}", "N_TEAMS": str(len(idx["teams"])), "Y0": years[0], "Y1": years[-1],
        "N_MATCHES": f"{sum(sum(t['matches_per_season'].values()) for t in ipl['teams']) // 2:,}",
        "N_SLOTS": str(comp["n_slots"]), "N_TEAMSEASONS": str(len(comp["team_seasons"])),
        "N_SALES": f"{rows(f'{ROOT}/data/auctions.csv'):,}", "N_MOVES": f"{n_moves:,}",
        "LAST_MATCH": datetime.date.fromisoformat(dates[-1]).strftime("%-d %B %Y") if dates else years[-1],
        "REPL": f"{comp['rules']['replacement']:+.2f} SD".replace("-", "minus "),
        "ZIP_SIZE": size(os.path.getsize(zpath)), "FILES": "".join(blocks),
        "BUILT": datetime.date.today().strftime("%-d %B %Y"),
    }
    import hashlib
    ver = {f: hashlib.sha1(open(f"{SRC}/{f}", "rb").read()).hexdigest()[:8] for f in ("theme.css", "site.css", "site.js")}
    for page in ("index.html", "data.html"):
        h = open(f"{SRC}/{page}").read()
        for f, v in ver.items(): h = h.replace(f'"{f}"', f'"{f}?v={v}"')   # browsers refetch when the file changes
        for k, v in vals.items(): h = h.replace("{{" + k + "}}", str(v))
        assert "{{" not in h, f"unfilled placeholder in {page}"
        assert "—" not in h and "–" not in h, f"em or en dash in {page}"
        open(f"{OUT}/{page}", "w").write(h)
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
    print(f"site/ built: {len(idx['players'])} players, {len(idx['teams'])} teams, {size(total)} total")


if __name__ == "__main__":
    main()
