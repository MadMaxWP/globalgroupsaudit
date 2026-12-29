// removal requests for Steward requests/Permissions on meta
import { ref } from 'vue';
import { date } from './format.js';

const page = 'Steward requests/Permissions';
export const srp = 'https://meta.wikimedia.org/wiki/Steward_requests/Permissions';

const periods = { 6: 'six months', 12: 'a year', 24: 'two years' };
const same = name => { const text = name.replace(/_/g, ' ').trim(); return text.charAt(0).toUpperCase() + text.slice(1); };

export function message(row, rule, wikis) {
  // enwiki is written enwikipedia there
  const wiki = row.wiki && (wikis[row.wiki] || '').endsWith('.wikipedia.org') ? row.wiki.replace(/wiki$/, 'wikipedia') : row.wiki;
  const special = rule.counts.includes('interface') ? 'interface edit' : rule.counts.includes('sysop') ? 'global sysop action' : '';
  const what = special ? 'Last ' + special : row.kind === 'deleted' ? 'Last edit (now deleted)' : rule.counts.includes('log') ? 'Last visible action' : 'Last visible edit';
  const last = row.last
    ? what + ' more than ' + (periods[rule.months] || rule.months + ' months') + ' ago at ' + row.last.slice(11, 16) + ', ' + date(row.last) + ' (UTC) on ' + wiki + '.'
    : special ? 'No ' + special + 's in the last year.' : 'No visible activity was found.';
  return '==== ' + row.name + '@global ====\n{{Sr-request\n |status    = <!--don\'t change this line-->\n |domain    = global\n |user name = ' + row.name + '\n}}\n' +
    last + '\nPer the [[' + rule.policy_link + '|policy]], ' + rule.right + ' rights should be removed. Thanks! -- ~~~~';
}

// the global requests on the page now, as { user: status }. asked straight from the reader's browser
export async function readRequests() {
  const query = new URLSearchParams({
    action: 'query', format: 'json', formatversion: 2, prop: 'revisions', rvprop: 'content', rvslots: 'main', titles: page, origin: '*', maxage: 30, smaxage: 30
  });
  let text;
  try {
    const answer = await (await fetch('https://meta.wikimedia.org/w/api.php?' + query)).json();
    text = answer.query.pages[0].revisions[0].slots.main.content;
  } catch (e) { throw new Error('Meta did not answer. Please try again in a moment.'); }
  const found = {};
  for (const [, inside] of text.replace(/<!--[\s\S]*?-->/g, '').matchAll(/\{\{\s*sr-request\s*\|([\s\S]*?)\n?\s*\}\}/gi)) {
    const field = name => (inside.match(new RegExp('(?:^|\\|)[ \\t]*' + name + '[ \\t]*=[ \\t]*([^|\\n]*)', 'i')) || ['', ''])[1].trim();
    if (field('domain').toLowerCase() === 'global' && field('user name')) found[same(field('user name'))] = field('status').toLowerCase() || 'open';
  }
  return found;
}

export const sectionLink = name => srp + '#' + encodeURIComponent((name + '@global').replace(/ /g, '_'));

// for the pages with a "check" button
export function useRequests() {
  const requests = ref(null), checking = ref(false), problem = ref('');
  async function check() {
    checking.value = true;
    problem.value = '';
    try { requests.value = await readRequests(); } catch (e) { problem.value = e.message; }
    checking.value = false;
  }
  return { check, checking, problem, requests };
}
