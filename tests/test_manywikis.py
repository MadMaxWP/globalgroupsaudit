import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pymysql

from audit import manywikis, sysops

sql = "SELECT '{wiki}', u.user_name FROM `{wiki}_p`.user u WHERE u.user_name IN ({names})"
options = {"clusters": ("web", "analytics"), "seconds": 5}


class Plan(unittest.TestCase):
    def test_sizes(self):
        people = {f"w{n}": ["A", "B"] for n in range(5)} | {"big": [str(n) for n in range(1200)]}
        queries = manywikis.plan({"s1": ["w0", "w1", "w2", "w3"], "s2": ["big", "w4"], "s3": []}, people, 3, 1000)
        self.assertEqual([[(wiki, len(names)) for wiki, names in query] for query in queries],
                         [[("w0", 2), ("w1", 2), ("w2", 2)], [("w3", 2)], [("big", 500), ("big", 500)], [("big", 200), ("w4", 2)]])


class Read(unittest.TestCase):
    def setUp(self):
        self.asked, self.errors = [], {}
        connect = mock.patch.object(manywikis.replicas, "connect", side_effect=self.connect)
        rows = mock.patch.object(manywikis.replicas, "rows", self.rows)
        self.connect_calls = connect.start()
        rows.start()
        self.addCleanup(mock.patch.stopall)

    def connect(self, wiki, clusters):
        if wiki in self.errors.get("connect", ()):
            raise pymysql.err.OperationalError(1049, "unknown database")
        return mock.MagicMock()

    def rows(self, connection, text, names):
        self.asked.append(len(names))
        for wiki, code in self.errors.items():
            if f"`{wiki}_p`" in text:
                raise pymysql.err.OperationalError(code, "no")
        return [[line.split("'")[1], "A"] for line in text.split(" UNION ALL ")]

    def test_one_query(self):
        rows, failed = manywikis.read(sql, [(f"w{n}", ["A"]) for n in range(100)], **options)
        self.assertEqual((len(rows), failed, self.asked), (100, {}, [100]))

    def test_missing_wikis_are_cut_out(self):
        self.errors = {"w7": 1146, "w180": 1146}
        rows, failed = manywikis.read(sql, [(f"w{n}", ["A"]) for n in range(250)], **options)
        self.assertEqual((len(rows), set(failed)), (248, {"w7", "w180"}))
        self.assertLess(len(self.asked), 35)

    def test_other_errors_fail_the_query(self):
        self.errors = {"w1": 1969}
        query = [("w0", ["A"]), ("w1", ["A"])]
        rows, failed = manywikis.read(sql, query, tries=2, **options)
        self.assertEqual((rows, set(failed), len(self.asked)), ([], {"w0", "w1"}, 2))
        rows, failed = manywikis.read(sql, query, leave_out=manywikis.too_slow, **options)
        self.assertEqual((rows, set(failed)), ([["w0", "A"]], {"w1"}))

    def test_connects_through_another_wiki(self):
        self.errors = {"connect": ("w0",)}
        rows, failed = manywikis.read(sql, [("w0", ["A"]), ("w1", ["A"])], **options)
        self.assertEqual((len(rows), self.connect_calls.call_count), (2, 2))

    def test_all(self):
        self.errors = {"w2": 1146}
        with ThreadPoolExecutor(2) as pool:
            found, failed = manywikis.read_all(pool, sql, [[("w0", ["A"])], [("w1", ["A"]), ("w2", ["A"])]], **options)
        self.assertEqual((dict(found), set(failed)), ({"w0": [["A"]], "w1": [["A"]]}, {"w2"}))


@mock.patch.object(sysops.replicas, "open")
class SysopWikis(unittest.TestCase):
    def test_both_kinds_of_set(self, _):
        for kind, want in (("optout", {"aawiki"}), ("optin", {"enwiki"})):
            with mock.patch.object(sysops.replicas, "rows", return_value=[[kind, "dewiki,enwiki"]]):
                self.assertEqual(sysops.wikis(["aawiki", "enwiki"]), want)

    def test_no_set(self, _):
        with mock.patch.object(sysops.replicas, "rows", return_value=[]):
            self.assertRaises(ValueError, sysops.wikis, ["aawiki"])


if __name__ == "__main__":
    unittest.main()
