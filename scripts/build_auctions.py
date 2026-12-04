"""Did auctions fill the gaps? Links each buy to the buying team's gaps from the season before.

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

Input:  data/auctions.csv, data/roles.json, data/xi_slots.csv, data/completeness.json
Output: data/auction_buys.csv   one row per buy
        data/auction_gaps.csv   one row per team, season and gap slot
        data/auctions.json      both, for the dashboard
"""
import csv, json, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAP_SHORT = 0.25
LOOKBACK = 20   # use the most recent IPL season however old; prior_season records which
MEGA = {2011, 2014, 2018, 2022, 2025}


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

    buys = list(csv.DictReader(open(f"{ROOT}/data/auctions.csv")))
    by_team = defaultdict(list)
    for b in buys: by_team[(b["franchise"], int(b["season"]))].append(b)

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
            out_buys.append(dict(season=y, team=slug_of[fr], franchise=fr, player=b["player"], player_id=pid,
                                 amount_lakh=float(b["amount_lakh"]), price_pct=float(b["price_pct"]), mega=y in MEGA,
                                 prior_season=prior_season or "", prior_roles=";".join(f"{k}:{v:+.2f}" for k, v in sorted(prior.items())),
                                 prior_best=round(max(prior.values()), 3) if prior else "",
                                 targets=";".join(tg), matches_after=m_y,
                                 held_after=";".join(f"{k}:{v:.2f}" for k, v in sorted(heldY.items(), key=lambda x: -x[1]))))
        for s, before in gaps.items():
            after = rate(fr, y, s)
            fillers = [ob for ob in out_buys[-len(bl):] if s in ob["held_after"]]
            # share of the team's season-Y slot-matches (both seats where there are two) held by this auction's buys
            seats = slots_n[(fr, y, s)] / nY if nY else 1        # 2 for Opener, phase bowlers; 1 otherwise
            by_buy = sum(held[(fr, y, s, ob["player_id"])] for ob in out_buys[-len(bl):] if ob["player_id"]) / (nY * seats) if nY else 0
            out_gaps.append(dict(season=y, team=slug_of[fr], franchise=fr, slot=s, short_before=round(before, 3),
                                 short_after=round(after, 3) if after is not None else "", mega=y in MEGA,
                                 targeted_by=";".join(ob["player"] for ob in out_buys[-len(bl):] if s in ob["targets"].split(";")),
                                 filled_by_buys=round(by_buy, 3),
                                 buy_fillers=";".join(ob["player"] for ob in fillers)))

    for path, rows in (("auction_buys.csv", out_buys), ("auction_gaps.csv", out_gaps)):
        with open(f"{ROOT}/data/{path}", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    json.dump(dict(gap_short=GAP_SHORT, lookback=LOOKBACK, mega=sorted(MEGA), buys=out_buys, gaps=out_gaps),
              open(f"{ROOT}/data/auctions.json", "w"), separators=(",", ":"))
    print(f"{len(out_buys)} buys, {len(out_gaps)} team-season gaps -> data/auction_buys.csv, auction_gaps.csv, auctions.json")


if __name__ == "__main__":
    main()
