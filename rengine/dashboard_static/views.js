// Detail and diagnostic views reached from the four main views.
import { h, prose, inline, level, tier, ladder, flags, chains, roleName, MEMORY,
  humanize, when, claimRef, empty, details, code, mono, plural, RUNGS, LEVELS, to, statementSummary,
  num,
} from './ui.js';
import { page, header, section, linkify } from './reader.js';
import { resultRow, standing, standingMark, standingText } from './standing.js';

const byNumber = (lab) => new Map(lab.claims.map((claim) => [claim.number, claim]));
const byId = (lab) => new Map(lab.claims.map((claim) => [claim.id, claim]));
const who = (item) => item.researcher || item.lane || 'Operator';

// Results by the verdict of their latest supervised review, and by window.
export const VERDICTS = [
  ['pass', 'Accepted'], ['gaps', 'Gaps'], ['fail', 'Rejected'], ['none', 'Not reviewed'],
];
const crossChecked = (claim) => standing(claim) === 'cross';
const verdictOf = (claim) => claim.verdict || 'none';
const matches = (claim, verdict) => !verdict || (verdict === 'cross' ? crossChecked(claim) : verdictOf(claim) === verdict);
const windows = (lab) => lab.windows || [];
const day = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
export const windowLabel = (row) => `Window ${row.number} · ${day.format(new Date(row.from * 1000))}`;

function filterLink(label, count, href, active) {
  return h('a', { class: 'chip', href, 'aria-current': active ? 'true' : null },
    label, h('span', { class: 'chip-count' }, num(count)));
}

export function results({ lab, params }) {
  if (!lab.claims.length) return page(header('Results'), empty('No results yet', 'Submitted proofs appear here.'));
  const verdict = params?.get('verdict') || '';
  const windowNumber = Number(params?.get('window')) || null;
  const query = (next) => {
    const search = new URLSearchParams();
    const merged = { verdict, window: windowNumber || '', ...next };
    for (const [key, value] of Object.entries(merged)) if (value) search.set(key, value);
    const text = search.toString();
    return to(`/claims${text ? `?${text}` : ''}`);
  };
  const inWindow = lab.claims.filter((claim) => !windowNumber || claim.window === windowNumber);
  const shown = inWindow.filter((claim) => matches(claim, verdict));
  const span = windows(lab).find((row) => row.number === windowNumber);
  const filters = h('div', { class: 'filters' },
    h('nav', { class: 'chip-row', 'aria-label': 'Filter by latest review' },
      filterLink('All', inWindow.length, query({ verdict: '' }), !verdict),
      VERDICTS.map(([key, label]) => filterLink(label, inWindow.filter((claim) => verdictOf(claim) === key).length,
        query({ verdict: key }), verdict === key)),
      inWindow.some(crossChecked) ? filterLink('Accepted by two', inWindow.filter(crossChecked).length,
        query({ verdict: 'cross' }), verdict === 'cross') : null),
    windows(lab).length ? h('details', { class: 'disclosure', open: windowNumber ? '' : null }, h('summary', {}, 'By window'), h('nav', { class: 'chip-row', 'aria-label': 'Filter by window' },
      filterLink('All windows', lab.claims.filter((claim) => matches(claim, verdict)).length, query({ window: '' }), !windowNumber),
      windows(lab).map((row) => filterLink(windowLabel(row),
        lab.claims.filter((claim) => claim.window === row.number && matches(claim, verdict)).length,
        query({ window: String(row.number) }), row.number === windowNumber)))) : null);
  return page(
    header('Results', {
      meta: [h('span', {}, 'Filtered by the newest verdict of each reviewer: Gaps or Rejected if any reviewer says so'),
        span ? h('span', {}, `${windowLabel(span)}, ${plural(span.minutes, 'minute')}`) : null,
        h('a', { href: to('/graph') }, 'What rests on what'), h('a', { href: to('/attempts') }, 'What was tried')],
    }),
    filters,
    shown.length
      ? h('ol', { class: 'result-rows' }, shown.slice().reverse().map((claim) => resultRow(claim)))
      : empty('No results match', 'Choose another verdict or window.'));
}

export function windowsView({ lab }) {
  const rows = windows(lab).slice().reverse();
  const cell = (row, key) => (row.verdicts[key]
    ? h('a', { href: to(`/claims?window=${row.number}&verdict=${key}`) }, num(row.verdicts[key])) : h('span', { class: 'muted' }, '0'));
  return page(
    header('Windows', { crumbs: [['Results', to('/claims')]],
      meta: [h('span', {}, 'Open a window to see what each agent did. Verdicts are those of the latest supervised review.')] }),
    rows.length ? h('div', { class: 'table-scroll' }, h('table', { class: 'data-table' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Window'), h('th', {}, 'Started'), h('th', { class: 'num' }, 'Minutes'),
        h('th', { class: 'num' }, 'Results'), VERDICTS.map(([, label]) => h('th', { class: 'num' }, label)))),
      h('tbody', {}, rows.map((row) => h('tr', {},
        h('td', {}, h('a', { href: to(`/windows/${row.number}`) }, `Window ${row.number}`)),
        h('td', {}, when(row.from)),
        h('td', { class: 'num' }, num(row.minutes)),
        h('td', { class: 'num' }, h('a', { href: to(`/claims?window=${row.number}`) }, num(row.results))),
        VERDICTS.map(([key]) => h('td', { class: 'num' }, cell(row, key))))))))
      : empty('No windows yet', 'A window appears here once it starts.'));
}

const VERDICT = { pass: 'Accepted', gaps: 'Found gaps', fail: 'Rejected' };

export async function claim({ lab, id, detail }) {
  const summary = byNumber(lab).get(Number(id)) || lab.claims.find((item) => item.id === id);
  if (!summary) throw Object.assign(new Error('missing'), { status: 404 });
  const data = await detail(`/claim/${summary.id}`);
  const ids = byId(lab);
  const info = level(data.status);
  const weakest = chains(lab.claims).get(summary.id);

  const banner = data.status === 'refuted'
    ? h('aside', { class: 'notice notice-danger' }, h('p', { class: 'notice-title' }, 'Refuted'), data.refutation ? prose(data.refutation) : null)
    : data.status === 'retracted'
      ? h('aside', { class: 'notice notice-danger' }, h('p', { class: 'notice-title' }, 'Retracted'), data.retraction ? prose(data.retraction) : null)
      : data.suspect.length
        ? h('aside', { class: 'notice notice-warn' }, h('p', { class: 'notice-title' }, 'Rests on a rejected result'),
          h('p', {}, 'The proof uses ', data.suspect.map((key) => claimRef(ids.get(key))), '. Repair or replace that dependency before relying on this claim.'))
        : null;

  const theorem = h('article', { class: `theorem tier-${tier(data)}` },
    h('div', { class: 'theorem-statement' }, h('span', { class: 'theorem-label' }, `Result ${data.number}.`), linkify(prose(data.statement, 'math-text'), lab)));

  const definitions = Object.keys(data.definitions).length ? h('dl', { class: 'definitions' },
    Object.entries(data.definitions).map(([name, meaning]) => h('div', { class: 'definition' }, h('dt', {}, inline(name)), h('dd', {}, prose(meaning, 'math-text'))))) : null;

  // The end-of-proof mark closes the last line of text, as in print.
  const endMark = () => h('span', { class: 'qed', role: 'img', 'aria-label': 'End of proof' }, '∎');
  // A leading document title (# ...) repeats the claim; the proof starts after it.
  const proofSource = String(data.proof || '').replace(/^\s*#\s+[^\n]*\n+/, '');
  const proofText = data.proof ? linkify(prose(proofSource, 'math-text'), lab) : null;
  const lastParagraph = proofText && [...proofText.children].at(-1);
  if (lastParagraph?.tagName === 'P') lastParagraph.append(endMark());
  else if (proofText) proofText.append(h('p', { class: 'qed-line' }, endMark()));
  const proof = data.proof
    ? h('div', { class: 'proof' }, h('p', { class: 'proof-label' }, 'Proof.'), proofText)
    : empty(data.status === 'experimental' ? 'No proof yet, only computation' : 'No proof yet',
      data.status === 'experimental' ? 'The claim is supported by the computations below.' : 'The claim is stated without proof.');

  const reviews = data.reviews.length ? h('ol', { class: 'reviews' }, data.reviews.map((review) => h('li', { class: `review verdict-${review.verdict}` },
    h('div', { class: 'review-head' },
      h('span', { class: 'verdict' }, VERDICT[review.verdict] || review.verdict),
      h('span', { class: 'review-who' }, roleName(review.kind), ' ', review.model || review.lane || null),
      review.family ? h('span', { class: 'muted' }, `${review.family} family`) : null,
      review.at ? when(review.at, review.approximate) : null),
    review.errors.length ? h('div', { class: 'findings' }, h('p', { class: 'findings-title' }, 'Errors'), h('ul', {}, review.errors.map((text) => h('li', {}, inline(text))))) : null,
    review.gaps.length ? h('div', { class: 'findings' }, h('p', { class: 'findings-title' }, 'Gaps'), h('ul', {}, review.gaps.map((text) => h('li', {}, inline(text))))) : null,
    !review.errors.length && !review.gaps.length ? h('p', { class: 'muted small' }, 'No findings recorded.') : null,
    review.sources.length ? h('p', { class: 'muted small' }, `Inspected ${plural(review.sources.length, 'source')}.`) : null)))
    : data.supervised_reviews?.length ? null : h('p', { class: 'muted' }, data.has_proof ? 'Review pending.' : 'Reviews start once a proof exists.');

  const experiments = data.experiments.length ? h('ul', { class: 'plain-list' }, data.experiments.map((item) => {
    const index = lab.experiments.findIndex((row) => row.claim === data.id && row.scope === item.scope && row.seed === item.seed);
    return h('li', {}, h('a', { href: to(index >= 0 ? `/experiments/${index}` : '/experiments') }, inline(item.scope)),
      h('span', { class: 'muted' }, ` · ${methodName(item.method)}, ${outcomeName(item.outcome)} · `),
      item.supports ? h('span', {}, 'Recorded as support') : h('span', { class: 'muted' }, 'Not counted as support'));
  })) : null;

  const formal = data.formal.length ? h('ul', { class: 'plain-list' }, data.formal.map((item) => h('li', {},
    item.kind === 'lean' ? [h('strong', {}, item.passed ? 'Lean diagnostics passed on this machine. ' : 'Lean check failed. '),
      h('span', { class: 'muted' }, 'A local check is not a certificate.'), item.kernel ? h('span', { class: 'muted' }, ` ${item.kernel}.`) : null]
      : item.kind === 'certificate' ? h('strong', {}, 'Signed certificate imported.')
        : item.kind === 'formal_proposal' ? [h('strong', {}, 'Lean statement proposed. '), details('Show Lean source', code(item.lean, 'lean'), item.fidelity_notes ? prose(item.fidelity_notes) : null)]
          : [h('strong', {}, 'Formalization draft. '), details('Show Lean source', code(item.solution_lean || '', 'lean'))]))) : null;

  const weaker = weakest && level(weakest.status).rung < info.rung && info.rung >= 0;
  const rail = h('aside', { class: 'rail', 'aria-label': 'Claim details' },
    h('div', { class: 'rail-block' }, h('p', { class: 'rail-label' }, 'Certification'),
      h('div', { class: `rail-status tone-${info.tone}` }, ladder(data.status, { large: true }), h('strong', {}, info.label)),
      h('p', { class: 'muted small' }, info.help),
      weaker ? h('p', { class: 'small chain-note' }, 'Only as strong as its foundation: it rests on ', claimRef(weakest), `, which is ${level(weakest.status).label.toLowerCase()}.`) : null,
      flags(data).filter((node) => !node.textContent.startsWith('Rests on Claim')).length
        ? h('div', { class: 'flag-row' }, flags(data)) : null,
      ladderKey(data.status)),
    h('div', { class: 'rail-block' }, h('p', { class: 'rail-label' }, 'Dependencies'),
      data.deps.length || data.dependents.length ? h('p', { class: 'small' }, h('a', { href: to(`/graph?focus=${data.number}`) }, 'Show in the graph')) : null,
      data.deps.length ? h('ul', { class: 'ref-list' }, data.deps.map((key) => h('li', {}, claimRef(ids.get(key), { statement: true })))) : null,
      data.dependents.length ? h('p', { class: 'small' }, 'Used by ', data.dependents.map((key, index) => [index ? ', ' : '', claimRef(ids.get(key))])) : null,
      !data.deps.length && !data.dependents.length ? h('p', { class: 'muted small' }, 'No linked proofs.') : null),
    h('div', { class: 'rail-block' }, h('p', { class: 'rail-label' }, 'Author'),
      h('p', {}, who(data), data.model ? h('span', { class: 'muted small' }, ` · ${data.model}`) : null),
      data.at ? h('p', { class: 'small muted' }, 'Published ', when(data.at, data.approximate)) : null,
      data.family === 'external-unverified' ? h('p', { class: 'small muted' }, 'Submitted from a researcher session. The reported model is not a verified identity.') : null),
    details('Identifiers and provenance', h('dl', { class: 'kv' },
      h('dt', {}, 'Claim ID'), h('dd', {}, mono(data.provenance.claim_id)),
      h('dt', {}, 'Statement ID'), h('dd', {}, mono(data.provenance.statement_id)),
      h('dt', {}, 'Author family'), h('dd', {}, data.provenance.family),
      data.provenance.execution ? [
        h('dt', {}, 'Execution'), h('dd', {}, mono(data.provenance.execution.id)),
        h('dt', {}, 'Backend'), h('dd', {}, data.provenance.execution.backend),
        h('dt', {}, 'Contract'), h('dd', {}, mono(data.provenance.execution.contract_sha256)),
        h('dt', {}, 'Engine'), h('dd', {}, data.provenance.execution.engine_version)] : null)));

  return page(
    header(data.plain?.title ? inline(data.plain.title) : `Result ${data.number}`, { crumbs: [['Results', to('/claims')]],
      meta: [data.plain?.title ? h('span', {}, `Result ${data.number}`) : null,
        h('a', { class: 'standing-line', href: '#reviews', onclick: (event) => {
          event.preventDefault();
          document.getElementById('s-supervised-reviews')?.scrollIntoView({ block: 'start' });
        } }, standingMark(data), standingText(data)),
        data.dependents.length ? h('a', { href: to(`/graph?focus=${data.number}`) }, `${plural(data.dependents.length, 'result')} ${data.dependents.length === 1 ? 'uses' : 'use'} it`) : null] }),
    h('div', { class: 'detail-grid' },
      h('div', { class: 'reading' },
        banner,
        data.plain ? h('section', { class: 'plain-note', 'aria-labelledby': 's-plain' }, h('h2', { id: 's-plain' }, 'In plain words'),
          standing(data) === 'pass' || standing(data) === 'cross' ? null
            : h('p', { class: 'small warn-text' }, standing(data) === 'none' ? 'This says what the result claims. No one has reviewed the proof.' : 'This says what the result claims. At least one reviewer has not accepted the proof.'),
          linkify(prose(data.plain.body, 'plain-words'), lab)) : null,
        theorem, definitions,
        h('section', { class: 'section proof-section', 'aria-label': 'Proof' }, proof),
        reviews ? section('Reviews', reviews) : null,
        data.supervised_reviews?.length ? section('Supervised reviews', h('ol', { class: 'reviews' }, data.supervised_reviews.map((item) => h('li', { class: `review verdict-${item.review?.verdict}` },
          h('div', { class: 'review-head' }, h('span', { class: 'verdict' }, VERDICT[item.review?.verdict] || item.review?.verdict || 'No verdict'),
            h('span', { class: 'review-who' }, item.reviewer || 'Reviewer'),
            item.reported_execution?.observed_model ? h('span', { class: 'muted' }, item.reported_execution.observed_model) : null,
            item.at ? when(item.at) : null),
          item.text ? linkify(prose(item.text, 'small'), lab) : null))),
          h('p', { class: 'muted small' }, 'Model review of this version. Independent certification is recorded separately.')) : null,
        experiments ? section('Computations', experiments) : null,
        formal ? section('Formal evidence', formal) : null,
        data.references.length ? section('Cited sources', h('ul', { class: 'plain-list' }, data.references.map((ref) => h('li', {},
          h('a', { href: `https://arxiv.org/abs/${ref.arxiv_id}`, target: '_blank', rel: 'noopener noreferrer' }, `arXiv:${ref.arxiv_id}`),
          ` ${ref.locator}. `, inline(ref.claimed_statement, 'muted'))))) : null,
        data.history.length ? details('History', activityList(lab, data.history.slice().reverse())) : null),
      rail));
}

function ladderKey(current) {
  return details('How the levels work', h('ol', { class: 'ladder-key' }, [...RUNGS].reverse().map((key) => h('li', { class: key === current ? 'current' : '' },
    ladder(key), h('span', {}, LEVELS[key].label), h('span', { class: 'muted small' }, LEVELS[key].help)))));
}

// What was tried: recorded attempts first, then the failures written down before attempts were kept.
const ATTEMPT = { blocked: ['Blocked', 'gaps', '!'], open: ['Left open', 'none', '?'], refuted: ['Refuted', 'fail', '\u00d7'], proved: ['Proved', 'pass', '\u2713'] };

export async function attempts({ lab, params, detail }) {
  const data = await detail('/attempts');
  const outcome = params?.get('outcome') || '';
  const shown = data.attempts.filter((row) => !outcome || row.outcome === outcome);
  const said = (text) => linkify(prose(text), lab);
  const sections = [...new Set(data.earlier.map((row) => row.section))];
  return page(
    header('What was tried', { crumbs: [['Results', to('/claims')]],
      lead: h('p', {}, 'Each attempt is the author\u2019s own account of a method and where it stopped. It proves nothing by itself.') }),
    data.attempts.length ? h('nav', { class: 'chip-row', 'aria-label': 'Filter by outcome' },
      filterLink('All', data.attempts.length, to('/attempts'), !outcome),
      Object.entries(ATTEMPT).map(([key, [label]]) => filterLink(label, data.attempts.filter((row) => row.outcome === key).length,
        to(`/attempts?outcome=${key}`), outcome === key))) : null,
    data.attempts.length ? h('ol', { class: 'attempts' }, shown.map((row) => {
      const [label, tone, mark] = ATTEMPT[row.outcome];
      const claims = row.claims.map((key) => byId(lab).get(key)).filter(Boolean);
      return h('li', { class: 'attempt' },
        h('span', { class: `standing-mark dep-${tone}`, 'aria-hidden': 'true' }, mark),
        h('div', {}, h('div', { class: 'attempt-question' }, said(row.question)),
          h('p', { class: 'meta-line small' }, h('span', {}, label), h('span', {}, who(row)), when(row.at), claims.map((item) => claimRef(item))),
          h('dl', { class: 'attempt-facts' }, [['Method', row.method], ['Obstacle', row.obstacle], ['Retry when', row.retry]]
            .filter(([, text]) => !/^none\.?$/i.test(text)).map(([name, text]) => [h('dt', {}, name), h('dd', {}, said(text))]))));
    })) : h('p', { class: 'muted' }, 'No attempt has been recorded yet. Researchers record one when work on a question ends without a proof.'),
    data.earlier.length ? section('Failures recorded earlier',
      h('p', { class: 'muted small' }, 'From the project\u2019s notes. Researchers are shown the closest ones before they start.'),
      sections.map((name) => {
        const rows = data.earlier.filter((row) => row.section === name);
        return details(`${name.replace(/^\d+\.\s*/, '')} (${rows.length})`, h('ol', { class: 'attempts' }, rows.map((row) => h('li', { class: 'attempt' },
          h('div', {}, h('div', { class: 'attempt-question' }, said(row.title)),
            h('dl', { class: 'attempt-facts' }, row.details.map(([label, text]) => [h('dt', {}, label), h('dd', {}, said(text))])))))));
      })) : null);
}

const METHOD = { exact: 'Exact computation', monte_carlo: 'Monte Carlo', heuristic: 'Heuristic search' };
const OUTCOME = { ok: 'ran to completion', timeout: 'timed out', error: 'failed', output_limit: 'hit the output limit', signal: 'was killed' };
const methodName = (method) => METHOD[method] || method || 'Computation';
const outcomeName = (outcome) => OUTCOME[outcome] || outcome || 'unknown outcome';

function relation(lab, row, ids) {
  const target = row.claim ? ids.get(row.claim) : null;
  if (!target) return null;
  if (target.status === 'refuted') return h('span', {}, 'Checked ', claimRef(target), ', which was refuted');
  return h('span', {}, row.supports ? 'Supports ' : 'Tested against ', claimRef(target));
}

export function experiments({ lab }) {
  const ids = byId(lab);
  const rows = lab.experiments.slice().reverse();
  return page(
    header('Experiments', { lead: h('p', {}, 'Computations run in the network-isolated sandbox. A computation can support a claim or refute it; it never proves one.') }),
    rows.length ? h('ol', { class: 'experiment-list' }, rows.map((row) => h('li', { class: 'experiment-row' },
      h('a', { href: to(`/experiments/${row.index}`), class: 'experiment-main' }, inline(row.scope)),
      h('p', { class: 'experiment-meta' },
        h('span', {}, methodName(row.method)), row.outcome === 'ok' ? null : h('span', { class: 'warn-text' }, outcomeName(row.outcome)),
        relation(lab, row, ids),
        row.researcher ? h('span', {}, `by ${row.researcher}`) : null,
        when(row.at, row.approximate)))))
      : empty('No experiments yet', 'Agents with the experiment tool, researchers and the operator can record computations.'));
}

export async function experiment({ lab, id, detail }) {
  const row = await detail(`/experiment/${Number(id)}`);
  const ids = byId(lab);
  return page(
    header(inline(row.scope), { crumbs: [['Experiments', to('/experiments')]],
      meta: [h('span', {}, methodName(row.method)), h('span', { class: row.outcome === 'ok' ? '' : 'warn-text' }, outcomeName(row.outcome)),
        row.seed != null ? h('span', {}, `seed ${row.seed}`) : null, when(row.at, row.approximate)] }),
    row.claim ? h('p', { class: 'experiment-relation' }, relation(lab, row, ids), row.supports ? '.' : '. Not counted as support.') : null,
    section('Output', row.stdout ? code(row.stdout, 'text') : h('p', { class: 'muted' }, 'No output recorded.')),
    section('Source', row.source ? code(row.source, row.language || 'python') : h('p', { class: 'muted' }, 'No source recorded.')),
    details('Identifiers', h('dl', { class: 'kv' }, h('dt', {}, 'Source SHA-256'), h('dd', {}, mono(row.source_sha256 || 'not recorded')))));
}

function activityText(lab, entry, ids) {
  const claim = entry.claim ? ids.get(entry.claim) : null;
  switch (entry.type) {
    case 'claim': return [who(entry), ' published ', claimRef(claim), claim ? h('span', { class: 'act-quote' }, inline(statementSummary(claim.statement), 'clamp-1')) : null];
    case 'verifier': case 'reviewer':
      return [who(entry), ` ${entry.type === 'verifier' ? 'verified' : 'reviewed'} `, claimRef(claim), ': ',
        h('span', { class: `verdict-word verdict-${entry.verdict}` }, { pass: 'accepted', gaps: 'found gaps', fail: 'rejected' }[entry.verdict] || 'no verdict')];
    case 'experiment': return ['Computation recorded for ', claimRef(claim)];
    case 'refute': return [claimRef(claim), ' refuted. ', h('span', { class: 'act-quote' }, inline(entry.text, 'clamp-1'))];
    case 'retract': return [claimRef(claim), ' retracted. ', h('span', { class: 'act-quote' }, inline(entry.text, 'clamp-1'))];
    case 'recheck': return [claimRef(claim), ' reopened for review. ', h('span', { class: 'act-quote' }, inline(entry.text, 'clamp-1'))];
    case 'memory': return [h('span', { class: 'note-kind' }, MEMORY[entry.category] || humanize(entry.category)), entry.researcher ? ` · ${entry.researcher}` : null,
      h('span', { class: 'act-quote' }, inline(entry.text.split('\n').find((line) => line.trim() && !line.startsWith('#')) || '', 'clamp-1'))];
    case 'lean': return [entry.passed ? 'Lean diagnostics passed locally for ' : 'Lean check failed for ', claimRef(claim)];
    case 'certificate': return ['Certificate imported for ', claimRef(claim)];
    case 'formal_proposal': return ['Lean statement proposed for ', claimRef(claim)];
    case 'formal_draft': return ['Formalization drafted for ', claimRef(claim)];
    default: return [humanize(entry.type)];
  }
}

const KIND = {
  claim: 'claim', refute: 'rejected', retract: 'rejected', recheck: 'claim', verifier: 'review', reviewer: 'review',
  lean: 'formal', certificate: 'formal', formal_proposal: 'formal', formal_draft: 'formal', memory: 'note', experiment: 'compute',
};

function activityList(lab, entries) {
  if (!entries.length) return h('p', { class: 'muted' }, 'No activity yet.');
  const ids = byId(lab);
  return h('ol', { class: 'activity' }, entries.map((entry) => h('li', { class: `act act-${KIND[entry.type] || 'other'}${entry.verdict ? ` verdict-${entry.verdict}` : ''}` },
    h('span', { class: 'act-mark', 'aria-hidden': 'true' }),
    h('div', { class: 'act-body' }, activityText(lab, entry, ids)),
    when(entry.at, entry.approximate))));
}


export async function activity({ lab, detail }) {
  const history = await detail('/history');
  return page(header('Diagnostic history', { crumbs: [['Team', to('/sessions')]] }),
    history.notices.length ? section('Shared messages', h('ul', { class: 'plain-list' }, history.notices.map((row) =>
      h('li', {}, `${row.from} → ${row.to} · ${row.text} `, when(row.at, false, { style: 'ago' }))))) : null,
    section('Events', activityList(lab, history.events)));
}
