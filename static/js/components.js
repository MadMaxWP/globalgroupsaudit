import { computed } from 'vue';
import { CdxButton, CdxMessage, CdxProgressIndicator, CdxTable } from './codex.js';
import { actionLink, date, full, inDays, kinds, shortDate, states, userLink } from './format.js';
import { phone } from './router.js';

export const Loading = {
  props: { error: Object, text: String },
  components: { CdxMessage, CdxProgressIndicator },
  template: `<cdx-message v-if="error" type="error">{{ error.message }}</cdx-message><div v-else class="loading"><cdx-progress-indicator>{{ text }}</cdx-progress-indicator></div>`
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
    const link = row => actionLink(row.name, row.kind, row.wiki, props.wikis);
    const day = at => (phone.value ? shortDate(at) : date(at));
    return { columns, day, full, inDays, kinds, link, now, pages, phone, shown, states, userLink };
  },
  template: `
<cdx-table :caption="caption" hide-caption :columns="columns" :data="shown" :sort="sort" @update:sort="$emit('update:sort', $event)">
  <template #item-name="{ row }"><a class="uname" :href="userLink(row.name)">{{ row.name }}</a><div v-if="phone" class="small"><span :class="row.state">{{ states[row.state] }}</span><template v-if="groups">, {{ groups[row.group].short }}</template></div></template>
  <template #item-group="{ row }"><span :class="{ nw: !phone }">{{ groups[row.group].title }}</span><div v-if="phone" class="small" :class="row.state">{{ states[row.state] }}</div></template>
  <template #item-last="{ row }">
    <template v-if="row.last"><span class="nw" :title="full(row.last)">{{ day(row.last) }}</span><div class="small">{{ kinds[row.kind] }} on <a v-if="link(row)" :href="link(row)">{{ row.wiki }}</a><template v-else>{{ row.wiki }}</template></div></template>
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
