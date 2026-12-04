"""Does squad completeness or star power go with winning? Reads data/team_seasons.csv, prints a summary."""
import os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
t = pd.read_csv(f"{ROOT}/data/team_seasons.csv")
t = t[t.decided >= 8].copy()
t["era"] = np.where(t.season >= 2023, "2023+ (impact player)", "2008-2022")


def zs(x): return (x - x.mean()) / x.std()


def fit(d, cols):
    X = np.column_stack([np.ones(len(d))] + [zs(d[c]) for c in cols]); y = d.win_pct.values
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b; r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
    se = np.sqrt(np.diag((res ** 2).sum() / (len(y) - X.shape[1]) * np.linalg.inv(X.T @ X)))
    return b[1:], se[1:], r2


for era, d in [("all", t)] + list(t.groupby("era")):
    print(f"\n== {era}: {len(d)} team-seasons")
    for c in ["coverage", "quality", "star3"]:
        print(f"  r(win%, {c}) = {np.corrcoef(d[c], d.win_pct)[0, 1]:+.2f}")
    b, se, r2 = fit(d, ["coverage", "star3"])
    print(f"  win% ~ coverage + star3 (per SD): coverage {b[0]:+.3f} ± {se[0]:.3f}, star3 {b[1]:+.3f} ± {se[1]:.3f}, R² {r2:.2f}")
    b, se, r2 = fit(d, ["quality", "star3"])
    print(f"  win% ~ quality + star3 (per SD):  quality {b[0]:+.3f} ± {se[0]:.3f}, star3 {b[1]:+.3f} ± {se[1]:.3f}, R² {r2:.2f}")
    print(f"  r(coverage, star3) = {np.corrcoef(d.coverage, d.star3)[0, 1]:+.2f}")

lo = t.coverage <= t.coverage.quantile(0.25)
print("\n== bottom-quarter coverage, top win% (stars carrying blanks?)")
print(t[lo].sort_values("win_pct", ascending=False).head(8)[["team", "season", "win_pct", "coverage", "star3", "gaps"]].to_string(index=False))
print("\n== top-quarter coverage, worst win%")
hi = t.coverage >= t.coverage.quantile(0.75)
print(t[hi].sort_values("win_pct").head(6)[["team", "season", "win_pct", "coverage", "star3", "gaps"]].to_string(index=False))
