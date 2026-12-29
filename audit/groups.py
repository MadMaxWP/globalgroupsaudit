# one entry per global group. to add a group, add it here
# months: how long someone can be inactive
# counts: what is activity for this group: edit, log, created (a new local account)
#   or interface (an edit to the interface, or to someone else's css, js or json)
# old_names: how the group is written in old rights logs
# exempt: name endings of accounts the policy doesn't apply to
# right and policy_link: how they're written in removal requests
groups = {
    "global-ipblock-exempt": {
        "title": "Global IP block exemption",
        "short": "GIPBE",
        "months": 12,
        "counts": ("edit", "log", "created"),
        "old_names": (),
        "policy": "Global IP block exemptions",
        "right": "GIPBE",
        "policy_link": "Special:PermaLink/30754121",
    },
    "global-rollbacker": {
        "title": "Global rollbackers",
        "short": "GR",
        "months": 24,
        "counts": ("edit",),
        "old_names": ("global rollback",),
        "policy": "Global rollback",
        "right": "global rollbacker",
        "policy_link": "Special:PermaLink/30731360",
    },
    "abusefilter-helper": {
        "title": "Abuse filter helpers",
        "short": "AFH",
        "months": 12,
        "counts": ("edit",),
        "old_names": (),
        "policy": "Abuse filter helpers",
        "right": "abuse filter helper",
        "policy_link": "Abuse filter helpers",
    },
    "abusefilter-maintainer": {
        "title": "Abuse filter maintainers",
        "short": "AFM",
        "months": 6,
        "counts": ("edit",),
        "old_names": (),
        "policy": "Abuse filter maintainers",
        "right": "abuse filter maintainer",
        "policy_link": "Abuse filter maintainers",
    },
    "global-interface-editor": {
        "title": "Global interface editors",
        "short": "GIE",
        "months": 6,
        "counts": ("interface",),
        "old_names": (),
        "exempt": ("(WMF)", "-WMF"),
        "policy": "Global interface editors",
        "right": "global interface editor",
        "policy_link": "Global interface editors",
    },
}

# never due, whatever their activity
excluded = {"Stwalkerbot", "Abusefilter global search service account"}

# due within this many days is shown as soon
soon_days = 30
# deleted edits are only looked up for people this close to their limit
near_days = 60
# how far back interface edits are looked for. has to be longer than the months of those groups
interface_days = 400
