// What the team does: the current window, or any earlier one.
import {
  h, inline, prose, stateMark, sessionMark, when, num, plural, empty, details, mono, to, statementSummary, claimHref,
} from './ui.js';
import { page, header, linkify } from './reader.js';

const NAMES = { main: 'Main', verifier: 'Verifier' };
export const agentName = (name) => NAMES[name]
  || String(name || 'Operator').replace(/-/g, ' ').replace(/^./, (letter) => letter.toUpperCase());

const VERDICT = { pass: ['Accepted', 'pass'], gaps: ['Found gaps', 'gaps'], fail: ['Rejected', 'fail'] };
const byId = (lab) => new Map(lab.claims.map((claim) => [claim.id, claim]));
const resultLink = (claim) => (claim ? h('a', { href: claimHref(claim.number) }, `Result ${claim.number}`) : 'a result');

// Agents name results by claim id; the reader knows them by number.
const CLAIM_ID = /(?:\b(?:claim|result)\s+)?`?\b([0-9a-f]{8,64})\b`?/gi;
function said(text, claims, cls) {
  return inline(String(text || '').replace(CLAIM_ID, (whole, id) => {
    const found = [...claims.values()].filter((claim) => claim.id.startsWith(id.toLowerCase()));
    return found.length === 1 ? `[Result ${found[0].number}](${claimHref(found[0].number)})` : whole;
  }), cls);
}

// ---- what needs the operator ---------------------------------------------- //
function attentionText(item, data) {
  const waiting = to(`/claims?window=${data.window.number}&verdict=none`);
  switch (item.kind) {
    case 'blocked': return [h('strong', {}, agentName(item.agent)), ' is waiting for your answer in Herdr.'];
    case 'quiet': return [h('strong', {}, agentName(item.agent)), ` has recorded nothing for ${plural(item.minutes, 'minute')}. It may be thinking, or stuck.`];
    case 'messages': return [`${item.used} of ${item.limit} messages are used. The team stops coordinating at the limit.`];
    case 'report': return ['The window ended without a published report.'];
    case 'reviews': return [h('a', { href: waiting }, plural(item.count, 'result')), item.count === 1 ? ' has no review.' : ' have no review.'];
    case 'config': return [`project.toml cannot be read: ${item.text}`];
    default: return [item.kind];
  }
}

export function attentionList(data) {
  if (!data.attention.length) return null;
  return h('section', { class: 'needs', 'aria-label': 'Needs attention' }, h('h2', {}, 'Needs attention'),
    h('ul', {}, data.attention.map((item) => h('li', { class: `need need-${item.kind}` }, attentionText(item, data)))));
}

// ---- one recorded act ------------------------------------------------------ //
function actText(act, claims) {
  const claim = claims.get(act.claim);
  switch (act.type) {
    case 'result': return ['submitted ', resultLink(claim),
      claim ? h('span', { class: 'act-quote' }, inline(statementSummary(claim.statement), 'clamp-1')) : null];
    case 'review': return ['reviewed ', resultLink(claim), ': ',
      h('span', { class: `verdict-word verdict-${act.verdict}` }, (VERDICT[act.verdict] || [act.verdict])[0].toLowerCase())];
    case 'task': return ['was asked to', h('span', { class: 'act-quote' }, said(act.text, claims, 'clamp-2'))];
    case 'message': return [`told ${agentName(act.to)}`, h('span', { class: 'act-quote' }, said(act.text, claims, 'clamp-2'))];
    case 'computation': return [h('a', { href: to(`/experiments/${act.experiment}`) }, act.outcome === 'ok' ? 'ran a computation' : 'ran a computation that did not finish'),
      h('span', { class: 'act-quote' }, said(act.text, claims, 'clamp-1'))];
    case 'attempt': return [h('a', { href: to('/attempts') }, { proved: 'answered a question', refuted: 'refuted a statement', blocked: 'was blocked', open: 'left a question open' }[act.outcome]),
      h('span', { class: 'act-quote' }, said(act.text, claims, 'clamp-2'))];
    case 'report': return ['published ', h('a', { href: to(`/reports/${act.report}`) }, inline(act.text))];
    default: return ['noted', h('span', { class: 'act-quote' }, said(act.text, claims, 'clamp-1'))];
  }
}

const MARK = { result: 'claim', review: 'review', computation: 'compute', report: 'formal' };

// ---- agents ---------------------------------------------------------------- //
const COUNTS = [['results', 'result'], ['reviews', 'review'], ['computations', 'computation'], ['messages', 'message']];

function agentRow(agent, data, claims) {
  const counts = COUNTS.filter(([key]) => agent.counts[key]).map(([key, label]) => plural(agent.counts[key], label));
  const live = data.window.open || (agent.status && agent.status !== 'closed');
  return h('li', { class: `agent${agent.status === 'blocked' ? ' is-blocked' : ''}` },
    h('div', { class: 'agent-head' }, h('strong', {}, agentName(agent.name)),
      live && agent.status ? sessionMark({ session_status: agent.status }) : null,
      h('span', { class: 'agent-counts muted small' }, counts.length ? counts.join(' · ') : agent.last ? null : 'Nothing recorded')),
    agent.task ? h('div', { class: 'agent-line' }, h('span', { class: 'agent-key' }, data.window.open ? 'Task' : 'Last task'),
      h('div', {}, said(agent.task.text, claims, 'clamp-2'))) : null,
    agent.last ? h('div', { class: 'agent-line' }, h('span', { class: 'agent-key' }, data.window.open ? 'Latest' : 'Last act'),
      h('div', {}, h('span', { class: 'agent-act' }, actText(agent.last, claims)), ' ', when(agent.last.at, false, { style: data.window.open ? 'ago' : 'date' }))) : null,
    agent.checkpoint ? details(h('span', {}, 'Checkpoint, ', when(agent.checkpoint.at, agent.checkpoint.approximate, { style: 'ago' })),
      prose(agent.checkpoint.text, 'checkpoint')) : null,
    live && agent.herdr_session ? h('p', { class: 'small' }, mono(`herdr --session ${agent.herdr_session}${agent.pane ? ` pane focus ${agent.pane}` : ''}`)) : null);
}

// ---- timeline -------------------------------------------------------------- //
// The outcomes come first; messages and computations outnumber them many times over.
const SHOW = [
  ['', 'Outcomes', ['result', 'review', 'attempt', 'report', 'note']], ['tasks', 'Tasks', ['task']],
  ['messages', 'Messages', ['message']], ['computations', 'Computations', ['computation']], ['all', 'Everything', null],
];
const clock = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });

function timeline(data, claims, params, path) {
  const show = params?.get('show') || '';
  const agent = params?.get('agent') || '';
  const [, , kinds] = SHOW.find(([key]) => key === show) || SHOW[0];
  const ofKind = (act, list) => !list || list.includes(act.type);
  const ofAgent = (act, name) => !name || act.agent === name;
  const link = (next) => {
    const search = new URLSearchParams(Object.entries({ show, agent, ...next }).filter(([, value]) => value));
    return to(`${path}${search.size ? `?${search}` : ''}`);
  };
  const chip = (label, count, href, active) => h('a', { class: 'chip', href, 'aria-current': active ? 'true' : null },
    label, h('span', { class: 'chip-count' }, num(count)));
  const rows = data.events.filter((act) => ofKind(act, kinds) && ofAgent(act, agent));
  return h('section', { class: 'section timeline', 'aria-labelledby': 's-timeline' },
    h('div', { class: 'section-head' }, h('h2', { id: 's-timeline' }, 'Timeline')),
    h('div', { class: 'filters' },
      h('nav', { class: 'chip-row', 'aria-label': 'Filter by kind' }, SHOW.map(([key, label, list]) => chip(label,
        data.events.filter((act) => ofKind(act, list) && ofAgent(act, agent)).length, link({ show: key }), key === show))),
      h('nav', { class: 'chip-row', 'aria-label': 'Filter by agent' },
        chip('Whole team', data.events.filter((act) => ofKind(act, kinds)).length, link({ agent: '' }), !agent),
        data.agents.map((row) => chip(agentName(row.name),
          data.events.filter((act) => ofKind(act, kinds) && act.agent === row.name).length, link({ agent: row.name }), agent === row.name)))),
    rows.length ? h('ol', { class: 'activity' }, rows.map((act) => h('li', { class: `act act-${MARK[act.type] || 'note'}${act.verdict ? ` verdict-${act.verdict}` : ''}` },
      h('span', { class: 'act-mark', 'aria-hidden': 'true' }),
      h('div', { class: 'act-body' }, h('strong', {}, agentName(act.agent)), ' ', actText(act, claims)),
      h('time', { class: 'when', datetime: new Date(act.at * 1000).toISOString() }, clock.format(new Date(act.at * 1000))))))
      : h('p', { class: 'muted' }, 'Nothing of this kind was recorded.'));
}

// ---- how it went ------------------------------------------------------------ //
function plainWords(data, lab) {
  if (!data.plain) return null;
  return h('section', { class: 'section', 'aria-labelledby': 's-plain' },
    h('div', { class: 'section-head' }, h('h2', { id: 's-plain' }, data.plain.title ? inline(data.plain.title) : 'In plain words')),
    linkify(prose(data.plain.body, 'plain-words'), lab));
}

function howItWent(data, lab) {
  const { process } = data;
  const first = process.first_verdicts;
  const judged = first.pass + first.gaps + first.fail;
  const ran = Object.values(process.computations).reduce((sum, count) => sum + count, 0);
  const facts = [
    process.questions ? ['Questions', `${process.questions_with_an_end} of ${process.questions} have a recorded end`] : null,
    judged ? ['First review', `${first.pass} of ${judged} accepted at once`] : null,
    process.median_review_wait_minutes != null ? ['Wait for review', `${plural(process.median_review_wait_minutes, 'minute')}, median`] : null,
    ran ? ['Computations', `${process.computations.ok || 0} of ${ran} finished`] : null,
  ].filter(Boolean);
  if (!facts.length && !data.proposals) return null;
  return h('section', { class: 'section', 'aria-labelledby': 's-process' },
    h('div', { class: 'section-head' }, h('h2', { id: 's-process' }, 'How the work went')),
    h('dl', { class: 'attempt-facts' }, facts.map(([name, text]) => [h('dt', {}, name), h('dd', {}, text)])),
    data.proposals ? h('div', { class: 'proposals' }, h('p', {}, h('strong', {}, 'Proposed changes to the team\u2019s instructions. '), 'Nothing changes until you approve it.'),
      linkify(prose(data.proposals.replace(/^#\s+.+\n?/, ''), 'reading'), lab)) : null);
}

// ---- views ------------------------------------------------------------------ //
function windowMeta(data) {
  const { window: span, messages } = data;
  return [
    span.open ? stateMark('running', 'Running') : h('span', {}, 'Finished'),
    h('span', {}, 'Started ', when(span.from)),
    span.open ? h('span', {}, 'Ends ', when(span.deadline)) : h('span', {}, plural(Math.round((span.to - span.from) / 60), 'minute')),
    messages ? h('span', {}, `${messages.used} of ${messages.limit} messages`) : null,
  ];
}

async function windowPage({ lab, params, detail }, key, title, path, crumbs) {
  const data = await detail(`/window/${key}`);
  if (!data.window) return page(header(title), empty('No window yet', 'The team appears here once a research window starts.'));
  const claims = byId(lab);
  const { number } = data.window;
  const others = (lab.windows || []).filter((row) => row.number !== number).reverse();
  return page(
    header(title || `Window ${number}`, { crumbs, meta: windowMeta(data) }),
    attentionList(data),
    plainWords(data, lab),
    h('section', { class: 'section', 'aria-labelledby': 's-team' }, h('div', { class: 'section-head' }, h('h2', { id: 's-team' }, 'Agents')),
      data.agents.length ? h('ul', { class: 'agent-list' }, data.agents.map((agent) => agentRow(agent, data, claims)))
        : h('p', { class: 'muted' }, 'No agent has recorded anything in this window.')),
    howItWent(data, lab),
    timeline(data, claims, params, path),
    h('p', { class: 'technical small muted' }, h('a', { href: to(`/claims?window=${number}`) }, 'Results of this window'),
      others.length ? h('a', { href: to('/windows') }, 'All windows') : null,
      h('a', { href: to('/activity') }, 'Diagnostic history')));
}

export const team = (context) => windowPage(context, 'latest', 'Team', '/sessions', []);
export const windowView = (context) => windowPage(context, Number(context.id), null, `/windows/${Number(context.id)}`, [['Windows', to('/windows')]]);

// The team in a few lines, for the overview.
export async function teamSummary({ lab, detail }) {
  const data = await detail('/window/latest');
  if (!data.window) return null;
  const claims = byId(lab);
  const row = (lab.windows || []).find((item) => item.number === data.window.number);
  const counts = row && row.results ? [plural(row.results, 'result'), ...[['pass', 'accepted'], ['gaps', 'with gaps'], ['fail', 'rejected'], ['none', 'not reviewed']]
    .filter(([key]) => row.verdicts[key]).map(([key, label]) => `${row.verdicts[key]} ${label}`)] : ['No results yet'];
  return h('section', { class: 'section', 'aria-labelledby': 's-now' },
    h('div', { class: 'section-head' }, h('h2', { id: 's-now' }, data.window.open ? 'Working now' : 'Last window')),
    h('p', { class: 'meta-line small' }, windowMeta(data)),
    h('p', { class: 'small' }, h('a', { href: to(`/claims?window=${data.window.number}`) }, counts[0]), counts.length > 1 ? `: ${counts.slice(1).join(', ')}` : null),
    data.window.open ? attentionList(data) : null,
    data.window.open ? h('ul', { class: 'now-team' }, data.agents.map((agent) => h('li', {},
      h('strong', {}, agentName(agent.name)), agent.status ? sessionMark({ session_status: agent.status }) : null,
      h('span', { class: 'now-what' }, agent.task ? said(agent.task.text, claims, 'clamp-1') : agent.last ? h('span', {}, actText(agent.last, claims)) : 'No task yet')))) : null,
    h('a', { class: 'more', href: to('/sessions') }, data.window.open ? 'Follow the team' : 'What each agent did', h('span', { 'aria-hidden': 'true' }, ' →')));
}
