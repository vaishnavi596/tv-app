import json
import pathlib
import unittest

CATALOG = pathlib.Path(__file__).resolve().parents[1] / "src" / "catalog.json"
KIDS_CATEGORIES = {"cartoon", "kids_edu"}
KIDS_URLS = {"https://pbskids.org/video"}
ADULT_GROUP = "18+ मनोरंजन"


class CatalogAgeTests(unittest.TestCase):
    """Kids mode and the 18+ PIN both work only from each tile's "age" value."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.adult_ids = {i for g in cls.data["groups"] if g["name"] == ADULT_GROUP for i in g["ids"]}

    def tiles(self):
        for category in self.data["categories"]:
            for tile in category["tiles"]:
                yield category["id"], tile

    def test_every_tile_has_an_age(self):
        missing = [t["name"] for _, t in self.tiles() if not isinstance(t.get("age"), int)]
        self.assertEqual(missing, [], "add \"age\": 0 for children, 16 for others, 18 for the 18+ group")

    def test_kids_mode_shows_only_kids_tiles(self):
        shown = [t["name"] for cid, t in self.tiles()
                 if t.get("age", 0) <= 7 and cid not in KIDS_CATEGORIES and t["url"] not in KIDS_URLS]
        self.assertEqual(shown, [])

    def test_adult_group_is_behind_the_pin(self):
        self.assertTrue(self.adult_ids)
        open_tiles = [t["name"] for cid, t in self.tiles() if cid in self.adult_ids and t.get("age", 0) < 18]
        self.assertEqual(open_tiles, [])


if __name__ == "__main__":
    unittest.main()
