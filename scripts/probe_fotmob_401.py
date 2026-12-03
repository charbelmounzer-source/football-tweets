"""TEMPORARY probe (remove before merge): why FotMob answers HTTP 401 since 1 Dec 2026.
Read only, no BigQuery. ~15 requests, 2 s apart. Prints what FotMob sends back and what its
website now does, so we can tell if a header fix is enough.
"""

import gzip
import re
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
API_HEADERS = {"User-Agent": UA, "Accept": "application/json", "Accept-Language": "en-GB,en;q=0.9",
               "Accept-Encoding": "gzip", "Referer": "https://www.fotmob.com/"}
PAGE_HEADERS = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "en-GB,en;q=0.9", "Accept-Encoding": "gzip"}
MATCH_ID = 5749756   # from the failing run of 3 Dec


def fetch(url, headers, show=400):
    time.sleep(2)
    print(f"\n=== GET {url}")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            status, hdrs, body = r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        status, hdrs, body = e.code, e.headers, e.read()
    except Exception as e:  # noqa: BLE001 - a probe prints everything
        print(f"  failed: {e!r}")
        return None, b""
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    print(f"  HTTP {status}, {len(body)} bytes")
    for k, v in hdrs.items():
        if k.lower() not in ("date", "content-length", "connection", "alt-svc", "report-to", "nel"):
            print(f"  < {k}: {v[:200]}")
    print("  body: " + body[:show].decode("utf-8", "replace").replace("\n", " "))
    return status, body


def main():
    base = "https://www.fotmob.com/api/data"
    # 1. what the daily run does today
    fetch(f"{base}/leagues?id=47&season=2026%2F2027", API_HEADERS)
    fetch(f"{base}/matchDetails?matchId={MATCH_ID}", API_HEADERS)
    # 2. older / other API paths
    fetch(f"https://www.fotmob.com/api/leagues?id=47", API_HEADERS)
    fetch(f"https://www.fotmob.com/api/matchDetails?matchId={MATCH_ID}", API_HEADERS)
    fetch(f"{base}/leagues?id=47", API_HEADERS)

    # 3. the website itself: does it still embed the data in the page (__NEXT_DATA__)?
    for url in ("https://www.fotmob.com/leagues/47/overview/premier-league",
                f"https://www.fotmob.com/match/{MATCH_ID}"):
        status, html = fetch(url, PAGE_HEADERS, show=200)
        text = html.decode("utf-8", "replace")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
        print(f"  __NEXT_DATA__: {'yes, %d chars' % len(m.group(1)) if m else 'no'}")
        if m:
            d = m.group(1)
            for key in ("matchId", "\"content\"", "playerStats", "shotmap", "\"table\"", "allMatches"):
                print(f"    contains {key}: {key in d}")

    # 4. the website's scripts: which special request headers does it send now?
    status, html = fetch("https://www.fotmob.com/", PAGE_HEADERS, show=0)
    text = html.decode("utf-8", "replace")
    scripts = sorted(set(re.findall(r'src="(/_next/static/[^"]+\.js)"', text)))
    print(f"\n  {len(scripts)} scripts on the home page")
    found = {}
    for src in scripts[:40]:
        time.sleep(0.5)
        try:
            req = urllib.request.Request("https://www.fotmob.com" + src, headers=PAGE_HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                js = r.read()
            if js[:2] == b"\x1f\x8b":
                js = gzip.decompress(js)
            js = js.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"  {src}: {e!r}")
            continue
        for h in re.findall(r'["\'](x-[a-z0-9-]{2,30})["\']', js, re.I):
            found.setdefault(h.lower(), set()).add(src)
        for pat in (r"x-mas", r"x-fm-req", r"Authorization", r"api/data/", r"turnstile", r"signature"):
            for m in re.finditer(pat, js):
                if pat in ("x-mas", "x-fm-req", "signature", "turnstile"):
                    print(f"  {src} ...{js[max(0, m.start()-250):m.end()+250]}...")
                    break
    print("\n  x-* header names in the scripts:")
    for h, srcs in sorted(found.items()):
        print(f"    {h}  ({len(srcs)} files)")


if __name__ == "__main__":
    main()
