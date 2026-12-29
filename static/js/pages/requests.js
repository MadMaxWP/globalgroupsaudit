import { computed, ref, watch } from 'vue';
import { useData } from '../api.js';
import { CdxButton, CdxMessage } from '../codex.js';
import { copy, Loading, RequestText } from '../components.js';
import { accountText, ago, crossActivity, date, guc, rightsLog, userLink } from '../format.js';
import { message, srp, useRequests } from '../srp.js';

export const RequestsPage = {
  components: { CdxButton, CdxMessage, Loading, RequestText },
  setup() {
    document.title = 'Requests - Global groups audit';
    const { data, error } = useData('people');
    const { check, checkedAt, checking, problem, requests } = useRequests();
    const rules = computed(() => Object.fromEntries(data.value.groups.map(group => [group.key, group])));
    const due = computed(() => data.value.people.filter(row => row.state === 'due' && !rules.value[row.group].apart));
    const apart = computed(() => data.value.groups.filter(group => group.apart).map(group => group.title).join(', '));
    const missing = computed(() => due.value.filter(row => !requests.value || !requests.value[row.name]));
    // nothing to ask meta when no one is inactive
    watch(() => data.value && due.value.length, some => { if (some && !requests.value) check(); }, { immediate: true });
    const copied = ref('');
    const copyAll = async () => { copied.value = await copy(missing.value.map(row => message(row, rules.value[row.group], data.value.wikis)).join('\n\n')); };
    return { accountText, ago, apart, check, checkedAt, checking, copied, copyAll, crossActivity, data, date, due, error, guc, message, missing, problem, requests, rightsLog, rules, srp, userLink };
  },
  template: `
<loading v-if="!data" :error="error" text="Loading…"/>
<p v-else-if="!due.length">No one is inactive right now.</p>
<template v-else>
  <p>Messages for inactive users, to paste at the end of <a :href="srp + '#Removal_of_access'">Removal of access</a> on SRP.</p>
  <p v-if="apart" class="small">Not listed here, because each user has to be checked by hand: {{ apart }}.</p>
  <div class="bar">
    <cdx-button :disabled="checking" @click="check(0)">Check SRP again</cdx-button>
    <cdx-button v-if="due.length > 1" :disabled="!missing.length" @click="copyAll">{{ requests ? 'Copy all not on SRP' : 'Copy all' }} ({{ missing.length }})</cdx-button>
    <span role="status">{{ copied || (checking ? 'Checking SRP…' : checkedAt && 'SRP checked ' + ago(checkedAt) + '.') }}</span>
  </div>
  <cdx-message v-if="problem" type="error">{{ problem }}</cdx-message>
  <section v-for="row in due" :key="row.group + row.name">
    <h3><a :href="userLink(row.name)">{{ row.name }}</a></h3>
    <p>{{ rules[row.group].title }}<template v-if="row.due">, inactive from {{ date(row.due) }}</template>. <a :href="guc(row.name)">Global contributions</a> · <a :href="crossActivity(row.name)">CrossActivity</a></p>
    <p v-if="accountText(row)">{{ accountText(row) }}</p>
    <p v-if="!row.since">The day they got the right is not known. Check the <a :href="rightsLog(row.name)">rights log</a> first, it may be recent.</p>
    <request-text :name="row.name" :text="message(row, rules[row.group], data.wikis)" :requests="requests"/>
  </section>
  <p v-if="data.updated.activity" class="small">Activity updated {{ ago(data.updated.activity) }}. Check the contributions before posting.</p>
</template>`
};
