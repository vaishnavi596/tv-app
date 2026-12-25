"""TV Hub: category-wise tiles that open official free apps/sites.
Nothing is downloaded or re-streamed here. Groups, search, favourites, recent,
kids mode, language filters, own links, OTA catalog, link doctor."""
import json
import os
import pathlib
import random
import tempfile
import threading
import time
import traceback
import urllib.request

import flet as ft

try:
    import check_links
except Exception:
    check_links = None
try:
    import smartlink
except Exception:
    smartlink = None

try:
    from _build_version import BUILD
except Exception:
    BUILD = 0
HERE = pathlib.Path(__file__).parent
APK_URL = "https://github.com/vaishnavi596/tv-app/releases/download/test-latest/tv-hub.apk"
REL_API = "https://api.github.com/repos/vaishnavi596/tv-app/releases/tags/test-latest"
RAW = "https://raw.githubusercontent.com/vaishnavi596/tv-app/main/src/"
STORE = pathlib.Path(os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir())
MODES = {  # name: (cols, tile height, name size, tag size)
    "phone": ("फ़ोन", 3, 100, 13, 10),
    "big": ("बड़े अक्षर", 2, 130, 17, 13),
    "tv": ("TV", 4, 120, 16, 12),
}
PROFILES = ["मैं", "परिवार", "मेहमान"]
BG, CARD, SEL, TXT, DIM = "#0d1117", "#1b2230", "#ffb300", "#ffffff", "#9aa4b2"
GOOD, WARN, BAD = "#3fb950", "#d29922", "#f85149"
MARK = {"ok": "✓ ", "warn": "? ", "down": "✗ "}
MCOL = {"ok": GOOD, "warn": WARN, "down": BAD}
HIDE_AFTER_FAILS = 6  # server doctor runs every 6h -> ~1.5 days of failures

GROUPS = [
    ("न्यूज़", ["news", "regional"]),
    ("फिल्म/शो", ["movies", "hindi_movies", "romantic", "world_tv"]),
    ("बच्चे", ["cartoon", "kids_edu"]),
    ("खेल", ["sports", "w_sports"]),
    ("संगीत/ऑडियो", ["music", "bhakti", "radio", "podcast", "reels"]),
    ("ज्ञान", ["know", "w_docs"]),
    ("दुनिया", ["world_news", "w_us", "w_eu", "w_asia", "w_me", "w_latam", "w_neigh", "country_free"]),
]
LANGS = [("सभी भाषा", "all"), ("हिंदी", "hi"), ("अंग्रेज़ी", "en"), ("क्षेत्रीय/अन्य", "reg")]


def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def write_json(name, obj):
    """Persist app data atomically; report failures instead of hiding OTA cache errors."""
    try:
        STORE.mkdir(parents=True, exist_ok=True)
        target = STORE / name
        temp = STORE / (name + ".tmp")
        temp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        temp.replace(target)
        return True
    except Exception:
        try:
            (STORE / (name + ".tmp")).unlink(missing_ok=True)
        except Exception:
            pass
        return False


def load_data():
    return read_json(STORE / "catalog.json") or read_json(HERE / "catalog.json") or {}


def load_catalog():
    return load_data().get("categories", [])


def groups_from(data, cats):
    g = [(x["name"], x["ids"]) for x in data.get("groups", [])] or list(GROUPS)
    used = {i for _, ids in g for i in ids}
    rest = [c["id"] for c in cats if c["id"] not in used]
    if rest:
        g.append(("अन्य", rest))
    return g


def fetch(name):
    url = RAW + name + "?t=%d" % time.time()
    last_error = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "tv-hub/ota",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            })
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("invalid JSON object")
            return data
        except Exception as ex:
            last_error = ex
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise last_error


def fetch_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tv-hub"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def icon_src(t):
    if t.get("icon"):
        return t["icon"]
    try:
        import urllib.parse as up
        host = up.urlsplit(t["url"]).netloc
    except Exception:
        return ""
    if not host or "youtube.com" in host or "youtu.be" in host:
        return ""
    return "https://www.google.com/s2/favicons?domain=%s&sz=64" % host


def avatar(name):
    colors = ["#e53935", "#8e24aa", "#3949ab", "#00897b", "#f4511e", "#6d4c41", "#1e88e5", "#43a047"]
    ch = (name.strip()[:1] or "?").upper()
    return ft.Container(ft.Text(ch, size=11, weight=ft.FontWeight.BOLD, color="#ffffff"), width=20, height=20,
                        border_radius=10, alignment=ft.alignment.center,
                        bgcolor=colors[sum(map(ord, name)) % len(colors)])


def logo(t):
    src = icon_src(t)
    if not src:
        return avatar(t["name"])
    try:
        return ft.Image(src=src, width=20, height=20, fit=ft.ImageFit.CONTAIN, border_radius=4,
                        error_content=avatar(t["name"]))
    except Exception:
        return avatar(t["name"])


def tkey(t):
    return t["name"] + "|" + t["url"]


def app(page: ft.Page):
    cats = load_catalog()
    groups = groups_from(load_data(), cats)
    page.title = "TV Hub"
    page.bgcolor = BG
    page.padding = 10
    page.theme_mode = ft.ThemeMode.DARK
    st = {"g": 0, "c": 0, "t": 0, "zone": "grid", "age": 18, "lang": "all", "kids": False, "q": ""}
    health, hfails = {}, {}
    def rd(n, d):
        try:
            return (STORE / n).read_text(encoding="utf-8").strip() or d
        except Exception:
            return d

    prof = {"p": rd("profile.txt", PROFILES[0])}
    if prof["p"] not in PROFILES:
        prof["p"] = PROFILES[0]
    mode = {"m": rd("mode.txt", "phone")}
    if mode["m"] not in MODES:
        mode["m"] = "phone"

    def pf_(n):
        return n if prof["p"] == PROFILES[0] else "%d_%s" % (PROFILES.index(prof["p"]), n)

    def cs_get(key):
        try:
            v = page.client_storage.get("tvhub." + key)
            return json.loads(v) if isinstance(v, str) and v else None
        except Exception:
            return None

    def cs_set(key, obj):
        try:
            page.client_storage.set("tvhub." + key, json.dumps(obj, ensure_ascii=False))
        except Exception:
            pass

    save_err = {"e": ""}

    def sv(n, obj):
        # two independent stores: a file in app storage AND the phone's own key-value store
        try:
            STORE.mkdir(parents=True, exist_ok=True)
            (STORE / pf_(n)).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        except Exception as ex:
            save_err["e"] = "फ़ाइल-सेव नहीं हुई (%s)" % type(ex).__name__
        cs_set(pf_(n), obj)

    def ld(n):
        v = read_json(STORE / pf_(n))
        return v if v is not None else cs_get(pf_(n))

    def load_prof():
        return (list(ld("favs.json") or []), list(ld("recent.json") or []),
                list(ld("mine.json") or []), list(ld("hidden.json") or []),
                dict(ld("counts.json") or {}))

    favs, recent, mine, hidden, counts = [], [], [], [], {}
    favs[:], recent[:], mine[:], hidden[:] = load_prof()[:4]
    counts.update(load_prof()[4])
    seen = set(read_json(STORE / "seen.json") or [])
    newk = list(read_json(STORE / "new.json") or [])
    upd = {"build": 0}
    last_report = {"text": ""}

    group_row = ft.Row(spacing=6, scroll=ft.ScrollMode.AUTO)
    sub_row = ft.Row(spacing=6, scroll=ft.ScrollMode.AUTO)
    grid = ft.Column(spacing=10, expand=True, scroll=ft.ScrollMode.AUTO)
    status = ft.Text("", color=DIM, size=12)
    report_box = ft.Text("", size=11, color=TXT, selectable=True)
    report_wrap = ft.Container(ft.Column([report_box], scroll=ft.ScrollMode.AUTO), visible=False,
                               bgcolor=CARD, border_radius=10, padding=10, height=200)
    group_boxes, sub_boxes, tile_boxes, tag_texts = [], [], [], []
    lang_boxes = []

    def ui():
        m = MODES[mode["m"]]
        return m[1], m[2], m[3], m[4]

    # ---------- data helpers ----------
    def all_tiles():
        d = {}
        for c in cats:
            for t in c["tiles"]:
                d[tkey(t)] = t
        for t in mine:
            d[tkey(t)] = t
        return d

    def tile_ok(t, show_hidden=False):
        if not show_hidden and (tkey(t) in hidden or hfails.get(t["url"], 0) >= HIDE_AFTER_FAILS):
            return False
        if st["kids"] and t.get("age", 0) > 7:
            return False
        if t.get("age", 0) >= 18 and not st.get("adult_unlocked", False):
            return False
        lg = t.get("lang", "any")
        return st["lang"] == "all" or lg in ("any", st["lang"])

    def virtual(cid):
        at = all_tiles()
        if cid == "fav":
            return {"name": "⭐ पसंदीदा", "tiles": [at[k] for k in favs if k in at]}
        if cid == "recent":
            return {"name": "🕘 हाल में", "tiles": [at[k] for k in reversed(recent) if k in at]}
        if cid == "mine":
            return {"name": "📁 मेरे लिंक", "tiles": list(reversed(mine))}
        if cid == "today":
            pool = sorted((t for t in at.values() if tile_ok(t)), key=tkey)
            rg = random.Random(time.strftime("%Y-%m-%d") + prof["p"])
            return {"name": "🔥 आज क्या देखें", "tiles": rg.sample(pool, min(12, len(pool)))}
        if cid == "top":
            ks = sorted((k for k in counts if k in at), key=lambda k: -counts[k])[:30]
            return {"name": "📈 ज़्यादा खोले", "tiles": [at[k] for k in ks]}
        if cid == "new":
            return {"name": "🆕 नए", "tiles": [at[k] for k in newk if k in at]}
        if cid == "hidden":
            return {"name": "🙈 छिपे", "tiles": [at[k] for k in hidden if k in at], "show_hidden": True}
        q = st["q"].strip().lower()
        return {"name": "🔍 खोज", "tiles": [t for t in at.values()
                                           if q in t["name"].lower() or q in t.get("tag", "").lower()]}

    def has_visible(ids):
        return any(c["id"] in ids and any(tile_ok(t) for t in c["tiles"]) for c in cats)

    def vgroups():
        return [g for g in groups if (g[0] == "18+ मनोरंजन" and not st["kids"]) or has_visible(g[1])]

    def group_names():
        return ["मेरे"] + [g[0] for g in vgroups()]

    def subcats():
        if st["q"].strip():
            return [virtual("search")]
        if st["g"] == 0:
            return [virtual("mine"), virtual("today"), virtual("fav"), virtual("recent"), virtual("top"),
                    virtual("new"), virtual("hidden")]
        vg = vgroups()
        if st["g"] - 1 >= len(vg):
            st["g"] = 1
            vg = vgroups()
            if not vg:
                return []
        ids = vg[st["g"] - 1][1]
        out = []
        for cid in ids:
            for c in cats:
                if c["id"] == cid and any(tile_ok(t) for t in c["tiles"]):
                    out.append(c)
        return out

    def cur_tiles():
        sc = subcats()
        if not sc:
            return []
        st["c"] = min(st["c"], len(sc) - 1)
        sh = sc[st["c"]].get("show_hidden", False)
        return [t for t in sc[st["c"]]["tiles"] if tile_ok(t, sh)]

    def tag_for(t):
        s = health.get(t["url"])
        return (MARK.get(s, "") + t.get("tag", "")), MCOL.get(s, DIM)

    # ---------- painting ----------
    def paint():
        for i, b in enumerate(group_boxes):
            on = i == st["g"] and not st["q"].strip()
            b.bgcolor = SEL if on else CARD
            b.content.color = "#000000" if on else TXT
        for i, b in enumerate(sub_boxes):
            on = i == st["c"]
            b.bgcolor = SEL if on else "#2a3345"
            b.border = ft.border.all(3, SEL if (on and st["zone"] == "cat") else "transparent")
            b.content.color = "#000000" if on else TXT
        for i, b in enumerate(tile_boxes):
            on = st["zone"] == "grid" and i == st["t"]
            b.border = ft.border.all(4, SEL if on else "transparent")
            b.scale = 1.04 if on else 1.0
        for v, b in lang_boxes:
            b.bgcolor = SEL if v == st["lang"] else CARD
            b.content.color = "#000000" if v == st["lang"] else TXT
        page.update()

    def build_groups():
        group_boxes.clear()
        for i, n in enumerate(group_names()):
            group_boxes.append(ft.Container(
                ft.Text(n, size=14, weight=ft.FontWeight.BOLD, color=TXT),
                padding=ft.padding.symmetric(horizontal=12, vertical=8), border_radius=18,
                bgcolor=CARD, on_click=lambda e, i=i: pick_group(i)))
        group_row.controls = group_boxes

    def build_subs():
        sub_boxes.clear()
        for i, c in enumerate(subcats()):
            sub_boxes.append(ft.Container(
                ft.Text(c["name"], size=12, weight=ft.FontWeight.BOLD, color=TXT),
                padding=ft.padding.symmetric(horizontal=10, vertical=6), border_radius=14,
                bgcolor="#2a3345", on_click=lambda e, i=i: pick_sub(i)))
        sub_row.controls = sub_boxes

    def build_grid():
        tile_boxes.clear()
        tag_texts.clear()
        grid.controls.clear()
        tiles = cur_tiles()
        for i, t in enumerate(tiles):
            txt, col = tag_for(t)
            star = ("⭐ " if tkey(t) in favs else "") + ("🆕 " if tkey(t) in newk else "")
            tg = ft.Text(txt, size=ui()[3], color=col, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
            tag_texts.append(tg)
            tile_boxes.append(ft.Container(
                content=ft.Column([
                    logo(t),
                    ft.Text(star + t["name"], size=ui()[2], weight=ft.FontWeight.BOLD, color=TXT,
                            max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), tg,
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=4),
                bgcolor=CARD, border_radius=12, padding=8, height=ui()[1],
                expand=True, animate_scale=120,
                on_click=lambda e, i=i: open_tile(i),
                on_long_press=lambda e, i=i: tile_menu(i)))
        for r in range(0, len(tile_boxes), ui()[0]):
            row = tile_boxes[r:r + ui()[0]]
            while len(row) < ui()[0]:
                row = row + [ft.Container(expand=True)]
            grid.controls.append(ft.Row(row, spacing=10))
        if not tiles:
            if st["q"].strip():
                grid.controls.append(ft.Text("'%s' से कोई चैनल नहीं मिला, दूसरा नाम लिखकर खोजें।" % st["q"].strip(), size=12, color=DIM))
            else:
                grid.controls.append(ft.Text(("यहाँ अभी कोई लिंक नहीं। नीचे '+ लिंक' दबाकर जोड़िए" if st["g"] == 0 and st["c"] == 0
                                              else "यहाँ कुछ नहीं है। (फ़िल्टर बदलिए, या टाइल को देर तक दबाकर मेन्यू से ⭐ बनाइए)"),
                                             size=12, color=DIM))
        st["t"] = min(st["t"], max(0, len(tiles) - 1))

    def rebuild(reset=True):
        if reset:
            st["c"], st["t"] = 0, 0
        build_groups()
        build_subs()
        build_grid()
        paint()

    def refresh_tags():
        for t, tg in zip(cur_tiles(), tag_texts):
            tg.value, tg.color = tag_for(t)

    # ---------- actions ----------
    def pick_group(i):
        vg = vgroups()
        if i > 0 and i - 1 < len(vg) and vg[i - 1][0] == "18+ मनोरंजन":
            if st["kids"]:
                status.value = "बच्चे मोड में 18+ सेक्शन बंद है"
                page.update()
                return
            pin = STORE / "adult_pin.txt"
            def unlock(v):
                if not pin.exists():
                    pin.write_text(v, encoding="utf-8")
                    status.value = "18+ PIN बनाया गया — यह PIN सुरक्षित रखें"
                else:
                    good = pin.read_text(encoding="utf-8").strip()
                    if v != good:
                        status.value = "गलत 18+ PIN"
                        page.update()
                        return
                    status.value = "18+ सेक्शन अनलॉक हुआ"
                st["adult_unlocked"] = True
                st["g"], st["q"] = i, ""
                search.value = ""
                rebuild()
            pin_dialog("18+ सेक्शन का PIN डालें" if pin.exists() else "18+ के लिए नया 4-अंकीय PIN बनाइए", unlock)
            return
        st["g"], st["q"] = i, ""
        search.value = ""
        rebuild()

    def pick_sub(i):
        st["c"], st["t"] = i, 0
        build_grid()
        paint()

    def set_lang(v):
        st["lang"] = v
        rebuild()

    def on_search(e):
        st["q"] = search.value or ""
        rebuild()

    def open_tile(i):
        tiles = cur_tiles()
        if not tiles or i >= len(tiles):
            return
        st["t"], st["zone"] = i, "grid"
        t = tiles[i]
        k = tkey(t)
        if k in recent:
            recent.remove(k)
        recent.append(k)
        del recent[:-30]
        sv("recent.json", recent)
        counts[k] = counts.get(k, 0) + 1
        sv("counts.json", counts)
        if k in newk:
            newk.remove(k)
            write_json("new.json", newk)
        status.value = "खुल रहा है: " + t["name"]
        paint()
        try:
            page.launch_url(t["url"])
        except Exception as ex:
            status.value = "नहीं खुला: %s" % ex
            page.update()

    def toggle_fav(i):
        tiles = cur_tiles()
        if not tiles or i >= len(tiles):
            return
        k = tkey(tiles[i])
        if k in favs:
            favs.remove(k)
            status.value = "पसंदीदा से हटाया: " + tiles[i]["name"]
        else:
            favs.append(k)
            status.value = "⭐ पसंदीदा में जोड़ा: " + tiles[i]["name"]
        sv("favs.json", favs)
        build_grid()
        paint()

    def move(dx, dy):
        n = len(cur_tiles())
        if st["zone"] == "cat":
            sc = subcats()
            if dx and sc:
                st["c"] = (st["c"] + dx) % len(sc)
                st["t"] = 0
                build_grid()
            elif dy > 0 and n:
                st["zone"] = "grid"
        else:
            t = st["t"] + dx + dy * ui()[0]
            if dy < 0 and t < 0:
                st["zone"] = "cat"
            elif 0 <= t < n:
                st["t"] = t
        paint()

    def ok():
        if st["zone"] == "grid":
            open_tile(st["t"])
        else:
            st["zone"] = "grid"
            paint()

    def on_key(e: ft.KeyboardEvent):
        k = e.key
        if k == "Arrow Left": move(-1, 0)
        elif k == "Arrow Right": move(1, 0)
        elif k == "Arrow Up": move(0, -1)
        elif k == "Arrow Down": move(0, 1)
        elif k in ("Enter", "Select"): ok()

    page.on_keyboard_event = on_key

    # ---------- tile menu (long press) ----------
    def reload_view(msg=None):
        if msg:
            status.value = msg
        build_subs()
        build_grid()
        paint()

    def tile_menu(i):
        tiles = cur_tiles()
        if not tiles or i >= len(tiles):
            return
        t = tiles[i]
        k = tkey(t)
        is_mine = any(tkey(m) == k for m in mine)

        def close():
            dlg.open = False
            page.update()

        def act(fn):
            def h(ev):
                close()
                fn()
            return h

        def do_fav():
            toggle_fav(i)

        def do_hide():
            if k in hidden:
                hidden.remove(k)
                sv("hidden.json", hidden)
                reload_view("फिर दिखाया: " + t["name"])
            else:
                hidden.append(k)
                sv("hidden.json", hidden)
                reload_view("छिपा दिया: %s (मेरे → 🙈 छिपे में मिलेगा)" % t["name"])

        def do_store():
            try:
                page.launch_url("https://play.google.com/store/apps/details?id=" + t["pkg"])
                status.value = "Play Store खुल रहा है: " + t["name"]
            except Exception as ex:
                status.value = "नहीं खुला: %s" % ex
            page.update()

        def do_copy():
            page.set_clipboard(t["url"])
            status.value = "लिंक कॉपी हुआ"
            page.update()

        def do_delete():
            mine[:] = [m for m in mine if tkey(m) != k]
            sv("mine.json", mine)
            if k in favs:
                favs.remove(k)
                sv("favs.json", favs)
            reload_view("हटा दिया: " + t["name"])

        def do_rename():
            nf = ft.TextField(label="नया नाम", value=t["name"], dense=True, autofocus=True)

            def save(ev):
                nn = (nf.value or "").strip()
                d2.open = False
                page.update()
                if not nn:
                    return
                for m in mine:
                    if tkey(m) == k:
                        m["name"] = nn
                sv("mine.json", mine)
                if k in favs:
                    favs[favs.index(k)] = tkey({"name": nn, "url": t["url"]})
                    sv("favs.json", favs)
                reload_view("नाम बदला: " + nn)

            d2 = ft.AlertDialog(title=ft.Text("नाम बदलें"), content=nf,
                                actions=[ft.TextButton("सेव", on_click=save)])
            page.open(d2)

        items = [ft.TextButton("⭐ पसंदीदा से हटाओ" if k in favs else "⭐ पसंदीदा बनाओ", on_click=act(do_fav)),
                 ft.TextButton("👁 फिर दिखाओ" if k in hidden else "🙈 छिपाओ", on_click=act(do_hide))]
        if t.get("pkg"):
            items.append(ft.TextButton("⬇ Play Store से ऐप इंस्टॉल/खोलें", on_click=act(do_store)))
        items.append(ft.TextButton("📋 लिंक कॉपी करो", on_click=act(do_copy)))
        if is_mine:
            items.append(ft.TextButton("✏ नाम बदलो", on_click=act(do_rename)))
            items.append(ft.TextButton("🗑 हटाओ", on_click=act(do_delete)))
        dlg = ft.AlertDialog(title=ft.Text(t["name"], size=16), content=ft.Column(items, tight=True, spacing=0),
                             actions=[ft.TextButton("बंद", on_click=lambda ev: close())])
        page.open(dlg)

    # ---------- backup / restore ----------
    def do_backup(e=None):
        page.set_clipboard(json.dumps({"favs": favs, "mine": mine, "hidden": hidden, "counts": counts}, ensure_ascii=False))
        status.value = "बैकअप कॉपी हो गया — कहीं (जैसे WhatsApp 'खुद को संदेश') चिपकाकर रख लीजिए"
        page.update()

    def do_restore(e=None):
        tf = ft.TextField(label="बैकअप यहाँ चिपकाइए", multiline=True, min_lines=3, max_lines=6, dense=True)

        def go(ev):
            dlg.open = False
            page.update()
            try:
                data = json.loads(tf.value or "")
                for k in data.get("favs", []):
                    if k not in favs:
                        favs.append(k)
                for k in data.get("hidden", []):
                    if k not in hidden:
                        hidden.append(k)
                have = {m["url"] for m in mine}
                for m in data.get("mine", []):
                    if m.get("url") not in have and m.get("name"):
                        mine.append(m)
                for k, v in (data.get("counts") or {}).items():
                    if isinstance(v, int):
                        counts[k] = max(counts.get(k, 0), v)
                sv("counts.json", counts)
                sv("favs.json", favs)
                sv("hidden.json", hidden)
                sv("mine.json", mine)
                reload_view("बैकअप वापस आ गया ✓")
            except Exception:
                status.value = "बैकअप पढ़ नहीं पाया — पूरा चिपकाइए"
                page.update()

        dlg = ft.AlertDialog(title=ft.Text("बैकअप वापस लाएँ"), content=tf,
                             actions=[ft.TextButton("वापस लाओ", on_click=go)])
        page.open(dlg)

    # ---------- own link ----------
    def add_link(e=None):
        inp = ft.TextField(label="लिंक या चैनल का नाम (जैसा भी हो)", dense=True, autofocus=True)
        msg = ft.Text("टूटा-फूटा लिंक भी चलेगा; मैं सुधार दूँगा। सिर्फ़ नाम लिखें तो खोज बना दूँगा।",
                      size=12, color=DIM)

        def run(save):
            raw = (inp.value or "").strip()
            if not raw:
                msg.value = "पहले लिंक या साइट का नाम लिखिए"
                page.update()
                return

            # A pasted URL is a user-supplied destination: save/open it directly.
            # Do not require the app server to fetch it first; many legitimate sites
            # block automated requests (403/anti-bot) while still opening in a browser.
            import urllib.parse as up
            is_url = (" " not in raw and ("." in raw or raw.lower().startswith(("http://", "https://", "www."))))
            if is_url:
                cleaned = raw.strip().strip("\\\"'<>()[]")
                if cleaned.lower().startswith("www."):
                    cleaned = "https://" + cleaned
                elif not cleaned.lower().startswith(("http://", "https://")):
                    cleaned = "https://" + cleaned
                parsed = up.urlsplit(cleaned)
                if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
                    msg.value = "लिंक सही नहीं है — पूरा https:// वाला लिंक डालें"
                    page.update()
                    return
                if save:
                    if not any(m.get("url") == cleaned for m in mine):
                        mine.append({"name": parsed.netloc.replace("www.", ""), "url": cleaned,
                                     "tag": "मेरा लिंक", "age": 0, "lang": "any", "icon": ""})
                        sv("mine.json", mine)
                    msg.value = "✓ लिंक जुड़ गया — 📁 मेरे लिंक में सबसे ऊपर है"
                    dlg.open = False
                    goto_mine()
                    status.value = save_err["e"] or "✓ लिंक सेव हुआ — 📁 मेरे लिंक में सबसे ऊपर"
                    page.update()
                else:
                    msg.value = "ब्राउज़र में खोल रहा हूँ: " + parsed.netloc
                    page.update()
                    try:
                        page.launch_url(cleaned)
                    except Exception as ex:
                        msg.value = "लिंक खोलने में ऐप त्रुटि: %s" % ex
                        page.update()
                return

            if smartlink is None:
                msg.value = "स्मार्ट-लिंक मॉड्यूल नहीं मिला"
                page.update()
                return
            msg.value = "नाम से आधिकारिक साइट खोज रहा हूँ…"
            page.update()

            def work():
                known = {t["name"]: t["url"] for c in cats for t in c["tiles"]}
                try:
                    r = smartlink.resolve(raw, known)
                except Exception as ex:
                    r = {"ok": False, "note": "गड़बड़ी: %s" % type(ex).__name__}
                if not r.get("ok"):
                    msg.value = r.get("note", "")
                    page.update()
                    return
                if save:
                    if not any(m["url"] == r["url"] for m in mine):
                        mine.append({"name": r["name"], "url": r["url"], "tag": "मेरा लिंक", "age": 0,
                                     "lang": "any", "icon": r.get("icon", "")})
                        sv("mine.json", mine)
                    msg.value = "✓ जुड़ गया: %s — %s  (📁 मेरे लिंक में सबसे ऊपर)" % (r["name"], r["note"])
                    dlg.open = False
                    goto_mine()
                    status.value = save_err["e"] or "✓ %s सेव हुआ — 📁 मेरे लिंक में सबसे ऊपर" % r["name"]
                    page.update()
                else:
                    msg.value = "खोल रहा हूँ: %s — %s" % (r["name"], r["note"])
                    page.update()
                    try:
                        page.launch_url(r["url"])
                    except Exception as ex:
                        msg.value = "नहीं खुला: %s" % ex
                        page.update()

            threading.Thread(target=work, daemon=True).start()

        def close(ev):
            dlg.open = False
            page.update()

        def web(engine):
            q = (inp.value or "").strip()
            if not q:
                msg.value = "पहले कुछ लिखिए"
                page.update()
                return
            import urllib.parse as up
            u = (("https://www.google.com/search?q=" if engine == "g" else "https://www.bing.com/search?q=")
                 + up.quote(q + " official website"))
            msg.value = "खोज खुल रही है — सही साइट का लिंक कॉपी करके यहाँ चिपकाइए"
            page.update()
            page.launch_url(u)

        def mkb(label, fn):
            return ft.Container(ft.Text(label, size=14, weight=ft.FontWeight.BOLD, color="#000000"),
                                padding=ft.padding.symmetric(horizontal=14, vertical=9), border_radius=16,
                                bgcolor=SEL if label in ("जोड़ो", "खोलो") else "#8ab4f8", on_click=lambda ev: fn())

        inp.filled = True
        inp.bgcolor = "#1b2230"
        inp.border_color = SEL
        inp.color = TXT
        inp.text_size = 14
        inp.width = 300
        dlg = ft.AlertDialog(
            title=ft.Text("लिंक जोड़ें / खोलें", size=18),
            content=ft.Column([inp, msg,
                               ft.Row([mkb("जोड़ो", lambda: run(True)), mkb("खोलो", lambda: run(False)),
                                       mkb("Google", lambda: web("g")), mkb("Bing", lambda: web("b")),
                                       mkb("बंद", lambda: close(None))], spacing=8, run_spacing=8, wrap=True)],
                              tight=True, spacing=10, scroll=ft.ScrollMode.AUTO, width=300),
            inset_padding=ft.padding.symmetric(horizontal=16, vertical=10), scrollable=True)
        page.open(dlg)

    # ---------- 18+ discovery and improvement ----------
    def adult_discovery(e=None):
        q = ft.TextField(label="चैनल / वेबसाइट / देश खोजें", hint_text="उदा. official adult TV streaming Europe",
                         dense=True, autofocus=True, expand=True)
        info = ft.Text("यह खोज आधिकारिक वेबसाइटें ढूँढने में मदद करेगी। मुफ्त, पेड, देश-उपलब्धता और ब्राउज़र प्लेबैक अलग से जाँचें।",
                       size=12, color=DIM)
        checklist = ft.Text("जोड़ने से पहले जाँचें: आधिकारिक डोमेन • सार्वजनिक वेब प्लेयर • मुफ्त/पेड • देश की उपलब्धता • 18+ नियम",
                            size=11, color=TXT)
        def search_web(engine):
            term = (q.value or "").strip()
            if not term:
                info.value = "पहले चैनल, वेबसाइट या देश लिखें"
                page.update()
                return
            import urllib.parse as up
            suffix = " official website streaming live TV subscription availability"
            base = "https://www.google.com/search?q=" if engine == "g" else "https://www.bing.com/search?q="
            page.launch_url(base + up.quote(term + suffix))
            info.value = "ब्राउज़र में खोज खुली। सही आधिकारिक लिंक मिलने पर '+ लिंक' से अपने लिंक में जोड़ें।"
            page.update()
        def add_candidate(ev):
            dlg.open = False
            page.update()
            add_link()
        def close(ev):
            dlg.open = False
            page.update()
        dlg = ft.AlertDialog(title=ft.Text("18+ चैनल खोजें और सुधारें"),
            content=ft.Column([q, info, checklist,
                ft.Text("आगे क्या जोड़ना चाहिए", weight=ft.FontWeight.BOLD, color=SEL),
                ft.Text("1. मुफ्त आधिकारिक लाइव टीवी\n2. आधिकारिक पेड टीवी प्लेयर\n3. वीडियो ऑन डिमांड\n4. देश के अनुसार उपलब्ध सेवाएँ\n5. टूटे/रीडायरेक्ट लिंक का सुधार", size=12, color=TXT),
                ft.Row([chip("Google", lambda: search_web("g")), chip("Bing", lambda: search_web("b"))], wrap=True),
                ft.Row([chip("+ लिंक जोड़ें", add_candidate), chip("बंद", close)], wrap=True)
            ], tight=True, spacing=9, scroll=ft.ScrollMode.AUTO, width=320),
            inset_padding=ft.padding.symmetric(horizontal=16, vertical=10), scrollable=True)
        page.open(dlg)

    # ---------- kids mode (PIN) ----------
    def pin_dialog(title, done):
        pf = ft.TextField(label="4 अंक का PIN", password=True, keyboard_type=ft.KeyboardType.NUMBER,
                          max_length=4, dense=True)

        def go(ev):
            v = (pf.value or "").strip()
            dlg.open = False
            page.update()
            if len(v) == 4 and v.isdigit():
                done(v)
            else:
                status.value = "PIN 4 अंक का होना चाहिए"
                page.update()

        dlg = ft.AlertDialog(title=ft.Text(title), content=pf, actions=[ft.TextButton("ठीक", on_click=go)])
        page.open(dlg)

    def apply_kids(on):
        st["kids"] = on
        st["adult_unlocked"] = False
        if on:
            st["lang"] = "all"
        filters.visible = not on
        tools.visible = not on
        prof_btn.visible = not on
        kids_btn.content.value = "बच्चे: चालू" if on else "बच्चे मोड"
        kids_btn.bgcolor = GOOD if on else CARD
        names = group_names()
        st["g"] = (names.index("बच्चे") if "बच्चे" in names else 1) if on else 1
        rebuild()

    def kids_click(e=None):
        pin = (STORE / "pin.txt")
        if not st["kids"]:
            if pin.exists():
                apply_kids(True)
            else:
                def setp(v):
                    pin.write_text(v, encoding="utf-8")
                    status.value = "PIN सेव हुआ — बच्चे मोड बंद करने के लिए यही PIN चाहिए"
                    apply_kids(True)
                pin_dialog("बच्चों के लिए नया PIN बनाइए", setp)
        else:
            def chk(v):
                try:
                    good = pin.read_text(encoding="utf-8").strip()
                except Exception:
                    good = ""
                if v == good:
                    apply_kids(False)
                else:
                    status.value = "गलत PIN"
                    page.update()
            pin_dialog("बच्चे मोड बंद करने का PIN", chk)

    # ---------- profiles / view mode / app update ----------
    def goto_mine():
        st["g"], st["q"], st["zone"] = 0, "", "grid"
        search.value = ""
        rebuild()

    def switch_profile(e=None):
        i = (PROFILES.index(prof["p"]) + 1) % len(PROFILES)
        prof["p"] = PROFILES[i]
        try:
            (STORE / "profile.txt").write_text(prof["p"], encoding="utf-8")
        except Exception:
            pass
        a = load_prof()
        favs[:], recent[:], mine[:], hidden[:] = a[:4]
        counts.clear()
        counts.update(a[4])
        prof_btn.content.value = "👤 " + prof["p"]
        status.value = "प्रोफ़ाइल: %s (पसंदीदा/हाल/गिनती अलग)" % prof["p"]
        rebuild()

    def switch_mode(e=None):
        ks = list(MODES)
        mode["m"] = ks[(ks.index(mode["m"]) + 1) % len(ks)]
        try:
            (STORE / "mode.txt").write_text(mode["m"], encoding="utf-8")
        except Exception:
            pass
        mode_btn.content.value = "🔍 " + MODES[mode["m"]][0]
        rebuild(False)

    def app_update(e=None):
        page.launch_url(APK_URL)
        status.value = "APK डाउनलोड खुल रहा है — खत्म होने पर खोलकर इंस्टॉल दबाइए (डेटा बना रहेगा)"
        page.update()

    # ---------- OTA + doctor ----------
    ota_lock = threading.Lock()

    def ota():
        if not ota_lock.acquire(False):
            status.value = "OTA अपडेट पहले से चल रहा है…"
            page.update()
            return
        msg = ["OTA जाँच शुरू…"]
        try:
            d = fetch("catalog.json")
            remote_count = sum(len(c.get("tiles", [])) for c in d.get("categories", []))
            if not d.get("categories") or remote_count < 1:
                raise ValueError("कैटलॉग खाली या अमान्य है")
            cats[:] = d["categories"]
            groups[:] = groups_from(d, cats)
            saved = write_json("catalog.json", d)
            cached = read_json(STORE / "catalog.json") if saved else None
            if not saved or not cached or len(cached.get("categories", [])) != len(cats):
                msg.append("कैटलॉग डाउनलोड हुआ (%d टाइल), पर फोन में सेव नहीं हुआ" % remote_count)
            else:
                msg.append("सूची अपडेट ✓ (%d टाइल, %d श्रेणियाँ)" % (remote_count, len(cats)))
            keys = {tkey(t) for c in cats for t in c.get("tiles", [])}
            if not (STORE / "seen.json").exists():
                seen.update(keys)
            else:
                for k in keys - seen:
                    if k not in newk:
                        newk.append(k)
                seen.update(keys)
            del newk[:-40]
            write_json("seen.json", sorted(seen))
            write_json("new.json", newk)
        except Exception as ex:
            msg.append("कैटलॉग OTA विफल: %s — इंटरनेट/नेटवर्क जाँचें" % (str(ex)[:140] or type(ex).__name__))
        try:
            h = fetch("health.json")
            for u, r in h.get("urls", {}).items():
                hfails[u] = r.get("fails", 0)
                health.setdefault(u, "down" if r.get("fails", 0) >= 3 else r.get("s"))
            msg.append("सर्वर जाँच: " + str(h.get("checked", "")))
        except Exception as ex:
            msg.append("सर्वर जाँच उपलब्ध नहीं (%s)" % type(ex).__name__)
        try:
            r = fetch_url(REL_API)
            import re as _re
            m = _re.search(r"build ([0-9]+)", r.get("name", ""))
            upd["build"] = int(m.group(1)) if m else 0
            if BUILD and upd["build"] > BUILD:
                msg.append("🔔 नया ऐप-वर्ज़न %d तैयार (अभी %d) — नीचे 'ऐप अपडेट' दबाइए" % (upd["build"], BUILD))
                upd_btn.visible = True
        except Exception:
            pass
        status.value = " • ".join(msg)
        try:
            rebuild(False)
        finally:
            ota_lock.release()

    def doctor(e=None):
        if check_links is None:
            status.value = "जाँच मॉड्यूल नहीं मिला"
            page.update()
            return
        status.value = "जाँच चल रही है… (2-3 मिनट)"
        page.update()

        def work():
            try:
                allc = cats + [{"name": "मेरे लिंक", "tiles": mine}]
                res = check_links.run(allc)
                for url, result in res.items():
                    health[url] = result.get("s", "warn")
                down, warn, okc = [], [], 0
                for category in allc:
                    for tile in category.get("tiles", []):
                        url = (tile.get("url") or "").strip()
                        result = res.get(url, {"s": "warn", "reason": "जाँच परिणाम नहीं मिला"})
                        state = result.get("s", "warn")
                        label = "%s / %s" % (category.get("name", "—"), tile.get("name", "—"))
                        detail = result.get("reason") or ("HTTP " + str(result.get("code")))
                        if state == "down":
                            down.append("✗ %s  [%s]" % (label, detail))
                        elif state == "warn":
                            warn.append("? %s  [%s]" % (label, detail))
                        else:
                            okc += 1
                duplicates = check_links.duplicate_urls(allc)
                unique_count = len(res)
                tile_count = sum(len(c.get("tiles", [])) for c in allc)
                duplicate_lines = []
                for url, names in list(duplicates.items())[:30]:
                    duplicate_lines.append("• %s — %s" % (url, "; ".join(names)))
                lines = [
                    "डॉक्टर रिपोर्ट %s" % time.strftime("%d-%m %H:%M"),
                    "टाइल: %d | अलग URL: %d | डुप्लिकेट URL: %d" % (tile_count, unique_count, len(duplicates)),
                    "ठीक टाइल: %d | जाँच-अनिश्चित(?): %d | निश्चित रूप से अनुपलब्ध(✗): %d" %
                    (okc, len(warn), len(down)),
                    "", "--- निश्चित रूप से अनुपलब्ध (404/410) ---"
                ] + (down or ["कोई नहीं"]) + [
                    "", "--- जाँच-अनिश्चित (ब्लॉक/टाइमआउट/सर्वर त्रुटि) ---"
                ] + (warn or ["कोई नहीं"]) + [
                    "", "--- डुप्लिकेट URL ---"
                ] + (duplicate_lines or ["कोई नहीं"]) + [
                    "", "ध्यान: HTTP जाँच केवल वेबसाइट तक पहुँच बताती है; इससे लाइव चैनल/वीडियो चलने की पुष्टि नहीं होती।"
                ]
                last_report["text"] = "\n".join(lines)
                report_box.value = last_report["text"]
                report_wrap.visible = True
                status.value = "जाँच पूरी: %d अनुपलब्ध, %d अनिश्चित, %d डुप्लिकेट" % (
                    len(down), len(warn), len(duplicates))
                refresh_tags()
                paint()
            except Exception as ex:
                status.value = "Link Doctor विफल: %s" % type(ex).__name__
                page.update()

        threading.Thread(target=work, daemon=True).start()

    def copy_report(e=None):
        if last_report["text"]:
            page.set_clipboard(last_report["text"])
            status.value = "रिपोर्ट कॉपी हो गई"
            page.update()

    def toggle_report(e=None):
        report_wrap.visible = not report_wrap.visible
        page.update()

    # ---------- layout ----------
    def chip(label, fn, size=12):
        return ft.Container(ft.Text(label, size=size, weight=ft.FontWeight.BOLD, color=TXT),
                            padding=ft.padding.symmetric(horizontal=10, vertical=6), border_radius=14,
                            bgcolor=CARD, on_click=lambda e: fn())

    for lab, v in (load_data().get("langs") or LANGS):
        lang_boxes.append((v, chip(lab, lambda v=v: set_lang(v))))
    filters = ft.Row([ft.Text("भाषा:", size=12, color=DIM)] + [b for _, b in lang_boxes], spacing=6, wrap=True)

    def btn(label, fn, w=56):
        return ft.Container(ft.Text(label, size=18 if len(label) < 3 else 13, color=TXT, weight=ft.FontWeight.BOLD),
                            width=w, height=44, alignment=ft.alignment.center,
                            bgcolor=CARD, border_radius=22, on_click=lambda e: fn())

    remote = ft.Row([
        btn("‹", lambda: move(-1, 0)), btn("˄", lambda: move(0, -1)),
        btn("OK", ok), btn("˅", lambda: move(0, 1)), btn("›", lambda: move(1, 0)),
    ], alignment=ft.MainAxisAlignment.CENTER, spacing=6, wrap=True)
    tools = ft.Row([btn("जाँच", doctor, 64), btn("रिपोर्ट", toggle_report, 72), btn("कॉपी", copy_report, 60),
                    btn("अपडेट", lambda: threading.Thread(target=ota, daemon=True).start(), 72),
                    btn("18+ खोज", adult_discovery, 76), btn("+ लिंक", add_link, 70), btn("बैकअप", do_backup, 66), btn("रिस्टोर", do_restore, 72)],
                   alignment=ft.MainAxisAlignment.CENTER, spacing=6, wrap=True)

    search = ft.TextField(hint_text="खोजें…", dense=True, height=38, text_size=13, expand=True,
                          content_padding=ft.padding.symmetric(horizontal=10, vertical=4),
                          on_change=on_search, border_radius=18)
    kids_btn = ft.Container(ft.Text("बच्चे मोड", size=12, weight=ft.FontWeight.BOLD, color=TXT),
                            padding=ft.padding.symmetric(horizontal=10, vertical=8), border_radius=16,
                            bgcolor=CARD, on_click=kids_click)

    prof_btn = ft.Container(ft.Text("👤 " + prof["p"], size=12, weight=ft.FontWeight.BOLD, color=TXT),
                            padding=ft.padding.symmetric(horizontal=10, vertical=8), border_radius=16,
                            bgcolor=CARD, on_click=switch_profile)
    mode_btn = ft.Container(ft.Text("🔍 " + MODES[mode["m"]][0], size=12, weight=ft.FontWeight.BOLD, color=TXT),
                            padding=ft.padding.symmetric(horizontal=10, vertical=8), border_radius=16,
                            bgcolor=CARD, on_click=switch_mode)
    upd_btn = ft.Container(ft.Text("⬇ ऐप अपडेट", size=13, weight=ft.FontWeight.BOLD, color="#000000"),
                           padding=ft.padding.symmetric(horizontal=12, vertical=8), border_radius=16,
                           bgcolor=SEL, on_click=app_update, visible=False)

    page.add(ft.SafeArea(ft.Column([
        ft.Row([ft.Text("TV Hub", size=18, weight=ft.FontWeight.BOLD, color=SEL), search, kids_btn],
               vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        ft.Row([prof_btn, mode_btn, upd_btn], spacing=8, wrap=True),
        group_row, sub_row, filters, grid, status, report_wrap,
        ft.Text("सिर्फ़ आधिकारिक फ्री ऐप/साइट खुलती हैं। हब में कुछ डाउनलोड या स्ट्रीम नहीं होता। टाइल देर तक दबाएँ = मेन्यू (⭐ छिपाओ इंस्टॉल कॉपी)।",
                size=10, color=DIM),
        tools, remote,
    ], expand=True, spacing=6), expand=True))
    st["g"] = 0 if mine else 1  # saved links exist -> open on "मेरे / 📁 मेरे लिंक"; else News
    if mine:
        status.value = "📁 %d लिंक सेव हैं" % len(mine)
    rebuild()
    threading.Thread(target=ota, daemon=True).start()


def main(page: ft.Page):
    try:
        app(page)
    except Exception:
        page.add(ft.SafeArea(ft.Text("ऐप में गड़बड़ी:\n" + traceback.format_exc(), size=11, color="#f85149", selectable=True)))
        page.update()


ft.app(target=main)
