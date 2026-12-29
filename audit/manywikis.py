from collections import defaultdict

import pymysql

from audit import replicas

# one question to many wikis. wikis on the same server are asked with one union all query,
# so 1010 wikis take about a dozen queries and not 1010.
# in the sql, {wiki} is the wiki and {names} the users. the first column has to be '{wiki}'

names_per_wiki = 500
# access denied, unknown database, table denied, no such table
not_there = (1044, 1049, 1142, 1146)
# the query took too long or was killed
too_slow = (1317, 1969)


def plan(servers, people, most_wikis, most_names):
    # [[(wiki, names), ...], ...], one list per query
    queries = []
    for wikis in servers.values():
        query, count = [], 0
        for wiki in wikis:
            for start in range(0, len(people[wiki]), names_per_wiki):
                names = people[wiki][start:start + names_per_wiki]
                if query and (len(query) >= most_wikis or count + len(names) > most_names):
                    queries.append(query)
                    query, count = [], 0
                query.append((wiki, names))
                count += len(names)
        if query:
            queries.append(query)
    return queries


def connect(wikis, clusters, seconds):
    # any wiki of a server will do to get on it, so one that's gone doesn't matter
    for wiki in wikis[:3]:
        try:
            connection = replicas.connect(wiki, clusters)
            break
        except pymysql.MySQLError as error:
            problem = error
    else:
        raise problem
    with connection.cursor() as cursor:
        cursor.execute(f"SET SESSION max_statement_time = {seconds}")
    return connection


def ask(connection, sql, query, leave_out):
    # (rows, {wiki: error}). one bad wiki fails the whole query, so for the errors in
    # leave_out it's cut in half until only that wiki is left out
    text = " UNION ALL ".join(sql.replace("{wiki}", wiki).replace("{names}", ",".join(["%s"] * len(names))) for wiki, names in query)
    try:
        return replicas.rows(connection, text, [name for _, names in query for name in names]), {}
    except pymysql.MySQLError as error:
        if error.args[0] not in leave_out:
            raise
        if len(query) == 1:
            return [], {query[0][0]: str(error)}
    half = len(query) // 2
    rows, failed = ask(connection, sql, query[:half], leave_out)
    more, bad = ask(connection, sql, query[half:], leave_out)
    return rows + more, failed | bad


def read(sql, query, clusters, seconds, tries=1, leave_out=not_there):
    wikis = [wiki for wiki, _ in query]
    while True:
        connection, tries = None, tries - 1
        try:
            connection = connect(wikis, clusters, seconds)
            return ask(connection, sql, query, leave_out)
        except (pymysql.MySQLError, OSError) as error:
            # the server is away. the others can still answer
            if tries <= 0:
                return [], dict.fromkeys(wikis, str(error))
        finally:
            if connection is not None:
                connection.close()


def read_all(pool, sql, queries, **options):
    # ({wiki: rows without the wiki}, {wiki: error})
    found, failed = defaultdict(list), {}
    for rows, bad in pool.map(lambda query: read(sql, query, **options), queries):
        for wiki, *row in rows:
            found[wiki].append(row)
        failed |= bad
    return found, failed
