"""TV Hub: category-wise tiles that open official free apps/sites.
Nothing is downloaded or re-streamed here. D-pad / keyboard friendly.
OTA: catalog.json + health.json are refreshed from GitHub at start (no reinstall).
Doctor: "जाँच" button tests every link from THIS device's network and reports."""
import json
import os
import pathlib
import tempfile
import threading
import time
import urllib.request

import flet as ft

try:
    import check_links
except Exception:  # keep the app usable even if the helper is missing
    check_links = None

HERE = pathlib.Path(__file__).parent
RAW = "https://raw.githubusercontent.com/vaishnavi596/tv-app/main/src/"
STORE = pathlib.Path(os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir())
COLS = 3
BG, CARD, SEL, TXT, DIM = "#0d1117", "#1b2230", "#ffb300", "#ffffff", "#9aa4b2"
GOOD, WARN, BAD = "#3fb950", "#d29922", "#f85149"
MARK = {"ok": "✓ ", "warn": "? ", "down": "✗ "}
MCOL = {"ok": GOOD, "warn": WARN, "down": BAD}


def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def load_catalog():
    d = read_json(STORE / "catalog.json") or read_json(HERE / "catalog.json")
    return (d or {}).get("categories", [])


def fetch(name):
    req = urllib.request.Request(RAW + name + "?t=%d" % time.time(), headers={"User-Agent": "tv-hub"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def main(page: ft.Page):
    cats = load_catalog()
    page.title = "TV Hub"
    page.bgcolor = BG
    page.padding = 10
    page.theme_mode = ft.ThemeMode.DARK
    st = {"c": 0, "t": 0, "zone": "grid", "age": 16}
    health = {}  # url -> status
    cat_row = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
    grid = ft.Column(spacing=10, expand=True, scroll=ft.ScrollMode.AUTO)
    status = ft.Text("", color=DIM, size=12)
    report_box = ft.Text("", size=11, color=TXT, selectable=True)
    report_wrap = ft.Container(report_box, visible=False, bgcolor=CARD, border_radius=10,
                               padding=10, height=200)
    report_col = ft.Column([report_box], scroll=ft.ScrollMode.AUTO)
    report_wrap.content = report_col
    cat_boxes, tile_boxes, tag_texts = [], [], []
    last_report = {"text": ""}

    def ok_age(t):
        return t.get("age", 16) <= st["age"]

    def vcats():
        return [c for c in cats if any(ok_age(t) for t in c["tiles"])]

    def cur_tiles():
        v = vcats()
        if not v:
            return []
        st["c"] = min(st["c"], len(v) - 1)
        return [t for t in v[st["c"]]["tiles"] if ok_age(t)]

    def paint():
        for i, b in enumerate(cat_boxes):
            on = i == st["c"]
            b.bgcolor = SEL if on else CARD
            b.border = ft.border.all(3, SEL if (on and st["zone"] == "cat") else "transparent")
            b.content.color = "#000000" if on else TXT
        for i, b in enumerate(tile_boxes):
            on = st["zone"] == "grid" and i == st["t"]
            b.border = ft.border.all(4, SEL if on else "transparent")
            b.scale = 1.04 if on else 1.0
        page.update()

    def tag_for(t):
        s = health.get(t["url"])
        a = t.get("age", 16)
        return (MARK.get(s, "") + ("%d+ " % a if a else "") + t.get("tag", "")), (MCOL.get(s, DIM))

    def build_cats():
        cat_boxes.clear()
        for i, c in enumerate(vcats()):
            cat_boxes.append(ft.Container(
                content=ft.Text(c["name"], size=15, weight=ft.FontWeight.BOLD, color=TXT),
                padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=20,
                bgcolor=CARD, on_click=lambda e, i=i: pick_cat(i)))
        cat_row.controls = cat_boxes

    def build_grid():
        tile_boxes.clear()
        tag_texts.clear()
        grid.controls.clear()
        tiles = cur_tiles()
        for i, t in enumerate(tiles):
            txt, col = tag_for(t)
            tg = ft.Text(txt, size=10, color=col, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
            tag_texts.append(tg)
            tile_boxes.append(ft.Container(
                content=ft.Column([
                    ft.Text(t["name"], size=13, weight=ft.FontWeight.BOLD, color=TXT, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), tg,
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=4),
                bgcolor=CARD, border_radius=12, padding=8, height=84,
                expand=True, animate_scale=120,
                on_click=lambda e, i=i: open_tile(i)))
        for r in range(0, len(tile_boxes), COLS):
            row = tile_boxes[r:r + COLS]
            while len(row) < COLS:
                row = row + [ft.Container(expand=True)]
            grid.controls.append(ft.Row(row, spacing=10))
        st["t"] = min(st["t"], max(0, len(tiles) - 1))

    def refresh_tags():
        for t, tg in zip(cur_tiles(), tag_texts):
            tg.value, tg.color = tag_for(t)

    def pick_cat(i):
        st["c"], st["t"] = i, 0
        build_grid()
        paint()

    def open_tile(i):
        tiles = cur_tiles()
        if not tiles:
            return
        st["t"], st["zone"] = i, "grid"
        t = tiles[i]
        status.value = "खुल रहा है: " + t["name"]
        paint()
        try:
            page.launch_url(t["url"])
        except Exception as ex:
            status.value = "नहीं खुला: %s" % ex
            page.update()

    def move(dx, dy):
        n = len(cur_tiles())
        if st["zone"] == "cat":
            if dx and vcats():
                st["c"] = (st["c"] + dx) % len(vcats())
                st["t"] = 0
                build_grid()
            elif dy > 0 and n:
                st["zone"] = "grid"
        else:
            t = st["t"] + dx + dy * COLS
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
        elif k in ("Enter", "Select", " "): ok()

    page.on_keyboard_event = on_key

    # ---- OTA: refresh catalog + server health in the background ----
    def ota():
        msg = []
        try:
            d = fetch("catalog.json")
            if d.get("categories"):
                (STORE / "catalog.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                cats[:] = d["categories"]
                build_cats()
                build_grid()
                msg.append("सूची अपडेट ✓ (%d टाइल)" % sum(len(c["tiles"]) for c in cats))
        except Exception as ex:
            msg.append("सूची अपडेट नहीं हुई (%s)" % type(ex).__name__)
        try:
            h = fetch("health.json")
            for u, r in h.get("urls", {}).items():
                # server-side result is only a hint; the device check overrides it
                health.setdefault(u, "down" if r.get("fails", 0) >= 3 else r.get("s"))
            msg.append("सर्वर जाँच: " + str(h.get("checked", "")))
            refresh_tags()
        except Exception:
            pass
        status.value = " • ".join(msg)
        paint()

    # ---- Doctor: test every link from this device ----
    def doctor(e=None):
        if check_links is None:
            status.value = "जाँच मॉड्यूल नहीं मिला"
            page.update()
            return
        status.value = "जाँच चल रही है… (1-2 मिनट)"
        page.update()

        def work():
            res = check_links.run(cats)
            for u, r in res.items():
                health[u] = r["s"]
            refresh_tags()
            down, warn, okc = [], [], 0
            for c in cats:
                for t in c["tiles"]:
                    s = health.get(t["url"])
                    if s == "down":
                        down.append("✗ %s / %s  [%s]" % (c["name"], t["name"], res[t["url"]].get("code") or res[t["url"]].get("err")))
                    elif s == "warn":
                        warn.append("? %s / %s" % (c["name"], t["name"]))
                    else:
                        okc += 1
            lines = ["डॉक्टर रिपोर्ट %s" % time.strftime("%d-%m %H:%M"),
                     "ठीक: %d  |  शायद ठीक(?): %d  |  नहीं चले(✗): %d" % (okc, len(warn), len(down))]
            lines += ["", "--- नहीं चले ---"] + (down or ["कोई नहीं"])
            lines += ["", "--- ? (साइट ने जाँच रोकी, ऐप में खुल सकती है) ---"] + (warn or ["कोई नहीं"])
            lines += ["", "ध्यान: YouTube LIVE लिंक हमेशा ✓ दिखेंगे; चैनल उस समय लाइव है या नहीं यह जाँच से नहीं पता चलता."]
            last_report["text"] = "\n".join(lines)
            report_box.value = last_report["text"]
            report_wrap.visible = True
            status.value = "जाँच पूरी: %d ✗, %d ?" % (len(down), len(warn))
            paint()

        threading.Thread(target=work, daemon=True).start()

    def copy_report(e=None):
        if last_report["text"]:
            page.set_clipboard(last_report["text"])
            status.value = "रिपोर्ट कॉपी हो गई"
            page.update()

    def toggle_report(e=None):
        report_wrap.visible = not report_wrap.visible
        page.update()

    age_boxes = []

    def set_age(a):
        st["age"], st["c"], st["t"] = a, 0, 0
        build_cats()
        build_grid()
        for (v, b) in age_boxes:
            b.bgcolor = SEL if v == a else CARD
            b.content.color = "#000000" if v == a else TXT
        paint()

    for lab, v in (("16 तक", 16), ("13 तक", 13), ("7 तक", 7), ("सभी उम्र", 0)):
        bx = ft.Container(ft.Text(lab, size=12, weight=ft.FontWeight.BOLD, color="#000000" if v == 16 else TXT),
                          padding=ft.padding.symmetric(horizontal=10, vertical=6), border_radius=14,
                          bgcolor=SEL if v == 16 else CARD, on_click=lambda e, v=v: set_age(v))
        age_boxes.append((v, bx))
    age_row = ft.Row([ft.Text("उम्र:", size=12, color=DIM)] + [b for _, b in age_boxes], spacing=6, wrap=True)

    def btn(label, fn, w=56):
        return ft.Container(ft.Text(label, size=18 if len(label) < 3 else 13, color=TXT, weight=ft.FontWeight.BOLD),
                            width=w, height=44, alignment=ft.alignment.center,
                            bgcolor=CARD, border_radius=24, on_click=lambda e: fn())

    remote = ft.Row([
        btn("‹", lambda: move(-1, 0)), btn("˄", lambda: move(0, -1)),
        btn("OK", ok), btn("˅", lambda: move(0, 1)), btn("›", lambda: move(1, 0)),
    ], alignment=ft.MainAxisAlignment.CENTER, spacing=6, wrap=True)
    tools = ft.Row([btn("जाँच", doctor, 70), btn("रिपोर्ट", toggle_report, 76),
                    btn("कॉपी", copy_report, 66), btn("अपडेट", lambda: threading.Thread(target=ota, daemon=True).start(), 76)],
                   alignment=ft.MainAxisAlignment.CENTER, spacing=6, wrap=True)

    page.add(ft.SafeArea(ft.Column([
        ft.Text("TV Hub", size=20, weight=ft.FontWeight.BOLD, color=SEL),
        cat_row, age_row, grid, status, report_wrap,
        ft.Text("सिर्फ़ आधिकारिक फ्री ऐप/साइट खुलती हैं। हब में कुछ डाउनलोड या स्ट्रीम नहीं होता।",
                size=10, color=DIM),
        tools, remote,
    ], expand=True, spacing=8), expand=True))
    build_cats()
    if cats:
        build_grid()
    else:
        status.value = "catalog.json नहीं मिला"
    paint()
    threading.Thread(target=ota, daemon=True).start()


ft.app(target=main)
