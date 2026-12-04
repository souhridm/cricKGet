"""Did auctions (and retentions, trades and other signings) fill the gaps? Links each player a team acquired or kept
for season Y to that team's gaps from season Y-1, then splits how each gap slot was held in season Y by how the holder
came to the team.

How a player came to the team for season Y (first match wins):
  auction      sold at the auction before Y (data/auctions.csv)
  trade        traded in before Y (data/squad_moves.csv)
  replacement  signed to replace an injured or unavailable player during Y
  signing      other direct signing listed on the page
  retained     on the team's published retention list
  kept         not on any list, but played for the same team in Y-1 (contract carried over; inferred from Cricsheet)
  other        played for the team in Y with no record above and not in Y-1 (earlier contract, or missing record)

For an auction before season Y:
  gap        a slot the team was short in (weak or blank) in at least GAP_SHORT of season Y-1's slot-matches
  buy roles  the roles a bought player held in his most recent IPL season before Y (any franchise, however
             long ago; prior_season says which), with that season's score. Scored on earlier seasons only, so nothing a buy did
             in Y leaks into how he is described at the auction.
  targets    a buy "targets" a gap when one of his earlier roles is a slot the team was short in.
  outcome    in season Y: matches played for the buyer, share of the team's matches where he held each slot, and
             how short the team was in each of last season's gap slots afterwards.
New franchises (no season Y-1) have no gaps. Mega auctions (2011, 2014, 2018, 2022, 2025) are flagged: squads were
mostly rebuilt, so last season's gaps say less about what the team needed.

Input:  data/auctions.csv, data/squad_moves.csv, data/roles.json, data/xi_slots.csv, data/completeness.json
Output: data/acquisitions.csv   one row per player a team acquired or kept for a season (column how)
        data/auction_gaps.csv   one row per team, season and gap slot
        data/auctions.json      both, for the dashboard
"""
import csv, json, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAP_SHORT = 0.25
LOOKBACK = 20   # use the most recent IPL season however old; prior_season records which
MEGA = {2011, 2014, 2018, 2022, 2025}
HOW = ["auction", "trade", "replacement", "signing", "retained", "kept", "other"]


def main():
    comp = json.load(open(f"{ROOT}/data/completeness.json"))
    slug_of = {t["franchise"]: t["team"] for t in comp["team_seasons"]}
    roles = json.load(open(f"{ROOT}/data/roles.json"))
    # player -> season -> merged roles across franchises (best z per role)
    hist = defaultdict(lambda: defaultdict(dict))
    for r in roles:
        for k, v in r["elig"].items():
            cur = hist[r["id"]][int(r["season"])].get(k)
            if cur is None or v["z"] > cur: hist[r["id"]][int(r["season"])][k] = v["z"]
        if r["keeper"]: hist[r["id"]][int(r["season"])].setdefault("Wicketkeeper", r.get("best_bat_z") or 0.0)
        if r["bowls"] and r.get("best_bat_z") is not None:
            hist[r["id"]][int(r["season"])].setdefault("Sixth bowler", r["best_bat_z"])
    played = {(r["fr"], int(r["season"]), r["id"]): r["m"] for r in roles}

    # short rate per team-season-slot, and who held each slot in each team-match
    n_match = defaultdict(set); short = defaultdict(int); slots_n = defaultdict(int); held = defaultdict(int)
    for s in csv.DictReader(open(f"{ROOT}/data/xi_slots.csv")):
        k = (s["fr"], int(s["season"]))
        n_match[k].add(s["match"]); slots_n[k + (s["slot"],)] += 1
        if s["status"] != "filled": short[k + (s["slot"],)] += 1
        elif s["player"]: held[k + (s["slot"], s["player"])] += 1
    rate = lambda fr, y, slot: short[(fr, y, slot)] / slots_n[(fr, y, slot)] if slots_n[(fr, y, slot)] else None

    # every way a player joined or stayed, best-documented first
    acq = {}
    def add(fr, y, pid, name, how, **kw):
        key = (fr, y, pid or "name:" + name)
        if key not in acq or HOW.index(how) < HOW.index(acq[key]["how"]):
            acq[key] = dict(franchise=fr, season=y, player_id=pid, player=name, how=how, **kw)
    for b in csv.DictReader(open(f"{ROOT}/data/auctions.csv")):
        add(b["franchise"], int(b["season"]), b["player_id"], b["player"], "auction",
            amount_lakh=float(b["amount_lakh"]), price_pct=float(b["price_pct"]), from_franchise="")
    for m in csv.DictReader(open(f"{ROOT}/data/squad_moves.csv")):
        add(m["franchise"], int(m["season"]), m["player_id"], m["player"], m["type"],
            amount_lakh=float(m["amount_lakh"]) if m["amount_lakh"] else "", price_pct="", from_franchise=m["from_franchise"])
    name_of = {r["id"]: r["name"] for r in roles}
    for (fr, y, pid), m in sorted(played.items()):
        if (fr, y, pid) in acq: continue
        how = "kept" if (fr, y - 1, pid) in played else "other"
        add(fr, y, pid, name_of.get(pid, pid), how, amount_lakh="", price_pct="", from_franchise="")
    buys = list(acq.values())
    by_team = defaultdict(list)
    for b in buys:
        if b["franchise"] in slug_of: by_team[(b["franchise"], int(b["season"]))].append(b)
    out_buys, out_gaps = [], []
    for (fr, y), bl in sorted(by_team.items(), key=lambda x: (x[0][1], x[0][0])):
        prev_exists = bool(n_match.get((fr, y - 1)))
        gaps = {s: rate(fr, y - 1, s) for s in comp["slots"]} if prev_exists else {}
        gaps = {s: v for s, v in gaps.items() if v is not None and v >= GAP_SHORT}
        nY = len(n_match.get((fr, y), ()))
        for b in bl:
            pid = b["player_id"]
            prior_season, prior = None, {}
            for yy in range(y - 1, y - 1 - LOOKBACK, -1):
                if pid and hist[pid].get(yy):
                    prior_season, prior = yy, hist[pid][yy]; break
            tg = sorted(s for s in prior if s in gaps)
            m_y = played.get((fr, y, pid), 0) if pid else 0
            heldY = {s: held[(fr, y, s, pid)] / nY for s in comp["slots"] if nY and held[(fr, y, s, pid)]} if pid else {}
            out_buys.append(dict(season=y, team=slug_of[fr], franchise=fr, player=b["player"], player_id=pid, how=b["how"],
                                 from_franchise=b["from_franchise"], amount_lakh=b["amount_lakh"], price_pct=b["price_pct"], mega=y in MEGA,
                                 prior_season=prior_season or "", prior_roles=";".join(f"{k}:{v:+.2f}" for k, v in sorted(prior.items())),
                                 prior_best=round(max(prior.values()), 3) if prior else "",
                                 targets=";".join(tg), matches_after=m_y,
                                 held_after=";".join(f"{k}:{v:.2f}" for k, v in sorted(heldY.items(), key=lambda x: -x[1]))))
        mine = out_buys[-len(bl):]
        for s, before in gaps.items():
            after = rate(fr, y, s)
            # share of the team's season-Y slot-matches (both seats where there are two) held, by how the holder came
            seats = slots_n[(fr, y, s)] / nY if nY else 1        # 2 for Opener, phase bowlers; 1 otherwise
            share = {h_: 0.0 for h_ in HOW}
            for ob in mine:
                if ob["player_id"] and nY:
                    share[ob["how"]] += held[(fr, y, s, ob["player_id"])] / (nY * seats)
            auc = [ob for ob in mine if ob["how"] == "auction"]
            out_gaps.append(dict(season=y, team=slug_of[fr], franchise=fr, slot=s, short_before=round(before, 3),
                                 short_after=round(after, 3) if after is not None else "", mega=y in MEGA,
                                 targeted_by=";".join(ob["player"] for ob in auc if s in ob["targets"].split(";")),
                                 traded_for=";".join(ob["player"] for ob in mine if ob["how"] == "trade" and s in ob["targets"].split(";")),
                                 filled_by_buys=round(share["auction"], 3),
                                 **{f"held_{h_}": round(v, 3) for h_, v in share.items()},
                                 holders=";".join(f"{ob['player']}|{ob['how']}|{held[(fr, y, s, ob['player_id'])] / (nY * seats):.2f}"
                                                  for ob in sorted(mine, key=lambda o: -held[(fr, y, s, o["player_id"])])
                                                  if ob["player_id"] and nY and held[(fr, y, s, ob["player_id"])]),
                                 buy_fillers=";".join(ob["player"] for ob in auc if s in ob["held_after"])))

    for path, rows in (("acquisitions.csv", out_buys), ("auction_gaps.csv", out_gaps)):
        with open(f"{ROOT}/data/{path}", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    json.dump(dict(gap_short=GAP_SHORT, lookback=LOOKBACK, mega=sorted(MEGA), how=HOW, buys=out_buys, gaps=out_gaps),
              open(f"{ROOT}/data/auctions.json", "w"), separators=(",", ":"))
    from collections import Counter
    print(Counter(b["how"] for b in out_buys))
    print(f"{len(out_buys)} players, {len(out_gaps)} team-season gaps -> data/acquisitions.csv, auction_gaps.csv, auctions.json")


if __name__ == "__main__":
    main()
