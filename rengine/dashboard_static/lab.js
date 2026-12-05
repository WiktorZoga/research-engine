// The lab: every project in the folder the dashboard was started on.
import { h, inline, campaignState, stateMark, when, plural, empty } from './ui.js';

const projectHref = (slug, path = '') => `#/p/${encodeURIComponent(slug)}${path}`;

function order(projects) {
  const rank = (item) => [campaignState(item.campaign).kind === 'running' || item.sessions_working?.length ? 0 : 1, item.demo ? 1 : 0];
  return projects.slice().sort((a, b) => {
    const [x, y] = [rank(a), rank(b)];
    return x[0] - y[0] || x[1] - y[1] || (b.last_at || 0) - (a.last_at || 0);
  });
}

const ASSISTANT = { working: ['running', 'working'], blocked: ['paused', 'waiting for your answer'] };

function assistantLine(assistant) {
  if (!assistant) return null;
  const [kind, label] = ASSISTANT[assistant.status] || ['idle', 'idle'];
  return h('p', { class: 'meta-line small' }, stateMark(kind, `Lab Assistant: ${label}`));
}

function nowRows(projects, assistant) {
  const rows = [];
  if (assistant?.status === 'working') {
    rows.push(h('li', { class: 'now-row' }, stateMark('running'), h('span', { class: 'now-agent' }, 'Lab Assistant'),
      h('span', { class: 'now-task' }, 'Answering the operator'), h('span', { class: 'now-project' }), h('span', { class: 'now-time' })));
  }
  for (const item of projects) {
    for (const name of item.sessions_working || []) {
      rows.push(h('li', { class: 'now-row' },
        stateMark('running'),
        h('a', { class: 'now-agent', href: projectHref(item.slug, '/sessions') }, name),
        h('span', { class: 'now-task' }, 'Researcher working'),
        h('a', { class: 'now-project', href: projectHref(item.slug) }, inline(item.title || item.slug)),
        h('span', { class: 'now-time' })));
    }
  }
  return rows;
}

function projectRow(item) {
  if (item.error) {
    return h('li', { class: 'project-row has-error' }, h('span', { class: 'project-title' }, item.slug),
      h('p', { class: 'warn-text small' }, 'The journal of this project could not be read.'));
  }
  const state = campaignState(item.campaign);
  const working = item.sessions_working?.length || 0;
  return h('li', { class: 'project-row' },
    h('a', { class: 'project-title', href: projectHref(item.slug) }, inline(item.title || item.slug)),
    h('p', { class: 'meta-line small' }, stateMark(state.kind, `Campaign: ${state.label.toLowerCase()}`),
      working ? h('span', {}, `${plural(working, 'agent')} working`) : null,
      item.last_at ? h('span', {}, 'last change ', when(item.last_at, false, { style: 'ago' })) : null,
      item.demo ? h('span', { class: 'tag tag-sim' }, 'Demo') : null,
      h('span', { class: 'project-slug', translate: 'no' }, item.slug)),
    item.report ? h('p', { class: 'project-report' }, 'Latest report: ',
      h('a', { href: projectHref(item.slug, `/reports/${item.report.id}`) }, inline(item.report.title))) : null);
}

export function labHome({ projects: data }) {
  const projects = order(data.projects || []);
  const now = nowRows(projects, data.assistant);
  if (!projects.length) {
    return h('div', { class: 'page' },
      h('header', { class: 'page-header' }, h('h1', {}, 'Research Lab')),
      empty('No projects in this folder', 'Create one with rengine new <folder> PROBLEM.md, then reload.'));
  }
  return h('div', { class: 'page' },
    h('header', { class: 'page-header' }, h('p', { class: 'kicker', translate: 'no' }, data.name), h('h1', {}, 'Research Lab'),
      assistantLine(data.assistant)),
    h('ol', { class: 'project-list' }, projects.map(projectRow)),
    now.length ? h('section', { class: 'section', 'aria-labelledby': 's-now' },
      h('div', { class: 'section-head' }, h('h2', { id: 's-now' }, 'Working now')), h('ul', { class: 'now-list' }, now)) : null);
}
