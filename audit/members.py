from collections import defaultdict

from audit import replicas, rights, store
from audit.groups import groups
from audit.status import is_excluded, special_kinds


class ListLooksWrong(Exception):
    pass


def current():
    with replicas.open("centralauth") as central:
        return replicas.rows(central, f"""
            SELECT gu_id, gu_name, gug_group, gug_expiry FROM global_user_groups JOIN globaluser ON gu_id = gug_user
            WHERE gug_group IN ({",".join(["%s"] * len(groups))})
              AND (gug_expiry IS NULL OR gug_expiry > DATE_FORMAT(UTC_TIMESTAMP(), '%%Y%%m%%d%%H%%i%%S'))
            """, tuple(groups))


def needs_check(row):
    # nobody has looked at this person yet, or not for what this group counts
    if row["checked_at"] is None:
        return True
    return any(row[f"{kind}_at"] is None for kind in special_kinds(row["grp"])) and not is_excluded(row["grp"], row["name"])


def update():
    found = current()
    now = {(user, group): expiry for user, _, group, expiry in found}
    names = {user: name for user, name, _, _ in found}
    with store.open() as cursor:
        cursor.execute("SELECT user_id, grp, since FROM members")
        before = {(row["user_id"], row["grp"]): row["since"] for row in cursor.fetchall()}
    sizes = defaultdict(lambda: [0, 0])
    for place, pairs in enumerate((before, now)):
        for _, group in pairs:
            sizes[group][place] += 1
    # half of a group doesn't leave in an hour. that's a bad answer, so change nothing
    for group, (had, has) in sizes.items():
        if group in groups and had >= 10 and has < had / 2:
            raise ListLooksWrong(f"{group} went from {had} to {has}")

    look = {names[user] for user, group in now if before.get((user, group)) is None}
    since = rights.since_dates(look) if look else {}
    gone = set(before) - set(now)
    with store.open() as cursor:
        cursor.executemany("INSERT INTO users (id, name) VALUES (%s, %s) ON DUPLICATE KEY UPDATE name = VALUES(name)", list(names.items()))
        cursor.executemany(
            "INSERT INTO members (user_id, grp, since, expiry) VALUES (%s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE since = COALESCE(since, VALUES(since)), expiry = VALUES(expiry)",
            [(user, group, since.get(names[user], {}).get(group), replicas.when(expiry)) for (user, group), expiry in now.items()])
        cursor.executemany("DELETE FROM members WHERE user_id = %s AND grp = %s", list(gone))
        cursor.execute("DELETE FROM users WHERE id NOT IN (SELECT user_id FROM members)")
        cursor.execute("DELETE FROM activity WHERE user_id NOT IN (SELECT user_id FROM members)")
        cursor.execute("""
            SELECT u.id, u.name, m.grp, a.* FROM users u
            JOIN members m ON m.user_id = u.id LEFT JOIN activity a ON a.user_id = u.id""")
        new = {row["id"]: row["name"] for row in cursor.fetchall() if needs_check(row)}
        cursor.execute("SELECT COUNT(*) AS n FROM members WHERE since IS NULL")
        unknown = cursor.fetchone()["n"]
    note = f"{len(names)} users, {len(set(now) - set(before))} added, {len(gone)} removed, {unknown} without a since date"
    return note, new
