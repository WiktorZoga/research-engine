// How far a result has been checked, in the same words and marks on every page.
import { h, inline, to, statementSummary, num } from './ui.js';

export const STANDING = {
  cross: { label: 'Accepted by two reviewers', mark: '\u2713\u2713', tone: 'pass' },
  pass: { label: 'Accepted by one reviewer', mark: '\u2713', tone: 'pass' },
  gaps: { label: 'Has gaps', count: 'with gaps', mark: '!', tone: 'gaps' },
  fail: { label: 'Rejected', mark: '\u00d7', tone: 'fail' },
  none: { label: 'Not reviewed', mark: '?', tone: 'none' },
};
const SAID = { pass: 'accepted', gaps: 'found gaps', fail: 'rejected' };

export function standing(claim) {
  const verdicts = Object.values(claim.reviewers || {});
  if (!verdicts.length) return claim.verdict || 'none';
  return claim.verdict === 'pass' && verdicts.length > 1 ? 'cross' : claim.verdict || 'none';
}

// "Accepted by Verifier", or each reviewer's own verdict when they differ.
export function standingText(claim) {
  const reviewers = Object.entries(claim.reviewers || {});
  if (!reviewers.length) return STANDING[standing(claim)].label;
  const verdicts = new Set(reviewers.map(([, verdict]) => verdict));
  const names = reviewers.map(([name]) => name).join(' and ');
  if (verdicts.size > 1) return `Reviewers disagree: ${reviewers.map(([name, verdict]) => `${name} ${SAID[verdict] || verdict}`).join(', ')}`;
  return { pass: `Accepted by ${names}`, gaps: `${names} found gaps`, fail: `Rejected by ${names}` }[[...verdicts][0]] || names;
}

export const standingMark = (claim) => {
  const { mark, tone, label } = STANDING[standing(claim)];
  return h('span', { class: `standing-mark dep-${tone}`, role: 'img', 'aria-label': label, title: standingText(claim) }, mark);
};

export const resultName = (claim) => claim.plain?.title || null;

// One result on one line: what it says if someone explained it, its statement otherwise.
export function resultRow(claim, { carried } = {}) {
  const name = resultName(claim);
  return h('li', { class: 'result-row' },
    standingMark(claim),
    h('a', { class: 'result-row-link', href: to(`/claims/${claim.number}`) },
      h('span', { class: 'claim-no' }, `Result ${claim.number}`),
      name ? h('span', { class: 'result-name' }, inline(name)) : inline(statementSummary(claim.statement), 'result-row-text clamp-1')),
    h('span', { class: 'result-row-note' }, carried ? `${num(carried)} ${carried === 1 ? 'result rests' : 'results rest'} on it`
      : Object.keys(claim.reviewers || {}).join(', ')));
}

// The whole record as one bar; each part opens its results.
export function standingBar(claims) {
  const order = ['cross', 'pass', 'gaps', 'fail', 'none'];
  const parts = order.map((key) => [key, claims.filter((claim) => standing(claim) === key).length]).filter(([, count]) => count);
  return h('div', { class: 'standing' },
    h('div', { class: 'standing-bar', 'aria-hidden': 'true' }, parts.map(([key, count]) => h('span', { class: `dep-${STANDING[key].tone} standing-${key}`, style: `flex-grow:${count}` }))),
    h('ul', { class: 'standing-key' }, parts.map(([key, count]) => h('li', {},
      h('a', { href: to(`/claims?verdict=${key}`) },
        h('span', { class: `standing-mark dep-${STANDING[key].tone}`, 'aria-hidden': 'true' }, STANDING[key].mark),
        h('strong', {}, num(count)), ` ${STANDING[key].count || STANDING[key].label.toLowerCase()}`)))));
}
