import re
from collections import defaultdict

from audit import replicas
from audit.groups import groups
from audit.logparams import normalize

# more renames than this for one person is not a real case
most_renames = 5


def plain(name):
    return re.sub(r"[\s_-]+", " ", name).strip().lower()


known = {plain(old): group for group, info in groups.items() for old in (group, *info["old_names"])}


def read_groups(raw):
    # (before, after). old logs are two lines of text, new ones have lists
    params = normalize(raw)
    if "newGroups" in params:
        before, after = params.get("oldGroups") or [], params["newGroups"] or []
    else:
        lines = params.get("legacy") or params.get("list") or []
        before, after = (list(lines) + ["", ""])[:2]
        before, after = before.split(","), after.split(",")
    return tuple({known[plain(name)] for name in side if plain(name) in known} for side in (before, after))


def since_dates(names):
    # when each person last got each group, also from logs under their old names
    owner = {name: name for name in names}
    look = set(names)
    with replicas.open("metawiki") as meta:
        for _ in range(most_renames):
            earlier = {}
            for title, raw in replicas.in_batches(meta, """
                SELECT log_title, log_params FROM metawiki_p.logging_logindex
                WHERE log_type = 'gblrename' AND log_action = 'rename' AND log_namespace = -1 AND log_title IN ({names})
                """, ["CentralAuth/" + name.replace(" ", "_") for name in look]):
                old = normalize(raw).get("olduser")
                name = title.split("/", 1)[1].replace("_", " ")
                if old and old not in owner:
                    earlier[old] = owner[name]
            owner |= earlier
            look = set(earlier)
            if not look:
                break
        logs = replicas.in_batches(meta, """
            SELECT log_timestamp, log_title, log_params FROM metawiki_p.logging_logindex
            WHERE log_type = 'gblrights' AND log_action = 'usergroups' AND log_namespace = 2 AND log_title IN ({names})
            """, [name.replace(" ", "_") for name in owner])
    since = defaultdict(dict)
    for when, title, raw in sorted(logs, key=lambda log: log[0]):
        before, after = read_groups(raw)
        for group in after - before:
            since[owner[title.replace("_", " ")]][group] = replicas.when(when)
    return since
