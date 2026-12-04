"""Player nationality = the international side a player has played most men's T20Is/ODIs/Tests for.

Input:  data/raw/intl/{t20s,odis,tests}_male_json/*.json (Cricsheet)
Output: data/nationality.csv  identifier,team,matches,all_teams
A player who never played an international is absent (uncapped).
"""
import csv, glob, json, os
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
counts = defaultdict(Counter)
files = glob.glob(f"{ROOT}/data/raw/intl/*/*.json")
for f in files:
    info = json.load(open(f))["info"]
    reg = info["registry"]["people"]
    for team, xi in info["players"].items():
        if team.endswith(" XI"):   # ICC World XI, Asia XI, Africa XI are not a nationality
            continue
        for p in xi:
            counts[reg[p]][team] += 1

with open(f"{ROOT}/data/nationality.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["identifier", "team", "matches", "all_teams"])
    for pid, c in sorted(counts.items()):
        team, n = c.most_common(1)[0]
        w.writerow([pid, team, n, ";".join(f"{t}:{k}" for t, k in c.most_common())])
print(f"{len(files)} international matches, {len(counts)} players -> data/nationality.csv")
