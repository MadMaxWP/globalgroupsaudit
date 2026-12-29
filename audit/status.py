import calendar
from datetime import timedelta

from audit.groups import excluded, groups, soon_days


def add_months(when, months):
    month = when.month - 1 + months
    year, month = when.year + month // 12, month % 12 + 1
    return when.replace(year=year, month=month, day=min(when.day, calendar.monthrange(year, month)[1]))


def last_action(group, activity):
    # newest thing that counts for the group, as (time, kind). a deleted edit is an edit
    kinds = groups[group]["counts"] + ("deleted",)
    found = [(activity[f"last_{kind}"], kind) for kind in kinds if activity.get(f"last_{kind}")]
    return max(found, default=(None, None))


def status(group, name, since, activity, now):
    last, kind = last_action(group, activity)
    # someone who just got the right has the whole period from that day
    start = max((when for when in (last, since) if when), default=None)
    due = start and add_months(start, groups[group]["months"])
    if name in excluded:
        state = "excluded"
    elif due and due > now + timedelta(days=soon_days):
        state = "active"
    elif activity.get("missing") or not activity.get("checked_at"):
        state = "incomplete"
    elif due and due > now:
        state = "soon"
    else:
        state = "due"
    return {"state": state, "last": last, "kind": kind, "due": due}
