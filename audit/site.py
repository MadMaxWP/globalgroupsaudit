import logging
import threading
import time
from datetime import datetime, timezone

import pymysql

from audit import store
from audit.groups import groups, special
from audit.status import status

# what the pages show. everything is read at once and kept for a minute,
# so it's one small read from toolsdb however many people are looking
keep = 60
kinds = ("edit", "log", "created", "deleted", "interface", "sysop")
order = {"due": 0, "soon": 1, "incomplete": 2, "active": 3, "excluded": 4}

log = logging.getLogger(__name__)
lock = threading.Lock()
saved = {"at": 0, "data": None}


def stamp(when):
    return when and when.strftime("%Y-%m-%dT%H:%M:%SZ")


def read():
    with store.open() as cursor:
        cursor.execute("""
            SELECT u.name, u.locked, m.grp, m.since, m.expiry, a.* FROM members m
            JOIN users u ON u.id = m.user_id LEFT JOIN activity a ON a.user_id = m.user_id""")
        members = [row for row in cursor.fetchall() if row["grp"] in groups]
        cursor.execute("SELECT name, url FROM wikis")
        wikis = {row["name"]: row["url"] for row in cursor.fetchall()}
        # and always the last good one of each job, however old it is
        cursor.execute("""
            SELECT job, started_at, finished_at, ok, note FROM runs
            WHERE started_at > UTC_TIMESTAMP() - INTERVAL 1 DAY
              OR (job = 'activity' AND started_at > UTC_TIMESTAMP() - INTERVAL 7 DAY)
              OR id IN (SELECT MAX(id) FROM runs WHERE ok = 1 GROUP BY job)
            ORDER BY id DESC""")
        runs = cursor.fetchall()
    return members, wikis, runs


def load():
    with lock:
        if saved["data"] is None:
            store.make_tables()
            saved.update(data=read(), at=time.monotonic())
        elif time.monotonic() - saved["at"] > keep:
            try:
                saved["data"] = read()
            except pymysql.MySQLError:
                # toolsdb is away for a moment, show what we had
                log.exception("could not read toolsdb")
            saved["at"] = time.monotonic()
        return saved["data"]


def person(row, now):
    found = status(row["grp"], row["name"], row["since"], row, now)
    kind = found["kind"]
    return {
        "name": row["name"],
        "group": row["grp"],
        "locked": bool(row["locked"]),
        # what someone is renamed to when they ask to vanish
        "vanished": row["name"].startswith("Renamed user"),
        "state": found["state"],
        "last": stamp(found["last"]),
        "kind": kind,
        "type": row["last_sysop_type"] if kind == "sysop" else None,
        "wiki": kind and row[f"last_{kind}_wiki"],
        "due": stamp(found["due"]),
        "since": stamp(row["since"]),
        "expiry": stamp(row["expiry"]),
    }


def people(only=None):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = [person(row, now) for row in load()[0] if only is None or only(row)]
    return sorted(rows, key=lambda row: (order[row["state"]], row["due"] or "", row["name"]))


def with_wikis(answer, used):
    urls = load()[1]
    return answer | {"wikis": {wiki: urls[wiki] for wiki in sorted(set(used) - {None}) if wiki in urls}}


def updated():
    # when each job last went well
    done = {}
    for run in load()[2]:
        if run["ok"]:
            done.setdefault(run["job"], stamp(run["finished_at"]))
    return done


def rule(key):
    group = groups[key]
    return {name: group[name] for name in ("title", "short", "months", "counts", "policy", "right", "policy_link")} | {
        "key": key, "apart": group.get("apart", False), "notes": group.get("notes", ())}


def everyone():
    rows = people()
    return with_wikis({"groups": [rule(key) for key in groups], "people": rows, "updated": updated()}, [row["wiki"] for row in rows])


def tidy(name):
    # names start with a capital, but not all letters that have one get it in mediawiki (like georgian)
    name = name.replace("_", " ").strip()
    return name if is_member(name) else name[:1].upper() + name[1:]


def is_member(name):
    return any(row["name"] == name for row in load()[0])


def user(name):
    name = tidy(name)
    rows = [row for row in load()[0] if row["name"] == name]
    if not rows:
        return None
    row = rows[0]
    actions = [{"kind": kind, "at": stamp(row[f"last_{kind}"]), "wiki": row[f"last_{kind}_wiki"],
                "type": row[f"last_{kind}_type"] if kind in ("log", "sysop") else None}
               for kind in kinds if kind not in special or any(kind in groups[row["grp"]]["counts"] for row in rows)]
    return with_wikis({
        "name": name,
        "groups": [found | {"rule": rule(found["group"])} for found in people(lambda row: row["name"] == name)],
        "actions": actions,
        "missing": row["missing"].split(",") if row["missing"] else [],
        "checked": stamp(row["checked_at"]),
        "wiki_count": row["wiki_count"],
    }, [action["wiki"] for action in actions])


def search(text):
    text = text.replace("_", " ").strip().casefold()
    names = {row["name"] for row in load()[0] if text in row["name"].casefold()}
    return sorted(names, key=lambda name: (not name.casefold().startswith(text), name))[:10] if text else []


def about():
    # the note of a run can name servers, so only say how it went
    runs = [{"job": run["job"], "started": stamp(run["started_at"]), "finished": stamp(run["finished_at"]), "ok": run["ok"]}
            for run in load()[2]]
    return {"groups": [rule(key) for key in groups], "runs": runs, "updated": updated()}
