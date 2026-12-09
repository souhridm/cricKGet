"""Embed data/ipl.json, data/completeness.json and data/auctions.json into dashboard/template.html -> dashboard/index.html (opens from disk)."""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(f"{ROOT}/data/ipl.json").read()
json.loads(data)  # fail early on bad JSON
html = open(f"{ROOT}/dashboard/template.html").read()
assert "/*DATA*/null" in html
# "</" inside a <script> block would end it early
html = html.replace("/*DATA*/null", data.replace("</", "<\\/"))
comp = open(f"{ROOT}/data/completeness.json").read()
json.loads(comp)
assert "/*COMP*/null" in html
html = html.replace("/*COMP*/null", comp.replace("</", "<\\/"))
auc = open(f"{ROOT}/data/auctions.json").read()
json.loads(auc)
assert "/*AUC*/null" in html
html = html.replace("/*AUC*/null", auc.replace("</", "<\\/"))
d3 = open(f"{ROOT}/vendor/d3.v7.9.0.min.js").read().strip()   # inlined so the page works offline
assert "/*D3*/" in html
html = html.replace("/*D3*/", d3.replace("</", "<\\/"), 1)
theme = open(f"{ROOT}/site_src/theme.css").read()   # same tokens, nav and heading as the site pages
assert "/*THEMECSS*/" in html
html = html.replace("/*THEMECSS*/", theme.replace("</", "<\\/"), 1)
out = f"{ROOT}/dashboard/index.html"
open(out, "w").write(html)
print(out, f"{len(html)/1e6:.1f} MB")
