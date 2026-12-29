import gzip
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from app import app
from audit import site

now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def member(name, days, group="global-ipblock-exempt"):
    row = {f"last_{kind}{end}": None for kind in site.kinds for end in ("", "_wiki")}
    return row | {"name": name, "grp": group, "since": None, "expiry": None, "missing": None, "checked_at": now, "interface_at": None, "sysop_at": None, "last_sysop_type": None, "wiki_count": 3, "locked": 0,
                  "last_log_type": None, "last_edit": now - timedelta(days=days), "last_edit_wiki": "enwiki"}


data = ([member("Active one", 5), member("Late one", 800), member("Late one", 800, "global-rollbacker"), member("Almost", 350)],
        {"enwiki": "https://en.wikipedia.org", "dewiki": "https://de.wikipedia.org"},
        [{"job": "activity", "started_at": now, "finished_at": now, "ok": 0, "note": "secret"},
         {"job": "activity", "started_at": now, "finished_at": now, "ok": 1, "note": ""}])


@mock.patch.object(site, "load", lambda: data)
class Site(unittest.TestCase):
    def get(self, url):
        return app.test_client().get(url)

    def test_people(self):
        found = self.get("/api/people").json
        self.assertEqual([(row["name"], row["state"]) for row in found["people"]],
                         [("Late one", "due"), ("Late one", "due"), ("Almost", "soon"), ("Active one", "active")])
        self.assertEqual(found["wikis"], {"enwiki": "https://en.wikipedia.org"})
        self.assertIn("activity", found["updated"])

    def test_account_state(self):
        rows = [member("Renamed user 1a2b", 5), member("Some one", 5) | {"locked": 1}, member("Unrenamed user", 5)]
        with mock.patch.object(site, "load", lambda: (rows, {}, [])):
            found = {row["name"]: (row["vanished"], row["locked"]) for row in self.get("/api/people").json["people"]}
        self.assertEqual(found, {"Renamed user 1a2b": (True, False), "Some one": (False, True), "Unrenamed user": (False, False)})

    def test_first_letter(self):
        rows = [member("ლაშა", 5), member("Élan", 5)]
        with mock.patch.object(site, "load", lambda: (rows, {}, [])):
            for url in ("ლაშა", "Élan", "élan"):
                self.assertEqual(self.get("/api/user/" + url).status_code, 200, url)

    def test_apart(self):
        apart = {group["key"]: group["notes"] for group in self.get("/api/people").json["groups"] if group["apart"]}
        self.assertEqual(list(apart), ["global-interface-editor"])
        self.assertTrue(apart["global-interface-editor"])

    def test_packed(self):
        many = ([member(f"User {n}", n) for n in range(50)], {}, [])
        with mock.patch.object(site, "load", lambda: many):
            packed = app.test_client().get("/api/people", headers={"Accept-Encoding": "gzip"})
            self.assertEqual(packed.headers.get("Content-Encoding"), "gzip")
            self.assertEqual(json.loads(gzip.decompress(packed.data)), self.get("/api/people").json)

    def test_user(self):
        self.assertEqual(len(self.get("/api/user/late_one").json["groups"]), 2)
        self.assertEqual(self.get("/api/user/Nobody").status_code, 404)

    def test_search(self):
        self.assertEqual(self.get("/api/search?q=ONE").json, ["Active one", "Late one"])
        self.assertEqual(self.get("/api/search?q=").json, [])
        self.assertEqual(self.get("/user/?search=Late+one").location, "/user/Late%20one")

    def test_run_notes_stay_private(self):
        self.assertNotIn("secret", self.get("/api/about").text)

    def test_pages(self):
        for url in ("/", "/requests", "/about", "/user/", "/user/Late_one", "/healthz"):
            self.assertEqual(self.get(url).status_code, 200)


if __name__ == "__main__":
    unittest.main()
