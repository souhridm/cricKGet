"""Role tags per player-season and a completeness score for every IPL XI.

Roles come from what a player did that season for that franchise (batting position, which overs they batted and
bowled), plus Wikipedia for spin/pace and wicketkeeping. Each role has a quality score: a z-score against every
player in the league who held that role that season, shrunk toward 0 for small samples.

Slots in a complete XI (14):
  batting  Opener, Opener, Top order (3-4), Middle order (4-6), Finisher      five different players
  bowling  Powerplay x2, Middle overs x2, Death x2                             one seat per bowler per phase, so a
                                                                               bowler who covers two phases fills both
  extra    Wicketkeeper; Spinner; Sixth bowler (a batter who also bowls)       overlap the slots above
A slot is "filled" when an eligible player in the XI scores at least the replacement level, "weak" when the best
eligible player scores below it, and "blank" when nobody in the XI is eligible.
Every threshold is in RULES so scripts/sensitivity_roles.py can vary them.

Input:  data/raw/ipl/*.json, data/ipl.json (ids, cricinfo), data/wiki_roles.csv
Output: data/roles.json         player-season-team role profiles and scores
        data/xi_slots.csv       one row per match, team and slot
        data/team_seasons.csv   coverage, quality, star power and results per team-season
        data/completeness.json  per team-season slot breakdown, for the dashboard
"""
import csv, glob, json, os, sys
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_ipl import ALIAS, FRANCHISES  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHASE = lambda over: "pp" if over < 6 else ("mid" if over < 15 else "death")   # overs 1-6, 7-15, 16-20
PHASE_OVERS = {"pp": 6, "mid": 9, "death": 5}

RULES = dict(
    shrink_k=60,           # balls of evidence at which a z-score is shrunk by half
    replacement=-0.75,     # a slot holder below this z is "weak"
    blank_z=-1.5,          # quality credited to a slot nobody can fill
    min_inn=3,             # innings in a batting band to hold that role
    open_share=0.5,        # share of a player's innings spent opening
    band_share=0.4,        # share of innings in the top / middle / finisher band
    min_bf=60,             # balls faced in the season for any batting role but opener
    open_min_pp_bf=30,     # powerplay balls faced for an opener
    fin_min_bf=40,         # balls faced for a finisher (they face few; the No. 5-7 band keeps tail-enders out)
    fin_death_bf=20,       # death-over balls faced for a finisher
    fin_death_share=0.4,   # share of a finisher's balls that come in overs 16-20
    phase_min_balls=36,    # balls in a phase in the season for a phase bowling role
    phase_per_over=1.0,    # balls per match for each over in the phase (6 powerplay, 9 middle, 5 death)
    spin_min_balls=48, spin_per_match=12,    # a regular spinner: 48 balls, 2 overs a match
    sixth_min_balls=36, sixth_per_match=6,   # a sixth bowler: 36 balls, 1 over a match
)
BAT_SLOTS = ["Opener", "Opener", "Top order", "Middle order", "Finisher"]
PHASE_SLOTS = {"pp": "Powerplay bowler", "mid": "Middle-overs bowler", "death": "Death bowler"}
BOWL_SLOTS = [PHASE_SLOTS[p] for p in ("pp", "pp", "mid", "mid", "death", "death")]
EXTRA_SLOTS = ["Wicketkeeper", "Spinner", "Sixth bowler"]
SLOTS = BAT_SLOTS + BOWL_SLOTS + EXTRA_SLOTS
NOT_OUT = {"retired hurt", "retired not out"}
NON_BOWLER = {"run out", "retired hurt", "retired not out", "retired out", "obstructing the field"}


def rec():
    return defaultdict(float)


def parse():
    """One pass over the ball-by-ball files: per (franchise, season, player) counters and per-match XIs."""
    ipl = json.load(open(f"{ROOT}/data/ipl.json"))
    ctx = dict(ci_of={p["id"]: p["cricinfo"] for t in ipl["teams"] for p in t["players"]},
               name_of={p["id"]: p["name"] for t in ipl["teams"] for p in t["players"]},
               wiki={r["cricinfo"]: r for r in csv.DictReader(open(f"{ROOT}/data/wiki_roles.csv"))},
               slug={f: v[0] for f, v in FRANCHISES.items()})
    S = defaultdict(rec)
    matches = []
    for f in sorted(glob.glob(f"{ROOT}/data/raw/ipl/*.json")):
        m = json.load(open(f)); info = m["info"]; season = info["dates"][0][:4]
        winner = info["outcome"].get("winner")
        for team in info["teams"]:
            fr = ALIAS[team]
            matches.append(dict(fr=fr, season=season, date=info["dates"][0], file=os.path.basename(f),
                                xi=info["players"][team], won=(winner == team) if winner else None))
            for p in info["players"][team]:
                S[(fr, season, p)]["m"] += 1
        for inn in m.get("innings", []):
            if inn.get("super_over"):
                continue
            bat_fr = ALIAS[inn["team"]]
            bowl_fr = ALIAS[[t for t in info["teams"] if t != inn["team"]][0]]
            order, runs = [], defaultdict(int)
            for over in inn["overs"]:
                ph = PHASE(over["over"])
                for d in over["deliveries"]:
                    for who in (d["batter"], d["non_striker"]):
                        if who not in order: order.append(who)
                    ex = d.get("extras", {}); b = d["batter"]
                    r = S[(bat_fr, season, b)]
                    if "wides" not in ex: r[f"bf_{ph}"] += 1
                    r[f"r_{ph}"] += d["runs"]["batter"]; runs[b] += d["runs"]["batter"]
                    w = S[(bowl_fr, season, d["bowler"])]
                    if "wides" not in ex and "noballs" not in ex: w[f"bb_{ph}"] += 1
                    w[f"rc_{ph}"] += d["runs"]["batter"] + ex.get("wides", 0) + ex.get("noballs", 0)
                    for wk in d.get("wickets", []):
                        if wk["kind"] not in NOT_OUT: S[(bat_fr, season, wk["player_out"])]["out"] += 1
                        if wk["kind"] not in NON_BOWLER: w[f"w_{ph}"] += 1
                        if wk["kind"] == "stumped":
                            for fl in wk.get("fielders", []):
                                if not fl.get("substitute"): S[(bowl_fr, season, fl["name"])]["stumpings"] += 1
                        if wk["player_out"] not in order: order.append(wk["player_out"])
            for pos, b in enumerate(order, 1):
                r = S[(bat_fr, season, b)]
                r["inn"] += 1; r["pos_sum"] += pos
                if pos <= 2: r["inn_open"] += 1; r["r_open"] += runs[b]
                if 3 <= pos <= 4: r["inn_top"] += 1
                if 4 <= pos <= 6: r["inn_mid"] += 1
                if 5 <= pos <= 7: r["inn_fin"] += 1
    return dict(ctx, S=S, matches=matches)


def tot(r, pre):
    return r[f"{pre}_pp"] + r[f"{pre}_mid"] + r[f"{pre}_death"]


def tag_roles(P, R):
    rows = {}
    for key, r in P["S"].items():
        fr, season, p = key
        if not r["m"]:
            continue
        w = P["wiki"].get(P["ci_of"].get(p) or "", {})
        bf, runs, bb, rc, wk = tot(r, "bf"), tot(r, "r"), tot(r, "bb"), tot(r, "rc"), tot(r, "w")
        inn, m = r["inn"], r["m"]
        share = lambda k: r[k] / inn if inn else 0
        sr, rpi = (100 * runs / bf if bf else None), (runs / inn if inn else None)
        avg_pos = r["pos_sum"] / inn if inn else None
        e = {}
        if r["inn_open"] >= R["min_inn"] and share("inn_open") >= R["open_share"] and r["bf_pp"] >= R["open_min_pp_bf"]:
            e["Opener"] = dict(n=bf, c=[r["r_open"] / r["inn_open"], 100 * r["r_pp"] / r["bf_pp"]])
        if bf >= R["min_bf"]:
            if r["inn_top"] >= R["min_inn"] and share("inn_top") >= R["band_share"]:
                e["Top order"] = dict(n=bf, c=[rpi, sr])
            if r["inn_mid"] >= R["min_inn"] and share("inn_mid") >= R["band_share"]:
                e["Middle order"] = dict(n=bf, c=[rpi, sr])
            # a batter who moved around the order and never settled in one band: place by average position
            if not any(k in e for k in BAT_SLOTS) and inn >= R["min_inn"] + 1 and avg_pos <= 7:
                e["Top order" if avg_pos <= 4.5 else "Middle order"] = dict(n=bf, c=[rpi, sr])
        if (bf >= R["fin_min_bf"] and r["inn_fin"] >= R["min_inn"] and share("inn_fin") >= R["band_share"]
                and r["bf_death"] >= R["fin_death_bf"] and r["bf_death"] / bf >= R["fin_death_share"]):
            e["Finisher"] = dict(n=r["bf_death"], c=[100 * r["r_death"] / r["bf_death"], rpi])
        for ph, slot in PHASE_SLOTS.items():
            b = r[f"bb_{ph}"]
            if b >= R["phase_min_balls"] and b / m >= R["phase_per_over"] * PHASE_OVERS[ph]:
                e[slot] = dict(n=b, c=[-6 * r[f"rc_{ph}"] / b, 6 * r[f"w_{ph}"] / b])
        if w.get("bowl_type") == "spin" and bb >= R["spin_min_balls"] and bb / m >= R["spin_per_match"]:
            e["Spinner"] = dict(n=bb, c=[-6 * rc / bb, 6 * wk / bb])
        rows[key] = dict(fr=fr, season=season, id=p, name=P["name_of"].get(p, p), m=int(m), elig=e,
                         keeper="keeper" in (w.get("role") or "").lower() or r["stumpings"] > 0,
                         bowls=bb >= R["sixth_min_balls"] and bb / m >= R["sixth_per_match"],
                         bowl_type=w.get("bowl_type", "unknown"), avg_pos=avg_pos,
                         bat=dict(inn=int(inn), r=int(runs), bf=int(bf), out=int(r["out"])),
                         bowl=dict(bb=int(bb), rc=int(rc), w=int(wk), bb_pp=int(r["bb_pp"]),
                                   bb_mid=int(r["bb_mid"]), bb_death=int(r["bb_death"])),
                         econ_all=(-6 * rc / bb) if bb else None)
    # z within season and role, shrunk for small samples
    by = defaultdict(list)
    for key, row in rows.items():
        for role, v in row["elig"].items():
            by[(row["season"], role)].append(v)
    for lst in by.values():
        C = np.array([v["c"] for v in lst], float)
        mu = C.mean(0); sd = C.std(0, ddof=1) if len(lst) > 2 else np.ones(C.shape[1])
        sd[sd == 0] = 1
        for v, c in zip(lst, C):
            z = float(np.mean((c - mu) / sd))
            v["z"], v["z_raw"] = z * v["n"] / (v["n"] + R["shrink_k"]), z
    bowl_roles = set(PHASE_SLOTS.values()) | {"Spinner"}
    for row in rows.values():
        bats = [v["z"] for k, v in row["elig"].items() if k in BAT_SLOTS]
        bowls = [v["z"] for k, v in row["elig"].items() if k in bowl_roles]
        row["best_bat_z"] = max(bats) if bats else None
        row["best_bowl_z"] = max(bowls) if bowls else None
        row["value"] = max([z for z in (row["best_bat_z"], row["best_bowl_z"]) if z is not None], default=None)
    for season in {r["season"] for r in rows.values()}:
        regs = [r for r in rows.values() if r["season"] == season and r["bowls"]]
        ec = np.array([r["econ_all"] for r in regs]); mu, sd = ec.mean(), ec.std(ddof=1) or 1
        for r in regs:
            r["econ_z"] = float((r["econ_all"] - mu) / sd) * r["bowl"]["bb"] / (r["bowl"]["bb"] + R["shrink_k"])
    return rows


def slot_score(row, slot):
    if slot == "Wicketkeeper":
        return (row["best_bat_z"] if row["best_bat_z"] is not None else 0.0) if row["keeper"] else None
    if slot == "Sixth bowler":
        if row["best_bat_z"] is None or not row["bowls"]: return None
        return (row["best_bat_z"] + row.get("econ_z", 0.0)) / 2
    v = row["elig"].get(slot)
    return v["z"] if v else None


def best_k(xi_rows, slot, k, used=None):
    """The k best eligible players for a slot, skipping any in `used`; pads with None for blanks."""
    c = sorted(((slot_score(r, slot), r) for r in xi_rows if (used is None or r["id"] not in used)
                and slot_score(r, slot) is not None), key=lambda x: -x[0])[:k]
    return [(slot, r, z) for z, r in c] + [(slot, None, None)] * (k - len(c))


def fill_batting(xi_rows):
    """Best one-to-one assignment of players to the five batting slots."""
    from scipy.optimize import linear_sum_assignment
    A = np.full((len(BAT_SLOTS), len(xi_rows)), -99.0)
    for i, s in enumerate(BAT_SLOTS):
        for j, r in enumerate(xi_rows):
            z = slot_score(r, s)
            if z is not None: A[i, j] = z + 10       # +10 keeps any eligible player above "nobody"
    ri, ci = linear_sum_assignment(-A)
    return [(BAT_SLOTS[i], xi_rows[j] if A[i, j] > -99 else None, A[i, j] - 10 if A[i, j] > -99 else None)
            for i, j in zip(ri, ci)]


def compute(P, R=RULES):
    rows = tag_roles(P, R)
    slot_rows, per_match = [], []
    for mt in P["matches"]:
        xi_rows = [x for x in (rows.get((mt["fr"], mt["season"], p)) for p in mt["xi"]) if x]
        filled = fill_batting(xi_rows)
        for ph in ("pp", "mid", "death"):                     # one seat per bowler per phase
            filled += best_k(xi_rows, PHASE_SLOTS[ph], 2)
        for s in EXTRA_SLOTS:
            filled += best_k(xi_rows, s, 1)
        zs, cov = [], 0
        for s, r, z in filled:
            status = "blank" if r is None else ("weak" if z < R["replacement"] else "filled")
            cov += status == "filled"; zs.append(R["blank_z"] if r is None else z)
            slot_rows.append(dict(fr=mt["fr"], season=mt["season"], date=mt["date"], match=mt["file"], slot=s,
                                  player=r["id"] if r else "", z=round(z, 3) if z is not None else "", status=status))
        per_match.append(dict(mt, coverage=cov / len(SLOTS), quality=float(np.mean(zs))))

    ts = defaultdict(lambda: dict(n=0, won=0, decided=0, cov=[], q=[]))
    for pm in per_match:
        t = ts[(pm["fr"], pm["season"])]
        t["n"] += 1; t["cov"].append(pm["coverage"]); t["q"].append(pm["quality"])
        if pm["won"] is not None: t["decided"] += 1; t["won"] += pm["won"]
    short = defaultdict(lambda: defaultdict(int))
    for sr in slot_rows:
        if sr["status"] != "filled": short[(sr["fr"], sr["season"])][sr["slot"]] += 1
    squads = defaultdict(list)
    for r in rows.values():
        if r["value"] is not None: squads[(r["fr"], r["season"])].append(r["value"])
    out_ts = []
    for (fr, season), t in sorted(ts.items(), key=lambda x: (x[0][1], x[0][0])):
        top3 = sorted(squads[(fr, season)], reverse=True)[:3]
        gaps = {s: c / t["n"] for s, c in short[(fr, season)].items()}   # above 1 means both copies were short
        out_ts.append(dict(team=P["slug"][fr], franchise=fr, season=season, matches=t["n"], decided=t["decided"],
                           wins=t["won"], win_pct=round(t["won"] / t["decided"], 3) if t["decided"] else "",
                           coverage=round(float(np.mean(t["cov"])), 3), quality=round(float(np.mean(t["q"])), 3),
                           star3=round(float(np.mean(top3)), 3) if top3 else "",
                           gaps=";".join(f"{s}:{v:.2f}" for s, v in sorted(gaps.items(), key=lambda x: -x[1]) if v >= 0.25)))
    return rows, slot_rows, per_match, out_ts


def write(P, rows, slot_rows, out_ts, R=RULES):
    with open(f"{ROOT}/data/team_seasons.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_ts[0])); w.writeheader(); w.writerows(out_ts)
    with open(f"{ROOT}/data/xi_slots.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(slot_rows[0])); w.writeheader(); w.writerows(slot_rows)
    json.dump([dict(r, elig={k: dict(n=int(v["n"]), z=round(v["z"], 3), z_raw=round(v["z_raw"], 3)) for k, v in r["elig"].items()})
               for r in rows.values()], open(f"{ROOT}/data/roles.json", "w"), separators=(",", ":"))
    agg = defaultdict(lambda: defaultdict(lambda: dict(filled=0, weak=0, blank=0, who=defaultdict(int), z=[])))
    for sr in slot_rows:
        a = agg[(sr["fr"], sr["season"])][sr["slot"]]
        a[sr["status"]] += 1
        if sr["player"]: a["who"][sr["player"]] += 1; a["z"].append(sr["z"])
    comp = []
    for t in out_ts:
        A = agg[(t["franchise"], t["season"])]
        slots = []
        for name in dict.fromkeys(SLOTS):            # Opener etc. once; counts cover both copies
            a = A[name]
            who = sorted(a["who"].items(), key=lambda x: -x[1])[:3]
            slots.append(dict(slot=name, copies=SLOTS.count(name), filled=a["filled"], weak=a["weak"], blank=a["blank"],
                              who=[dict(id=w, name=P["name_of"].get(w, w), n=n) for w, n in who],
                              z=round(float(np.mean(a["z"])), 2) if a["z"] else None))
        comp.append(dict({k: t[k] for k in ("team", "franchise", "season", "matches", "decided", "wins", "win_pct",
                                            "coverage", "quality", "star3")}, slots=slots))
    json.dump(dict(slots=list(dict.fromkeys(SLOTS)), n_slots=len(SLOTS), rules=R, team_seasons=comp),
              open(f"{ROOT}/data/completeness.json", "w"), separators=(",", ":"))


def main():
    P = parse()
    rows, slot_rows, per_match, out_ts = compute(P)
    write(P, rows, slot_rows, out_ts)
    print(f"{len(rows)} player-seasons, {len(per_match)} team-matches, {len(out_ts)} team-seasons")
    roles = defaultdict(int)
    for r in rows.values():
        for k in r["elig"]: roles[k] += 1
        roles["Wicketkeeper"] += r["keeper"]
    print("player-seasons per role:", dict(roles))


if __name__ == "__main__":
    main()
