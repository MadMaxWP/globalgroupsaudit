from contextlib import contextmanager
from datetime import datetime

import toolforge

batch = 500


def text(value):
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def when(value):
    return datetime.strptime(value[:14], "%Y%m%d%H%M%S") if value else None


def connect(wiki, clusters=("analytics", "web")):
    # some servers refuse our login on one of the two clusters, so try both
    first, second = clusters
    try:
        return toolforge.connect(wiki, cluster=first, connect_timeout=10, read_timeout=300)
    except Exception:
        return toolforge.connect(wiki, cluster=second, connect_timeout=10, read_timeout=300)


@contextmanager
def open(wiki):
    connection = connect(wiki)
    try:
        yield connection
    finally:
        connection.close()


def rows(connection, sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [[text(value) for value in row] for row in cursor.fetchall()]


def in_batches(connection, sql, names):
    # sql has {names} where the list goes
    names, found = list(names), []
    for start in range(0, len(names), batch):
        part = names[start:start + batch]
        found += rows(connection, sql.replace("{names}", ",".join(["%s"] * len(part))), part)
    return found
