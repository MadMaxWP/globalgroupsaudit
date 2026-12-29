from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from audit import replicas, store, sysops
from audit.groups import groups, near_days, special_days
from audit.status import is_excluded, status

kinds = ("edit", "log", "created", "deleted", "interface", "sysop")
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
# the interface is the mediawiki namespace, and with this right also other people's scripts.
# only reads back to {since}, so someone with many other edits doesn't take forever
interface = """
SELECT u.user_name,
  (SELECT r.rev_timestamp FROM `{db}`.revision_userindex r JOIN `{db}`.page p ON p.page_id = r.rev_page
    WHERE r.rev_actor = a.actor_id AND r.rev_timestamp > '{since}' AND (p.page_namespace = 8
      OR (p.page_namespace = 2 AND p.page_title REGEXP '[.](css|js|json)$'
        AND SUBSTRING_INDEX(p.page_title, '/', 1) <> REPLACE(u.user_name, ' ', '_')))
    ORDER BY r.rev_timestamp DESC LIMIT 1),
  (SELECT d.ar_timestamp FROM `{db}`.archive_userindex d
    WHERE d.ar_actor = a.actor_id AND d.ar_timestamp > '{since}' AND d.ar_namespace = 8
    ORDER BY d.ar_timestamp DESC LIMIT 1)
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
    slices, urls, closed = defaultdict(list), {}, set()
    with replicas.open("meta") as meta:
        for wiki, server, url, is_closed in replicas.rows(meta, "SELECT dbname, slice, url, is_closed FROM wiki"):
            if wiki in wikis:
                if is_closed:
                    closed.add(wiki)
                slices[server].append(wiki)
                if url:
                    urls[wiki] = url
    return [group[i:i + set_size] for group in slices.values() for i in range(0, len(group), set_size)], urls, closed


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
    for kind in kinds:
        then, wiki = old.get(f"last_{kind}"), old.get(f"last_{kind}_wiki")
        if then and wiki in failed and (not row[f"last_{kind}"] or then > row[f"last_{kind}"]):
            row |= {f"last_{kind}": then, f"last_{kind}_wiki": wiki}
            if kind in ("log", "sysop"):
                row[f"last_{kind}_type"] = old[f"last_{kind}_type"]


def read_for(some, sql, people, sets):
    # one more query, only for some people and only on their wikis
    theirs = {wiki: names for wiki, all_names in people.items() if (names := [name for name in all_names if name in some])}
    return read(sql, theirs, [wikis for group in sets if (wikis := [wiki for wiki in group if wiki in theirs])])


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
    sets, urls, closed = make_sets(people)
    unlisted = set(people) - {wiki for group in sets for wiki in group}
    found, failed = read(visible, people, sets)
    best = {name: {} for name in ids}
    for wiki, some in found.items():
        for name, edit, log, created in some:
            for kind, value in (("edit", edit), ("log", log), ("created", created)):
                newest(best, name, kind, value, wiki)

    missing, wiki_count = defaultdict(set), defaultdict(int)
    for names in people.values():
        for name in names:
            wiki_count[name] += 1
    # a wiki that isn't on the replicas yet can't be read either
    for wiki in unlisted | set(failed):
        for name in people[wiki]:
            missing[name].add(wiki)

    def who_counts(kind):
        return {row["name"] for row in members if kind in groups[row["grp"]]["counts"] and not is_excluded(row["grp"], row["name"])}

    since = (now - timedelta(days=special_days)).strftime("%Y%m%d%H%M%S")
    editors = who_counts("interface")
    if editors:
        found, bad = read_for(editors, interface.replace("{since}", since), people, sets)
        for wiki, some in found.items():
            for name, *times in some:
                for then in times:
                    newest(best, name, "interface", then, wiki)
        for wiki in bad:
            for name in editors & set(people[wiki]):
                missing[name].add(wiki)
        failed |= bad

    admins, not_looked = who_counts("sysop"), set()
    if admins:
        global_groups = defaultdict(set)
        for row in members:
            global_groups[row["name"]].add(row["grp"])
        try:
            # closed wikis aren't in the list, but global sysops still clean up there
            theirs = sysops.wikis() | closed
        except (OSError, ValueError, KeyError, IndexError) as error:
            # they stay incomplete with what was known, and the hourly job tries again
            failed["global sysop wikis"] = str(error)
            admins, not_looked = set(), admins
        else:
            sql = sysops.actions.replace("{since}", since).replace("{now}", now.strftime("%Y%m%d%H%M%S"))
            found, bad = read_for(admins, sql, {wiki: names for wiki, names in people.items() if wiki in theirs}, sets)
            for wiki, some in found.items():
                for row in some:
                    name, values = sysops.used(row, global_groups[row[0]])
                    for value in values:
                        newest(best, name, "sysop", value, wiki)
            for wiki in bad:
                for name in admins & set(people[wiki]):
                    missing[name].add(wiki)
            failed |= bad

    def row_for(name):
        row = {"user_id": ids[name], "checked_at": now, "missing": ",".join(sorted(missing[name])) or None,
               "interface_at": now if name in editors else None, "sysop_at": now if name in admins else None,
               "wiki_count": wiki_count[name]}
        for kind in kinds:
            then, wiki, extra = best[name].get(kind, (None, None, None))
            row |= {f"last_{kind}": replicas.when(then), f"last_{kind}_wiki": wiki}
            if kind in ("log", "sysop"):
                row[f"last_{kind}_type"] = extra
        before = old.get(ids[name], {})
        keep_old(row, before, missing[name])
        if name in not_looked:
            row |= {column: before.get(column) for column in ("last_sysop", "last_sysop_wiki", "last_sysop_type")}
        return row

    # deleted edits only matter for people who are about to be due
    near = {row["name"] for row in members if "edit" in groups[row["grp"]]["counts"]
            and ((due := status(row["grp"], row["name"], row["since"], row_for(row["name"]), now)["due"]) is None
                 or due < now + timedelta(days=near_days))}
    if near:
        found, bad = read_for(near, deleted, people, sets)
        for wiki, some in found.items():
            for name, then in some:
                newest(best, name, "deleted", then, wiki)
        for wiki in bad:
            for name in near & set(people[wiki]):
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
    if editors:
        note += f", {len(editors)} for interface edits"
    if admins:
        note += f", {len(admins)} for global sysop actions"
    if unlisted:
        note += f". not on the replicas: {', '.join(sorted(unlisted))}"
    if failed:
        note += ". failed: " + ", ".join(f"{wiki} ({error})" for wiki, error in sorted(failed.items()))
    return note
