"""Retentions, trades, replacement and other signings per season from the saved Wikipedia pages.

Reads every table under a section heading about retention, trades/transfers, replacement signings or signings.
Layouts differ by year:
  - a table with a Team column, or one table per team with the team named just before it (caption, heading or an
    enclosing table's header cell);
  - trades as Player / From / To columns ("Moving from", "Moving to"), or 2009-2013 style "To <team> <player>" cells;
  - replacement signings as Player / Replaced / Team.
Players are linked as in parse_auctions.py. Salaries are parsed where the table gives one (in lakh rupees).

Season Y means the moves made before season Y, as on the "List of Y ... personnel changes" page.
Output: data/squad_moves.csv  season, franchise, player, player_id, type, from_franchise, amount_lakh, replaced
"""
import csv, os, re, sys
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_ipl import ALIAS  # noqa: E402
from parse_auctions import ROOT, SHORT, grid, amount, norm, make_linker, USD_INR  # noqa: E402

SECTION = [("retained", r"retain|retention|re-sign"), ("trade", r"trade|transfer|trading"),
           ("replacement", r"replace"), ("signing", r"signing")]
SKIP_HEAD = r"polic|summary|released|support|staff|withdraw|unsold|sold|auction$"


def team_of(text):
    """Strict franchise match: the text names a franchise in full (or a short code)."""
    t = re.sub(r"\[.*?\]", "", text).strip()
    if not t or len(t) > 60:
        return None
    if t in SHORT: t = SHORT[t]
    nt = norm(t)
    best = None
    for name, fr in ALIAS.items():
        if norm(name) and norm(name) in nt and (best is None or len(norm(name)) > best[0]):
            best = (len(norm(name)), fr)
    return best[1] if best else None


def team_before(table):
    if table.caption and team_of(table.caption.get_text(" ", strip=True)):
        return team_of(table.caption.get_text(" ", strip=True))
    for i, s in enumerate(table.find_all_previous(string=True)):
        if i > 40: break
        fr = team_of(str(s))
        if fr: return fr
    return None


def section_type(table):
    if table.caption:                    # a caption ("Traded players") beats the section heading
        cap = table.caption.get_text(" ", strip=True).lower()
        for kind, pat in SECTION:
            if re.search(pat, cap): return kind
        if re.search(r"retire|release|withdraw", cap): return None
    h = table.find_previous(["h2", "h3", "h4"])
    txt = h.get_text(" ", strip=True).lower() if h else ""
    if re.search(SKIP_HEAD, txt) and not re.search(r"retain|trade|transfer|replace|signing", txt):
        return None
    if re.search(r"polic", txt):
        return None
    for kind, pat in SECTION:
        if re.search(pat, txt): return kind
    return None


def main():
    link = make_linker()
    out = []
    for y in range(2009, 2027):
        path = f"{ROOT}/data/raw/wiki_auction/{y}.html"
        if not os.path.exists(path): continue
        soup = BeautifulSoup(open(path).read(), "lxml")
        for t in soup.find_all("table"):
            if t.find("table"):                 # only leaf tables; outer layout tables hold the real ones
                continue
            kind = section_type(t)
            if not kind: continue
            trs = grid(t)
            if len(trs) < 2: continue
            heads = [c.get_text(" ", strip=True) for c in trs[0]]
            low = [h.lower() for h in heads]
            col = lambda pat: next((i for i, h in enumerate(low) if re.search(pat, h)), None)
            ci_name = col(r"^(player|name)s?$")
            ci_team = col(r"^(team|franchise|to|moving to|new team)$") if kind != "trade" else col(r"^(to|moving to|new team)$")
            ci_from = col(r"^(from|moving from|old team|previous team)$")
            ci_sal = col(r"salary after|^salary|price|fee|amount")
            ci_repl = col(r"^replac")
            default_team = None if ci_team is not None else team_before(t)
            rows = trs[1:]
            if ci_name is None:
                # 2009-2013 trades: each cell "To <team> <player>"; the header row is a trade too
                if kind == "trade":
                    for tr in trs:
                        sides = []
                        for c in dict.fromkeys(tr):
                            txt = c.get_text(" ", strip=True)
                            m = re.match(r"to\s+(.*)", txt, re.I)
                            if not m: continue
                            fr = None
                            for name, f in sorted(ALIAS.items(), key=lambda x: -len(x[0])):
                                if m.group(1).lower().startswith(name.lower()):
                                    fr, rest = f, m.group(1)[len(name):].strip(); break
                            if fr:
                                players = [a for a in c.find_all("a", title=True) if not team_of(a.get_text())]
                                sides.append((fr, players or [None], rest))
                        for i, (fr, players, rest) in enumerate(sides):
                            other = sides[1 - i][0] if len(sides) == 2 else ""
                            for a in players:
                                title, pname, pid = link(a) if a is not None else link(None, rest)
                                if pname and not re.search(r"cash|pick|considerat", pname, re.I):
                                    out.append(dict(season=y, franchise=fr, player=pname, player_id=pid, type="trade",
                                                    from_franchise=other, amount_lakh="", replaced=""))
                continue
            cur_team = default_team
            for tr in rows:
                uniq = list(dict.fromkeys(tr))
                if len(uniq) == 1:              # a full-width row naming the team groups the rows below it
                    cur_team = team_of(uniq[0].get_text(" ", strip=True)) or cur_team
                    continue
                get = lambda i: tr[i].get_text(" ", strip=True) if i is not None and i < len(tr) else ""
                fr = team_of(get(ci_team)) if ci_team is not None else cur_team
                if not fr: continue
                title, pname, pid = link(tr[ci_name])
                if not pname or team_of(pname) or norm(pname) in ("total", ""): continue
                amt = ""
                if ci_sal is not None:
                    a, cur = amount(get(ci_sal), heads[ci_sal])
                    if a is not None:
                        if cur == "USD" and y in USD_INR: a = a / 1e5 * USD_INR[y]
                        amt = round(a, 1)
                frm = team_of(get(ci_from)) if ci_from is not None else ""
                out.append(dict(season=y, franchise=fr, player=pname, player_id=pid, type=kind,
                                from_franchise=frm or "", amount_lakh=amt,
                                replaced=re.sub(r"\s*[\[(].*$", "", get(ci_repl)) if ci_repl is not None else ""))
    seen, dedup = set(), []
    for r in out:
        k = (r["season"], r["franchise"], r["player"], r["type"])
        if k not in seen: seen.add(k); dedup.append(r)
    with open(f"{ROOT}/data/squad_moves.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(dedup[0])); w.writeheader(); w.writerows(dedup)
    from collections import Counter
    c = Counter((r["season"], r["type"]) for r in dedup)
    for y in range(2009, 2027):
        print(y, {k: c[(y, k)] for k, _ in SECTION if c[(y, k)]},
              f"linked {sum(1 for r in dedup if r['season'] == y and r['player_id'])}/{sum(1 for r in dedup if r['season'] == y)}")
    print(f"total {len(dedup)} -> data/squad_moves.csv")


if __name__ == "__main__":
    main()
