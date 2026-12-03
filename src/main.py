"""TV Hub: category-wise tiles that open official free apps/sites.
Nothing is downloaded or re-streamed here. D-pad / keyboard friendly:
arrows move, Enter opens, plus an on-screen remote for phone testing."""
import json
import pathlib

import flet as ft

HERE = pathlib.Path(__file__).parent
COLS = 3
BG, CARD, SEL, TXT, DIM = "#0d1117", "#1b2230", "#ffb300", "#ffffff", "#9aa4b2"


def load_catalog():
    try:
        return json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))["categories"]
    except Exception:
        return []


def main(page: ft.Page):
    cats = load_catalog()
    page.title = "TV Hub"
    page.bgcolor = BG
    page.padding = 10
    page.theme_mode = ft.ThemeMode.DARK
    st = {"c": 0, "t": 0, "zone": "grid"}  # zone: cat | grid
    cat_row = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
    grid = ft.Column(spacing=10, expand=True, scroll=ft.ScrollMode.AUTO)
    status = ft.Text("", color=DIM, size=12)
    cat_boxes, tile_boxes = [], []

    def cur_tiles():
        return cats[st["c"]]["tiles"] if cats else []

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

    def build_grid():
        tile_boxes.clear()
        grid.controls.clear()
        tiles = cur_tiles()
        for i, t in enumerate(tiles):
            box = ft.Container(
                content=ft.Column([
                    ft.Text(t["name"], size=16, weight=ft.FontWeight.BOLD, color=TXT, max_lines=2),
                    ft.Text(t.get("tag", ""), size=11, color=DIM, max_lines=2),
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=4),
                bgcolor=CARD, border_radius=12, padding=12, height=96,
                expand=True, animate_scale=120,
                on_click=lambda e, i=i: open_tile(i),
            )
            tile_boxes.append(box)
        for r in range(0, len(tile_boxes), COLS):
            row = tile_boxes[r:r + COLS]
            while len(row) < COLS:
                row = row + [ft.Container(expand=True)]
            grid.controls.append(ft.Row(row, spacing=10))
        st["t"] = min(st["t"], max(0, len(tiles) - 1))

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

    for i, c in enumerate(cats):
        cat_boxes.append(ft.Container(
            content=ft.Text(c["name"], size=15, weight=ft.FontWeight.BOLD, color=TXT),
            padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=20,
            bgcolor=CARD, on_click=lambda e, i=i: pick_cat(i)))
    cat_row.controls = cat_boxes

    def move(dx, dy):
        n = len(cur_tiles())
        if st["zone"] == "cat":
            if dx:
                st["c"] = (st["c"] + dx) % len(cats)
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

    def btn(label, fn):
        return ft.Container(ft.Text(label, size=20, color=TXT, weight=ft.FontWeight.BOLD),
                            width=64, height=48, alignment=ft.alignment.center,
                            bgcolor=CARD, border_radius=24, on_click=lambda e: fn())

    remote = ft.Row([
        btn("◀", lambda: move(-1, 0)), btn("▲", lambda: move(0, -1)),
        btn("OK", ok), btn("▼", lambda: move(0, 1)), btn("▶", lambda: move(1, 0)),
    ], alignment=ft.MainAxisAlignment.CENTER, spacing=8)

    page.add(
        ft.Text("TV Hub", size=22, weight=ft.FontWeight.BOLD, color=SEL),
        cat_row, grid, status,
        ft.Text("सिर्फ़ आधिकारिक फ्री ऐप/साइट खुलती हैं। हब में कुछ डाउनलोड या स्ट्रीम नहीं होता।",
                size=11, color=DIM),
        remote,
    )
    if cats:
        build_grid()
        paint()
    else:
        status.value = "catalog.json नहीं मिला"
        page.update()


ft.app(target=main)
