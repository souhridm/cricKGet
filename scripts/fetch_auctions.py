"""Download Wikipedia's yearly IPL personnel-change pages (retentions, auction sales, prices) as rendered HTML.

Page "List of YYYY Indian Premier League personnel changes" covers the squad changes before season YYYY.
Saved to data/raw/wiki_auction/YYYY.html; existing files are not refetched.
Polite: one page at a time with a pause, backoff when Wikipedia rate-limits.
"""
import json, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "cricket-dash/0.1 (personal research script)"
OUT = f"{ROOT}/data/raw/wiki_auction"


def parse_page(title, tries=6):
    q = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "text", "format": "json",
                                "formatversion": 2, "redirects": 1, "maxlag": 5})
    for i in range(tries):
        try:
            req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q, headers={"User-Agent": UA})
            d = json.loads(urllib.request.urlopen(req, timeout=120).read())
            if "error" in d:
                return None
            return d["parse"]["text"]
        except Exception as e:
            wait = 15 * (i + 1)
            print(f"  {title}: retry in {wait}s ({type(e).__name__})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("gave up on " + title)


def main():
    os.makedirs(OUT, exist_ok=True)
    years = [int(a) for a in sys.argv[1:]] or range(2008, 2027)
    for y in years:
        path = f"{OUT}/{y}.html"
        if os.path.exists(path):
            continue
        html = parse_page(f"List of {y} Indian Premier League personnel changes")
        if html is None:
            print(f"{y}: no page", file=sys.stderr)
        else:
            open(path, "w").write(html)
            print(f"{y}: {len(html) // 1000} kB", file=sys.stderr)
        time.sleep(5)


if __name__ == "__main__":
    main()
