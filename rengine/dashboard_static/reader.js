// The four views of a project: Overview, Reports, Library and Sessions.
// Each takes { lab, id, detail } and returns a node. Technical views stay in views.js.
import {
  statementSummary, h, prose, inline, firstParagraph, level, campaignState, stateMark,
  when, empty, details, mono, plural, to, projectSlug,
} from './ui.js';
import { teamSummary } from './team.js';
import { reach } from './graph.js';
import { resultRow, standingBar } from './standing.js';

export const page = (...children) => h('div', { class: 'page' }, ...children);
const byId = (lab) => new Map(lab.claims.map((claim) => [claim.id, claim]));

export function header(title, { crumbs = [], meta, lead, aside } = {}) {
  return h('header', { class: 'page-header' },
    crumbs.length ? h('nav', { class: 'crumbs', 'aria-label': 'Breadcrumb' },
      crumbs.map(([label, href]) => [h('a', { href }, label), h('span', { 'aria-hidden': 'true' }, '/')])) : null,
    aside ? h('div', { class: 'page-title-row' }, h('h1', {}, title), aside) : h('h1', {}, title),
    meta ? h('p', { class: 'meta-line' }, meta) : null,
    lead || null);
}

export function section(title, ...body) {
  const id = `s-${String(title).toLowerCase().replace(/[^a-z0-9]+/g, '-')}`;
  return h('section', { class: 'section', 'aria-labelledby': id }, h('div', { class: 'section-head' }, h('h2', { id }, title)), ...body);
}

const more = (href, label) => h('a', { class: 'more', href }, label, h('span', { 'aria-hidden': 'true' }, ' →'));

export function problemTitle(problem, fallback) {
  const match = /^#\s+(.+)$/m.exec(problem || '');
  return match ? match[1].trim() : fallback;
}

// One reviewer: "by Verifier". Several: each one's newest verdict, so a disagreement shows.
function reviewerNote(reviewers = {}) {
  const names = Object.keys(reviewers);
  if (!names.length) return null;
  if (names.length === 1) return h('span', { class: 'result-reviewer' }, ` by ${names[0]}`);
  return h('span', { class: 'result-reviewer' }, ' · ', names.map((name) => `${name}: ${reviewers[name]}`).join(', '));
}

export function resultLine(claim) {
  return h('li', { class: 'result-line' },
    h('a', { href: to(`/claims/${claim.number}`) }, h('span', { class: 'claim-no' }, `Result ${claim.number}`)),
    h('span', { class: 'result-standing' }, level(claim.status).label,
      claim.supervised?.at(-1) === 'pass' ? ' · supervised model review passed' : claim.supervised?.length ? ` · supervised review: ${claim.supervised.at(-1)}` : '',
      reviewerNote(claim.reviewers)),
    inline(statementSummary(claim.statement), 'result-text clamp-3'));
}

// Links written by agents: claim:<id>, source:<id>#<result>, experiment:<index>.
// Plain mentions are linked too: "claim b3721c9b…" by a unique id prefix, and the
// identifiers of sources in the library. Figures from the project's figures/ folder
// are captioned with their alt text.
const MENTION = /\b(claims?|results?)\s+([0-9a-f]{8,64})(…|\.\.\.)?|\b(?:arXiv:\s?)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+\/\d{7}(?:v\d+)?)\b/gi;

function mentionLinks(node, lab, sources) {
  const claims = lab.claims;
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, {
    acceptNode: (text) => (text.parentElement.closest('a, code, pre, .katex') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  for (const text of texts) {
    const value = text.textContent;
    const parts = [];
    let last = 0;
    for (const match of value.matchAll(MENTION)) {
      let href = null;
      if (match[2]) {
        const found = claims.filter((claim) => claim.id.startsWith(match[2].toLowerCase()));
        if (found.length === 1) href = to(`/claims/${found[0].number}`);
      } else if (match[4] && sources.has(match[4])) href = to(`/library/${encodeURIComponent(match[4])}`);
      if (!href) continue;
      // A reader knows results by number, not by the id the agents use.
      const known = match[2] && claims.find((claim) => claim.id.startsWith(match[2].toLowerCase()));
      parts.push(value.slice(last, match.index), h('a', { href, title: known ? match[0] : null }, known ? `Result ${known.number}` : match[0]));
      last = match.index + match[0].length;
    }
    if (parts.length) text.replaceWith(...parts, value.slice(last));
  }
}

const PROJECT_FILE = /^(?:\.\/)?((?:figures|evidence|experiments|knowledge)\/[a-zA-Z0-9][a-zA-Z0-9_./-]*?)(#.*)?$/;
const fileUrl = (path) => `/api/p/${encodeURIComponent(projectSlug())}/file/${path.split('/').map(encodeURIComponent).join('/')}`;

function figures(node) {
  for (const image of node.querySelectorAll('img[src]')) {
    const src = image.getAttribute('src');
    const name = /^(?:figure:|(?:\.\/)?figures\/)([a-zA-Z0-9][a-zA-Z0-9._-]*)$/.exec(src)?.[1];
    if (!name) { image.remove(); continue; }  // Only the project's own figures are shown.
    image.src = fileUrl(`figures/${name}`);
    const caption = image.getAttribute('title') || image.getAttribute('alt') || '';
    const figure = h('figure', { class: 'figure-block' }, image.cloneNode(), caption ? h('figcaption', {}, inline(caption)) : null);
    const holder = image.parentElement?.tagName === 'P' && image.parentElement.textContent.trim() === '' ? image.parentElement : image;
    holder.replaceWith(figure);
  }
}

// A paragraph the author opened with a bold "Theorem.", "Lemma 2." and the like is set
// as a statement, together with the list that directly follows it. Nothing is added.
const STATEMENT = /^(theorem|lemma|proposition|corollary|definition|conjecture|claim|twierdzenie|lemat|stwierdzenie|wniosek|definicja|hipoteza|fakt)\b/i;

function statements(node) {
  for (const label of node.querySelectorAll(':scope > p > strong:first-child')) {
    const paragraph = label.parentElement;
    if (paragraph.firstChild !== label || !STATEMENT.test(label.textContent.trim())) continue;
    const block = h('div', { class: 'statement' });
    paragraph.replaceWith(block);
    block.append(paragraph);
    while (block.nextElementSibling && /^(OL|UL)$/.test(block.nextElementSibling.tagName)) block.append(block.nextElementSibling);
  }
}

export function linkify(node, lab, sources = new Set()) {
  const claims = byId(lab);
  for (const link of node.querySelectorAll('a[href]')) {
    const href = link.getAttribute('href');
    let target = null;
    if (href.startsWith('claim:')) {
      const claim = claims.get(href.slice(6));
      target = claim ? to(`/claims/${claim.number}`) : null;
    } else if (href.startsWith('source:')) {
      const [source, result] = href.slice(7).split('#');
      target = to(`/library/${encodeURIComponent(source)}${result ? `?result=${encodeURIComponent(result)}` : ''}`);
    } else if (href.startsWith('experiment:')) {
      target = to(`/experiments/${encodeURIComponent(href.slice(11))}`);
    } else if (/^(?:\.\/)?knowledge\/[^/#]+\.md$/.test(href)) {
      target = to(`/library/${encodeURIComponent(`note:${href.split('/').at(-1)}`)}`);
    } else if (PROJECT_FILE.test(href)) {
      // Evidence, code and figures in the project: opened as plain files in a new tab.
      link.setAttribute('href', fileUrl(PROJECT_FILE.exec(href)[1]));
      link.setAttribute('target', '_blank');
      link.setAttribute('rel', 'noopener');
      link.classList.add('file-link');
      continue;
    } else if (!/^(https?:|mailto:|#)/.test(href)) {
      link.replaceWith(...link.childNodes);  // A path we cannot serve: keep the text, drop the link.
      continue;
    }
    if (target) {
      link.setAttribute('href', target);
      link.removeAttribute('target');
      link.removeAttribute('rel');
    }
  }
  figures(node);
  statements(node);
  mentionLinks(node, lab, sources);
  return node;
}

// Versions of one report: saved again in the same session, published with --revises, or
// published twice with the same text. Two reports that only share a title stay apart.
function family(reports) {
  const parent = new Map(reports.map((row) => [row.id, row.id]));
  const find = (id) => (parent.get(id) === id ? id : find(parent.get(id)));
  const join = (a, b) => { if (parent.has(a) && parent.has(b)) parent.set(find(a), find(b)); };
  const first = new Map();
  for (const row of reports) {
    if (row.revises) join(row.id, row.revises);
    for (const key of [`w|${row.author?.researcher || ''}|${row.window?.from ?? row.id}`, `b|${row.body}`]) {
      if (first.has(key)) join(row.id, first.get(key));
      else first.set(key, row.id);
    }
  }
  return find;
}
function current(reports) {
  const root = family(reports);
  const latest = new Map();
  for (const row of reports) {
    const key = root(row.id);
    if (!latest.has(key) || (row.at || 0) > (latest.get(key).at || 0)) latest.set(key, row);
  }
  return newest([...latest.values()]);
}
const versions = (reports, row) => {
  const root = family(reports);
  return newest(reports.filter((item) => root(item.id) === root(row.id)));
};
const byline = (row) => [row.author?.researcher, row.author?.model ? `(${row.author.model})` : null].filter(Boolean).join(' ');

const reportStatus = (report) => ({ unreviewed: 'Not reviewed yet', pass: 'Reviewed', gaps: 'Review found gaps', fail: 'Review rejected it' }[report.status] || report.status);

const newest = (rows) => rows.slice().sort((a, b) => (b.at || 0) - (a.at || 0));

// ---- overview ------------------------------------------------------------ //
function certified(claims) {
  const count = claims.filter((claim) => claim.formal.includes('certificate')).length;
  return h('p', { class: 'small muted' }, count ? `${plural(count, 'result')} carry a Lean certificate. ` : 'None of these results has a Lean certificate. ',
    'A reviewer here is a model: its verdict is evidence, not proof.');
}

export async function overview({ lab, detail }) {
  const title = problemTitle(lab.project.problem, lab.project.name);
  const body = (lab.project.problem || '').replace(/^#\s+.+$/m, '').trim();
  const intro = firstParagraph(body);
  const rest = body.slice(body.indexOf(intro) + intro.length).trim();
  const state = campaignState(lab.campaign);
  const working = lab.researchers.filter((row) => row.session_status === 'working').length;
  const notebook = await detail('/notebook');
  const latest = current(notebook.reports)[0];
  const results = lab.claims.slice().reverse();
  const plain = lab.project.plain;
  const overview = lab.project.overview
    ? linkify(prose(lab.project.overview.replace(/^#\s+.+\n?/, '').replace(/^(#{2,5}) /gm, '#$1 '), 'reading'), lab) : null;
  const claims = byId(lab);
  const keys = lab.claims.map((claim) => ({ claim, carried: reach(claims, claim.id, 'dependents').size }))
    .filter((row) => row.carried).sort((a, b) => b.carried - a.carried || a.claim.number - b.claim.number).slice(0, 5);

  return page(
    header(inline(title), {
      meta: [state.kind === 'idle' && working ? null : stateMark(state.kind, state.label), h('span', {}, working ? `${plural(working, 'agent')} working` : 'No agent working'),
        lab.last_at ? h('span', {}, 'Last change ', when(lab.last_at, false, { style: 'ago' })) : null],
      lead: !intro || plain ? null
        : h('div', { class: 'lead' }, prose(intro, 'problem'), rest ? details('Full problem', prose(rest, 'problem')) : null),
    }),
    plain ? h('section', { class: 'section', 'aria-labelledby': 's-plain' },
      h('div', { class: 'section-head' }, h('h2', { id: 's-plain' }, plain.title ? inline(plain.title) : 'In plain words')),
      linkify(prose(plain.body, 'plain-words'), lab), details('The exact problem', prose(body, 'problem'))) : null,
    results.length ? section('How far it is checked', standingBar(lab.claims), certified(lab.claims)) : null,
    keys.length ? section('What the rest depends on', h('ol', { class: 'result-rows' }, keys.map(({ claim, carried }) => resultRow(claim, { carried }))),
      more(to('/graph'), 'See what rests on what')) : null,
    await teamSummary({ lab, detail }),
    lab.project.overview ? h('section', { class: 'section overview-text', 'aria-labelledby': 's-state' },
      h('div', { class: 'section-head' }, h('h2', { id: 's-state' }, 'State of research')),
      // Its own headings sit one level below the section's.
      plain ? details('Read the full account, in technical terms', overview) : overview) : null,
    section('Latest report', latest
      ? h('div', { class: 'report-teaser' },
        h('a', { class: 'report-title', href: to(`/reports/${latest.id}`) }, inline(latest.title)),
        h('p', { class: 'meta-line small' }, byline(latest) ? h('span', {}, byline(latest)) : null, when(latest.at), h('span', {}, reportStatus(latest))),
        latest.next_steps?.length ? h('div', {}, h('p', { class: 'label' }, 'Next'), h('ul', { class: 'plain-list' }, latest.next_steps.map((step) => h('li', {}, inline(step))))) : null)
      : h('p', { class: 'muted' }, notebook.pending?.length ? 'A session report is pending.' : 'No report yet. Researchers write one at the end of a session.')),
    results.length ? section('Newest results', h('ol', { class: 'result-rows' }, results.slice(0, 8).map((claim) => resultRow(claim))),
      results.length > 8 ? more(to('/claims'), `All ${results.length} results`) : null) : null,
    h('p', { class: 'technical small muted' },
      [['All results', '/claims'], ['Dependencies', '/graph'], ['What was tried', '/attempts'], ['Windows', '/windows'], ['Experiments', '/experiments'], ['History', '/activity']]
        .map(([label, path]) => h('a', { href: to(path) }, label))));
}

// ---- reports ------------------------------------------------------------- //
export async function reports({ detail }) {
  const notebook = await detail('/notebook');
  const rows = current(notebook.reports);
  return page(
    header('Reports'),
    rows.length ? h('ol', { class: 'report-list' }, rows.map((report) => h('li', {},
      h('a', { class: 'report-title', href: to(`/reports/${report.id}`) }, inline(report.title)),
      h('p', { class: 'meta-line small' }, byline(report) ? h('span', {}, byline(report)) : null, when(report.at), h('span', {}, reportStatus(report))))))
      : empty('No reports yet', 'A researcher writes a report when a session ends.'),
    notebook.pending?.length ? h('p', { class: 'muted small' }, `${plural(notebook.pending.length, 'session')} waiting for a report.`) : null);
}

export async function report({ lab, id, detail }) {
  const notebook = await detail('/notebook');
  const row = notebook.reports.find((item) => item.id === id);
  if (!row) throw Object.assign(new Error('missing'), { status: 404 });
  const insights = await Promise.all((row.insights || []).map((key) => detail(`/knowledge/insight/${key}`).catch(() => null)));
  // The report's own first heading is its title.
  const body = row.body.replace(/^#\s+.+\n?/, '');
  const claims = byId(lab);
  const library = await detail('/library');
  const sourceList = new Map(library.literature.sources.map((item) => [item.id, item]));
  const ids = new Set(sourceList.keys());
  const all = versions(notebook.reports, row);
  const later = all[0].id !== row.id ? all[0] : null;
  return page(
    h('article', { class: 'report' },
      header(inline(row.title), {
        crumbs: [['Reports', to('/reports')]],
        meta: [byline(row) ? h('span', {}, byline(row)) : null, when(row.at), h('span', {}, reportStatus(row))],
      }),
      later ? h('p', { class: 'notice-line' }, 'A later version of this report was saved. ', h('a', { href: to(`/reports/${later.id}`) }, 'Read the latest version')) : null,
      linkify(prose(body, 'reading'), lab, ids),
      row.proved?.length ? section('Results proved', h('ol', { class: 'result-lines' }, row.proved.map((key) => claims.get(key)).filter(Boolean).map(resultLine))) : null,
      row.dead_ends?.length ? section('What did not work', h('div', {}, row.dead_ends.map((item) => linkify(prose(item.text, 'reading'), lab, ids)))) : null,
      insights.filter(Boolean).length ? section('Insights', h('div', { class: 'insights' }, insights.filter(Boolean).map((item) => h('div', { class: 'insight' },
        h('p', { class: 'insight-title' }, inline(item.title)), linkify(prose(item.text, 'reading'), lab, ids))))) : null,
      row.next_steps?.length ? section('Next steps', linkify(h('ul', { class: 'plain-list reading' }, row.next_steps.map((step) => h('li', {}, inline(step)))), lab, ids)) : null,
      row.cites?.length ? section('Sources', h('ul', { class: 'plain-list reading' }, row.cites.map((cite) => {
        const source = sourceList.get(cite.source);
        const where = [cite.locator?.label, cite.locator?.page ? `p. ${cite.locator.page}` : null].filter(Boolean).join(', ');
        const named = source?.title ? [(source.authors || []).join(', '), source.authors?.length ? ', ' : '', h('em', {}, inline(source.title)), ', '] : [];
        return h('li', {}, ...named, `arXiv:${cite.source}`, where ? ', ' : '',
          h('a', { href: to(`/library/${encodeURIComponent(cite.source)}${cite.result ? `?result=${cite.result}` : ''}`) }, where || 'in the library'), '.');
      }))) : null,
      all.length > 1 ? details(`Saved versions (${all.length})`, h('ul', { class: 'plain-list small' }, all.map((item) => h('li', {},
        item.id === row.id ? h('strong', {}, when(item.at)) : h('a', { href: to(`/reports/${item.id}`) }, when(item.at)))))) : null,
      row.reviews?.length ? details('Reviews of this report', h('ul', { class: 'plain-list small' }, row.reviews.map((item) => h('li', {},
        `${item.reviewer}: ${item.review?.verdict || 'no verdict'}`, (item.review?.gaps || []).concat(item.review?.errors || []).map((text) => h('div', { class: 'muted' }, inline(text))))))) : null));
}

// ---- library ------------------------------------------------------------- //
function sources(lab, library) {
  return library.literature.sources.map((source) => ({ ...source,
    cited_by: lab.citations[source.id.replace(/v\d+$/, '')] || [] }));
}

const noteText = (note) => (typeof note === 'string' ? note : note?.body || '');
const sourceMeta = (source) => [(source.authors || []).join(', '), source.published ? source.published.slice(0, 4) : null].filter(Boolean).join(' · ');

// Knowledge notes by their mathematical role; the server reads the role from the file name.
const SHELVES = [['results', 'Results'], ['conjectures', 'Conjectures'], ['refuted', 'Counterexamples and failed approaches'],
  ['open', 'Open problems and directions'], ['evidence', 'Experiments and numerical evidence'], ['literature', 'Literature'],
  ['definitions', 'Definitions and formulations'], ['other', 'Other notes']];

const noteHref = (note) => to(`/library/${encodeURIComponent(`note:${note.name}`)}`);

function noteList(notes, lab) {
  return h('ul', { class: 'note-list' }, notes.map((note) => h('li', {},
    h('a', { class: 'source-title', href: noteHref(note) }, inline(note.title)),
    note.summary ? linkify(prose(note.summary, 'reading excerpt'), lab) : null)));
}

export async function library({ lab, detail }) {
  const library = await detail('/library');
  const rows = sources(lab, library);
  const notes = library.notes;
  const guide = notes.find((note) => note.shelf === 'guide');
  const extra = {
    results: lab.claims.length ? more(to('/claims'), `All ${plural(lab.claims.length, 'registered result')} with their reviews`) : null,
    evidence: lab.experiments.length ? more(to('/experiments'), `All ${plural(lab.experiments.length, 'recorded experiment')}`) : null,
  };
  const shelves = SHELVES.map(([key, title]) => {
    const shelved = notes.filter((note) => note.shelf === key);
    const papers = key === 'literature' && rows.length ? sourceList(rows) : null;
    return shelved.length || extra[key] || papers ? section(title, shelved.length ? noteList(shelved, lab) : null, extra[key] || null, papers) : null;
  });
  return page(
    header('Library', { lead: h('p', { class: 'lead muted' }, 'The project\'s mathematical record, by what each part establishes.',
      guide ? [' ', h('a', { href: noteHref(guide) }, 'How it is organized')] : null) }),
    shelves.some(Boolean) ? shelves : empty('Nothing recorded yet', 'Notes appear here as Main writes knowledge/ and researchers read the literature.'));
}

function sourceList(rows) {
  return h('ol', { class: 'source-list' }, rows.map((source) => h('li', {},
      h('a', { class: 'source-title', href: to(`/library/${encodeURIComponent(source.id)}`) }, inline(source.title)),
      h('p', { class: 'meta-line small' }, h('span', {}, sourceMeta(source)),
        h('span', {}, source.inspected ? 'Text read' : 'Found by search, not read'),
        source.results?.length ? h('span', {}, plural(source.results.length, 'result') + ' taken') : null),
      noteText(source.note) ? prose(firstParagraph(noteText(source.note)), 'reading excerpt') : null)));
}

function locator(location) {
  if (!location) return null;
  const where = [location.label, location.section ? `§${location.section}` : null, location.page ? `p. ${location.page}` : null].filter(Boolean).join(', ');
  return h('div', { class: 'locator' }, where ? h('p', { class: 'small muted' }, where) : null,
    location.quote ? h('blockquote', { class: 'quote' }, location.quote) : null);
}

export async function source({ lab, id, params, detail }) {
  if (id.startsWith('note:')) {
    const note = await detail(`/note/${encodeURIComponent(id.slice(5))}`);
    const title = problemTitle(note.body, id.slice(5));
    const body = note.body.replace(/^#\s+.+$/m, '').trim();
    return page(header(inline(title), { crumbs: [['Library', to('/library')]] }),
      linkify(prose(body, 'reading'), lab));
  }
  const rows = sources(lab, await detail('/library'));
  const item = rows.find((row) => row.id === id);
  if (!item) throw Object.assign(new Error('missing'), { status: 404 });
  const claims = new Map(lab.claims.map((claim) => [claim.number, claim]));
  const focus = params.get('result');
  const view = page(
    header(inline(item.title), {
      crumbs: [['Library', to('/library')]],
      meta: [h('span', {}, sourceMeta(item)), item.url ? h('a', { href: item.url, target: '_blank', rel: 'noopener noreferrer' }, item.id) : mono(item.id),
        h('span', {}, item.inspected ? 'Text read' : 'Not read')],
    }),
    noteText(item.note) ? section('Why it matters here', linkify(prose(noteText(item.note), 'reading'), lab)) : null,
    item.results?.length ? section('Results we use', h('div', {}, item.results.map((result) => h('div', { class: `source-result${result.id === focus ? ' is-focus' : ''}`, id: `result-${result.id}` },
      locator(result.locator),
      h('div', { class: 'theorem' }, prose(result.statement, 'math-text')),
      result.assumptions?.length ? h('div', {}, h('p', { class: 'label' }, 'Assumptions'), h('ul', { class: 'plain-list' }, result.assumptions.map((text) => h('li', {}, inline(text))))) : null,
      result.body ? linkify(prose(result.body, 'reading small'), lab) : null)))) : null,
    item.cited_by.length ? section('Cited by', h('ul', { class: 'plain-list' }, item.cited_by.map((number) => claims.get(number)).filter(Boolean).map((claim) => resultLine(claim)))) : null,
    item.abstract ? section('Abstract', prose(item.abstract, 'reading')) : null,
    Object.keys(item.texts || {}).length ? details('Stored text', h('ul', { class: 'plain-list small' }, Object.entries(item.texts).map(([format, text]) => h('li', {},
      `${format.toUpperCase()}${text.truncated ? ', truncated' : ''} · `, mono((text.source_sha256 || '').slice(0, 12)))))) : null);
  if (focus) requestAnimationFrame(() => document.getElementById(`result-${focus}`)?.scrollIntoView({ block: 'start' }));
  return view;
}
