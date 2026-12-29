from audit import replicas

# what global sysops do with their rights, on the wikis where they have them

# someone with one of these groups on a wiki has the rights from there
local_admins = {"sysop", "eliminator"}
local_rollbackers = {"rollbacker"}
local_interface = {"interface-admin"}
# these global groups can also roll back, move without a redirect or edit the interface
global_rollbackers = "global-rollbacker"
global_interface = "global-interface-editor"

# only reads back to {since}.
# - moving over a redirect or a protected page writes a delete or protect log by itself, so those are left out
# - everyone can move pages, only a move without a redirect needs the right. user pages are
#   moved like that by a rename too, so they don't count
actions = """
SELECT '{wiki}', u.user_name,
  (SELECT GROUP_CONCAT(g.ug_group) FROM `{wiki}_p`.user_groups g
    WHERE g.ug_user = u.user_id AND (g.ug_expiry IS NULL OR g.ug_expiry > '{now}')),
  (SELECT CONCAT(l.log_timestamp, l.log_type) FROM `{wiki}_p`.logging_userindex l
    WHERE l.log_actor = a.actor_id AND l.log_timestamp > '{since}'
      AND l.log_type IN ('delete', 'block', 'protect', 'merge', 'import', 'abusefilter')
      AND l.log_action NOT IN ('delete_redir', 'delete_redir2', 'move_prot')
    ORDER BY l.log_timestamp DESC LIMIT 1),
  (SELECT r.rev_timestamp FROM `{wiki}_p`.revision_userindex r
    JOIN `{wiki}_p`.change_tag t ON t.ct_rev_id = r.rev_id
    JOIN `{wiki}_p`.change_tag_def d ON d.ctd_id = t.ct_tag_id AND d.ctd_name = 'mw-rollback'
    WHERE r.rev_actor = a.actor_id AND r.rev_timestamp > '{since}'
    ORDER BY r.rev_timestamp DESC LIMIT 1),
  (SELECT m.log_timestamp FROM `{wiki}_p`.logging_userindex m
    WHERE m.log_actor = a.actor_id AND m.log_timestamp > '{since}'
      AND m.log_type = 'move' AND m.log_namespace NOT IN (2, 3)
      AND LOCATE('"5::noredir";s:1:"1"', m.log_params) > 0
    ORDER BY m.log_timestamp DESC LIMIT 1),
  (SELECT e.rev_timestamp FROM `{wiki}_p`.revision_userindex e JOIN `{wiki}_p`.page p ON p.page_id = e.rev_page
    WHERE e.rev_actor = a.actor_id AND e.rev_timestamp > '{since}' AND (p.page_namespace = 8
      OR (p.page_namespace = 2 AND p.page_title REGEXP '[.](css|js|json)$'
        AND SUBSTRING_INDEX(p.page_title, '/', 1) <> REPLACE(u.user_name, ' ', '_')))
    ORDER BY e.rev_timestamp DESC LIMIT 1)
FROM `{wiki}_p`.user u JOIN `{wiki}_p`.actor a ON a.actor_user = u.user_id
WHERE u.user_name IN ({names})
"""


def wikis(names):
    # the ones where global sysops have their rights
    with replicas.open("centralauth") as central:
        found = replicas.rows(central, """
            SELECT ws_type, ws_wikis FROM centralauth_p.wikiset
            JOIN centralauth_p.global_group_restrictions ON ggr_set = ws_id WHERE ggr_group = 'global-sysop'""")
    if len(found) != 1 or found[0][0] not in ("optin", "optout"):
        raise ValueError("the set of global sysop wikis looks wrong")
    listed = set(found[0][1].split(","))
    return set(names) & listed if found[0][0] == "optin" else set(names) - listed


def used(row, global_groups):
    # (name, everything on this wiki that was done with the global sysop right)
    name, local, admin, rollback, move, interface = row
    local = set((local or "").split(","))
    if local & local_admins:
        return name, []
    found = [admin]
    if not local & local_rollbackers and global_rollbackers not in global_groups:
        found += [rollback and rollback + "rollback", move and move + "move"]
    if not local & local_interface and global_interface not in global_groups:
        found.append(interface and interface + "interface")
    return name, [value for value in found if value]
