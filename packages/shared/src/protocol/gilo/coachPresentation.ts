/** Shared Web/mobile/app Gilo presentation contract. Treat all transport data as untrusted display data. */
export interface DisplayMetric {
  label: string
  value: number
  unit: string
}

export interface DisplayRow {
  label: string
  metrics: DisplayMetric[]
}

export interface ResponseBlock {
  type: string
  id: string
  title: string
  evidence_ref: string
  source_kind: string
  source_label: string
  range_start?: string | null
  range_end?: string | null
  rows: DisplayRow[]
  detail?: string | null
}

export interface TermAnnotation {
  term_id: string
  name_zh: string
  name_en: string
  aliases: string[]
  category: string
  definition: string
  applicability: string
  common_misconceptions: string
  source_ids: string[]
  version: string
  status: string
}

export interface SuggestedQuestion {
  id: string
  question: string
}

export interface FollowUpRef {
  message_id: string
  question_id: string
}

export interface PresentationAction {
  type: 'open_adaptive_proposal'
  proposal_id: number
}

export interface CoachPresentation {
  schema_version: string
  blocks: ResponseBlock[]
  term_annotations: TermAnnotation[]
  suggested_questions: SuggestedQuestion[]
  actions: PresentationAction[]
}

export interface TermPart {
  text: string
  term?: TermAnnotation
}

const kinds = [
  'metric_card',
  'metric_comparison',
  'training_volume_chart',
  'training_splits',
  'evidence_card',
  'knowledge_citation',
  'training_proposal',
  'warning_card',
]
const units = ['km', 'm', 's', 's/km', 'bpm', 'count', '%', 'spm']

export function visibleBlocks(p?: CoachPresentation | null): ResponseBlock[] {
  if (p?.schema_version !== '1.0' || !Array.isArray(p.blocks)) return []
  const seen = new Set<string>()
  return p.blocks
    .filter(
      (b) =>
        b &&
        kinds.includes(b.type) &&
        typeof b.id === 'string' &&
        typeof b.title === 'string' &&
        typeof b.evidence_ref === 'string' &&
        typeof b.source_label === 'string' &&
        Array.isArray(b.rows) &&
        b.rows.length <= 50 &&
        b.rows.every(
          (r) =>
            r &&
            typeof r.label === 'string' &&
            Array.isArray(r.metrics) &&
            r.metrics.length <= 8 &&
            r.metrics.every(
              (m) =>
                m &&
                typeof m.label === 'string' &&
                typeof m.value === 'number' &&
                Number.isFinite(m.value) &&
                m.value >= 0 &&
                units.includes(m.unit),
            ),
        ),
    )
    .filter((b) => {
      if (seen.has(b.id)) return false
      seen.add(b.id)
      return true
    })
}

export function visibleTerms(p?: CoachPresentation | null): TermAnnotation[] {
  return p?.schema_version === '1.0' && Array.isArray(p.term_annotations)
    ? p.term_annotations.filter(
        (t) =>
          t &&
          t.status === 'active' &&
          typeof t.term_id === 'string' &&
          typeof t.name_zh === 'string' &&
          typeof t.name_en === 'string' &&
          typeof t.version === 'string' &&
          Array.isArray(t.source_ids) &&
          t.source_ids.every((s) => typeof s === 'string') &&
          typeof t.definition === 'string' &&
          typeof t.applicability === 'string' &&
          typeof t.common_misconceptions === 'string' &&
          Array.isArray(t.aliases) &&
          t.aliases.every((a) => typeof a === 'string'),
      )
    : []
}

export function visibleActions(p?: CoachPresentation | null): PresentationAction[] {
  return p?.schema_version === '1.0' && Array.isArray(p.actions)
    ? p.actions
        .filter(
          (a) =>
            a &&
            a.type === 'open_adaptive_proposal' &&
            Number.isSafeInteger(a.proposal_id) &&
            a.proposal_id > 0,
        )
        .slice(0, 1)
    : []
}

export function visibleQuestions(p?: CoachPresentation | null): SuggestedQuestion[] {
  return p?.schema_version === '1.0' && Array.isArray(p.suggested_questions)
    ? p.suggested_questions
        .filter(
          (q) =>
            q &&
            typeof q.id === 'string' &&
            typeof q.question === 'string' &&
            q.question.length > 0 &&
            q.question.length <= 300,
        )
        .slice(0, 3)
    : []
}

function plainParts(text: string, terms: TermAnnotation[]): TermPart[] {
  const candidates: Array<{ alias: string; term: TermAnnotation }> = []
  for (const term of terms) {
    for (const alias of term.aliases) {
      if (alias.length > 1) candidates.push({ alias, term })
    }
  }
  candidates.sort((a, b) => b.alias.length - a.alias.length)
  const parts: TermPart[] = []
  let i = 0
  let plain = ''
  const ascii = (s: string) => /^[A-Za-z0-9_]$/.test(s)
  while (i < text.length) {
    const hit = candidates.find((c) => {
      if (text.slice(i, i + c.alias.length).toLowerCase() !== c.alias.toLowerCase()) return false
      if (ascii(c.alias[0]) && i > 0 && ascii(text[i - 1])) return false
      if (ascii(c.alias[c.alias.length - 1]) && ascii(text[i + c.alias.length] || '')) return false
      return true
    })
    if (!hit) {
      plain += text[i++]
      continue
    }
    if (plain) {
      parts.push({ text: plain })
      plain = ''
    }
    parts.push({ text: text.slice(i, i + hit.alias.length), term: hit.term })
    i += hit.alias.length
  }
  if (plain) parts.push({ text: plain })
  return parts
}

export function termParts(text: string, terms: TermAnnotation[]): TermPart[] {
  if (!terms.length) return [{ text }]
  // Never interpret links or code as interactive term text.
  const protectedText =
    /```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*(?:`|$)|!?\[[^\]\n]*\]\([^\n)]*\)|https?:\/\/[^\s]+/g
  const result: TermPart[] = []
  let cursor = 0
  for (const m of text.matchAll(protectedText)) {
    const at = m.index ?? 0
    if (at > cursor) result.push(...plainParts(text.slice(cursor, at), terms))
    result.push({ text: m[0] })
    cursor = at + m[0].length
  }
  if (cursor < text.length) result.push(...plainParts(text.slice(cursor), terms))
  return result
}

export function displayMetric(m: DisplayMetric): string {
  if (m.unit === 's/km') {
    const value = Math.round(m.value)
    return Math.floor(value / 60) + ':' + String(value % 60).padStart(2, '0') + ' /km'
  }
  return String(m.value) + (m.unit === 'count' ? '' : ' ' + m.unit)
}
