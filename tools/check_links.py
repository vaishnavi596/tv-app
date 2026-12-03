"""Link doctor: checks every catalog URL, prints/saves a report.
Used by the scheduled GitHub workflow (writes src/health.json) and imported by the app logic."""
import json, sys, time, urllib.request, urllib.error, concurrent.futures as cf

UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"


def check(url, timeout=10):
    """ok = 2xx/3xx; warn = blocked for bots (403/429/999) so unknown; down = error/timeout/404/5xx."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"s": "ok", "code": r.status, "ms": int((time.time() - t0) * 1000)}
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403, 429, 452, 999):
            return {"s": "warn", "code": e.code}
        return {"s": "down", "code": e.code}
    except Exception as e:
        return {"s": "down", "code": 0, "err": type(e).__name__}


def run(catalog, workers=12):
    urls = sorted({t["url"] for c in catalog for t in c["tiles"]})
    with cf.ThreadPoolExecutor(workers) as ex:
        res = dict(zip(urls, ex.map(check, urls)))
    return res


if __name__ == "__main__":
    cat = json.load(open("src/catalog.json", encoding="utf-8"))["categories"]
    res = run(cat)
    try:
        old = json.load(open("src/health.json", encoding="utf-8")).get("urls", {})
    except Exception:
        old = {}
    for u, r in res.items():
        prev = old.get(u, {}).get("fails", 0)
        r["fails"] = prev + 1 if r["s"] == "down" else 0
    out = {"checked": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "urls": res}
    json.dump(out, open("src/health.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    bad = [u for u, r in res.items() if r["s"] == "down"]
    print(len(res), "urls;", len(bad), "down")
    for u in bad:
        print("DOWN", u, res[u])
