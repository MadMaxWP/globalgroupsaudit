import calendar
from datetime import timedelta

from audit.groups import excluded, groups, soon_days, special, special_days


def add_months(when, months):
    month = when.month - 1 + months
    year, month = when.year + month // 12, month % 12 + 1
    return when.replace(year=year, month=month, day=min(when.day, calendar.monthrange(year, month)[1]))


def last_action(group, activity):
    # newest thing that counts for the group, as (time, kind). a deleted edit is an edit
    kinds = groups[group]["counts"]
    if "edit" in kinds:
        kinds += ("deleted",)
    found = [(activity[f"last_{kind}"], kind) for kind in kinds if activity.get(f"last_{kind}")]
    return max(found, default=(None, None))


def is_excluded(group, name):
    return name in excluded or name.endswith(groups[group].get("exempt", ()))


def special_kinds(group):
    return [kind for kind in special if kind in groups[group]["counts"]]


def is_checked(group, activity):
    if any(not activity.get(f"{kind}_at") for kind in special_kinds(group)):
        return False
    return bool(activity.get("checked_at")) and not activity.get("missing")


def status(group, name, since, activity, now):
    last, kind = last_action(group, activity)
    # someone who just got the right has the whole period from that day
    start = max((when for when in (last, since) if when), default=None)
    due = start and add_months(start, groups[group]["months"])
    if is_excluded(group, name):
        state = "excluded"
    elif due and due > now + timedelta(days=soon_days):
        state = "active"
    elif not is_checked(group, activity):
        state = "incomplete"
    elif due and due > now:
        state = "soon"
    else:
        state = "due"
    if last is None and state == "due" and special_kinds(group) and due and due < now - timedelta(days=special_days):
        # there may be an older one than we looked for, so the day isn't known
        due = None
    return {"state": state, "last": last, "kind": kind, "due": due}
