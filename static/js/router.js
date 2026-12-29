// plain urls without reloading the page
import { ref } from 'vue';

const read = () => {
  const [name = '', ...rest] = location.pathname.slice(1).split('/');
  let arg = rest.join('/');
  try { arg = decodeURIComponent(arg); } catch (e) {}
  return { name: name || 'home', arg, query: new URLSearchParams(location.search) };
};

export const route = ref(read());

export function go(url) {
  history.pushState(null, '', url);
  route.value = read();
  scrollTo(0, 0);
}

// filters go in the url so a link opens the same list, but don't fill up the back button
export function setQuery(values) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value) query.set(key, value);
  const text = query.toString();
  history.replaceState(null, '', location.pathname + (text ? '?' + text : ''));
}

addEventListener('popstate', () => { route.value = read(); });

document.addEventListener('click', event => {
  const link = event.target.closest && event.target.closest('a[href]');
  if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (link.origin !== location.origin || link.target || link.hasAttribute('download') || !/^\/(|requests|about|user\/.*)$/.test(link.pathname)) return;
  event.preventDefault();
  go(link.href);
});

// tables have fewer columns on phones. same width as in app.css
const narrow = matchMedia('(max-width: 940px)');
export const phone = ref(narrow.matches);
narrow.addEventListener('change', () => { phone.value = narrow.matches; });
