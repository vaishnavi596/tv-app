"""Smart link helper: turns whatever the user typed (broken link, bare domain, or just a name)
into a working link + name + logo. Pure python (urllib) so it can be tested offline."""
import difflib
import json
import html as _html
import re
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"
BLOCKED = (400, 401, 403, 405, 429, 452, 999)


def looks_like_url(s):
    s = s.strip()
    return bool(s) and " " not in s and ("." in s or s.lower().startswith(("http", "www")))


def normalize(raw):
    """Fix typos in the scheme, stray spaces/quotes, missing https://."""
    s = (raw or "").strip().strip("\"'<>()[]").replace("\u200b", "")
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"^(?i:(https?|htps?|ttps?|http|hhtps?|htttps?))[:;]?/{0,3}", "", s)
    return s


def repair(raw):
    """A pasted link with a broken start ("htps:/x.com", "https//x.com", "x,com") -> a full link. No network."""
    s = re.sub(r"\s+", "", (raw or "").strip().strip("\\\"'<>()[]").replace("\u200b", ""))
    plain = s.lower().startswith("http://")
    s = re.sub(r"^(?i:h{0,2}t{1,3}p{1,2}s?)(?:[:;.,]*/+|[:;]+)", "", s).lstrip("/")
    host, slash, rest = s.partition("/")
    host = host.replace(",", ".")
    host = re.sub(r"^(?i:w{2,4})\.", "www.", host)
    return ("http://" if plain else "https://") + host + slash + rest


def short_name(url):
    """A name to start with: the YouTube handle, or the site without www."""
    p = urllib.parse.urlsplit(url)
    m = re.match(r"/@([^/]+)", p.path)
    if m and "youtube." in p.netloc:
        return urllib.parse.unquote(m.group(1))
    return p.netloc.replace("www.", "")


def describe(url, fetch_fn=None):
    """(name, logo) as the site itself gives them; the name is None when it only says "YouTube"."""
    final, _, htm = (fetch_fn or fetch)(url)
    if not htm:
        return None, favicon_for(url)
    name, icon = meta(htm, final)
    if "youtube." in urllib.parse.urlsplit(url).netloc:
        m = re.search(r"<title[^>]*>(.*?)</title>", htm, re.I | re.S)
        title = _html.unescape(m.group(1)).replace("- YouTube", "").strip(" -") if m else ""
        return (title[:40] if title and title != "YouTube" else None), icon
    return name, icon or favicon_for(final)


def candidates(raw):
    s = normalize(raw)
    if not s:
        return []
    p = urllib.parse.urlsplit("https://" + s)
    host, path, query = p.netloc, p.path, p.query
    hosts = [host]
    if host.startswith("www."):
        hosts.append(host[4:])
    else:
        hosts.append("www." + host)
    paths = [path + ("?" + query if query else "")]
    segs = [x for x in path.split("/") if x]
    while segs:
        segs.pop()
        paths.append("/" + "/".join(segs))
    out = []
    for sch in ("https", "http"):
        for pa in paths:
            for h in hosts:
                u = "%s://%s%s" % (sch, h, pa)
                if u not in out:
                    out.append(u)
    return out


def fetch(url, timeout=8):
    """-> (final_url, status, html_text). Raises on DNS/timeouts/404."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,hi"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(300000)
            ct = r.headers.get_content_charset() or "utf-8"
            return r.geturl(), r.status, body.decode(ct, "replace")
    except urllib.error.HTTPError as e:
        if e.code in BLOCKED:
            return url, e.code, ""
        raise


def meta(htm, base):
    name = None
    m = re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)', htm, re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:site_name', htm, re.I)
    if m:
        name = _html.unescape(m.group(1)).strip()
    if not name:
        m = re.search(r"<title[^>]*>(.*?)</title>", htm, re.I | re.S)
        if m:
            t = _html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
            parts = [x.strip() for x in re.split(r"\s[|\-–—:·»]\s", t) if x.strip()]
            if parts:
                name = min(parts, key=lambda x: (len(x) < 3, len(x)))
                if len(name) > 40:
                    name = parts[0][:40]
    icon = None
    best = 0
    for tag in re.findall(r"<link\b[^>]*>", htm, re.I):
        if not re.search(r'rel=["\'][^"\']*icon', tag, re.I):
            continue
        h = re.search(r'href=["\']([^"\']+)', tag, re.I)
        if not h:
            continue
        score = 3 if "apple-touch" in tag.lower() else 1
        sz = re.search(r'sizes=["\'](\d+)x', tag, re.I)
        score = score * 1000 + (int(sz.group(1)) if sz else 0)
        if score > best:
            best, icon = score, urllib.parse.urljoin(base, _html.unescape(h.group(1)))
    return name, icon


def favicon_for(url):
    host = urllib.parse.urlsplit(url).netloc
    return "https://www.google.com/s2/favicons?domain=%s&sz=128" % host if host else ""


def yt_search(q):
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)


def _get_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(400000).decode("utf-8", "replace"))


def web_lookup(name, get_json=None):
    """Name -> official website via Wikidata (free, official API, no key). Returns (site, label) or None."""
    get_json = get_json or _get_json
    q = urllib.parse.quote(name)
    for lang in ("en", "hi"):
        try:
            d = get_json("https://www.wikidata.org/w/api.php?action=wbsearchentities&format=json&limit=4"
                         "&language=%s&uselang=%s&search=%s" % (lang, lang, q))
        except Exception:
            continue
        for hit in d.get("search", []):
            try:
                e = get_json("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json"
                             "&props=claims|labels&ids=%s" % hit["id"])
                claims = e["entities"][hit["id"]]["claims"].get("P856", [])
                for c in claims:
                    site = c["mainsnak"]["datavalue"]["value"]
                    if site.startswith("http"):
                        return site, hit.get("label") or name
            except Exception:
                continue
    return None


def resolve(raw, known_names=None, fetch_fn=None, get_json=None):
    """-> dict(ok, url, name, icon, note). known_names: {name: url} of catalog tiles for fuzzy match."""
    fetch_fn = fetch_fn or fetch
    raw = (raw or "").strip()
    if not raw:
        return {"ok": False, "note": "कुछ लिखिए: लिंक या चैनल का नाम"}
    if not looks_like_url(raw) and not looks_like_url(normalize(raw)):
        # a plain name: first look in our own list, else a YouTube search tile
        if known_names:
            def k(x):
                return re.sub(r"[\W_]+", "", x.lower())
            keys = {k(n): n for n in known_names}
            q = k(raw)
            hit = None
            if len(q) >= 3:
                subs = [kn for kn in keys if q in kn or kn in q]
                if subs:
                    hit = keys[min(subs, key=len)]
                else:
                    m = difflib.get_close_matches(q, list(keys), n=1, cutoff=0.7)
                    hit = keys[m[0]] if m else None
            if hit:
                return {"ok": True, "url": known_names[hit], "name": hit, "icon": "",
                        "note": "सूची में मिल गया: " + hit}
        found = web_lookup(raw, get_json)
        if found:
            site, label = found
            r = resolve(site, None, fetch_fn)
            if r.get("ok"):
                r["name"] = label
                r["note"] = "वेब से आधिकारिक साइट मिली: " + r["url"]
                return r
        return {"ok": True, "url": yt_search(raw + " live"), "name": raw, "icon": "",
                "note": "वेब पर साइट नहीं मिली, इसलिए '%s' की YouTube खोज बना दी (Google/Bing बटन से खुद खोज सकते हैं)" % raw}
    cands = candidates(raw)
    fixed_from = normalize(raw)
    last = None
    for i, u in enumerate(cands):
        try:
            final, code, htm = fetch_fn(u)
        except Exception as ex:
            last = ex
            continue
        name, icon = meta(htm, final) if htm else (None, None)
        host = urllib.parse.urlsplit(final).netloc.replace("www.", "")
        name = name or host.split(".")[0].title()
        note = "लिंक सही था" if i == 0 and final.rstrip("/") == ("https://" + fixed_from).rstrip("/") else \
            "लिंक सुधारा: %s" % final
        if code in BLOCKED:
            note += " (साइट ने जाँच रोकी, पर ऐप में खुल सकती है)"
        return {"ok": True, "url": final, "name": name, "icon": icon or favicon_for(final), "note": note}
    return {"ok": False, "note": "लिंक नहीं खुला (%s). नाम लिखकर देखिए, मैं खोज बना दूँगा." % type(last).__name__}
