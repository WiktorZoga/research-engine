// Shared rendering helpers: DOM, mathematics, verification levels, names and time.
// TeX protection before markdown adapted from Danus 6d92e8d observability/static,
// copyright 2026 FrenzyMath, Apache-2.0.

export function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [key, value] of Object.entries(attrs)) {
      if (value == null || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else if (key === 'dataset') Object.assign(node.dataset, value);
      else node.setAttribute(key, value === true ? '' : value);
    }
  }
  append(node, children);
  return node;
}

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

const svgNS = 'http://www.w3.org/2000/svg';
function s(tag, attrs, ...children) {
  const node = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value != null && value !== false) node.setAttribute(key, value);
  }
  append(node, children);
  return node;
}

// ---- routing inside a project -------------------------------------------- //
// Views build links with to(); the app sets the current project before rendering.
let current = '';
export function setProject(slug) { current = slug || ''; }
export const projectSlug = () => current;
export const to = (path = '') => `#/p/${encodeURIComponent(current)}${path}`;

// ---- mathematics --------------------------------------------------------- //
// Protect TeX spans before markdown so that _ * { } survive, then typeset.
let parser = null;
function markdown() {
  if (!parser && window.markdownit) parser = window.markdownit({ html: false, linkify: true, breaks: false });
  return parser;
}

function stashMath(text) {
  const math = [];
  const stash = (tex, display) => { math.push({ tex, display }); return `${math.length - 1}`; };
  const out = String(text ?? '')
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, tex) => stash(tex, true))
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => stash(tex, true))
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, tex) => stash(tex, false))
    .replace(/(^|[^\\])\$([^$\n]+?)\$/g, (_, lead, tex) => lead + stash(tex, false));
  return { out, math };
}

function typeset(item) {
  const span = document.createElement('span');
  if (!window.katex) { span.textContent = item.display ? `$$${item.tex}$$` : `$${item.tex}$`; return span; }
  window.katex.render(item.tex, span, {
    displayMode: item.display, throwOnError: false, trust: false, maxExpand: 200, maxSize: 20,
  });
  // Wide display formulas scroll on their own instead of overflowing the column.
  if (item.display) span.className = 'math-display';
  return span;
}

function restore(root, math) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) if (walker.currentNode.textContent.includes('')) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const parts = node.textContent.split(/(\d+)/g);
    const out = [];
    parts.forEach((part, index) => {
      if (!(index % 2)) { if (part) out.push(document.createTextNode(part)); return; }
      const item = math[Number(part)];
      const formula = typeset(item);
      // Punctuation right after inline math stays on its line: no orphan ", where" below.
      const tail = !item.display && /^[,.;:!?)]+/.exec(parts[index + 1] || '');
      if (tail) {
        parts[index + 1] = parts[index + 1].slice(tail[0].length);
        out.push(formula, document.createTextNode(`\u2060${tail[0]}`));  // word joiner: no break before the comma
      } else out.push(formula);
    });
    node.replaceWith(...out);
  }
}

// Block markdown with TeX, for proofs, strategies and notes.
export function prose(text, cls = '') {
  const node = h('div', { class: `prose ${cls}`.trim() });
  const { out, math } = stashMath(text);
  const md = markdown();
  const template = document.createElement('template');
  if (md) template.innerHTML = md.render(out);
  else template.content.append(document.createTextNode(out));
  restore(template.content, math);
  for (const link of template.content.querySelectorAll('a')) {
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  }
  node.append(template.content);
  return node;
}

// Inline text with TeX and no block structure, for titles and list rows.
// Inline markdown (bold, italics, code) is rendered; block markers are dropped.
export function inline(text, cls = '') {
  const node = h('span', { class: `inline-math ${cls}`.trim() });
  const flat = String(text ?? '').split('\n')
    .map((line) => line.replace(/^\s*(?:#{1,6}\s+|[*+-]\s+|>\s?)/, '')).join(' ').replace(/\s+/g, ' ').trim();
  const { out, math } = stashMath(flat);
  for (const item of math) item.display = false;
  const md = markdown();
  if (md) {
    const template = document.createElement('template');
    template.innerHTML = md.renderInline(out);
    restore(template.content, math);
    node.append(template.content);
  } else {
    node.textContent = out;
    restore(node, math);
  }
  return node;
}

// The part of a claim worth showing in a list: the paragraph labelled Theorem,
// Claim, Proposition, Lemma or Corollary when the statement opens with a model or
// definitions; otherwise its first paragraph. A bare label keeps the next paragraph.
const LABEL = /^\s*(?:\*\*|__)?\s*(?:theorem|claim|proposition|lemma|corollary|statement)\b/i;
export function statementSummary(text) {
  const parts = String(text || '').split(/\n\s*\n/).map((part) => part.trim()).filter((part) => part && !part.startsWith('#'));
  const at = parts.findIndex((part) => LABEL.test(part));
  if (at < 0) return parts[0] || '';
  const bare = parts[at].replace(/[*_.:\s]/g, '').length <= 'proposition'.length;
  return bare && parts[at + 1] ? `${parts[at]} ${parts[at + 1]}` : parts[at];
}

// The first prose paragraph of a markdown text, without headings.
export function firstParagraph(text) {
  return String(text || '').split(/\n\s*\n/).map((part) => part.trim()).find((part) => part && !part.startsWith('#')) || '';
}

// ---- verification levels ------------------------------------------------- //
// The engine's ladder, from weakest to strongest. Model reviews never certify.
export const LEVELS = {
  hypothesis: { label: 'Conjecture', rung: 0, tone: 'conjecture',
    help: 'Stated without proof or supporting computation.' },
  experimental: { label: 'Numerical evidence', rung: 1, tone: 'evidence',
    help: 'Supported by a computation. No proof yet.' },
  informal: { label: 'Proof draft', rung: 2, tone: 'draft',
    help: 'A written proof with an informal evidence level.' },
  agent_verified: { label: 'Verifier-accepted', rung: 3, tone: 'checked',
    help: 'One verifier model accepted the proof. No second model family has reviewed it.' },
  cross_reviewed: { label: 'Cross-reviewed', rung: 4, tone: 'reviewed',
    help: 'Accepted by a verifier and by a reviewer from a different model family. Still not a certificate.' },
  lean_local: { label: 'Lean, local check', rung: 5, tone: 'formal',
    help: 'Passed Lean diagnostics on this machine. A local check is not a certificate.' },
  certified: { label: 'Certified', rung: 6, tone: 'certified',
    help: 'An independent verifier issued a signed certificate.' },
  refuted: { label: 'Refuted', rung: -1, tone: 'refuted',
    help: 'The statement was shown to be false.' },
  retracted: { label: 'Retracted', rung: -1, tone: 'refuted',
    help: 'Withdrawn after a failed check.' },
};
export const RUNGS = ['hypothesis', 'experimental', 'informal', 'agent_verified', 'cross_reviewed', 'lean_local', 'certified'];

// Four groups carry the colour. The names say who did the checking.
export function level(status) {
  return LEVELS[status] || { label: status || 'Unknown', rung: 0, tone: 'conjecture', help: '' };
}

export function tier(claim) {
  const rung = level(claim?.status).rung;
  if (rung < 0) return 'rejected';
  if (rung >= 5) return 'formal';
  if (rung >= 3) return 'reviewed';
  return 'open';
}

// A seven-step ladder: filled rungs show how far a claim has climbed.
export function ladder(status, { large = false } = {}) {
  const info = level(status);
  const svg = s('svg', { class: `ladder tone-${info.tone}${large ? ' large' : ''}`, viewBox: '0 0 34 10',
    width: large ? 68 : 34, height: large ? 20 : 10, 'aria-hidden': 'true' });
  if (info.rung < 0) {
    svg.append(s('path', { d: 'M2 5H32', class: 'struck' }));
    return svg;
  }
  RUNGS.forEach((_, index) => {
    svg.append(s('rect', { x: index * 4.8 + 0.4, y: 1, width: 3.6, height: 8, rx: 0.8,
      class: index <= info.rung ? 'on' : 'off' }));
  });
  return svg;
}

export function sessionMark(row) {
  const [kind, label] = {
    working: ['running', 'Working'],
    blocked: ['paused', 'Waiting for input'],
    done: ['idle', 'Done'],
    idle: ['idle', 'Idle'],
    unknown: ['idle', 'Open · activity unknown'],
    closed: ['idle', 'Closed'],
  }[row.session_status] || ['idle', 'Activity unknown'];
  return stateMark(kind, label);
}

export function statusTag(claim, { withLadder = true } = {}) {
  const info = level(claim.status);
  return h('span', { class: `status tone-${info.tone}`, title: info.help },
    withLadder ? ladder(claim.status) : null, h('span', { text: info.label }));
}

// The weakest result each claim rests on, through all its dependencies.
// A strong claim on a weak foundation is only as strong as that foundation.
export function chains(claims) {
  const byId = new Map(claims.map((claim) => [claim.id, claim]));
  const memo = new Map();
  const visit = (claim, stack = new Set()) => {
    if (memo.has(claim.id)) return memo.get(claim.id);
    let weakest = null;
    stack.add(claim.id);
    for (const key of claim.deps) {
      const dep = byId.get(key);
      if (!dep || stack.has(key)) continue;
      const candidates = [dep, visit(dep, stack)].filter(Boolean);
      for (const item of candidates) if (!weakest || level(item.status).rung < level(weakest.status).rung) weakest = item;
    }
    stack.delete(claim.id);
    memo.set(claim.id, weakest);
    return weakest;
  };
  for (const claim of claims) visit(claim);
  return memo;
}

// Exceptions worth a flag. Project-wide facts, such as simulated agents, are stated once.
export function flags(claim, { simulated = false, weakest = null } = {}) {
  const out = [];
  const alive = level(claim.status).rung >= 0;
  if (claim.fixture && !simulated) out.push(h('span', { class: 'flag flag-sim', title: 'A passing review came from the fake backend. It verifies nothing.' }, 'Simulated review'));
  if (claim.needs_review && alive) out.push(h('span', { class: 'flag flag-warn', title: 'A review found errors or gaps, or a dependency was rejected.' }, 'Needs repair'));
  if (claim.suspect?.length) out.push(h('span', { class: 'flag flag-danger', title: 'Depends on a refuted or retracted result.' }, 'Rests on a rejected result'));
  else if (alive && weakest && level(weakest.status).rung < level(claim.status).rung && level(weakest.status).rung < 3) {
    out.push(h('span', { class: 'flag', title: `The weakest result it relies on is Claim ${weakest.number}, ${level(weakest.status).label.toLowerCase()}.` }, `Rests on Claim ${weakest.number}, unreviewed`));
  }
  return out;
}

// ---- names --------------------------------------------------------------- //
export const ROLE = {
  main: 'Lead', worker: 'Prover', verifier: 'Verifier', reviewer: 'Reviewer', evaluator: 'Evaluator',
  scout: 'Scout', consultant: 'Consultant', formalizer: 'Formalizer', paper_planner: 'Paper planner',
  paper_writer: 'Paper writer', paper_reviewer: 'Paper reviewer', reference_auditor: 'Reference auditor',
  reference_verifier: 'Reference verifier',
};
export const roleName = (role) => ROLE[role] || role || 'Agent';

export const MEMORY = {
  attempt: 'Attempt', dead_end: 'Dead end', counterexample: 'Counterexample', obstacle: 'Obstacle',
  direction: 'Checkpoint', literature: 'Literature', definition: 'Definition', question: 'Open question',
  note: 'Note', survey: 'Survey', advice: 'Advice', evaluation: 'Evaluation', experiment: 'Experiment',
  article: 'Article',
};

// Campaign state: a label, a kind for the status mark, and what it means.
const CAMPAIGN = { running: ['Running', 'running'], stopped: ['Stopped by the operator', 'paused'],
  idle: ['Not running', 'idle'], error: ['Configuration error', 'problem'] };

export function campaignState(campaign) {
  const [label, kind] = CAMPAIGN[campaign?.config_error ? 'error' : campaign?.state] || CAMPAIGN.idle;
  return { label, kind };
}

export function stateMark(kind, label) {
  return h('span', { class: `state state-${kind}` }, h('span', { class: 'state-mark', 'aria-hidden': 'true' }), label ? h('span', {}, label) : null);
}

// Goal identifiers are slugs. Show them as words.
export function humanize(id) {
  const text = String(id || '').replace(/[-_]+/g, ' ').trim();
  return text ? text[0].toUpperCase() + text.slice(1) : '';
}

// ---- numbers and time ---------------------------------------------------- //
const numberFormat = new Intl.NumberFormat(undefined);
export const num = (value) => numberFormat.format(value ?? 0);

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
export function ago(seconds, now = Date.now() / 1000) {
  if (!seconds) return 'unknown time';
  const delta = seconds - now;
  const abs = Math.abs(delta);
  // A slightly fast clock on the writer must not read as "in 1 minute".
  if (abs < 45 || (delta > 0 && delta < 600)) return 'just now';
  const units = [['minute', 60], ['hour', 3600], ['day', 86400], ['week', 604800]];
  let chosen = units[0];
  for (const unit of units) if (abs >= unit[1]) chosen = unit;
  return relative.format(Math.round(delta / chosen[1]), chosen[0]);
}
const stamp = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const clock = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });
const seconds = new Intl.DateTimeFormat(undefined, { timeStyle: 'medium' });
const shortDay = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
const shortYear = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
export const fullTime = (value) => (value ? stamp.format(new Date(value * 1000)) : '');
export const clockSeconds = (value) => (value ? seconds.format(new Date(value * 1000)) : '');

// A date a reader can scan: the time today, the day this year, the full date before.
export function dateLabel(value, now = Date.now() / 1000) {
  if (!value) return 'undated';
  const date = new Date(value * 1000);
  const today = new Date(now * 1000);
  if (date.toDateString() === today.toDateString()) return `Today ${clock.format(date)}`;
  if (date.getFullYear() === today.getFullYear()) return `${shortDay.format(date)}, ${clock.format(date)}`;
  return shortYear.format(date);
}

// Dates in lists and relative times for recent activity.
export function when(value, approximate = false, { style = 'date' } = {}) {
  const text = style === 'ago' ? ago(value) : dateLabel(value);
  const title = [approximate ? 'No timestamp of its own; placed after the entry before it.' : '',
    style === 'ago' ? fullTime(value) : ago(value)].filter(Boolean).join(' ');
  return h('time', { class: `when${approximate ? ' approximate' : ''}`, datetime: value ? new Date(value * 1000).toISOString() : null, title },
    text);
}

// ---- small components ---------------------------------------------------- //
export const claimHref = (number) => to(`/claims/${number}`);

export function claimRef(claim, { statement = false } = {}) {
  if (!claim) return h('span', { class: 'muted' }, 'unknown claim');
  return h('a', { class: `claim-ref tone-${level(claim.status).tone}`, href: claimHref(claim.number),
    title: level(claim.status).label },
  ladder(claim.status), h('span', { class: 'claim-no' }, `Result ${claim.number}`),
  statement ? inline(statementSummary(claim.statement), 'claim-ref-text') : null);
}

export function empty(title, detail) {
  return h('div', { class: 'empty' }, h('p', { class: 'empty-title' }, title), detail ? h('p', {}, detail) : null);
}

export function details(summary, ...body) {
  return h('details', { class: 'disclosure' }, h('summary', {}, summary), h('div', { class: 'disclosure-body' }, ...body));
}

export function code(text, language = '') {
  return h('pre', { class: 'code', 'data-language': language, tabindex: '0' }, h('code', { translate: 'no' }, text));
}

export function mono(text, title) {
  return h('code', { class: 'mono', title, translate: 'no' }, text);
}

export function plural(count, one, many = `${one}s`) {
  return `${num(count)} ${count === 1 ? one : many}`;
}
