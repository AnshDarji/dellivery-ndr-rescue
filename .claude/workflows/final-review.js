export const meta = {
  name: 'final-review',
  description: 'Three independent reviewers check the finished project before submission',
  whenToUse: 'Once, on 26 December before submitting, and only after the user agrees to the token cost. args: { url: live link }',
  phases: [{ title: 'Review' }],
}

const url = (args && args.url) || 'not deployed'
const REPORT = {
  type: 'object',
  properties: {
    findings: { type: 'array', maxItems: 8, items: { type: 'object', properties: {
      title: { type: 'string' }, severity: { type: 'string', enum: ['critical', 'high', 'medium'] },
      reproduce: { type: 'string' }, fix: { type: 'string' },
    }, required: ['title', 'severity', 'reproduce', 'fix'] } },
    summary: { type: 'string' },
  },
  required: ['findings', 'summary'],
}
const REVIEWERS = ['safety-reviewer', 'language-reviewer', 'hackathon-judge']

phase('Review')
const reports = await parallel(REVIEWERS.map(agentType => () =>
  agent(`Final review before submission. Live link: ${url}. Report at most 8 findings, worst first.`,
    { label: agentType, agentType, schema: REPORT }).then(r => r && { reviewer: agentType, ...r })))
const done = reports.filter(Boolean)
// The main session reproduces each finding before fixing it; a verifier agent would double the cost.
return { reports: done, missing: REVIEWERS.filter(r => !done.some(d => d.reviewer === r)) }
