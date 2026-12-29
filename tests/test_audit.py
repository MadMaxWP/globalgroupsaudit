import unittest
from datetime import datetime

from audit import activity, rights, sysops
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


class KeepOld(unittest.TestCase):
    def test_only_from_the_wiki_that_failed(self):
        old = {"last_edit": datetime(2026, 5, 1), "last_edit_wiki": "enwiki"}
        for failed, want in (({"enwiki"}, 5), ({"dewiki"}, 1)):
            row = {f"last_{kind}": None for kind in ("log", "created", "deleted")} | {"last_edit": datetime(2026, 1, 1), "last_edit_wiki": "dewiki"}
            activity.keep_old(row, old, failed)
            self.assertEqual(row["last_edit"].month, want)


if __name__ == "__main__":
    unittest.main()
