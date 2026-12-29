import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pymysql

from app import app
from audit import live, site

listed = [["enwiki", "s1", "https://en.wikipedia.org"], ["aawiki", "s3", "https://aa.wikipedia.org"], ["abwiki", "s3", None], [None, None, None]]
found = {"enwiki": ["enwiki", "20100101000000", "20261201000000", "20261202000000block", "sysop,bot"], "aawiki": ["aawiki", None, None, None, None]}


class Connection:
    def cursor(self):
        return mock.MagicMock()

    def close(self):
        pass


def rows(connection, sql, params=()):
    if "localuser" in sql:
        return listed
    if "abwiki" in sql:
        raise pymysql.err.ProgrammingError(1146, "no such table")
    return [row for wiki, row in found.items() if f"'{wiki}'" in sql]


@mock.patch.object(site, "is_member", lambda name: name == "Some one")
@mock.patch.object(live.replicas, "connect", lambda *args: Connection())
class Live(unittest.TestCase):
    def setUp(self):
        live.answers.clear()

    def post(self, url):
        return app.test_client().post(url)

    def test_check(self):
        with mock.patch.object(live.replicas, "rows", rows):
            answer = self.post("/api/check/some_one").json
        self.assertEqual([row["wiki"] for row in answer["wikis"]], ["aawiki", "enwiki"])
        self.assertEqual(answer["wikis"][1], {
            "wiki": "enwiki", "url": "https://en.wikipedia.org", "edit": "2026-12-01T00:00:00Z", "log": "2026-12-02T00:00:00Z",
            "log_type": "block", "created": "2010-01-01T00:00:00Z", "groups": ["sysop", "bot"]})
        self.assertEqual((answer["wiki_count"], answer["failed"], answer["unlisted"]), (4, ["abwiki"], 1))
        self.assertFalse(live.answers)

    def test_kept_only_when_complete(self):
        answers = [{"failed": ["enwiki"]}, {"failed": []}, {"failed": []}]
        with mock.patch.object(live, "read", side_effect=answers) as read:
            for _ in range(4):
                live.check("Some one")
        self.assertEqual(read.call_count, 2)

    def test_missing_wikis_are_cut_out(self):
        gone, asked = {"w7wiki", "w180wiki"}, []

        def answer(connection, sql, params):
            asked.append(len(params))
            if any(f"`{wiki}_p`" in sql for wiki in gone):
                raise pymysql.err.ProgrammingError(1146, "no such table")
            return [[line.split("'")[1]] for line in sql.splitlines() if line.startswith("SELECT '")]

        with mock.patch.object(live.replicas, "rows", answer):
            rows, missing = live.ask(None, [f"w{n}wiki" for n in range(250)], "Some one", "20261229000000")
        self.assertEqual((len(rows), set(missing)), (248, gone))
        self.assertLess(len(asked), 35)

    def test_other_errors_fail_the_server(self):
        def answer(connection, sql, params):
            raise pymysql.err.OperationalError(1969, "too slow")

        with mock.patch.object(live.replicas, "rows", answer):
            self.assertEqual(live.read_activity(["enwiki"], "Some one", "20261229000000"), ([], ["enwiki"]))

    def test_same_user_is_read_once(self):
        started, go_on = threading.Event(), threading.Event()

        def read(user):
            started.set()
            go_on.wait(5)
            return {"failed": []}

        with mock.patch.object(live, "read", side_effect=read) as reads, ThreadPoolExecutor(3) as pool:
            first = pool.submit(live.check, "Some one")
            started.wait(5)
            others = [pool.submit(live.check, "Some one") for _ in range(2)]
            go_on.set()
            self.assertTrue(all(one.result(5) is first.result(5) for one in others))
        self.assertEqual(reads.call_count, 1)

    def test_error_is_not_kept(self):
        with mock.patch.object(live, "read", side_effect=[OSError("away"), {"failed": []}]):
            self.assertRaises(OSError, live.check, "Some one")
            self.assertEqual(live.check("Some one"), {"failed": []})

    def test_turned_off(self):
        with mock.patch.object(live, "enabled", False):
            self.assertEqual(self.post("/api/check/Some_one").status_code, 404)

    def test_limits(self):
        self.assertEqual(self.post("/api/check/Nobody").status_code, 404)
        self.assertEqual(app.test_client().get("/api/check/Some_one").status_code, 405)
        with mock.patch.object(live, "seats", threading.BoundedSemaphore(1)):
            live.seats.acquire()
            answer = self.post("/api/check/Some_one")
        self.assertEqual((answer.status_code, answer.json["error"][:8]), (503, "Too many"))


if __name__ == "__main__":
    unittest.main()
