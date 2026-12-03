"""TEMPORARY probe 2 (remove before merge): the API answers 401 (x-mas header missing), but the
web pages load and embed the data in __NEXT_DATA__. Does that page data have the same shape
slim_league / slim_match read? Read only, no BigQuery, 6 FotMob requests, 3 s apart.
"""

import gzip
import json
import re
import time
import urllib.request
from collections import Counter

from football.model import slim_league, slim_match

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
           "Accept-Language": "en-GB,en;q=0.9", "Accept-Encoding": "gzip"}


def page_props(url):
    time.sleep(3)
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
        body = r.read()
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    m = re.search(rb'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.S)
    props = json.loads(m.group(1))["props"]["pageProps"]
    print(f"\n=== {url}\n  pageProps keys: {sorted(props)[:30]}")
    return props


def show_league(url):
    p = page_props(url)
    for k in ("details", "fixtures", "table", "overview"):
        v = p.get(k)
        print(f"  {k}: {type(v).__name__} {sorted(v)[:15] if isinstance(v, dict) else (len(v) if isinstance(v, list) else v)}")
    s = slim_league(p)
    print(f"  slim_league: {len(s['matches'])} matches, {len(s['standings'])} standing rows, "
          f"status {Counter('finished' if x['finished'] else 'other' for x in s['matches'])}, "
          f"season in details: {(p.get('details') or {}).get('selectedSeason')}")
    played = [x for x in s["matches"] if x["finished"]]
    if played:
        print(f"  last played: {played[-1]}")
    return played


def show_match(mid):
    p = page_props(f"https://www.fotmob.com/match/{mid}")
    print(f"  content keys: {sorted((p.get('content') or {}))}")
    s = slim_match(p)
    out = {}
    for k, v in s.items():
        out[k] = len(v) if isinstance(v, (list, dict)) else v
    print(f"  slim_match sizes: {out}")
    print(f"  slim size {len(json.dumps(s))} bytes")


def main():
    played = show_league("https://www.fotmob.com/leagues/47/overview/premier-league?season=2026-2027")
    show_league("https://www.fotmob.com/leagues/53/overview/ligue-1?season=2025-2026")
    show_match(played[-1]["id"] if played else 5749756)
    show_match(5749756)
    show_match(3412104)   # a 2020/21 match id area, may 404


if __name__ == "__main__":
    main()
