// Research Engine dashboard: read-only views over a lab of project journals.
//
//   #/                         the lab: every project in the folder
//   #/p/<project>/<view>/<id>  one project
import { h, ago, clockSeconds, campaignState, stateMark, setProject, to, projectSlug } from './ui.js';
import * as views from './views.js';
import { labHome } from './lab.js';
import * as reader from './reader.js';
import { team, windowView } from './team.js';
import { graph } from './graph.js';

const POLL_MS = 10000;
// Five views in the navigation. The rest opens from links in their text.
const NAV = [
  { path: 'overview', label: 'Overview', view: reader.overview },
  { path: 'claims', label: 'Results', view: views.results, detail: views.claim },
  { path: 'reports', label: 'Reports', view: reader.reports, detail: reader.report },
  { path: 'library', label: 'Library', view: reader.library, detail: reader.source },
  { path: 'sessions', label: 'Team', view: team },
];
const LINKED = [
  { path: 'windows', label: 'Windows', view: views.windowsView, detail: windowView, under: 'overview' },
  { path: 'graph', label: 'Dependencies', view: graph, under: 'claims' },
  { path: 'attempts', label: 'What was tried', view: views.attempts, under: 'claims' },
  { path: 'experiments', label: 'Experiments', view: views.experiments, detail: views.experiment, under: 'overview' },
  { path: 'activity', label: 'History', view: views.activity, under: 'sessions' },
];
const ROUTES = [...NAV, ...LINKED];

const app = {
  projects: null,       // /api/projects
  labs: new Map(),      // slug -> /api/p/<slug>/lab
  receivedAt: 0,
  online: true,
  failures: 0,
  nextAttempt: 0,
  cache: new Map(),
  renderToken: 0,
  shown: '',            // what the main area shows, to skip renders that change nothing
};

// ---- data ---------------------------------------------------------------- //
async function fetchJSON(path) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(path, { signal: controller.signal, cache: 'no-store' });
    if (!response.ok) {
      const error = new Error(`${response.status}`);
      error.status = response.status;
      throw error;
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

// Detail bodies are cached per project revision.
async function detail(path) {
  const slug = projectSlug();
  const key = `${slug}:${app.labs.get(slug)?.revision}:${path}`;
  // The team changes between journal events, so its view is read again each time.
  if (path.startsWith('/window/') || path === "/library" || path.startsWith("/note/")) return fetchJSON(`/api/p/${encodeURIComponent(slug)}${path}`);
  if (!app.cache.has(key)) {
    app.cache.set(key, fetchJSON(`/api/p/${encodeURIComponent(slug)}${path}`).catch((error) => { app.cache.delete(key); throw error; }));
  }
  return app.cache.get(key);
}

function signature() {
  const route = parseHash();
  if (route.scope === 'lab') {
    return JSON.stringify([app.projects?.assistant?.status, (app.projects?.projects || []).map((item) =>
      [item.slug, item.revision, campaignState(item.campaign).label, item.sessions_working])]);
  }
  const lab = app.labs.get(route.slug);
  // While a window runs, the views that say how long an agent has been quiet are redrawn each minute.
  const minute = lab?.campaign?.state === 'running' && ['overview', 'sessions'].includes(route.section) ? Math.floor(Date.now() / 60000) : 0;
  return JSON.stringify([route.slug, minute, lab?.revision, lab?.campaign,
    lab?.budget, lab?.researchers.map((row) => [row.name, row.session_status, row.herdr_pane, row.checkpoint])]);
}

async function refresh({ force = false } = {}) {
  const route = parseHash();
  try {
    const projects = await fetchJSON('/api/projects');
    app.projects = projects;
    if (route.scope === 'project') {
      const known = projects.projects.some((item) => item.slug === route.slug);
      if (known) {
        const lab = await fetchJSON(`/api/p/${encodeURIComponent(route.slug)}/lab`);
        app.labs.set(route.slug, lab);
      }
    }
    const recovered = !app.online;
    app.receivedAt = Date.now();
    setOnline(true);
    renderChrome();
    if (force || recovered || route.section === 'library' || signature() !== app.shown) render();
  } catch (error) {
    if (error.status && error.status < 500) throw error;
    setOnline(false);
  }
}

function setOnline(online) {
  app.failures = online ? 0 : app.failures + 1;
  app.online = online;
  const delay = online ? POLL_MS : Math.min(60000, 3000 * 2 ** Math.min(app.failures - 1, 4));
  app.nextAttempt = Date.now() + delay;
  clearTimeout(app.timer);
  app.timer = setTimeout(() => refresh(), delay);
  renderConnection();
}

// ---- chrome -------------------------------------------------------------- //
function renderConnection() {
  const banner = document.getElementById('connection');
  const indicator = document.getElementById('live');
  const since = app.receivedAt ? clockSeconds(app.receivedAt / 1000) : null;
  document.body.classList.toggle('is-offline', !app.online);
  if (app.online) {
    banner.hidden = true;
    indicator.className = 'live';
    indicator.title = app.receivedAt ? `Connected, read ${ago(app.receivedAt / 1000)}` : 'Connecting…';
    indicator.replaceChildren(h('span', { class: 'live-dot', 'aria-hidden': 'true' }), h('span', { class: 'visually-hidden' }, indicator.title));
    return;
  }
  const seconds = Math.max(0, Math.round((app.nextAttempt - Date.now()) / 1000));
  if (banner.hidden || !banner.firstChild) {
    banner.replaceChildren(h('p', { id: 'connection-text' }),
      h('button', { type: 'button', class: 'button', onclick: () => refresh({ force: true }) }, 'Retry now'));
    banner.hidden = false;
  }
  document.getElementById('connection-text').replaceChildren(
    h('strong', {}, 'The dashboard server is not responding. '),
    since ? `Showing what was read at ${since}. ` : 'Nothing has been read yet. ',
    seconds ? `Retrying in ${seconds} s. ` : 'Retrying… ',
    'Check that ', h('code', {}, 'rengine dashboard'), ' is still running.');
  indicator.className = 'live offline';
  indicator.replaceChildren(h('span', { class: 'live-dot', 'aria-hidden': 'true' }), h('span', {}, 'Offline'));
}

function projectTitle(item) {
  return item?.title || item?.name || item?.slug || '';
}

function renderChrome() {
  const route = parseHash();
  const projects = app.projects?.projects || [];
  const lab = route.scope === 'project' ? app.labs.get(route.slug) : null;
  const summary = projects.find((item) => item.slug === route.slug);
  document.title = summary ? `${projectTitle(summary)} · Research Lab` : 'Research Lab';

  // Project switcher.
  const current = document.getElementById('switcher-current');
  current.replaceChildren(...(summary
    ? [h('span', { class: 'switcher-name' }, projectTitle(summary))]
    : [h('span', { class: 'muted' }, projects.length ? 'Choose a project' : 'No projects')]));
  const list = document.getElementById('switcher-list');
  list.replaceChildren(
    h('a', { href: '#/', class: 'switcher-item switcher-all' }, h('span', { class: 'switcher-item-name' }, 'All projects'), h('span', { class: 'switcher-item-slug' }, String(projects.length))),
    ...projects.map((item) => h('a', {
      href: `#/p/${encodeURIComponent(item.slug)}`, class: 'switcher-item', 'aria-current': item.slug === route.slug ? 'true' : null,
    }, stateMark(campaignState(item.campaign).kind), h('span', { class: 'switcher-item-name' }, projectTitle(item)),
    h('span', { class: 'switcher-item-slug', translate: 'no' }, item.slug))));

  // Project navigation.
  const nav = document.getElementById('nav');
  nav.hidden = route.scope !== 'project' || !summary;
  if (!nav.hidden) {
    for (const item of ROUTES) {
      const link = nav.querySelector(`[data-route="${item.path}"]`);
      if (!link) continue;
      // Built from the route, not from ui.js state, which is set only when the view renders.
      link.href = `#/p/${encodeURIComponent(route.slug)}${item.path === 'overview' ? '' : `/${item.path}`}`;
    }
  }
  const home = document.getElementById('lab-home');
  if (route.scope === 'lab') home.setAttribute('aria-current', 'page');
  else home.removeAttribute('aria-current');

  // What kind of data this project holds, stated once for every view.
  const env = document.getElementById('env');
  env.hidden = route.scope !== 'project' || !lab?.project.demo;
  if (!env.hidden) env.textContent = 'Demonstration project.';
}

function buildNav() {
  const nav = document.getElementById('nav');
  nav.replaceChildren(...NAV.map((route) => h('a', { href: '#/', class: 'nav-item', dataset: { route: route.path } },
    h('span', {}, route.label))));
}

// ---- routing ------------------------------------------------------------- //
function parseHash() {
  const raw = decodeURIComponent(location.hash.replace(/^#\/?/, ''));
  const [pathPart, query = ''] = raw.split('?');
  const parts = pathPart.split('/').filter(Boolean);
  const params = new URLSearchParams(query);
  if (!parts.length) return { scope: 'lab', params };
  if (parts[0] === 'p' && parts[1]) {
    const [, slug, section = 'overview', ...rest] = parts;
    return { scope: 'project', slug, section, id: rest.join('/') || null, params };
  }
  // Links from the single-project dashboard: #/claims/5 and so on.
  return { scope: 'legacy', section: parts[0], id: parts.slice(1).join('/') || null, query };
}

async function render() {
  const main = document.getElementById('main');
  const route = parseHash();
  const projects = app.projects?.projects || [];
  if (route.scope === 'legacy' && projects.length) {
    location.replace(`#/p/${encodeURIComponent(projects[0].slug)}/${route.section}${route.id ? `/${route.id}` : ''}${route.query ? `?${route.query}` : ''}`);
    return;
  }
  // A dashboard started on one project opens that project.
  if (route.scope === 'lab' && app.projects?.single && projects.length === 1 && !app.visitedLab) {
    app.visitedLab = true;
    location.replace(`#/p/${encodeURIComponent(projects[0].slug)}`);
    return;
  }
  if (app.projects) app.visitedLab = true;
  setProject(route.slug);
  const definition = ROUTES.find((item) => item.path === route.section) || ROUTES[0];
  const current = definition.under || definition.path;
  for (const item of document.querySelectorAll('.nav-item')) {
    if (route.scope === 'project' && item.dataset.route === current) item.setAttribute('aria-current', 'page');
    else item.removeAttribute('aria-current');
  }
  document.body.dataset.view = route.scope === 'lab' ? 'lab' : definition.path + (route.id ? '-detail' : '');
  closeMenus();
  if (!app.projects) return;
  const token = ++app.renderToken;
  const place = `${location.hash.split('?')[0]}`;
  const scroll = main.dataset.route === place ? main.scrollTop : 0;
  try {
    let content;
    if (route.scope === 'lab') {
      content = labHome({ projects: app.projects });
    } else {
      const lab = app.labs.get(route.slug);
      if (!projects.some((item) => item.slug === route.slug)) throw Object.assign(new Error('missing'), { status: 404, project: true });
      if (!lab) { refresh({ force: true }); return; }
      const view = route.id && definition.detail ? definition.detail : definition.view;
      content = await view({ lab, id: route.id, params: route.params, detail });
    }
    if (token !== app.renderToken) return;
    main.replaceChildren(content);
    app.shown = signature();
  } catch (error) {
    if (token !== app.renderToken) return;
    const back = error.project ? ['#/', 'Back to the lab'] : [to(definition.path === 'overview' ? '' : `/${definition.path}`), `Back to ${definition.label}`];
    main.replaceChildren(h('div', { class: 'page' }, h('div', { class: 'empty' },
      h('p', { class: 'empty-title' }, error.status === 404 ? (error.project ? 'No such project' : 'Not found') : 'This view could not be loaded'),
      h('p', {}, error.status === 404 ? (error.project ? 'The lab folder has no project with this name.' : 'This item does not exist in the project.') : 'The server stopped responding. The view loads again when the connection returns.'),
      h('p', {}, h('a', { href: back[0] }, back[1])))));
    if (!error.status) setOnline(false);
  }
  if (main.dataset.route === place) main.scrollTop = scroll;
  else {
    main.scrollTop = 0;
    main.dataset.route = place;
    const heading = main.querySelector('h1');
    if (heading && document.activeElement?.closest('.topbar, #main')) {
      heading.setAttribute('tabindex', '-1');
      heading.focus({ preventScroll: true });
    }
  }
}

// ---- menus --------------------------------------------------------------- //
function closeMenus() {
  toggleSwitcher(false, { focus: false });
}

function toggleSwitcher(open, { focus = true } = {}) {
  const button = document.getElementById('switcher-button');
  const list = document.getElementById('switcher-list');
  list.hidden = !open;
  button.setAttribute('aria-expanded', String(open));
  if (open && focus) (list.querySelector('[aria-current="true"]') || list.querySelector('a'))?.focus();
}

function initMenus() {
  const button = document.getElementById('switcher-button');
  const list = document.getElementById('switcher-list');
  button.addEventListener('click', () => toggleSwitcher(list.hidden));
  list.addEventListener('keydown', (event) => {
    const items = [...list.querySelectorAll('a')];
    const index = items.indexOf(document.activeElement);
    if (event.key === 'ArrowDown') { items[(index + 1) % items.length]?.focus(); event.preventDefault(); }
    if (event.key === 'ArrowUp') { items[(index - 1 + items.length) % items.length]?.focus(); event.preventDefault(); }
    if (event.key === 'Escape') { toggleSwitcher(false); button.focus(); }
  });
  document.addEventListener('click', (event) => { if (!event.target.closest('.switcher')) toggleSwitcher(false, { focus: false }); });
}

// ---- theme --------------------------------------------------------------- //
const THEMES = ['system', 'light', 'dark'];
function applyTheme(theme) {
  const root = document.documentElement;
  if (theme === 'system') delete root.dataset.theme;
  else root.dataset.theme = theme;
  const dark = theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.querySelector('meta[name="theme-color"]').content = dark ? '#16181c' : '#f6f6f4';
  const button = document.getElementById('theme');
  button.textContent = { system: 'Auto', light: 'Light', dark: 'Dark' }[theme];
  button.setAttribute('aria-label', `Color theme: ${theme}. Change theme`);
}
function initTheme() {
  let theme = localStorage.getItem('rengine-theme') || 'system';
  if (!THEMES.includes(theme)) theme = 'system';
  applyTheme(theme);
  document.getElementById('theme').addEventListener('click', () => {
    theme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
    localStorage.setItem('rengine-theme', theme);
    applyTheme(theme);
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => applyTheme(theme));
}

// ---- start --------------------------------------------------------------- //
buildNav();
initTheme();
initMenus();
window.addEventListener('hashchange', () => {
  const route = parseHash();
  renderChrome();
  // A project whose journal is not loaded yet is read first.
  if (route.scope === 'project' && !app.labs.has(route.slug)) { refresh({ force: true }); return; }
  render();
});
setInterval(() => renderConnection(), 1000);
refresh({ force: true });
