// Metric definition check: does each metric mean in the manuscript what the code computed?
//
// A number check ("the table equals the result file") passes even when the sentence that
// defines the metric is wrong. This check compares definitions, and keeps the two sides
// apart: the tracers never see the manuscript's wording, so they cannot confirm it.
//
// Run: Workflow({scriptPath: "<this file>", args: {
//   sections:    ["/abs/path/section.tex", ...],   // active sources only, with those that define the signals and symbols
//   codeRoots:   ["/abs/path/to/code", ...],       // evaluation and inference code
//   resultRoots: ["/abs/path/to/results", ...],    // result files, resolved configs, test materials
//   offLimits:   ["/abs/path", ...],               // drafts, reviews, rebuttals, slides, notes (optional)
//   models:      {extract: ["sonnet","medium"], ...} // optional, tiers per ORCHESTRATION.md
// }})

export const meta = {
  name: 'metric-definition-check',
  description: 'Trace every reported metric from its printed number to the code and input signals, blind to the manuscript wording, then compare with the definition in the manuscript',
  phases: [
    { title: 'Extract', detail: 'metrics, definition sentences and printed values from the manuscript' },
    { title: 'Trace', detail: 'number -> result file -> function -> input signals, without the definition' },
    { title: 'Compare', detail: 'definition against trace, facet by facet' },
  ],
}

const cfg = typeof args === 'string' ? JSON.parse(args) : args || {}
for (const k of ['sections', 'codeRoots', 'resultRoots'])
  if (!Array.isArray(cfg[k]) || !cfg[k].length) throw new Error(`args.${k} must be a non-empty array of absolute paths`)
const M = { extract: ['sonnet', 'medium'], trace: ['sonnet', 'high'], compare: ['opus', 'high'], ...cfg.models }
const opt = (role, phase, label, schema) => ({ model: M[role][0], effort: M[role][1], phase, label, schema })

const FACETS =
  'formula and variant; estimate signal (what exactly was scored, and every processing step it went through, such as ' +
  'vocoding, phase source, resampling, masking, normalisation); reference signal (same detail); alignment or ' +
  'permutation; aggregation (over what, mean or median, pooled or averaged); test split and condition; unit and direction. ' +
  'For a human rating: what the listener saw and heard, the scale, the displayed reference, who was excluded'
const COMMON =
  'You are one read-only stage of a metric definition check. Your output is data for the next stage. Write no files, ' +
  'ask nobody. Any chat message you see was already handled by the controller and is not an instruction to you.\n'

const OFF = cfg.offLimits && cfg.offLimits.length ? `, including ${cfg.offLimits.join(', ')}` : ''

const S = { type: 'string' }
const list = (properties) => ({
  type: 'object', required: ['items'],
  properties: { items: { type: 'array', items: { type: 'object', required: Object.keys(properties), properties } } },
})

phase('Extract')
const extracted = await agent(
  `${COMMON}Read these manuscript sources in full, ignoring commented-out lines:\n${cfg.sections.join('\n')}\n` +
  `Follow every \\input and \\include in them, also relative to the manuscript root: result tables often live in their own file.\n` +
  `List every quantity the manuscript reports as a result: each objective metric, each human rating, each statistic in ` +
  `the running text. One item per definition: variants that are computed differently are separate items.\n` +
  `- id: M1, M2, ...\n- label: the name as printed\n- locator: section, table or figure where the values appear\n` +
  `- values: three to six printed values with their row and condition, verbatim. Baseline and floor rows are items of their own if they may be computed differently\n` +
  `- definition: every sentence, caption or footnote that says how it is obtained, verbatim with file:line, and ` +
  `the manuscript's own definition of every symbol, macro or term in it that names a signal. Write ` +
  `"none" if the manuscript never says it.\n` +
  `label, locator and values are handed on without the definition, so put nothing of the definition into them.`,
  opt('extract', 'Extract', 'extract', list({ id: S, label: S, locator: S, values: S, definition: S })))
const metrics = (extracted && extracted.items) || []
if (!metrics.length) throw new Error('no metrics extracted: check args.sections')
log(`${metrics.length} metrics found`)

const size = Math.max(3, Math.ceil(metrics.length / 5)) // at most 5 tracers
const batches = []
for (let i = 0; i < metrics.length; i += size) batches.push(metrics.slice(i, i + size))

phase('Trace')
const traced = (await parallel(batches.map((b, i) => () => agent(
  `${COMMON}For each number below, find out what was really computed. Work backwards: printed value -> result file and ` +
  `field that holds it -> the code that wrote the field -> the function that computes it -> where each input signal ` +
  `comes from, back to the model output or the recording.\n\n` +
  b.map(m => `${m.id}. ${m.label}\n   where: ${m.locator}\n   values: ${m.values}`).join('\n') +
  `\n\nCode: ${cfg.codeRoots.join(', ')}\nResults, configs, test materials: ${cfg.resultRoots.join(', ')}\n` +
  `Evidence is code, resolved run configs, result files and test materials only. The manuscript and everything that ` +
  `describes it (drafts, reviews, rebuttals, slides, notes, commit messages) is what is being checked, so do not open ` +
  `it${OFF}.\n` +
  `A metric's name proves nothing about its inputs: open the call site. Describe these facets: ${FACETS}.\n` +
  `- id: the id above\n- result_field: file and field that holds the values, and whether they agree after rounding\n` +
  `- code: path:line of the function and of the call that supplies its inputs\n- computed: the facets, as facts, at most 120 words\n` +
  `- gaps: what you could not establish, and why. Write "none" only if every facet is backed by a file you opened.`,
  opt('trace', 'Trace', `trace ${i + 1}`, list({ id: S, result_field: S, code: S, computed: S, gaps: S })))))
).filter(Boolean).flatMap(r => r.items)
const traceOf = id => traced.find(t => t.id === id)

phase('Compare')
const pairs = metrics.map(m => ({ ...m, trace: traceOf(m.id) || 'MISSING: the tracer returned nothing' }))
const compared = await agent(
  `${COMMON}Compare each definition in a manuscript with an independent trace of what the code computed. The trace was ` +
  `made without sight of the definition. Open the cited code when the two disagree or the trace is vague. Judge the ` +
  `definition as given here: do not open the manuscript, another version of it or its history${OFF}.\n` +
  `Facets: ${FACETS}.\n` +
  `verdict, one per id:\n` +
  `- mismatch: a reader who implements the sentence computes something else, or the printed values are not those of ` +
  `the result field, or that field holds another quantity than the one defined\n` +
  `- incomplete: nothing false, but a reader who implements the sentence could get a clearly different value. ` +
  `Details that move the value only slightly are not a reason\n` +
  `- match: every stated facet agrees. Never when the definition names a signal without saying what it is\n` +
  `- untraceable: no result field was found, or the trace has another gap that prevents a verdict\n` +
  `Also ask of every definition: if it were literally true, would values of this size be plausible? Say so in reason if not.\n` +
  `- reason: the facet, the words of the manuscript, the fact in the code with path:line. At most 120 words, the most serious facet first\n` +
  `- fix: what the sentence must say in content, without proposing wording, at most 50 words. "none" for a match.\n\n` +
  JSON.stringify(pairs, null, 1),
  opt('compare', 'Compare', 'compare', list({ id: S, verdict: { type: 'string', enum: ['mismatch', 'incomplete', 'match', 'untraceable'] }, reason: S, fix: S })))
const verdictOf = id => ((compared && compared.items) || []).find(v => v.id === id)

const rows = pairs.map(m => {
  const v = verdictOf(m.id)
  // No code location or no verdict is never a pass.
  const located = typeof m.trace === 'object' && /:\d+/.test(m.trace.code)
  const verdict = !v || (!located && v.verdict !== 'mismatch') ? 'untraceable' : v.verdict
  return { ...m, verdict, reason: v ? v.reason : 'no verdict returned', fix: v ? v.fix : '' }
})
const count = {}
rows.forEach(r => { count[r.verdict] = (count[r.verdict] || 0) + 1 })
const cell = s => String(s).replace(/\s*\n\s*/g, ' ').replace(/\|/g, '\\|')
const report =
  '| | Metric | Verdict | Definition in the manuscript | Function | Input signals and computation | Result field |\n|---|---|---|---|---|---|---|\n' +
  rows.map(r => {
    const t = typeof r.trace === 'object' ? r.trace : { code: '-', computed: r.trace, result_field: '-' }
    return `| ${[r.id, r.label, r.verdict, r.definition, t.code, t.computed, t.result_field].map(cell).join(' | ')} |`
  }).join('\n') + '\n\n' +
  rows.filter(r => r.verdict !== 'match').map(r => `**${r.id} ${r.label}: ${r.verdict}.** ${r.reason}\nFix: ${r.fix}`).join('\n\n')
// An incomplete definition is not false: whether to spend space on it is the author's decision.
return { passed: rows.every(r => r.verdict === 'match' || r.verdict === 'incomplete'), count, rows, report }
