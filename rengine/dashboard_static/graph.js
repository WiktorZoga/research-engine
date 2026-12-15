// Which results rest on which: foundations on the left, what is built on them to the right.
import { h, inline, num, plural, empty, to, statementSummary } from './ui.js';
import { page, header, section } from './reader.js';

const SVG = 'http://www.w3.org/2000/svg';
function s(tag, attrs, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs || {})) if (value != null) node.setAttribute(key, value);
  node.append(...children.filter(Boolean));
  return node;
}

const VERDICT = { pass: ['Accepted', '✓'], gaps: ['Gaps', '!'], fail: ['Rejected', '×'], none: ['Not reviewed', '?'] };
const verdictOf = (claim) => claim.verdict || 'none';
const reviewersOf = (claim) => Object.keys(claim.reviewers || {});

// Every result reachable from one, along deps (what it rests on) or dependents (what rests on it).
export function reach(byId, id, key) {
  const seen = new Set();
  const queue = [id];
  while (queue.length) {
    for (const next of byId.get(queue.pop())?.[key] || []) {
      if (byId.has(next) && !seen.has(next)) { seen.add(next); queue.push(next); }
    }
  }
  return seen;
}

function groups(claims, byId) {
  const seen = new Set();
  const result = [];
  for (const claim of claims) {
    if (seen.has(claim.id)) continue;
    const members = [];
    const queue = [claim.id];
    seen.add(claim.id);
    while (queue.length) {
      const current = byId.get(queue.pop());
      members.push(current);
      for (const next of [...current.deps, ...current.dependents]) {
        if (byId.has(next) && !seen.has(next)) { seen.add(next); queue.push(next); }
      }
    }
    if (members.length > 1) result.push(members);
  }
  return result.sort((a, b) => b.length - a.length);
}

const NODE = { width: 84, height: 28, column: 124, row: 38 };

// Columns by the longest chain of foundations; order in a column by the average place of its neighbours.
function layout(members, byId) {
  const depth = new Map();
  const depthOf = (claim) => {
    if (!depth.has(claim.id)) {
      depth.set(claim.id, 0);
      depth.set(claim.id, 1 + Math.max(-1, ...claim.deps.filter((id) => byId.has(id)).map((id) => depthOf(byId.get(id)))));
    }
    return depth.get(claim.id);
  };
  const columns = [];
  for (const claim of members.slice().sort((a, b) => a.number - b.number)) (columns[depthOf(claim)] ||= []).push(claim);
  const place = new Map();
  const settle = (column) => column.forEach((claim, index) => place.set(claim.id, index - (column.length - 1) / 2));
  columns.forEach(settle);
  const sweep = (order, key) => {
    for (const column of order) {
      const score = new Map(column.map((claim) => {
        const near = claim[key].filter((id) => place.has(id)).map((id) => place.get(id));
        return [claim.id, near.length ? near.reduce((a, b) => a + b, 0) / near.length : place.get(claim.id)];
      }));
      column.sort((a, b) => score.get(a.id) - score.get(b.id));
      settle(column);
    }
  };
  for (let round = 0; round < 6; round += 1) { sweep(columns, 'deps'); sweep(columns.slice().reverse(), 'dependents'); }
  const tallest = Math.max(...columns.map((column) => column.length));
  const at = new Map();
  columns.forEach((column, index) => column.forEach((claim) => at.set(claim.id, {
    x: 2 + index * NODE.column, y: 2 + (place.get(claim.id) + (tallest - 1) / 2) * NODE.row })));
  return { at, width: (columns.length - 1) * NODE.column + NODE.width + 4, height: (tallest - 1) * NODE.row + NODE.height + 4 };
}

function drawing(members, byId, focus, related) {
  const { at, width, height } = layout(members, byId);
  const dim = (...ids) => (focus && !ids.every((id) => related.has(id)) ? ' is-dim' : '');
  const edges = members.flatMap((claim) => claim.deps.filter((id) => at.has(id)).map((id) => {
    const from = at.get(id);
    const end = at.get(claim.id);
    const [x1, y1, x2, y2] = [from.x + NODE.width, from.y + NODE.height / 2, end.x, end.y + NODE.height / 2];
    const bend = (x2 - x1) / 2;
    return s('path', { class: `dep-edge${dim(id, claim.id)}`, d: `M${x1},${y1} C${x1 + bend},${y1} ${x2 - bend},${y2} ${x2},${y2}` });
  }));
  const nodes = members.map((claim) => {
    const { x, y } = at.get(claim.id);
    const [label, mark] = VERDICT[verdictOf(claim)];
    const selected = focus?.id === claim.id;
    return s('a', { href: to(selected ? '/graph' : `/graph?focus=${claim.number}`), 'data-result': claim.number,
      class: `dep-node dep-${verdictOf(claim)}${selected ? ' is-focus' : ''}${dim(claim.id)}`,
      'aria-label': `Result ${claim.number}, ${label.toLowerCase()}`, 'aria-current': selected ? 'true' : null },
    s('rect', { x, y, width: NODE.width, height: NODE.height, rx: 5 }),
    s('text', { x: x + 10, y: y + 18, class: 'dep-mark' }, mark),
    s('text', { x: x + 26, y: y + 18 }, `No. ${claim.number}`));
  });
  return h('div', { class: 'dep-scroll' },
    s('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'group', 'aria-label': `${members.length} connected results` }, ...edges, ...nodes));
}

function focusPanel(claim, byId) {
  const below = reach(byId, claim.id, 'deps');
  const above = reach(byId, claim.id, 'dependents');
  const names = reviewersOf(claim);
  return h('section', { class: 'needs dep-focus', 'aria-live': 'polite' },
    h('h2', {}, `Result ${claim.number}: ${VERDICT[verdictOf(claim)][0].toLowerCase()}`),
    claim.plain?.title ? h('p', {}, h('strong', {}, inline(claim.plain.title))) : null,
    h('p', {}, inline(statementSummary(claim.statement), 'clamp-3')),
    h('p', { class: 'small' }, below.size ? `Rests on ${plural(below.size, 'result')}. ` : 'Rests on no other result here. ',
      above.size ? `If it is wrong, ${plural(above.size, 'result')} built on it ${above.size === 1 ? 'needs' : 'need'} a new proof. ` : 'Nothing is built on it yet. ',
      names.length ? `Reviewed by ${names.join(' and ')}.` : 'No one has reviewed it.'),
    h('p', { class: 'small' }, h('a', { href: to(`/claims/${claim.number}`) }, 'Read the statement and proof'), ' · ',
      h('a', { href: to('/graph') }, 'Show all results')));
}

// The results whose failure would cost most, and how many reviewers stand behind each.
function keystones(claims, byId) {
  const rows = claims.map((claim) => ({ claim, carried: reach(byId, claim.id, 'dependents').size }))
    .filter((row) => row.carried).sort((a, b) => b.carried - a.carried || a.claim.number - b.claim.number).slice(0, 10);
  return h('div', { class: 'table-scroll' }, h('table', { class: 'data-table keystones' },
    h('thead', {}, h('tr', {}, h('th', {}, 'Result'), h('th', {}, 'States'), h('th', { class: 'num' }, 'Carries'), h('th', {}, 'Reviewers'))),
    h('tbody', {}, rows.map(({ claim, carried }) => h('tr', {},
      h('td', {}, h('a', { href: to(`/graph?focus=${claim.number}`) }, `Result ${claim.number}`)),
      h('td', {}, inline(statementSummary(claim.statement), 'clamp-1')),
      h('td', { class: 'num' }, num(carried)),
      h('td', { class: reviewersOf(claim).length < 2 ? 'warn-text' : '' }, reviewersOf(claim).join(', ') || 'None'))))));
}

export function graph({ lab, params }) {
  const byId = new Map(lab.claims.map((claim) => [claim.id, claim]));
  const parts = groups(lab.claims, byId);
  const crumbs = [['Results', to('/claims')]];
  if (!parts.length) return page(header('Dependencies', { crumbs }), empty('No dependencies yet', 'A result appears here once another result is built on it.'));
  const focus = lab.claims.find((claim) => claim.number === Number(params?.get('focus')));
  const related = focus ? new Set([focus.id, ...reach(byId, focus.id, 'deps'), ...reach(byId, focus.id, 'dependents')]) : new Set();
  const connected = parts.reduce((sum, part) => sum + part.length, 0);
  const alone = lab.claims.length - connected;
  return page(
    header('Dependencies', { crumbs,
      meta: [h('span', {}, `${plural(connected, 'connected result')} in ${plural(parts.length, 'group')}`),
        alone ? h('span', {}, `${num(alone)} without recorded dependencies, not drawn`) : null],
      lead: h('p', { class: 'lead muted' }, 'Read from left to right: each result is proved using the ones its lines come from. Select one to see what it rests on and what is built on it.') }),
    h('p', { class: 'dep-legend small' }, Object.entries(VERDICT).map(([key, [label, mark]]) => h('span', { class: `dep-key dep-${key}` },
      h('span', { 'aria-hidden': 'true' }, mark), ` ${label}`))),
    focus ? focusPanel(focus, byId) : null,
    parts.map((members) => drawing(members, byId, focus, related)),
    section('Most depended on', h('p', { class: 'small muted' }, 'Carries: how many results need a new proof if this one is wrong. These are the first to check with a second reviewer.'),
      keystones(lab.claims, byId)));
}
