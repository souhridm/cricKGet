"""Do teams buy for last season's gaps, and who fills them? Reads data/acquisitions.csv and data/auction_gaps.csv."""
import os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = pd.read_csv(f"{ROOT}/data/acquisitions.csv"); b = A[A.how == "auction"].copy(); g = pd.read_csv(f"{ROOT}/data/auction_gaps.csv")
b["has_prior"] = b.prior_roles.notna(); b["targets_gap"] = b.targets.notna()
b["played"] = b.matches_after > 0
pct = lambda x: f"{100 * x:.0f}%"

print(f"{len(b)} buys 2009-2026, {pct(b.has_prior.mean())} with an earlier IPL role, "
      f"{pct(b.played.mean())} played for the buyer that season")

# 1. targeting: are buys that fit a gap more common than chance?
gs = g.groupby(["season", "team"]).slot.apply(set).to_dict()
hp = b[b.has_prior].copy()
def fits(row, slots): return any(r.split(":")[0] in slots for r in row.prior_roles.split(";"))
hp["fits_own"] = [fits(r, gs.get((r.season, r.team), set())) for r in hp.itertuples()]
rng = np.random.default_rng(0)
# compare with a random other team in the same auction, gaps or not (a team with no gaps has an empty set)
teams_by_year = {y: sorted(set(b[b.season == y].team)) for y in hp.season.unique()}
null = []
for _ in range(200):   # same buys, gaps of a random other team in the same auction
    f = [fits(r, gs.get((r.season, rng.choice([t for t in teams_by_year[r.season] if t != r.team])), set()))
         for r in hp.itertuples()]
    null.append(np.mean(f))
spend = lambda d: d.amount_lakh.sum()
print("\n== Do teams buy for their gaps?")
for label, d in [("all auctions", hp), ("regular auctions", hp[~hp.mega]), ("mega auctions", hp[hp.mega])]:
    print(f"  {label:17} buys fitting own gaps {pct(d.fits_own.mean())}, share of spend {pct(spend(d[d.fits_own]) / spend(d))}")
print(f"  chance (another team's gaps, same auction): {pct(np.mean(null))} (95% range {pct(np.percentile(null, 2.5))}-{pct(np.percentile(null, 97.5))})")

# 2. were gaps closed, and by whom?
g["closed"] = g.short_after < g.short_before / 2
print("\n== What happened to last season's gaps (team had a gap if short in 25%+ of slot-matches)")
for label, d in [("all", g), ("regular", g[~g.mega]), ("mega", g[g.mega])]:
    print(f"  {label:8} {len(d):3} gaps: closed (short rate halved) {pct(d.closed.mean())}; "
          f"buys held the slot in {pct(d.filled_by_buys.mean())} of matches on average; "
          f"short {d.short_before.mean():.2f} -> {d.short_after.mean():.2f}")
for s, d in g.groupby("slot"):
    print(f"    {s:20} {len(d):3} gaps, closed {pct(d.closed.mean()):>4}, filled by buys {pct(d.filled_by_buys.mean()):>4}")
g["targeted"] = g.targeted_by.notna()
print("\n  gaps the team bought for vs gaps it did not (closing on their own is common: short rates are noisy)")
for t, d in g.groupby("targeted"):
    print(f"    {'bought a player with that role' if t else 'bought nobody with that role':32} {len(d):3} gaps, closed {pct(d.closed.mean())}, short {d.short_before.mean():.2f} -> {d.short_after.mean():.2f}")
c = g[g.closed]
print(f"  closed gaps where an auction buy held the slot in half the matches or more: {pct((c.filled_by_buys >= 0.5).mean())}")

# 3. does price follow earlier value, and does it buy value?
print("\n== Price and value")
d = hp[hp.prior_best.notna()]
print(f"  r(price percentile, earlier best role score) = {np.corrcoef(d.price_pct, d.prior_best)[0, 1]:+.2f} ({len(d)} buys)")
print(f"  expensive buys (top 10% of their auction) that played: {pct(b[b.price_pct >= 0.9].played.mean())}; "
      f"cheapest half: {pct(b[b.price_pct <= 0.5].played.mean())}")
print(f"  buys with no IPL record: {pct((~b.has_prior).mean())} of buys, {pct(spend(b[~b.has_prior]) / spend(b))} of spend")

# 4. who held last season's gap slots?
HOW = ["auction", "trade", "replacement", "signing", "retained", "kept", "other"]
gg = g[g.short_after.notna()]
print("\n== Who held last season's gap slots (share of slot-matches; the rest is still short)")
for label, d in [("all", gg), ("regular", gg[~gg.mega]), ("mega", gg[gg.mega])]:
    print(f"  {label:8} " + ", ".join(f"{h_} {pct(d[f'held_{h_}'].mean())}" for h_ in HOW) + f", short {pct(d.short_after.mean())}")
t = A[A.how == "trade"]; tp = t[t.prior_roles.notna()]
tp_fit = [fits(r, gs.get((r.season, r.team), set())) for r in tp.itertuples()]
print(f"\n  trades: {len(t)}, {len(tp)} with an earlier role, {pct(np.mean(tp_fit))} of those fit a gap of the team trading in")
print(f"  gaps with a trade for the role: {g.traded_for.notna().sum()}")
print("\n  players per team-season by how they came: " +
      ", ".join(f"{h_} {A[A.how == h_].groupby(['season', 'team']).size().reindex(A.groupby(['season', 'team']).size().index, fill_value=0).mean():.1f}" for h_ in HOW))
