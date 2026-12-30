// removal requests for Steward requests/Permissions on meta
import { ref } from 'vue';
import { accountText, date, userLink } from './format.js';

const page = 'Steward requests/Permissions';
export const srp = 'https://meta.wikimedia.org/wiki/Steward_requests/Permissions';

const periods = { 6: 'six months', 12: 'a year', 24: 'two years' };
// as written and with a capital, because not all letters that have one get it in mediawiki (like georgian)
const spellings = name => { const text = name.replace(/_/g, ' ').trim(); return [text, text.charAt(0).toUpperCase() + text.slice(1)]; };

// "... on enwiki." gets "(check)" before the full stop, linked to the user's page here.
// two quotes in a name would turn into italics on wiki
const withCheck = (name, text) => text.replace(/\.$/, '') + ' ([https://globalgroupsaudit.toolforge.org' + userLink(name).replace(/'/g, '%27') + ' check]).';

const request = (name, text) => '==== ' + name + '@global ====\n{{Sr-request\n |status    = <!--don\'t change this line-->\n |domain    = global\n |user name = ' + name + '\n}}\n' + text + ' Thanks! -- ~~~~';

export function message(row, rule, wikis) {
  // enwiki is written enwikipedia there
  const wiki = row.wiki && (wikis[row.wiki] || '').endsWith('.wikipedia.org') ? row.wiki.replace(/wiki$/, 'wikipedia') : row.wiki;
  const special = rule.counts.includes('sysop') ? 'global sysop action' : '';
  const what = special ? 'Last ' + special : row.kind === 'deleted' ? 'Last edit (now deleted)' : rule.counts.includes('log') ? 'Last visible action' : 'Last visible edit';
  const last = row.last
    ? what + ' more than ' + (periods[rule.months] || rule.months + ' months') + ' ago at ' + row.last.slice(11, 16) + ', ' + date(row.last) + ' (UTC) on ' + wiki + '.'
    : special ? 'No ' + special + 's in the last year.' : 'No visible activity was found.';
  return request(row.name, withCheck(row.name, last) + '\nPer the [[' + rule.policy_link + '|policy]], ' + rule.right + ' rights should be removed.');
}

// for an account nobody uses anymore, all groups in one request
export function goneMessage(rows) {
  const rights = rows.map(row => row.rule.right);
  const all = rights.length > 1 ? rights.slice(0, -1).join(', ') + ' and ' + rights[rights.length - 1] : rights[0];
  return request(rows[0].name, withCheck(rows[0].name, accountText(rows[0])) + ' The ' + all + ' rights are not needed anymore.');
}

// meta and the browser keep the answer for this many seconds, so opening the page often is one request
const keep = 300;

// the global requests on the page now, as { user: status }. asked straight from the reader's browser
export async function readRequests(seconds) {
  const query = new URLSearchParams({
    action: 'query', format: 'json', formatversion: 2, prop: 'revisions', rvprop: 'content', rvslots: 'main', titles: page, curtimestamp: 1, origin: '*', maxage: seconds, smaxage: seconds
  });
  let text, at;
  try {
    const answer = await (await fetch('https://meta.wikimedia.org/w/api.php?' + query)).json();
    text = answer.query.pages[0].revisions[0].slots.main.content;
    at = answer.curtimestamp;
  } catch (e) { throw new Error('Meta did not answer. Please try again in a moment.'); }
  const found = {};
  for (const [, inside] of text.replace(/<!--[\s\S]*?-->/g, '').matchAll(/\{\{\s*sr-request\s*\|([\s\S]*?)\n?\s*\}\}/gi)) {
    const field = name => (inside.match(new RegExp('(?:^|\\|)[ \\t]*' + name + '[ \\t]*=[ \\t]*([^|\\n]*)', 'i')) || ['', ''])[1].trim();
    if (field('domain').toLowerCase() === 'global' && field('user name')) for (const name of spellings(field('user name'))) found[name] = field('status').toLowerCase() || 'open';
  }
  return { at, found };
}

export const sectionLink = name => srp + '#' + encodeURIComponent((name + '@global').replace(/ /g, '_'));

export function useRequests() {
  const requests = ref(null), checkedAt = ref(''), checking = ref(false), problem = ref('');
  async function check(seconds = keep) {
    checking.value = true;
    problem.value = '';
    try {
      const { at, found } = await readRequests(seconds);
      requests.value = found;
      checkedAt.value = at;
    } catch (e) { problem.value = e.message; }
    checking.value = false;
  }
  return { check, checkedAt, checking, problem, requests };
}
