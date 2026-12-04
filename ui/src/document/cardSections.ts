import type { components } from '@/api/schema'

export type DocumentCard = components['schemas']['DocumentCard']
export type CardFields = components['schemas']['CardFields']
/** A field the card shows: every one but `unfilled`, which lists the others. */
export type CardField = Exclude<keyof CardFields, 'unfilled'>

/** The template's sections; labels in the `card` catalog (`sections.*`). */
export type SectionId =
  'basic' | 'classification' | 'contents' | 'importance' | 'usage' | 'limits' | 'review'

/**
 * The fields by the template's sections, in its order (`cards/template.py` on the server:
 * section 3's prose is `summary`, its parts `structure`, `key_ideas` and `vocabulary`;
 * section 4 is `importance`). Two people's names are not kept, so they are not here.
 */
export const CARD_SECTIONS: readonly { id: SectionId; fields: readonly CardField[] }[] = [
  {
    id: 'basic',
    fields: [
      'title',
      'author',
      'source_year',
      'doc_type',
      'language',
      'source_file',
      'card_date',
      'card_version',
    ],
  },
  { id: 'classification', fields: ['topic', 'tags', 'phase', 'level', 'context'] },
  { id: 'contents', fields: ['summary', 'structure', 'key_ideas', 'vocabulary'] },
  { id: 'importance', fields: ['importance'] },
  {
    id: 'usage',
    fields: ['retrieve_when', 'apply_how', 'guide_questions', 'typical_errors', 'related'],
  },
  {
    id: 'limits',
    fields: [
      'illustrative',
      'not_covered',
      'outdated',
      'conversion_issues',
      'restrictions',
      'confidential',
    ],
  },
  { id: 'review', fields: ['review_date', 'chatbot_test', 'observations'] },
]

/**
 * Every field once: `tsc` fails here when the API adds or drops one, and
 * `cardSections.test.ts` checks `CARD_SECTIONS` holds exactly these.
 */
export const ALL_CARD_FIELDS: Record<CardField, true> = {
  title: true,
  author: true,
  source_year: true,
  doc_type: true,
  language: true,
  source_file: true,
  card_date: true,
  card_version: true,
  topic: true,
  tags: true,
  phase: true,
  level: true,
  context: true,
  summary: true,
  structure: true,
  key_ideas: true,
  vocabulary: true,
  importance: true,
  retrieve_when: true,
  apply_how: true,
  guide_questions: true,
  typical_errors: true,
  related: true,
  illustrative: true,
  not_covered: true,
  outdated: true,
  conversion_issues: true,
  restrictions: true,
  confidential: true,
  review_date: true,
  chatbot_test: true,
  observations: true,
}

/** The `unfilled` names the UI knows, in the template's order (an unknown one is dropped). */
export function unfilledFields(card: DocumentCard): CardField[] {
  const unfilled = new Set(card.fields.unfilled ?? [])
  return CARD_SECTIONS.flatMap((section) => section.fields).filter((field) => unfilled.has(field))
}
