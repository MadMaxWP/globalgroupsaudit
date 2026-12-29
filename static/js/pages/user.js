import { computed, onMounted, ref } from 'vue';
import { get } from '../api.js';
import { CdxButton, CdxField, CdxMessage, CdxTypeaheadSearch } from '../codex.js';
import { Loading, PeopleTable, RequestText } from '../components.js';
import { actionLink, ago, crossActivity, full, guc, kinds, meta, rightsLog, userLink } from '../format.js';
import { useRequests } from '../srp.js';

export const UserPage = {
  props: { name: String },
  components: { CdxButton, CdxField, CdxMessage, CdxTypeaheadSearch, Loading, PeopleTable, RequestText },
  setup(props) {
    const shownName = props.name.replace(/_/g, ' ');
    document.title = (shownName || 'User lookup') + ' - Global groups audit';
    const data = ref(null), error = ref(null), results = ref([]);
    onMounted(async () => {
      if (!shownName) return;
      try { data.value = await get('user/' + encodeURIComponent(shownName)); } catch (e) { error.value = e; }
    });
    const groups = computed(() => Object.fromEntries(data.value.groups.map(row => [row.group, row.rule])));

    const due = computed(() => data.value.groups.filter(row => row.state === 'due'));

    let text = '';
    async function look(value) {
      text = value;
      if (!value) { results.value = []; return; }
      try {
        const names = await get('search?q=' + encodeURIComponent(value));
        if (text === value) results.value = names.map(name => ({ value: name, label: name, url: userLink(name) }));
      } catch (e) { results.value = []; }
    }
    return { ...useRequests(), actionLink, ago, crossActivity, data, due, error, guc, full, groups, kinds, look, meta, results, rightsLog, shownName };
  },
  template: `
<cdx-field>
  <template #label>User name</template>
  <template #description>Show the groups and the latest activity of a user.</template>
  <cdx-typeahead-search id="find-user" form-action="/user/" :initial-input-value="shownName" :search-results="results" search-results-label="Users" :highlight-query="true"
    button-label="Look up user" placeholder="User name" @input="look">
    <template #search-no-results-text>No one with this name is in an audited group.</template>
  </cdx-typeahead-search>
</cdx-field>
<section v-if="data">
  <h2>{{ data.name }}</h2>
  <p><a :href="meta('Special:CentralAuth/' + data.name)">Global account</a> · <a :href="rightsLog(data.name)">Rights log</a> · <a :href="guc(data.name)">Global contributions</a> · <a :href="crossActivity(data.name)">CrossActivity</a> · <a :href="meta('User talk:' + data.name)">Talk page</a></p>
  <cdx-message v-if="data.missing.length" type="warning">These wikis did not answer, so newer activity there may be missing: {{ data.missing.join(', ') }}</cdx-message>
  <people-table caption="Global groups" :people="data.groups" :wikis="data.wikis" :groups="groups" hide-name/>
  <h3>Latest activity</h3>
  <ul>
    <li v-for="action in data.actions" :key="action.kind">{{ kinds[action.kind] }}:
      <template v-if="action.at">{{ full(action.at) }} on <a v-if="actionLink(data.name, action.kind, action.wiki, data.wikis)" :href="actionLink(data.name, action.kind, action.wiki, data.wikis)">{{ action.wiki }}</a><template v-else>{{ action.wiki }}</template><template v-if="action.type"> ({{ action.type }})</template></template>
      <template v-else>{{ action.kind === 'deleted' ? 'none found, or not looked up' : 'none found' }}</template>
    </li>
  </ul>
  <template v-if="due.length">
    <h3>Removal request</h3>
    <cdx-button :disabled="checking" @click="check">Check SRP</cdx-button>
    <cdx-message v-if="problem" type="error">{{ problem }}</cdx-message>
    <request-text v-for="row in due" :key="row.group" :row="row" :rule="row.rule" :wikis="data.wikis" :requests="requests"/>
  </template>
  <p v-if="data.checked" class="small">Checked <span :title="full(data.checked)">{{ ago(data.checked) }}</span>. Deleted edits are only looked up for people who are inactive or will be within 60 days.</p>
</section>
<cdx-message v-else-if="error && error.status === 404" type="warning">“{{ shownName }}” is not in an audited group.</cdx-message>
<loading v-else-if="shownName" :error="error" text="Looking up the user…"/>`
};
