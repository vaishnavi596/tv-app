"""TV Hub link doctor.

Checks reachability only; an HTTP success does not prove that a live stream plays.
Blocked/rate-limited/transient responses are reported as WARN, not broken links.
"""
import concurrent.futures as cf
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
      "Chrome/120 Mobile Safari/537.36")
BLOCKED = {400, 401, 403, 405, 406, 407, 408, 409, 418, 423, 425, 429, 451, 452, 999}


def classify_http(code):
    """Return (status, explanation); only definitive missing resources are DOWN."""
    if 200 <= code < 400:
        return "ok", "HTTP response received"
    if code in (404, 410):
        return "down", "resource not found"
    if code in BLOCKED:
        return "warn", "site blocked automated check / requires browser"
    if 500 <= code < 600:
        return "warn", "temporary server error"
    return "warn", "HTTP response needs manual review"


def check(url, timeout=10, opener=None):
    """Return status metadata without mistaking bot blocks or transient failures for dead links."""
    request = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en,hi",
    })
    started = time.time()
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=timeout) as response:
            status, reason = classify_http(response.status)
            return {"s": status, "code": response.status,
                    "reason": reason, "ms": int((time.time() - started) * 1000)}
    except urllib.error.HTTPError as exc:
        status, reason = classify_http(exc.code)
        return {"s": status, "code": exc.code, "reason": reason}
    except (TimeoutError, OSError) as exc:
        # A timeout/connection failure is not proof that the provider's page is gone.
        return {"s": "warn", "code": 0, "reason": "network/timeout: " + type(exc).__name__}
    except Exception as exc:
        return {"s": "warn", "code": 0, "reason": "check error: " + type(exc).__name__}


def unique_urls(catalog):
    return sorted({tile.get("url", "").strip()
                   for category in catalog for tile in category.get("tiles", [])
                   if tile.get("url", "").strip()})


def duplicate_urls(catalog):
    """Exact duplicate URLs with every category/tile name that uses them."""
    uses = {}
    for category in catalog:
        for tile in category.get("tiles", []):
            url = (tile.get("url") or "").strip()
            if url:
                uses.setdefault(url, []).append(
                    "%s / %s" % (category.get("name", "—"), tile.get("name", "—")))
    return {url: names for url, names in sorted(uses.items()) if len(names) > 1}


def run(catalog, workers=12, check_fn=None):
    urls = unique_urls(catalog)
    fn = check_fn or check
    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        return dict(zip(urls, executor.map(fn, urls)))


if __name__ == "__main__":
    import json
    import pathlib
    root = pathlib.Path(__file__).resolve().parent
    catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))["categories"]
    results = run(catalog)
    try:
        previous = json.loads((root / "health.json").read_text(encoding="utf-8")).get("urls", {})
    except Exception:
        previous = {}
    for url, result in results.items():
        old_fails = previous.get(url, {}).get("fails", 0)
        result["fails"] = old_fails + 1 if result["s"] == "down" else 0
    output = {
        "checked": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "urls": results,
        "summary": {
            "unique_urls": len(results),
            "ok": sum(r["s"] == "ok" for r in results.values()),
            "warn": sum(r["s"] == "warn" for r in results.values()),
            "down": sum(r["s"] == "down" for r in results.values()),
            "duplicate_url_count": len(duplicate_urls(catalog)),
        },
    }
    (root / "health.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print("URLs:", len(results), "| duplicates:", len(duplicate_urls(catalog)),
          "| down:", output["summary"]["down"], "| warn:", output["summary"]["warn"])
    for url, result in results.items():
        if result["s"] != "ok":
            print(result["s"].upper(), result.get("code"), result.get("reason"), url)
