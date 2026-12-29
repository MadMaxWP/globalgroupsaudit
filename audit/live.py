import threading
import time
from collections import OrderedDict, defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone

import pymysql

from audit import replicas

# one user on all their wikis, read when someone asks for it. False turns the whole thing off
enabled = True

# wikis on the same server are read with one query, and all servers at the same time.
# someone with an account on all 1010 wikis takes 11 queries and about a second
wikis_per_query = 250
query_seconds = 20
# for the whole tool, not for each check
connections = ThreadPoolExecutor(8)
# requests that can wait for a check. the web server has 8 threads, so pages still open
seats = threading.BoundedSemaphore(4)
keep_seconds = 300
keep_answers = 30

accounts = """
SELECT w.dbname, w.slice, w.url FROM centralauth_p.localuser l
LEFT JOIN meta_p.wiki w ON w.dbname = l.lu_wiki WHERE l.lu_name = %s
"""
# order by and limit 1 stop at the newest row, however many edits there are.
# someone who never did anything on a wiki may not have an actor there
activity = """
SELECT '{wiki}', u.user_registration,
  (SELECT r.rev_timestamp FROM `{wiki}_p`.revision_userindex r
    WHERE r.rev_actor = a.actor_id ORDER BY r.rev_timestamp DESC LIMIT 1),
  (SELECT CONCAT(l.log_timestamp, l.log_type) FROM `{wiki}_p`.logging_userindex l
    WHERE l.log_actor = a.actor_id AND l.log_type <> 'newusers' ORDER BY l.log_timestamp DESC LIMIT 1),
  (SELECT GROUP_CONCAT(g.ug_group ORDER BY g.ug_group) FROM `{wiki}_p`.user_groups g
    WHERE g.ug_user = u.user_id AND (g.ug_expiry IS NULL OR g.ug_expiry > '{now}'))
FROM `{wiki}_p`.user u LEFT JOIN `{wiki}_p`.actor a ON a.actor_user = u.user_id WHERE u.user_name = %s
"""
# access denied, unknown database, table denied, no such table
not_there = (1044, 1049, 1142, 1146)


class Busy(Exception):
    pass


def connect(wikis):
    # any wiki of a server will do to get on it, so one that's gone doesn't matter
    for wiki in wikis[:3]:
        try:
            connection = replicas.connect(wiki, ("web", "analytics"))
            break
        except pymysql.MySQLError as error:
            problem = error
    else:
        raise problem
    with connection.cursor() as cursor:
        cursor.execute(f"SET SESSION max_statement_time = {query_seconds}")
    return connection


def read_accounts(user):
    connection = connect(["centralauth"])
    try:
        return replicas.rows(connection, accounts, (user,))
    finally:
        connection.close()


def ask(connection, wikis, user, now):
    # (rows, wikis that aren't there). one missing wiki fails the whole query,
    # so cut it in half until only that wiki is left out
    sql = " UNION ALL ".join(activity.replace("{wiki}", wiki).replace("{now}", now) for wiki in wikis)
    try:
        return replicas.rows(connection, sql, [user] * len(wikis)), []
    except pymysql.MySQLError as error:
        if error.args[0] not in not_there:
            raise
    if len(wikis) == 1:
        return [], wikis
    half = len(wikis) // 2
    first, second = (ask(connection, some, user, now) for some in (wikis[:half], wikis[half:]))
    return first[0] + second[0], first[1] + second[1]


def read_activity(wikis, user, now):
    connection = None
    try:
        connection = connect(wikis)
        return ask(connection, wikis, user, now)
    except (pymysql.MySQLError, OSError):
        # the server is away or too slow. the others can still answer
        return [], wikis
    finally:
        if connection is not None:
            connection.close()


def iso(value):
    then = replicas.when(value)
    return then and then.strftime("%Y-%m-%dT%H:%M:%SZ")


def read(user):
    now = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    found = connections.submit(read_accounts, user).result()
    servers, urls = defaultdict(list), {}
    for wiki, server, url in found:
        # a new wiki can have accounts before it's on the replicas
        if wiki:
            servers[server].append(wiki)
            urls[wiki] = url
    queries = [wikis[i:i + wikis_per_query] for wikis in servers.values() for i in range(0, len(wikis), wikis_per_query)]
    rows, failed = [], []
    for some, missing in connections.map(lambda wikis: read_activity(wikis, user, now), queries):
        rows += some
        failed += missing
    return {
        "name": user,
        "at": iso(now),
        "wiki_count": len(found),
        "failed": sorted(failed),
        "unlisted": len(found) - len(urls),
        "wikis": [{"wiki": wiki, "url": urls[wiki], "created": iso(created), "edit": iso(edit), "log": iso(log),
                   "log_type": log[14:] if log else None, "groups": groups.split(",") if groups else []}
                  for wiki, created, edit, log, groups in sorted(rows, key=lambda row: row[0])],
    }


lock = threading.Lock()
answers = OrderedDict()


def check(user):
    # people who ask for the same user share one answer, also while it's being read
    with lock:
        until, answer = answers.get(user, (0, None))
        fresh = time.monotonic() < until
    if fresh and answer.done():
        return answer.result()
    if not seats.acquire(blocking=False):
        raise Busy
    try:
        with lock:
            until, answer = answers.get(user, (0, None))
            mine = time.monotonic() >= until
            if mine:
                answer = Future()
                answers[user] = (time.monotonic() + keep_seconds, answer)
                answers.move_to_end(user)
                if len(answers) > keep_answers:
                    answers.popitem(last=False)
        if mine:
            try:
                answer.set_result(read(user))
            except Exception as error:
                answer.set_exception(error)
            # an answer with something missing isn't kept, so trying again helps
            if answer.exception() or answer.result()["failed"]:
                with lock:
                    answers.pop(user, None)
        return answer.result()
    finally:
        seats.release()
