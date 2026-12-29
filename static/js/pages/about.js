import { useData } from '../api.js';
import { CdxTable } from '../codex.js';
import { Loading } from '../components.js';
import { full, meta, ruleText } from '../format.js';

export const AboutPage = {
  components: { CdxTable, Loading },
  setup() {
    document.title = 'About - Global groups audit';
    const columns = [{ id: 'job', label: 'Update' }, { id: 'started', label: 'Started' }, { id: 'ok', label: 'Result' }];
    return { ...useData('about'), columns, full, jobs: { members: 'Members', activity: 'Activity' }, meta, ruleText };
  },
  template: `
<loading v-if="!data" :error="error" text="Loading…"/>
<section v-else>
  <h2>Rules</h2>
  <ul><li v-for="group in data.groups" :key="group.key"><a :href="'/?group=' + group.key">{{ group.title }}</a>: {{ ruleText(group) }} <a :href="meta(group.policy)">Policy</a></li></ul>
  <p>The time is counted from the last activity, or from the day the user joined the group if that is later. Deleted edits count as edits. The Wiki Replicas only show when and where they were made, not the page or the text.</p>
  <p>An interface edit is an edit in the MediaWiki namespace, or to the CSS, JS or JSON page of another user.</p>
  <p>For global sysops, admin actions and interface edits count on wikis where global sysops have access and the user is not a local admin. Rollbacks and moves without a redirect only count if the user is not a local or global rollbacker, because those groups can do them too.</p>
  <p>Interface edits and global sysop actions are looked for in the last 400 days.</p>
  <h2>Statuses</h2>
  <ul>
    <li>Inactive: no activity for longer than the policy allows.</li>
    <li>Soon inactive: will be inactive in 30 days or less.</li>
    <li>Incomplete: looks inactive, but a wiki did not answer, so it has to be checked again.</li>
    <li>Excluded: accounts the policy does not apply to, like WMF staff with interface rights.</li>
  </ul>
  <h2>Updates</h2>
  <p>Members are updated every hour, activity every day at 03:37 UTC. Inactive, incomplete and new members are checked again every hour. Below are the member updates of the last day and the activity updates of the last week.</p>
  <cdx-table class="half" caption="Updates" hide-caption :columns="columns" :data="data.runs">
    <template #item-job="{ item }">{{ jobs[item] || item }}</template>
    <template #item-started="{ item }">{{ full(item) }}</template>
    <template #item-ok="{ row }">{{ row.ok ? 'Done' : row.finished ? 'Failed' : 'Running' }}</template>
  </cdx-table>
</section>`
};
