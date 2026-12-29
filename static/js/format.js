// dates, words and links. all times are utc

const exact = new Intl.RelativeTimeFormat('en');
const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

const format = month => new Intl.DateTimeFormat('en-GB', { day: 'numeric', month, year: 'numeric', timeZone: 'UTC' });
const long = format('long'), short = format('short');
export const date = at => (at ? long.format(new Date(at)) : '');
export const shortDate = at => (at ? short.format(new Date(at)) : '');
export const full = at => (at ? date(at) + ', ' + at.slice(11, 16) + ' UTC' : '');
// for files, where dates have to sort
export const plain = at => (at ? at.replace('T', ' ').replace('Z', '') : '');
export const number = n => n.toLocaleString('en');

export function ago(at) {
  const seconds = (new Date(at) - Date.now()) / 1000, size = Math.abs(seconds);
  for (const [unit, length] of [['year', 31557600], ['month', 2629800], ['day', 86400], ['hour', 3600], ['minute', 60]]) {
    if (size >= length) return exact.format(Math.trunc(seconds / length), unit);
  }
  return 'just now';
}

// these dates are about days, so "1 month ago" is too rough here
// counted from date to date in utc, like the dates themselves
const dayNumber = at => Math.floor(new Date(at) / 86400000);
export const inDays = at => relative.format(dayNumber(at) - dayNumber(Date.now()), 'day');

export const accountState = row => [row.vanished && 'Vanished', row.locked && 'Locked'].filter(Boolean).join(', ');
export const accountText = row => row.vanished ? 'This user has vanished' + (row.locked ? ' and the account is globally locked.' : '.') : row.locked ? 'This account is globally locked.' : '';

export const states = {
  due: 'Inactive', soon: 'Soon inactive', incomplete: 'Incomplete', active: 'Active', excluded: 'Excluded'
};

export const kinds = { edit: 'Edit', log: 'Log action', created: 'New account', deleted: 'Deleted edit', interface: 'Interface edit', sysop: 'Global sysop action' };
const sysopActions = {
  delete: 'Deletion', block: 'Block', protect: 'Protection', merge: 'History merge', import: 'Import', abusefilter: 'Filter edit',
  rollback: 'Rollback', move: 'Move', interface: 'Interface edit'
};
// in tables the action itself says more than "global sysop action"
export const kindName = row => sysopActions[row.type] || kinds[row.kind];

export const period = months => (months % 12 ? months + ' months' : months === 12 ? '1 year' : months / 12 + ' years');

export function ruleText(group) {
  if (group.counts.includes('sysop')) return 'Inactive after ' + period(group.months) + ' without using the rights on a wiki where they come from this group.';
  const words = { edit: 'edit', log: 'log action', created: 'new local account', interface: 'interface edit' };
  const what = group.counts.map(kind => words[kind]);
  return 'Inactive after ' + period(group.months) + ' without an ' + (what.length > 1 ? what.slice(0, -1).join(', ') + ' or ' : '') + what[what.length - 1] + ' on any wiki.';
}

const title = name => encodeURIComponent(name.replace(/ /g, '_')).replace(/%3A/g, ':').replace(/%2F/g, '/');
export const meta = page => 'https://meta.wikimedia.org/wiki/' + title(page);
export const guc = name => 'https://guc.toolforge.org/?by=date&user=' + encodeURIComponent(name);
export const crossActivity = name => 'https://crossactivity.toolforge.org/for/' + encodeURIComponent(name);
export const userLink = name => '/user/' + title(name);
export const rightsLog = name => 'https://meta.wikimedia.org/w/index.php?title=Special:Log&type=gblrights&page=' + title('User:' + name);

// where the action can be seen on its wiki
export function actionLink(name, kind, wiki, wikis, at, type) {
  if (!wikis[wiki]) return null;
  if (kind === 'edit') return wikis[wiki] + '/wiki/' + title('Special:Contributions/' + name);
  // that day's edits, because it's somewhere among all the others
  if (kind === 'interface' || type === 'rollback' || type === 'interface') return wikis[wiki] + '/wiki/Special:Contributions?target=' + encodeURIComponent(name) + '&start=' + at.slice(0, 10) + '&end=' + at.slice(0, 10);
  if (kind === 'log' || kind === 'sysop') return wikis[wiki] + '/wiki/' + title('Special:Log/' + name);
  if (kind === 'created') return wikis[wiki] + '/wiki/Special:Log?type=newusers&user=' + encodeURIComponent(name);
  // no link for deleted edits, only admins could open it
  return null;
}
