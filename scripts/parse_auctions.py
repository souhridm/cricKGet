"""Auction buys per season from the saved Wikipedia pages (scripts/fetch_auctions.py).

Every year's "Sold players" table names the player, the buying team for that season, the winning bid and the base
price, under different column names. Columns are found by name; rows without a buyer or price (unsold) are dropped.
Players are linked by their Wikipedia page link -> data/wiki_roles.csv title -> ESPNcricinfo ID -> Cricsheet name,
with a name match as fallback.

Prices: 2009-2013 auctions were in US dollars, converted at that year's average rupee rate (approximate, below);
later years are in rupees. amount_lakh is in lakh rupees (1 crore = 100 lakh). price_pct is the price's percentile
among that year's sales, which compares across years without any exchange rate.

Output: data/auctions.csv
"""
import csv, json, os, re, sys
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_ipl import ALIAS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USD_INR = {2009: 48.4, 2010: 45.7, 2011: 46.7, 2012: 53.4, 2013: 58.6}   # approximate yearly averages
SHORT = {"CSK": "Chennai Super Kings", "MI": "Mumbai Indians", "KKR": "Kolkata Knight Riders", "RR": "Rajasthan Royals",
         "RCB": "Royal Challengers Bengaluru", "DC": "Delhi Capitals", "DD": "Delhi Daredevils", "KXIP": "Kings XI Punjab",
         "PBKS": "Punjab Kings", "SRH": "Sunrisers Hyderabad", "GT": "Gujarat Titans", "LSG": "Lucknow Super Giants"}


def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())


def franchise(cell, year):
    t = re.sub(r"\[.*?\]", "", cell).strip()
    if not t or t.lower() in ("unsold", "-", "—", "– n/a", "— n/a", "n/a"):
        return None
    if t in SHORT: t = SHORT[t]
    for name, fr in ALIAS.items():
        if norm(name) in norm(t) or norm(t) == norm(name):
            return fr
    for name, fr in ALIAS.items():   # "Bangalore", "Delhi", "Punjab", "Hyderabad"
        if norm(t) and norm(t) in norm(name) and len(norm(t)) >= 5:
            return fr
    return None


def amount(cell, header):
    c = re.sub(r"\(.*?\)", "", cell).replace(",", "")   # drop "(US$210,000)" conversions after a rupee price
    m = re.search(r"(\d+(?:\.\d+)?)", c)
    if not m:
        return None, None
    v = float(m.group(1))
    if "$" in c or "us$" in header.lower() or "usd" in header.lower():
        return v, "USD"
    if "crore" in c.lower():
        return v * 100, "INR"
    if "lakh" in c.lower() or "lakh" in header.lower() or "lac" in header.lower():
        return v, "INR"
    return v, "INR?"


def grid(table):
    """Rows of a wikitable as lists of cells, with rowspan/colspan expanded so columns line up."""
    out, carry = [], {}          # carry: column -> (cell, rows left)
    for tr in table.find_all("tr"):
        row, ci = [], 0
        cells = tr.find_all(["td", "th"], recursive=False)
        it = iter(cells)
        while True:
            while ci in carry:
                cell, left = carry[ci]
                row.append(cell)
                if left <= 1: del carry[ci]
                else: carry[ci] = (cell, left - 1)
                ci += 1
            c = next(it, None)
            if c is None: break
            span = int(re.sub(r"\D", "", c.get("colspan", "1")) or 1)
            rs = int(re.sub(r"\D", "", c.get("rowspan", "1")) or 1)
            for _ in range(span):
                row.append(c)
                if rs > 1: carry[ci] = (c, rs - 1)
                ci += 1
        out.append(row)
    return out


def link_titles():
    """Every player link title in the sold tables, for redirect resolution."""
    titles = set()
    for y in range(2009, 2027):
        path = f"{ROOT}/data/raw/wiki_auction/{y}.html"
        if os.path.exists(path):
            for a in BeautifulSoup(open(path).read(), "lxml").select("table a[title]"):
                titles.add(a["title"])
    return titles


def resolve_redirects():
    import time, urllib.parse, urllib.request
    rp = f"{ROOT}/data/raw/wiki_redirects.json"
    done = json.load(open(rp)) if os.path.exists(rp) else {}
    known = {r["title"] for r in csv.DictReader(open(f"{ROOT}/data/wiki_roles.csv"))}
    teams_etc = set(ALIAS) | {"India", "Australia", "England", "South Africa", "New Zealand", "Sri Lanka", "Pakistan",
                               "West Indies", "Bangladesh", "Afghanistan", "Zimbabwe", "Ireland"}
    todo = sorted(t for t in link_titles() if t not in done and t not in known and t not in teams_etc
                  and not t.startswith(("Template", "Help", "Wikipedia", "Indian Premier", "List of")))
    for i in range(0, len(todo), 50):
        q = urllib.parse.urlencode({"action": "query", "titles": "|".join(todo[i:i + 50]), "redirects": 1,
                                    "format": "json", "formatversion": 2, "maxlag": 5})
        req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q,
                                     headers={"User-Agent": "cricket-dash/0.1 (personal research script)"})
        for k in range(6):
            try:
                d = json.loads(urllib.request.urlopen(req, timeout=120).read())["query"]; break
            except Exception as e:
                print(f"  retry in {30 * (k + 1)}s ({e})", file=sys.stderr); time.sleep(30 * (k + 1))
        else:
            raise RuntimeError("Wikipedia kept refusing; rerun later")
        m = {x["from"]: x["to"] for x in d.get("normalized", [])}
        r = {x["from"]: x["to"] for x in d.get("redirects", [])}
        for t in todo[i:i + 50]:
            n = m.get(t, t); done[t] = r.get(n, n)
        json.dump(done, open(rp, "w"))
        print(f"  redirects {min(i + 50, len(todo))}/{len(todo)}", file=sys.stderr)
        time.sleep(6)


def make_linker():
    """cell -> (wiki title, player name, Cricsheet id or ''), via Wikipedia link -> ESPNcricinfo ID, then name."""
    wiki = list(csv.DictReader(open(f"{ROOT}/data/wiki_roles.csv")))
    title_ci = {r["title"]: r["cricinfo"] for r in wiki if r["title"]}
    ipl = json.load(open(f"{ROOT}/data/ipl.json"))
    ci_id = {p["cricinfo"]: p["id"] for t in ipl["teams"] for p in t["players"] if p["cricinfo"]}
    name_id = {}
    for t in ipl["teams"]:
        for p in t["players"]:
            name_id.setdefault(norm(p["name"]), p["id"])
    rp = f"{ROOT}/data/raw/wiki_redirects.json"     # link title -> canonical page title (--resolve)
    redirects = json.load(open(rp)) if os.path.exists(rp) else {}

    def link(cell, text=None):
        a = cell.find("a", title=True) if cell is not None else None
        title = a.get("title", "") if a else ""
        title = redirects.get(title, title)
        raw = text if text is not None else (cell.get_text(" ", strip=True) if cell is not None else "")
        pname = re.sub(r"\s*[\[(†*].*$", "", raw).strip()
        return title, pname, ci_id.get(title_ci.get(title, ""), "") or name_id.get(norm(pname), "")
    return link


def main():
    if "--resolve" in sys.argv:
        resolve_redirects()
    link = make_linker()
    out, report = [], []
    for y in range(2009, 2027):
        path = f"{ROOT}/data/raw/wiki_auction/{y}.html"
        if not os.path.exists(path):
            continue
        soup = BeautifulSoup(open(path).read(), "lxml")
        rows_y = []
        for t in soup.find_all("table"):
            trs = grid(t)
            if len(trs) < 2: continue
            heads = [th.get_text(" ", strip=True) for th in trs[0]]
            low = [h.lower() for h in heads]
            heading = t.find_previous(["h2", "h3"])
            htxt = heading.get_text(" ", strip=True).lower() if heading else ""
            if "sold" not in htxt and "auction" not in htxt:
                continue
            col = lambda pat: next((i for i, h in enumerate(low) if re.search(pat, h)), None)
            ci_name = col(r"^(player|name)$")
            ci_price = col(r"winning bid|auctioned price|sold price|^price")
            ci_base = col(r"base price|reserve price")
            ci_team = col(rf"ipl {y} team|{y} ipl team") or col(r"^(team|franchise)$")
            if None in (ci_name, ci_price, ci_team):
                continue
            for tr in trs[1:]:
                cells = tr
                if len(set(map(id, cells))) < len(heads) - 2:      # set divider or footnote row
                    continue
                get = lambda i: cells[i].get_text(" ", strip=True) if i is not None and i < len(cells) else ""
                fr = franchise(get(ci_team), y)
                amt, cur = amount(get(ci_price), heads[ci_price])
                if not fr or amt is None:
                    continue
                base, _ = amount(get(ci_base), heads[ci_base] if ci_base is not None else "")
                title, pname, pid = link(cells[ci_name])
                if cur == "USD":
                    amt, base = amt / 1e5 * USD_INR[y], (base / 1e5 * USD_INR[y]) if base else None
                rows_y.append(dict(season=y, franchise=fr, player=pname, wiki_title=title, player_id=pid,
                                   amount_lakh=round(amt, 1), base_lakh=round(base, 1) if base else "",
                                   currency="USD" if y in USD_INR and cur == "USD" else "INR"))
        # one sale per player per year (some pages repeat a player across set tables)
        seen, dedup = set(), []
        for r in rows_y:
            k = (r["player"], r["franchise"])
            if k not in seen: seen.add(k); dedup.append(r)
        prices = sorted(r["amount_lakh"] for r in dedup)
        for r in dedup:
            r["price_pct"] = round(sum(p <= r["amount_lakh"] for p in prices) / len(prices), 3)
        out += dedup
        report.append((y, len(dedup), sum(1 for r in dedup if r["player_id"])))
    with open(f"{ROOT}/data/auctions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    for y, n, m in report:
        print(f"{y}: {n:4} sold, {m:4} matched to a Cricsheet player")
    print(f"total {len(out)} -> data/auctions.csv")


if __name__ == "__main__":
    main()
