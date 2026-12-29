import re
from collections import defaultdict
from datetime import datetime

from audit import replicas
from audit.groups import groups
from audit.logparams import normalize

# more renames than this for one person is not a real case
most_renames = 5


def plain(name):
    return re.sub(r"[\s_-]+", " ", name).strip().lower()


known = {plain(old): group for group, info in groups.items() for old in (group, *info["old_names"])}


def as_list(value):
    # a list with gaps, {0: a, 4: b}, is how some logs from 2022 to 2024 were saved
    return list(value.values()) if isinstance(value, dict) else value or []


def read_groups(raw):
    # (before, after). old logs are two lines of text, new ones have lists
    params = normalize(raw)
    if "newGroups" in params:
        before, after = as_list(params.get("oldGroups")), as_list(params["newGroups"])
    else:
        lines = params.get("legacy") or params.get("list") or []
        before, after = (list(lines) + ["", ""])[:2]
        before, after = before.split(","), after.split(",")
    return tuple({known[plain(name)] for name in side if plain(name) in known} for side in (before, after))


def since_dates(names):
    # when each person last got each group, also from logs under their old names.
    # an old name can belong to someone else later, so it only counts until the rename
    spans = [(name, name, "9" * 14) for name in names]
    look = spans
    with replicas.open("metawiki") as meta:
        for _ in range(most_renames):
            renames = defaultdict(list)
            for when, title, raw in replicas.in_batches(meta, """
                SELECT log_timestamp, log_title, log_params FROM metawiki_p.logging_logindex
                WHERE log_type = 'gblrename' AND log_action = 'rename' AND log_namespace = -1 AND log_title IN ({names})
                """, {"CentralAuth/" + name.replace(" ", "_") for _, name, _ in look}):
                old = normalize(raw).get("olduser")
                if old:
                    renames[title.split("/", 1)[1].replace("_", " ")].append((when, old.replace("_", " ")))
            earlier = []
            for person, name, until in look:
                when, old = max((one for one in renames[name] if one[0] < until), default=(None, None))
                if old:
                    earlier.append((person, old, when))
            spans, look = spans + earlier, earlier
            if not look:
                break
        logs = defaultdict(list)
        for when, title, raw in replicas.in_batches(meta, """
            SELECT log_timestamp, log_title, log_params FROM metawiki_p.logging_logindex
            WHERE log_type = 'gblrights' AND log_action = 'usergroups' AND log_namespace = 2 AND log_title IN ({names})
            """, {name.replace(" ", "_") for _, name, _ in spans}):
            logs[title.replace("_", " ")].append((when, *read_groups(raw)))
    since = defaultdict(dict)
    for person, name, until in spans:
        for when, before, after in logs[name]:
            for group in after - before if when < until else ():
                since[person][group] = max(replicas.when(when), since[person].get(group, datetime.min))
    return since
