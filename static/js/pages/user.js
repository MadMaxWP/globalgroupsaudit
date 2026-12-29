import { computed, onMounted, ref, watch } from 'vue';
import { get } from '../api.js';
import { CdxAccordion, CdxButton, CdxField, CdxMessage, CdxTypeaheadSearch } from '../codex.js';
import { GroupNotes, Loading, PeopleTable, RequestText, WikiTable } from '../components.js';
import { accountText, actionLink, ago, crossActivity, full, guc, kinds, meta, rightsLog, userLink } from '../format.js';
import { goneMessage, srp, useRequests } from '../srp.js';

export const UserPage = {
  props: { name: String },
  components: { CdxAccordion, CdxButton, CdxField, CdxMessage, CdxTypeaheadSearch, GroupNotes, Loading, PeopleTable, RequestText, WikiTable },
  setup(props) {
    const shownName = props.name.replace(/_/g, ' ');
    document.title = (shownName || 'User lookup') + ' - Global groups audit';
    const data = ref(null), error = ref(null), results = ref([]);
    onMounted(async () => {
      if (!shownName) return;
      try { data.value = await get('user/' + encodeURIComponent(shownName)); } catch (e) { error.value = e; }
    });
    const groups = computed(() => Object.fromEntries(data.value.groups.map(row => [row.group, row.rule])));

    // notes only matter when someone looks inactive
    const notes = computed(() => data.value.groups.filter(row => ['due', 'soon'].includes(row.state)).flatMap(row => row.rule.notes));
    const nothing = { deleted: 'none found, or not looked up', interface: 'none in the last 400 days', sysop: 'none in the last 400 days' };

    const { check: checkRequests, problem: requestProblem, requests } = useRequests();
    const requestOpen = ref(false);
    watch(requestOpen, open => { if (open && !requests.value) checkRequests(); });

    const live = ref(null), checking = ref(false), problem = ref('');
    async function check() {
      checking.value = true;
      problem.value = '';
      try { live.value = await get('check/' + encodeURIComponent(data.value.name), 'POST'); } catch (e) { problem.value = e.message; }
      checking.value = false;
    }
    const quiet = computed(() => live.value.wikis.filter(row => !row.edit && !row.log).length);
    // these groups only count some of what a user does
    const special = computed(() => data.value.groups.some(row => row.rule.counts.some(kind => ['interface', 'sysop'].includes(kind))));

    let text = '';
    async function look(value) {
      text = value;
      if (!value) { results.value = []; return; }
      try {
        const names = await get('search?q=' + encodeURIComponent(value));
        if (text === value) results.value = names.map(name => ({ value: name, label: name, url: userLink(name) }));
      } catch (e) { results.value = []; }
    }
    return { accountText, actionLink, ago, check, checking, crossActivity, data, error, guc, full, goneMessage, groups, kinds, live, look, meta, nothing, notes, problem, quiet, requestOpen, requestProblem, requests, results, rightsLog, shownName, special, srp };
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
  <cdx-message v-if="accountText(data.groups[0])" type="warning">{{ accountText(data.groups[0]) }}</cdx-message>
  <people-table caption="Global groups" :people="data.groups" :wikis="data.wikis" :groups="groups" hide-name/>
  <group-notes :notes="notes"/>
  <cdx-accordion v-if="accountText(data.groups[0])" v-model="requestOpen" separation="outline">
    <template #title>Removal request</template>
    <p>To paste at the end of <a :href="srp + '#Removal_of_access'">Removal of access</a> on SRP.</p>
    <p v-if="requestProblem">{{ requestProblem }}</p>
    <request-text :name="data.name" :text="goneMessage(data.groups)" :requests="requests"/>
  </cdx-accordion>
  <h3>Latest activity</h3>
  <ul>
    <li v-for="action in data.actions" :key="action.kind">{{ kinds[action.kind] }}:
      <template v-if="action.at">{{ full(action.at) }} on <a v-if="actionLink(data.name, action.kind, action.wiki, data.wikis, action.at, action.type)" :href="actionLink(data.name, action.kind, action.wiki, data.wikis, action.at, action.type)">{{ action.wiki }}</a><template v-else>{{ action.wiki }}</template><template v-if="action.type"> ({{ action.type }})</template></template>
      <template v-else>{{ nothing[action.kind] || 'none found' }}</template>
    </li>
  </ul>
  <p v-if="data.checked" class="small">Checked <span :title="full(data.checked)">{{ ago(data.checked) }}</span><template v-if="data.wiki_count"> on {{ data.missing.length ? (data.wiki_count - data.missing.length) + ' of the ' + data.wiki_count : 'all ' + data.wiki_count }} wikis with an account</template>. Deleted edits are only looked up for people who are inactive or will be within 60 days.</p>
  <template v-if="data.live">
  <h3>All wikis</h3>
  <p>Read the last edit and log action of this user from every wiki now.<template v-if="special"> Any edit or log action is shown, also when it does not count for the group.</template></p>
  <div class="bar">
    <cdx-button :disabled="checking" @click="check">Check all wikis now</cdx-button>
    <span role="status">{{ checking ? 'Checking…' : live && !problem ? 'Checked ' + ago(live.at) + '.' : '' }}</span>
  </div>
  <cdx-message v-if="problem" type="error">{{ problem }}</cdx-message>
  <template v-if="live">
    <cdx-message v-if="live.failed.length || live.unlisted" type="warning">Could not read {{ live.failed.length + live.unlisted }} of {{ live.wiki_count }} wikis<template v-if="live.failed.length">: {{ live.failed.slice(0, 20).join(', ') }}<template v-if="live.failed.length > 20"> and more</template></template>.</cdx-message>
    <wiki-table :key="live.at" :data="live"/>
    <p v-if="quiet" class="small">{{ quiet === 1 ? "1 more wiki has" : quiet + " more wikis have" }} an account but no edits or log actions.</p>
  </template>
  </template>
</section>
<cdx-message v-else-if="error && error.status === 404" type="warning">“{{ shownName }}” is not in an audited group.</cdx-message>
<loading v-else-if="shownName" :error="error" text="Looking up the user…"/>`
};
