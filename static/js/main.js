import { computed, createApp } from 'vue';
import { CdxTab, CdxTabs } from './codex.js';
import { AboutPage } from './pages/about.js';
import { MembersPage } from './pages/members.js';
import { RequestsPage } from './pages/requests.js';
import { UserPage } from './pages/user.js';
import { go, route } from './router.js';

const tabs = [
  { name: 'home', label: 'Members', url: '/' },
  { name: 'requests', label: 'Requests', url: '/requests' },
  { name: 'user', label: 'Users', url: '/user/' },
  { name: 'about', label: 'About', url: '/about' }
];

const source = 'https://github.com/MadMaxWP/globalgroupsaudit';
const { commit, logo } = document.getElementById('app').dataset;

const App = {
  components: { AboutPage, CdxTab, CdxTabs, MembersPage, RequestsPage, UserPage },
  setup() {
    const active = computed({
      get: () => route.value.name,
      set: name => { if (name !== route.value.name) go(tabs.find(tab => tab.name === name).url); }
    });
    return { active, commit, logo, route, source, tabs };
  },
  template: `
<header>
  <h1><img :src="logo" alt="" width="36" height="36">Global groups audit</h1>
  <p>Find inactive members of global groups.</p>
</header>
<main>
  <cdx-tabs v-model:active="active" framed>
    <cdx-tab v-for="tab in tabs" :key="tab.name" :name="tab.name" :label="tab.label">
      <template v-if="route.name === tab.name">
        <members-page v-if="tab.name === 'home'" :key="route.query"/>
        <requests-page v-else-if="tab.name === 'requests'"/>
        <user-page v-else-if="tab.name === 'user'" :key="route.arg" :name="route.arg"/>
        <about-page v-else/>
      </template>
    </cdx-tab>
  </cdx-tabs>
</main>
<footer>
  <p>Brought to you by <a href="https://meta.wikimedia.org/wiki/User:Max">Max</a></p>
  <p><a :href="source">Source</a><template v-if="commit"> (<a class="mono" :href="source + '/commit/' + commit">{{ commit.slice(0, 7) }}</a>)</template> &middot; <a :href="source + '/issues'">Report an issue</a></p>
</footer>`
};

createApp(App).mount('#app');
