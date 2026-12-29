from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from audit import replicas, store
from audit.groups import near_days
from audit.status import status

workers = 4
# wikis one connection reads before the next set
set_size = 20

# user_editcount also counts deleted edits, so 0 means there is nothing to look for.
# order by and limit 1 stop at the newest row, max() reads all of them on the replicas
visible = """
SELECT u.user_name,
  IF(u.user_editcount = 0, NULL, (SELECT r.rev_timestamp FROM `{db}`.revision_userindex r
    WHERE r.rev_actor = a.actor_id ORDER BY r.rev_timestamp DESC LIMIT 1)),
  (SELECT CONCAT(l.log_timestamp, l.log_type) FROM `{db}`.logging_userindex l
    WHERE l.log_actor = a.actor_id AND l.log_type <> 'newusers' ORDER BY l.log_timestamp DESC LIMIT 1),
  u.user_registration
FROM `{db}`.user u JOIN `{db}`.actor a ON a.actor_user = u.user_id
WHERE u.user_name IN ({names})
"""
deleted = """
SELECT u.user_name, (SELECT d.ar_timestamp FROM `{db}`.archive_userindex d
    WHERE d.ar_actor = a.actor_id ORDER BY d.ar_timestamp DESC LIMIT 1)
FROM `{db}`.user u JOIN `{db}`.actor a ON a.actor_user = u.user_id
WHERE u.user_name IN ({names}) AND (u.user_editcount IS NULL OR u.user_editcount > 0)
"""


def accounts(names):
    # wiki -> the people who have an account there
    found = defaultdict(list)
    with replicas.open("centralauth") as central:
        for name, wiki in replicas.in_batches(central, "SELECT lu_name, lu_wiki FROM localuser WHERE lu_name IN ({names})", names):
            found[wiki].append(name)
    return found


def make_sets(wikis):
    # wikis on the same server can share a connection
    slices, urls = defaultdict(list), {}
    with replicas.open("meta") as meta:
        for wiki, server, url in replicas.rows(meta, "SELECT dbname, slice, url FROM wiki"):
            if wiki in wikis:
                slices[server].append(wiki)
                if url:
                    urls[wiki] = url
    return [group[i:i + set_size] for group in slices.values() for i in range(0, len(group), set_size)], urls


def read_set(sql, wikis, people):
    connection, found, failed = None, {}, {}
    try:
        for wiki in wikis:
            for attempt in (1, 2):
                try:
                    connection = connection or replicas.connect(wiki)
                    found[wiki] = replicas.in_batches(connection, sql.replace("{db}", wiki + "_p"), people[wiki])
                    break
                except Exception as error:
                    if connection is not None:
                        connection.close()
                        connection = None
                    if attempt == 2:
                        failed[wiki] = str(error)
    finally:
        if connection is not None:
            connection.close()
    return found, failed


def read(sql, people, sets):
    found, failed = {}, {}
    with ThreadPoolExecutor(workers) as pool:
        for some, bad in pool.map(lambda wikis: read_set(sql, wikis, people), sets):
            found |= some
            failed |= bad
    return found, failed


def newest(best, name, kind, value, wiki):
    if value and value[:14] > best[name].get(kind, ("",))[0]:
        best[name][kind] = (value[:14], wiki, value[14:])


def keep_old(row, old, failed):
    # a wiki that didn't answer may still have the newest action we knew about
    for kind in ("edit", "log", "created", "deleted"):
        then, wiki = old.get(f"last_{kind}"), old.get(f"last_{kind}_wiki")
        if then and wiki in failed and (not row[f"last_{kind}"] or then > row[f"last_{kind}"]):
            row |= {f"last_{kind}": then, f"last_{kind}_wiki": wiki}
            if kind == "log":
                row["last_log_type"] = old["last_log_type"]


def update(only=None):
    # only: {id: name}, for people who just joined. everyone without it
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with store.open() as cursor:
        cursor.execute("SELECT u.id, u.name, m.grp, m.since FROM users u JOIN members m ON m.user_id = u.id")
        members = [row for row in cursor.fetchall() if only is None or row["id"] in only]
        cursor.execute("SELECT * FROM activity")
        old = {row["user_id"]: row for row in cursor.fetchall()}
    ids = {row["name"]: row["id"] for row in members}
    if not ids:
        return "nobody to check"

    people = accounts(ids)
    sets, urls = make_sets(people)
    unlisted = set(people) - {wiki for group in sets for wiki in group}
    found, failed = read(visible, people, sets)
    best = {name: {} for name in ids}
    for wiki, some in found.items():
        for name, edit, log, created in some:
            for kind, value in (("edit", edit), ("log", log), ("created", created)):
                newest(best, name, kind, value, wiki)

    missing = defaultdict(set)
    for wiki in failed:
        for name in people[wiki]:
            missing[name].add(wiki)

    def row_for(name):
        row = {"user_id": ids[name], "checked_at": now, "missing": ",".join(sorted(missing[name])) or None}
        for kind in ("edit", "log", "created", "deleted"):
            then, wiki, extra = best[name].get(kind, (None, None, None))
            row |= {f"last_{kind}": replicas.when(then), f"last_{kind}_wiki": wiki}
            if kind == "log":
                row["last_log_type"] = extra
        keep_old(row, old.get(ids[name], {}), missing[name])
        return row

    # deleted edits only matter for people who are about to be due
    near = {row["name"] for row in members
            if (due := status(row["grp"], row["name"], row["since"], row_for(row["name"]), now)["due"]) is None
            or due < now + timedelta(days=near_days)}
    if near:
        theirs = {wiki: some for wiki, names in people.items() if (some := [name for name in names if name in near])}
        found, bad = read(deleted, theirs, [some for wikis in sets if (some := [wiki for wiki in wikis if wiki in theirs])])
        for wiki, some in found.items():
            for name, then in some:
                newest(best, name, "deleted", then, wiki)
        for wiki in bad:
            for name in theirs[wiki]:
                missing[name].add(wiki)
        failed |= bad

    rows = [row_for(name) for name in ids]
    columns = list(rows[0])
    with store.open() as cursor:
        cursor.executemany(
            f"REPLACE INTO activity ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})",
            [[row[column] for column in columns] for row in rows])
        cursor.executemany("REPLACE INTO wikis (name, url) VALUES (%s, %s)", list(urls.items()))
    note = f"{len(ids)} users on {len(people)} wikis, {len(near)} checked for deleted edits"
    if unlisted:
        note += f". not on the replicas: {', '.join(sorted(unlisted))}"
    if failed:
        note += ". failed: " + ", ".join(f"{wiki} ({error})" for wiki, error in sorted(failed.items()))
    return note
