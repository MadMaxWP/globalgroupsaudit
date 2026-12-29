import { computed, ref } from 'vue';
import { CdxButton, CdxMessage, CdxProgressIndicator, CdxTable } from './codex.js';
import { accountState, actionLink, date, full, inDays, kindName, shortDate, states, userLink } from './format.js';
import { phone } from './router.js';
import { message, sectionLink } from './srp.js';

export const Loading = {
  props: { error: Object, text: String },
  components: { CdxMessage, CdxProgressIndicator },
  template: `<cdx-message v-if="error" type="error">{{ error.message }}</cdx-message><div v-else class="loading"><cdx-progress-indicator>{{ text }}</cdx-progress-indicator></div>`
};

// things to check by hand before calling someone inactive
export const GroupNotes = {
  props: { notes: Array },
  components: { CdxMessage },
  template: `<cdx-message v-if="notes.length" class="notes"><p><strong>Check before asking for removal</strong></p><ul><li v-for="note in notes" :key="note">{{ note }}</li></ul></cdx-message>`
};

const size = 50;

export const PeopleTable = {
  props: { people: Array, wikis: Object, groups: Object, caption: String, sort: Object, page: { type: Number, default: 1 }, hideName: Boolean },
  emits: ['update:sort', 'update:page'],
  components: { CdxButton, CdxTable },
  setup(props) {
    const pages = computed(() => Math.max(1, Math.ceil(props.people.length / size)));
    const now = computed(() => Math.min(props.page, pages.value));
    const shown = computed(() => props.people.slice((now.value - 1) * size, now.value * size));
    // on phones the group and status go under the name, and the rest is on the user's page
    const columns = computed(() => {
      const wide = !phone.value, allowSort = !!props.sort;
      return [
        ...(props.hideName ? [] : [{ id: 'name', label: 'User', allowSort }]),
        ...(props.groups && (wide || props.hideName) ? [{ id: 'group', label: 'Group' }] : []),
        { id: 'last', label: 'Last activity', allowSort },
        { id: 'due', label: 'Inactive from', allowSort },
        ...(wide ? [{ id: 'since', label: 'Member since', allowSort }, { id: 'state', label: 'Status', allowSort }] : [])
      ];
    });
    const link = row => actionLink(row.name, row.kind, row.wiki, props.wikis, row.last, row.type);
    const day = at => (phone.value ? shortDate(at) : date(at));
    return { accountState, columns, day, full, inDays, kindName, link, now, pages, phone, shown, states, userLink };
  },
  template: `
<cdx-table :caption="caption" hide-caption :columns="columns" :data="shown" :sort="sort" @update:sort="$emit('update:sort', $event)">
  <template #item-name="{ row }"><a class="uname" :href="userLink(row.name)">{{ row.name }}</a><div v-if="accountState(row)" class="small">{{ accountState(row) }}</div><div v-if="phone" class="small"><span :class="row.state">{{ states[row.state] }}</span><template v-if="groups">, {{ groups[row.group].short }}</template></div></template>
  <template #item-group="{ row }"><span :class="{ nw: !phone }">{{ groups[row.group].title }}</span><div v-if="phone" class="small" :class="row.state">{{ states[row.state] }}</div></template>
  <template #item-last="{ row }">
    <template v-if="row.last"><span class="nw" :title="full(row.last)">{{ day(row.last) }}</span><div class="small">{{ kindName(row) }} on <a v-if="link(row)" :href="link(row)">{{ row.wiki }}</a><template v-else>{{ row.wiki }}</template></div></template>
    <template v-else>None found</template>
  </template>
  <template #item-due="{ row }">
    <template v-if="row.due"><span class="nw" :title="full(row.due)">{{ day(row.due) }}</span><div v-if="row.state !== 'active'" class="small">{{ inDays(row.due) }}</div></template>
    <template v-else>Unknown</template>
  </template>
  <template #item-since="{ row }">
    <span v-if="row.since" class="nw" :title="full(row.since)">{{ day(row.since) }}</span><template v-else>Unknown</template>
    <div v-if="row.expiry" class="small">Expires {{ day(row.expiry) }}</div>
  </template>
  <template #item-state="{ row }"><span class="nw" :class="row.state">{{ states[row.state] }}</span></template>
</cdx-table>
<div v-if="pages > 1" class="pager">
  <cdx-button :disabled="now <= 1" @click="$emit('update:page', now - 1)">Previous</cdx-button>
  <span>Page {{ now }} of {{ pages }}</span>
  <cdx-button :disabled="now >= pages" @click="$emit('update:page', now + 1)">Next</cdx-button>
</div>`
};

// what a live check found, one row per wiki
export const WikiTable = {
  props: { data: Object },
  components: { CdxButton, CdxTable },
  setup(props) {
    const sort = ref({ last: 'desc' }), page = ref(1);
    const rows = computed(() => props.data.wikis.filter(row => row.edit || row.log)
      .map(row => ({ ...row, last: (row.edit || '') > (row.log || '') ? row.edit : row.log })));
    const sorted = computed(() => {
      const [key, way] = Object.entries(sort.value).find(([, one]) => one !== 'none') || ['last', 'desc'];
      const down = way === 'desc' ? -1 : 1;
      // nothing goes last whichever way it's sorted
      return [...rows.value].sort((a, b) => (!a[key] || !b[key] ? !a[key] - !b[key] : down * (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0)));
    });
    const pages = computed(() => Math.max(1, Math.ceil(sorted.value.length / size)));
    const shown = computed(() => sorted.value.slice((page.value - 1) * size, page.value * size));
    const columns = computed(() => [
      { id: 'wiki', label: 'Wiki', allowSort: true }, { id: 'edit', label: 'Last edit', allowSort: true }, { id: 'log', label: 'Last log action', allowSort: true },
      ...(phone.value ? [] : [{ id: 'created', label: 'Account created', allowSort: true }, { id: 'groups', label: 'Local groups' }])
    ]);
    const link = (row, kind) => actionLink(props.data.name, kind, row.wiki, { [row.wiki]: row.url });
    const resort = value => { sort.value = value; page.value = 1; };
    const day = at => (phone.value ? shortDate(at) : date(at));
    return { columns, day, full, link, page, pages, phone, resort, rows, shown, sort };
  },
  template: `
<cdx-table v-if="rows.length" caption="Wikis" hide-caption :columns="columns" :data="shown" :sort="sort" @update:sort="resort">
  <template #item-wiki="{ row }">{{ row.wiki }}<div v-if="phone && row.groups.length" class="small">{{ row.groups.join(', ') }}</div></template>
  <template #item-edit="{ row }"><a v-if="row.edit" class="nw" :href="link(row, 'edit')" :title="full(row.edit)">{{ day(row.edit) }}</a></template>
  <template #item-log="{ row }"><template v-if="row.log"><a class="nw" :href="link(row, 'log')" :title="full(row.log)">{{ day(row.log) }}</a><div class="small">{{ row.log_type }}</div></template></template>
  <template #item-created="{ row }"><span v-if="row.created" class="nw" :title="full(row.created)">{{ day(row.created) }}</span></template>
  <template #item-groups="{ row }">{{ row.groups.join(', ') }}</template>
</cdx-table>
<div v-if="pages > 1" class="pager">
  <cdx-button :disabled="page <= 1" @click="page--">Previous</cdx-button>
  <span>Page {{ page }} of {{ pages }}</span>
  <cdx-button :disabled="page >= pages" @click="page++">Next</cdx-button>
</div>`
};

export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return 'Copied.';
  } catch (e) { return 'The browser did not allow copying.'; }
}

// the message for one user. requests is what's on SRP, or null when nobody has looked yet
export const RequestText = {
  props: { row: Object, rule: Object, wikis: Object, requests: Object },
  components: { CdxButton },
  setup(props) {
    const text = computed(() => message(props.row, props.rule, props.wikis));
    const status = computed(() => props.requests && props.requests[props.row.name]);
    const copied = ref('');
    return { copied, copyText: async () => { copied.value = await copy(text.value); }, sectionLink, status, text };
  },
  template: `
<p v-if="requests"><a v-if="status" :href="sectionLink(row.name)">Already on SRP ({{ status }})</a><template v-else>Not on SRP yet.</template></p>
<pre class="message">{{ text }}</pre>
<div class="bar"><cdx-button @click="copyText">Copy</cdx-button><span role="status">{{ copied }}</span></div>`
};
