import { computed, reactive, ref, watch } from 'vue';
import { useData } from '../api.js';
import { CdxButton, CdxField, CdxMessage, CdxSearchInput, CdxSelect, CdxToggleButtonGroup } from '../codex.js';
import { copy, GroupNotes, Loading, PeopleTable } from '../components.js';
import { accountState, ago, date, full, kindName, kinds, meta, number, plain, ruleText, states, userLink } from '../format.js';
import { route, setQuery } from '../router.js';

const order = Object.keys(states);
const usual = 'due,soon';
const columns = ['state', 'due', 'last', 'since', 'name'];

function compare(key) {
  const down = key[0] === '-' ? -1 : 1, field = key.replace('-', '');
  return (a, b) => {
    if (field === 'state') return down * (order.indexOf(a.state) - order.indexOf(b.state)) || (a.due || '').localeCompare(b.due || '');
    if (field === 'name') return down * a.name.localeCompare(b.name);
    // unknown dates go last whichever way it's sorted
    if (!a[field] || !b[field]) return (a[field] ? 0 : 1) - (b[field] ? 0 : 1);
    return down * (a[field] < b[field] ? -1 : a[field] > b[field] ? 1 : 0);
  };
}

// excel runs cells that start with these as a formula
const cell = value => '"' + String(value || '').replace(/^[=+\-@]/, "'$&").replace(/"/g, '""') + '"';

export const MembersPage = {
  components: { CdxButton, CdxField, CdxMessage, CdxSearchInput, CdxSelect, CdxToggleButtonGroup, GroupNotes, Loading, PeopleTable },
  setup() {
    document.title = 'Global groups audit';
    const { data, error } = useData('people');
    const query = route.value.query;
    const from = (key, allowed, other) => (allowed.includes(query.get(key)) ? query.get(key) : other);
    const filters = reactive({
      group: query.get('group') || 'all',
      status: (query.get('status') || usual).split(',').filter(state => order.includes(state)),
      q: query.get('q') || '',
      kind: from('kind', [...Object.keys(kinds), 'none'], 'all'),
      time: from('time', ['permanent', 'temporary'], 'all'),
      sort: from('sort', columns.flatMap(key => [key, '-' + key]), 'state')
    });
    const page = ref(Math.max(1, parseInt(query.get('page'), 10) || 1));
    const copied = ref('');
    watch(filters, () => { page.value = 1; copied.value = ''; });
    const chosen = computed(() => order.filter(state => filters.status.includes(state)).join(','));
    watch([filters, page], () => setQuery({
      group: filters.group !== 'all' && filters.group, status: chosen.value !== usual && (chosen.value || 'none'), q: filters.q,
      kind: filters.kind !== 'all' && filters.kind, time: filters.time !== 'all' && filters.time,
      sort: filters.sort !== 'state' && filters.sort, page: page.value > 1 && page.value
    }));

    const groups = computed(() => Object.fromEntries(data.value.groups.map(group => [group.key, group])));
    const group = computed(() => data.value && groups.value[filters.group]);
    const apart = computed(() => data.value.groups.filter(one => one.apart).map(one => one.title).join(', '));
    const listed = row => (group.value ? row.group === filters.group : !groups.value[row.group].apart);
    const found = computed(() => {
      const text = filters.q.trim().toLowerCase();
      return data.value.people.filter(row => listed(row) && filters.status.includes(row.state) &&
        (!text || row.name.toLowerCase().includes(text)) &&
        (filters.kind === 'all' || (row.kind || 'none') === filters.kind) &&
        (filters.time === 'all' || !!row.expiry === (filters.time === 'temporary'))).sort(compare(filters.sort));
    });

    // one line for each person, whatever is chosen below
    const gone = computed(() => Object.values(Object.fromEntries(data.value.people.filter(accountState).map(row => [row.name, row])))
      .sort((a, b) => a.name.localeCompare(b.name)));
    const inGroup = computed(() => (data.value ? data.value.people.filter(listed) : []));
    const groupItems = computed(() => [{ value: 'all', label: 'All groups' }, ...data.value.groups.map(one => ({ value: one.key, label: one.title }))]);
    const statusItems = computed(() => order.map(state => ({ value: state, label: states[state] + ' (' + number(inGroup.value.filter(row => row.state === state).length) + ')' })));
    const kindItems = [{ value: 'all', label: 'Any' }, ...Object.entries(kinds).map(([value, label]) => ({ value, label })), { value: 'none', label: 'None found' }];
    const timeItems = [{ value: 'all', label: 'Any' }, { value: 'permanent', label: 'Permanent' }, { value: 'temporary', label: 'Temporary' }];
    // the table has { column: 'asc' }, the url has column or -column
    const sort = computed({
      get: () => ({ [filters.sort.replace('-', '')]: filters.sort[0] === '-' ? 'desc' : 'asc' }),
      set: value => {
        const [key, way] = Object.entries(value)[0] || [];
        filters.sort = !key || way === 'none' ? 'state' : (way === 'desc' ? '-' : '') + key;
      }
    });
    const updatedAt = computed(() => data.value.updated.activity || data.value.updated.members);
    const stale = computed(() => !updatedAt.value || Date.now() - new Date(updatedAt.value) > 36 * 3600 * 1000);

    function csv() {
      const lines = [['User', 'Group', 'Status', 'Last activity (UTC)', 'Type', 'Wiki', 'Inactive from', 'Member since', 'Expires'],
        ...found.value.map(row => [row.name, row.group, states[row.state], plain(row.last), kindName(row), row.wiki, plain(row.due), plain(row.since), plain(row.expiry)])];
      const link = document.createElement('a');
      link.href = URL.createObjectURL(new Blob(['\ufeff' + lines.map(line => line.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }));
      link.download = (group.value ? filters.group : 'global-groups') + '.csv';
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }

    async function wikitext() {
      const lines = found.value.map(row => '|-\n| [[User:' + row.name + '|' + row.name + ']] || ' + groups.value[row.group].title + ' || ' + states[row.state] + ' || ' +
        (row.last ? date(row.last) + ' (' + row.wiki + ')' : '') + ' || ' + date(row.due) + ' || ' + date(row.since));
      const text = '{| class="wikitable sortable"\n! User !! Group !! Status !! Last activity !! Inactive from !! Member since\n' + lines.join('\n') + '\n|}';
      copied.value = await copy(text);
    }
    return { accountState, ago, apart, copied, csv, data, error, filters, found, full, gone, group, groupItems, groups, inGroup, kindItems, meta, number, page, ruleText, sort, stale, statusItems, timeItems, updatedAt, userLink, wikitext };
  },
  template: `
<loading v-if="!data" :error="error" text="Loading members…"/>
<template v-else>
  <cdx-message v-if="stale" type="warning">{{ updatedAt ? 'Activity was last updated ' + ago(updatedAt) + ', so people may have been active since.' : 'The data has not been read yet.' }}</cdx-message>
  <cdx-message v-if="gone.length">Locked or vanished accounts that are still in a group: <template v-for="(row, i) in gone" :key="row.name">{{ i ? ', ' : '' }}<a :href="userLink(row.name)">{{ row.name }}</a> ({{ accountState(row).toLowerCase() }})</template>.</cdx-message>
  <cdx-field class="half">
    <template #label>Global group</template>
    <template #description><template v-if="group">{{ ruleText(group) }} <a :href="meta(group.policy)">Policy</a></template><template v-else>How long someone can be inactive depends on the group.<template v-if="apart"> Only shown when chosen: {{ apart }}.</template></template></template>
    <cdx-select v-model:selected="filters.group" :menu-items="groupItems"/>
  </cdx-field>
  <cdx-field is-fieldset>
    <template #label>Status</template>
    <template #description>Select one or more.</template>
    <cdx-toggle-button-group v-model="filters.status" :buttons="statusItems"/>
  </cdx-field>
  <div class="row">
    <cdx-field><template #label>User name</template><cdx-search-input v-model="filters.q" placeholder="Part of a name"/></cdx-field>
    <cdx-field><template #label>Type of last activity</template><cdx-select v-model:selected="filters.kind" :menu-items="kindItems"/></cdx-field>
    <cdx-field><template #label>Membership</template><cdx-select v-model:selected="filters.time" :menu-items="timeItems"/></cdx-field>
  </div>
  <section>
    <h2>{{ group ? group.title : 'Members' }}</h2>
    <group-notes v-if="group" :notes="group.notes"/>
    <div v-if="inGroup.length" class="bar">
      <span role="status">{{ number(found.length) }} {{ found.length === 1 ? 'result' : 'results' }}. {{ copied }}</span>
      <template v-if="found.length"><cdx-button @click="csv">Download CSV</cdx-button><cdx-button @click="wikitext">Copy wikitext</cdx-button></template>
    </div>
    <p v-if="!inGroup.length">This group has no members right now.</p>
    <people-table v-if="found.length" caption="Members" :people="found" :wikis="data.wikis" :groups="group ? null : groups" v-model:sort="sort" v-model:page="page"/>
    <p v-if="updatedAt" class="small">Activity updated <span :title="full(updatedAt)">{{ ago(updatedAt) }}</span>. Check the user's contributions before asking for removal.</p>
  </section>
</template>`
};
