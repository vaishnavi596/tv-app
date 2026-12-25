import json
import pathlib
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fake_flet as ff

CATALOG = json.loads((ff.SRC / "catalog.json").read_text(encoding="utf-8"))
ALL = [(c["id"], t) for c in CATALOG["categories"] for t in c["tiles"]]
ADULT = {t["url"] for cid, t in ALL if cid == "global_adult_video"}


class Remote:
    """The app on a TV, driven only by key names, as the real remote sends them."""

    def __init__(self, store=None, net=None, w=960, h=540, storage=None):
        self.dir = store or tempfile.mkdtemp()
        self.m, self.page = ff.start(self.dir, net, w, h, storage)
        self.closed = []
        self.m.quit_app = lambda: self.closed.append(1)
        self.k = self.page.on_keyboard_event
        self.st = self.get("st")

    def get(self, name):
        return ff.inner(self.k, name)

    def press(self, *names):
        for n in names:
            self.get("dialog")["t"] = 0  # a person is slower than the 0.4 s guard
            self.k(types.SimpleNamespace(key=n))

    def back(self):
        self.press("Go Back")  # Android sends the key and the "back" both
        self.page.on_view_pop(None)

    def right(self):
        self.press("Arrow Right")

    def place(self):
        s = self.st
        return (s["zone"], s["s"], s["c"], s["t"], s["m"])

    def tiles(self):
        return self.get("cur_tiles")()

    def goto_side(self, label):
        while self.st["zone"] != "side":
            self.press("Arrow Left")
        labels = [x[2] for x in self.get("side_items")()]
        want = next(i for i, x in enumerate(labels) if label in x)
        for _ in range(40):
            if self.st["s"] == want:
                return
            self.press("Arrow Down" if self.st["s"] < want else "Arrow Up")
        raise AssertionError("cannot reach " + label)

    def setting(self, label):
        self.goto_side("सेटिंग")
        self.right()
        i = next(i for i, x in enumerate(self.get("settings")()) if x[0] == label)
        while self.st["t"] < i:
            self.press("Arrow Right" if (self.st["t"] + 1) % 3 else "Arrow Down")
            if self.st["t"] % 3 and self.st["t"] > i:
                self.press("Arrow Left", "Arrow Left")
        while self.st["t"] > i:
            self.press("Arrow Left")
        self.press("Select")

    def dialog(self):
        return self.page.dialogs[-1]

    def pin(self, v):
        d = self.dialog()
        d.content.value = v
        d.content.on_submit(None)
        ff.settle()


class TvPage(unittest.TestCase):
    def test_a_tv_opens_the_tv_page_and_a_phone_the_phone_page(self):
        self.assertIn(Remote().get("mode")["m"], ("tv",))
        for w, h in ((360, 800), (412, 915), (800, 360), (915, 412)):
            self.assertEqual(Remote(w=w, h=h).get("mode")["m"], "phone", (w, h))

    def test_a_tv_that_first_reported_an_upright_screen_is_found_by_its_remote(self):
        for key in ("Arrow Down", "Select"):
            r = Remote(w=540, h=960)
            r.page.media = types.SimpleNamespace(padding=types.SimpleNamespace(top=24, bottom=48))
            self.assertEqual(r.get("mode")["m"], "phone")
            r.press(key)
            self.assertEqual(r.get("mode")["m"], "tv")
        r = Remote(w=412, h=915)
        r.press("Arrow Down")
        self.assertEqual(r.get("mode")["m"], "phone")

    def test_the_remote_reaches_every_tile(self):
        r = Remote()
        reached = set()
        r.goto_side("मेरे")
        for i, (kind, _, _) in enumerate(r.get("side_items")()):
            while r.st["s"] < i:
                r.press("Arrow Down")
            if kind != "group":
                continue
            r.right()
            if r.st["zone"] == "grid":
                r.press(*["Arrow Up"] * 1)
            self.assertEqual(r.st["zone"], "cat")
            for c in range(len(r.get("subcats")())):
                self.assertEqual(r.st["c"], c)
                n = len(r.tiles())
                if n:
                    r.press("Arrow Down")
                    seen = {r.st["t"]}
                    for _ in range(40):  # row by row, left to right
                        while (r.st["t"] + 1) % 5 and r.st["t"] + 1 < n:
                            r.right()
                            seen.add(r.st["t"])
                        while r.st["t"] % 5:
                            r.press("Arrow Left")
                        before = r.st["t"]
                        r.press("Arrow Down")
                        seen.add(r.st["t"])
                        if r.st["t"] == before:
                            break
                        while r.st["t"] % 5:
                            r.press("Arrow Left")
                    self.assertEqual(len(seen), n)
                    reached |= {t["url"] for t in r.tiles()}
                    while r.st["zone"] == "grid":
                        r.press("Arrow Up")
                r.right()
            while r.st["zone"] != "side":
                r.press("Arrow Left")
        self.assertEqual({t["url"] for _, t in ALL} - reached, ADULT)

    def test_ok_opens_the_marked_tile(self):
        r = Remote()
        r.press("Arrow Right", "Arrow Down", "Select")
        self.assertEqual(r.page.opened, [r.tiles()[6]["url"]])

    def test_the_page_scrolls_with_the_marker(self):
        r = Remote()
        r.press(*["Arrow Down"] * 5)
        self.assertEqual(r.st["t"], 25)
        self.assertGreater(r.st["top"], 0)
        self.assertGreater(r.get("tv_grid").scrolled["offset"], 0)
        r.press(*["Arrow Up"] * 5)
        self.assertEqual(r.get("tv_grid").scrolled["offset"], 0)

    def test_only_one_box_is_marked(self):
        r = Remote()
        for k in ("Arrow Right", "Arrow Down", "Arrow Left", "Arrow Left", "Arrow Down", "Arrow Right", "Arrow Up"):
            r.press(k)
            boxes = r.get("side_boxes") + r.get("strip_boxes") + r.get("cell_boxes") + [r.get("tv_menu")]
            self.assertEqual(len([b for b in boxes if b.border and b.border[2] != "transparent"]), 1, k)

    def test_back_goes_to_the_list_and_then_asks(self):
        r = Remote()
        self.assertEqual(len(r.page.views), 2)  # what makes Android hand us the button
        r.back()
        self.assertEqual(r.st["zone"], "side")
        r.back()
        self.assertIn("Back", r.get("tv_info").value)
        r.press("Arrow Down")
        r.back()
        self.assertEqual(r.closed, [])
        r.back()
        self.assertEqual(r.closed, [1])

    def test_back_on_a_phone_closes_at_once(self):
        r = Remote(w=360, h=800)
        r.back()
        self.assertEqual(r.closed, [1])

    def test_tile_menu_makes_a_favourite(self):
        r = Remote()
        first = r.tiles()[7]["name"]
        r.press(*["Arrow Right"] * 4, "Arrow Up", "Select")
        self.assertTrue(r.st["pick"])
        while r.st["t"] != 7:
            r.press("Arrow Down" if r.st["t"] < 5 else "Arrow Left")
        r.press("Select")
        self.assertEqual(r.page.opened, [])
        d = r.dialog()
        self.assertEqual(d.title.value, first)
        d.content.controls[0].on_click(None)
        self.assertIn(first, (pathlib.Path(r.dir) / "favs.json").read_text(encoding="utf-8"))

    def test_keys_do_not_move_the_page_behind_a_dialog(self):
        r = Remote()
        r.press(*["Arrow Right"] * 4, "Arrow Up", "Select", "Select")
        was = r.place()
        r.k(types.SimpleNamespace(key="Arrow Down"))
        r.k(types.SimpleNamespace(key="Select"))
        self.assertEqual((r.place(), r.page.opened), (was, []))
        r.get("shut")(r.dialog())
        r.k(types.SimpleNamespace(key="Select"))  # the key that pressed the dialog's button
        self.assertEqual(r.page.opened, [])

    def test_search_by_hindi_name(self):
        r = Remote()
        r.goto_side("खोज")
        r.press("Select")
        d = r.dialog()
        d.content.value = "आज तक"
        d.content.on_submit(None)
        self.assertEqual(r.st["zone"], "grid")
        self.assertIn("Aaj Tak LIVE", [t["name"] for t in r.tiles()])
        r.goto_side("न्यूज़")
        self.assertEqual(r.st["q"], "")

    def test_adult_group_needs_its_pin(self):
        r = Remote()
        r.goto_side("18+")
        self.assertEqual(r.tiles(), [])
        r.right()
        self.assertEqual(r.st["zone"], "side")
        r.press("Select")
        r.pin("4321")
        self.assertEqual({t["url"] for t in r.tiles()}, ADULT)
        r = Remote(store=r.dir)
        r.goto_side("18+")
        r.press("Select")
        r.pin("1111")
        self.assertEqual(r.tiles(), [])

    def test_kids_mode_stays_on_after_a_restart(self):
        r = Remote()
        r.setting("बच्चे मोड")
        r.pin("1234")
        self.assertTrue(r.st["kids"])
        r = Remote(store=r.dir)
        self.assertTrue(r.st["kids"])
        shown = {t["url"] for _, t in ALL if r.get("tile_ok")(t)}
        self.assertTrue(0 < len(shown) < 60)
        self.assertNotIn("18+", " ".join(x[2] for x in r.get("side_items")()))
        self.assertEqual([x[0] for x in r.get("settings")()], ["बच्चे मोड"])
        r.setting("बच्चे मोड")
        r.pin("9999")
        self.assertTrue(r.st["kids"])
        r.setting("बच्चे मोड")
        r.pin("1234")
        self.assertFalse(r.st["kids"])
        self.assertFalse(Remote(store=r.dir).st["kids"])

    def test_every_setting_opens(self):
        r = Remote()
        for name in ("अक्षर", "प्रोफ़ाइल", "भाषा", "सूची अपडेट", "ऐप अपडेट", "+ लिंक", "बैकअप"):
            r.setting(name)
            ff.settle()
            if r.page.dialogs:
                r.page.dialogs[-1].open = False
        self.assertEqual(r.get("mode")["m"], "tvbig")
        self.assertEqual(r.st["lang"], "hi")

    def test_a_favourite_survives_a_new_name_or_link(self):
        store = tempfile.mkdtemp()
        a, b = ALL[0][1], ALL[1][1]
        saved = pathlib.Path(store) / "favs.json"
        saved.write_text(json.dumps([a["name"] + "|" + a["url"], b["name"] + "|" + b["url"]]), encoding="utf-8")
        new = json.loads(json.dumps(CATALOG))
        new["categories"][0]["tiles"][0]["name"] = "नया नाम"
        new["categories"][0]["tiles"][1]["url"] = "https://example.com/new"
        r = Remote(store=store, net=lambda n: new if n == "catalog.json" else {})
        favs = json.loads(saved.read_text(encoding="utf-8"))
        self.assertEqual(len(favs), 2)
        self.assertTrue(set(favs) <= set(r.get("all_tiles")()))

    def test_phone_page_can_show_the_tv_page_and_come_back(self):
        r = Remote(w=800, h=360)
        r.get("set_mode")("tv") if r.get("set_mode") else r.get("switch_mode")()
        self.assertEqual(r.get("mode")["m"], "tv")
        r.setting("फ़ोन वाला पेज")
        self.assertEqual(r.get("mode")["m"], "phone")


class Links(unittest.TestCase):
    def test_broken_links_are_repaired(self):
        sys.path.insert(0, str(ff.SRC))
        import smartlink
        good = "https://www.youtube.com/@aajtak"
        for raw in (good, "htps:/www.youtube.com/@aajtak", "https//www.youtube.com/@aajtak", "www.youtube.com/@aajtak",
                    "ttps://www.youtube.com/@aajtak", "https:www.youtube.com/@aajtak", "www,youtube,com/@aajtak",
                    "\"https://www.youtube.com/@aajtak\"", "https:///www.youtube.com/@aajtak"):
            self.assertEqual(smartlink.repair(raw), good, raw)
        for same in ("http://example.com/a?b=1,2", "https://http.cat/404", "https://httpbin.org/x", "https://tp-link.com"):
            self.assertEqual(smartlink.repair(same), same)
        self.assertEqual(smartlink.repair("httpbin.org/x"), "https://httpbin.org/x")
        self.assertEqual(smartlink.short_name(good), "aajtak")


if __name__ == "__main__":
    unittest.main()
