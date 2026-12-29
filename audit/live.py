import threading
import time
from collections import OrderedDict, defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone

from audit import manywikis, replicas

# one user on all their wikis, read when someone asks for it. False turns the whole thing off
enabled = True

# web is the cluster for things people wait for
clusters = ("web", "analytics")
# all servers are read at the same time, see manywikis.py.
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
FROM `{wiki}_p`.user u LEFT JOIN `{wiki}_p`.actor a ON a.actor_user = u.user_id WHERE u.user_name IN ({names})
"""


class Busy(Exception):
    pass


def read_accounts(user):
    connection = manywikis.connect(["centralauth"], clusters, query_seconds)
    try:
        return replicas.rows(connection, accounts, (user,))
    finally:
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
    queries = manywikis.plan(servers, dict.fromkeys(urls, [user]), wikis_per_query, wikis_per_query)
    rows, failed = manywikis.read_all(connections, activity.replace("{now}", now), queries, clusters=clusters, seconds=query_seconds)
    return {
        "name": user,
        "at": iso(now),
        "wiki_count": len(found),
        "failed": sorted(failed),
        "unlisted": len(found) - len(urls),
        "wikis": [{"wiki": wiki, "url": urls[wiki], "created": iso(created), "edit": iso(edit), "log": iso(log),
                   "log_type": log[14:] if log else None, "groups": groups.split(",") if groups else []}
                  for wiki in sorted(rows) for created, edit, log, groups in rows[wiki]],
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
