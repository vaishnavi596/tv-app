import unittest
import urllib.error
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))
import check_links


class LinkDoctorTests(unittest.TestCase):
    def test_http_classification(self):
        self.assertEqual(check_links.classify_http(200)[0], "ok")
        self.assertEqual(check_links.classify_http(302)[0], "ok")
        self.assertEqual(check_links.classify_http(404)[0], "down")
        self.assertEqual(check_links.classify_http(410)[0], "down")
        self.assertEqual(check_links.classify_http(403)[0], "warn")
        self.assertEqual(check_links.classify_http(406)[0], "warn")
        self.assertEqual(check_links.classify_http(503)[0], "warn")

    def test_duplicate_urls_are_reported_once(self):
        catalog = [
            {"name": "News", "tiles": [
                {"name": "A", "url": "https://example.com"},
                {"name": "B", "url": "https://example.com"}]},
            {"name": "Music", "tiles": [
                {"name": "C", "url": "https://music.example"}]},
        ]
        duplicates = check_links.duplicate_urls(catalog)
        self.assertEqual(list(duplicates), ["https://example.com"])
        self.assertEqual(len(duplicates["https://example.com"]), 2)
        self.assertEqual(len(check_links.unique_urls(catalog)), 2)

    def test_run_checks_each_unique_url_once(self):
        catalog = [{"name": "x", "tiles": [
            {"name": "a", "url": "https://example.com"},
            {"name": "b", "url": "https://example.com"}]}]
        calls = []
        def fake(url):
            calls.append(url)
            return {"s": "ok", "code": 200}
        result = check_links.run(catalog, workers=1, check_fn=fake)
        self.assertEqual(calls, ["https://example.com"])
        self.assertEqual(len(result), 1)

    def test_http_error_403_is_warning(self):
        def blocked(*args, **kwargs):
            raise urllib.error.HTTPError("https://example.com", 403, "Forbidden", {}, None)
        result = check_links.check("https://example.com", opener=blocked)
        self.assertEqual(result["s"], "warn")
        self.assertEqual(result["code"], 403)

    def test_timeout_is_warning(self):
        def timeout(*args, **kwargs):
            raise TimeoutError()
        result = check_links.check("https://example.com", opener=timeout)
        self.assertEqual(result["s"], "warn")
        self.assertIn("timeout", result["reason"])


if __name__ == "__main__":
    unittest.main()
