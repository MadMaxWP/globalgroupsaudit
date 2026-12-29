import json
import unittest
from datetime import datetime
from unittest import mock

from audit import activity, members, rights, sysops
from audit.status import add_months, status

now = datetime(2026, 12, 29, 12)


def state(group="global-ipblock-exempt", name="A", since=datetime(2020, 1, 1), **activity):
    return status(group, name, since, {"checked_at": now, **activity}, now)


class Status(unittest.TestCase):
    def test_a_year_is_a_calendar_year(self):
        self.assertEqual(add_months(datetime(2024, 2, 29), 12), datetime(2025, 2, 28))
        self.assertEqual(add_months(datetime(2026, 8, 31), 6), datetime(2027, 2, 28))
        self.assertEqual(state(last_edit=datetime(2025, 12, 29, 11))["state"], "due")
        self.assertEqual(state(last_edit=datetime(2025, 12, 29, 13))["state"], "soon")

    def test_what_counts(self):
        # an account creation counts for gipbe, not for rollbackers
        self.assertEqual(state(last_edit=datetime(2020, 1, 1), last_created=datetime(2026, 6, 1))["kind"], "created")
        old = dict(last_edit=datetime(2024, 1, 1), last_created=datetime(2026, 6, 1), last_log=datetime(2026, 6, 1))
        self.assertEqual(state("global-rollbacker", **old)["state"], "due")
        self.assertEqual(state("global-rollbacker", last_edit=datetime(2025, 6, 1))["state"], "active")
        self.assertEqual(state(last_edit=datetime(2024, 1, 1), last_deleted=datetime(2026, 5, 1))["state"], "active")

    def test_new_and_unknown(self):
        self.assertEqual(state(since=datetime(2026, 6, 1), last_edit=datetime(2024, 1, 1))["state"], "active")
        self.assertEqual(state(since=None, last_edit=datetime(2024, 1, 1))["state"], "due")
        self.assertEqual(state(name="Stwalkerbot")["state"], "excluded")

    def test_interface_editors(self):
        group = "global-interface-editor"
        looked = dict(interface_at=now, last_edit=datetime(2026, 12, 1), last_deleted=datetime(2026, 12, 1))
        self.assertEqual(state(group, last_interface=datetime(2026, 10, 1), **looked)["state"], "active")
        self.assertEqual(state(group, last_interface=datetime(2026, 5, 1), **looked)["state"], "due")
        self.assertEqual(state(group, **looked) | {"last": None}, {"state": "due", "last": None, "kind": None, "due": None})
        self.assertEqual(state(group, since=datetime(2026, 3, 1), **looked)["due"], datetime(2026, 9, 1))
        self.assertEqual(state(group, last_edit=datetime(2026, 12, 1))["state"], "incomplete")
        for name in ("Someone (WMF)", "Someone-WMF"):
            self.assertEqual(state(group, name=name)["state"], "excluded")
            self.assertEqual(state("global-rollbacker", name=name)["state"], "due")

    def test_global_sysop_actions(self):
        row = ["A", None, "1delete", "2", "3", "4"]
        self.assertEqual(sysops.used(row, {"global-sysop"}), ("A", ["1delete", "2rollback", "3move", "4interface"]))
        self.assertEqual(sysops.used(row, {"global-sysop", "global-rollbacker"})[1], ["1delete", "4interface"])
        self.assertEqual(sysops.used(["A", "rollbacker,bot"] + row[2:], {"global-sysop"})[1], ["1delete", "4interface"])
        self.assertEqual(sysops.used(["A", "sysop"] + row[2:], {"global-sysop"})[1], [])
        self.assertEqual(sysops.used(["A", None, None, None, None, None], {"global-sysop"})[1], [])

    def test_incomplete_is_never_due(self):
        self.assertEqual(state(last_edit=datetime(2024, 1, 1), missing="enwiki")["state"], "incomplete")
        self.assertEqual(state(last_edit=datetime(2024, 1, 1), checked_at=None)["state"], "incomplete")
        self.assertEqual(state(last_edit=datetime(2026, 12, 1), missing="enwiki")["state"], "active")


class Rights(unittest.TestCase):
    def test_log_formats(self):
        self.assertEqual(rights.read_groups("(none)\nGlobal_rollback"), (set(), {"global-rollbacker"}))
        self.assertEqual(rights.read_groups("global-ipblock-exempt\nglobal-ipblock-exempt, otrs-member"),
                         ({"global-ipblock-exempt"}, {"global-ipblock-exempt"}))
        new = 'a:4:{s:9:"oldGroups";a:0:{}s:9:"newGroups";a:1:{i:0;s:18:"abusefilter-helper";}s:11:"oldMetadata";a:0:{}s:11:"newMetadata";a:1:{i:0;a:1:{s:6:"expiry";N;}}}'
        self.assertEqual(rights.read_groups(new), (set(), {"abusefilter-helper"}))


class Dates(unittest.TestCase):
    def test_list_with_gaps(self):
        raw = 'a:2:{s:9:"oldGroups";a:1:{i:0;s:17:"global-rollbacker";}s:9:"newGroups";a:2:{i:0;s:17:"global-rollbacker";i:4;s:12:"global-sysop";}}'
        self.assertEqual(rights.read_groups(raw), ({"global-rollbacker"}, {"global-rollbacker", "global-sysop"}))

    def test_old_name_of_two_people(self):
        def rename(when, old, new):
            return [when, "CentralAuth/" + new, json.dumps({"olduser": old, "newuser": new})]

        def grant(when, name):
            return [when, name, json.dumps({"oldGroups": [], "newGroups": ["global-sysop"]})]

        renames = [rename("20201226000000", "NV", "Renvoy"), rename("20210630000000", "Other", "NV")]
        grants = [grant("20190101000000", "NV"), grant("20220101000000", "NV"), grant("20180101000000", "Other")]

        def answer(connection, sql, names):
            return [row for row in (renames if "gblrename" in sql else grants) if row[1] in names]

        with mock.patch.object(rights.replicas, "open"), mock.patch.object(rights.replicas, "in_batches", answer):
            found = rights.since_dates(["Renvoy", "NV"])
        self.assertEqual(found["Renvoy"]["global-sysop"].year, 2019)
        self.assertEqual(found["NV"]["global-sysop"].year, 2022)


class Hourly(unittest.TestCase):
    def test_who_is_checked_again(self):
        row = {"grp": "global-rollbacker", "name": "A", "since": None, "checked_at": now, "missing": None}
        self.assertFalse(members.needs_check(row | {"last_edit": now}, now))
        self.assertTrue(members.needs_check(row | {"last_edit": datetime(2020, 1, 1)}, now))
        self.assertTrue(members.needs_check(row | {"last_edit": datetime(2020, 1, 1), "missing": "enwiki"}, now))
        self.assertFalse(members.needs_check(row | {"last_edit": now, "missing": "enwiki"}, now))
        self.assertTrue(members.needs_check(row | {"checked_at": None}, now))


class KeepOld(unittest.TestCase):
    def test_only_from_the_wiki_that_failed(self):
        old = {"last_edit": datetime(2026, 5, 1), "last_edit_wiki": "enwiki"}
        for failed, want in (({"enwiki"}, 5), ({"dewiki"}, 1)):
            row = {f"last_{kind}": None for kind in ("log", "created", "deleted")} | {"last_edit": datetime(2026, 1, 1), "last_edit_wiki": "dewiki"}
            activity.keep_old(row, old, failed)
            self.assertEqual(row["last_edit"].month, want)


if __name__ == "__main__":
    unittest.main()
