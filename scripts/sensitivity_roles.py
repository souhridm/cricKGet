"""Do the completeness findings survive other reasonable thresholds? Varies one rule at a time."""
import copy, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_roles as B  # noqa: E402

VARY = dict(replacement=[-0.5, -1.0], shrink_k=[30, 120], band_share=[0.3, 0.5], open_share=[0.4, 0.6],
            min_bf=[40, 90], phase_per_over=[0.75, 1.25], fin_death_share=[0.3, 0.5])


def summary(out_ts):
    t = [r for r in out_ts if r["decided"] >= 8]
    w = np.array([r["win_pct"] for r in t]); c = np.array([r["coverage"] for r in t])
    q = np.array([r["quality"] for r in t]); s = np.array([r["star3"] for r in t])
    z = lambda x: (x - x.mean()) / x.std()
    X = np.column_stack([np.ones(len(t)), z(q), z(s)]); b, *_ = np.linalg.lstsq(X, w, rcond=None)
    return dict(cov=c.mean(), r_cov=np.corrcoef(c, w)[0, 1], r_q=np.corrcoef(q, w)[0, 1], r_star=np.corrcoef(s, w)[0, 1],
                b_q=b[1], b_star=b[2])


P = B.parse()
print(f"{'rule':16}{'value':>7} {'mean cov':>9}{'r cov':>7}{'r qual':>7}{'r star':>7}{'qual β':>8}{'star β':>8}")
base = summary(B.compute(P)[3])
print(f"{'(defaults)':16}{'':>7} {base['cov']:9.2f}{base['r_cov']:7.2f}{base['r_q']:7.2f}{base['r_star']:7.2f}{base['b_q']:8.3f}{base['b_star']:8.3f}")
for k, vals in VARY.items():
    for v in vals:
        R = copy.deepcopy(B.RULES); R[k] = v
        s = summary(B.compute(P, R)[3])
        print(f"{k:16}{v:7} {s['cov']:9.2f}{s['r_cov']:7.2f}{s['r_q']:7.2f}{s['r_star']:7.2f}{s['b_q']:8.3f}{s['b_star']:8.3f}")
