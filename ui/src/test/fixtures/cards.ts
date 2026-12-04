import type { components } from '@/api/schema'

type DocumentCard = components['schemas']['DocumentCard']

/** An invented ficha, as the API returns it once read into fields. */
export const FICHA_MD = `## Ficha de documento para la base de conocimiento del copiloto

### 1. Datos básicos

| Campo | Contenido |
|---|---|
| Título del documento | PRO-014 Control de sellado |
`

/** A card like the API returns it; `fields` overrides merge into the defaults. */
export function makeCard(
  docId: string,
  {
    fields = {},
    ...overrides
  }: Partial<Omit<DocumentCard, 'fields'>> & {
    fields?: Partial<DocumentCard['fields']>
  } = {},
): DocumentCard {
  return {
    doc_id: docId,
    source_key: 'Ficha - PRO-014.md',
    parser_version: '1',
    content_sha256: 'd'.repeat(64),
    markdown: FICHA_MD,
    created_at: '2026-12-04T09:30:00Z',
    updated_at: '2026-12-04T09:30:00Z',
    ...overrides,
    fields: {
      title: 'PRO-014 Control de sellado',
      author: 'AYO Consulting',
      topic: 'Sellado de bolsas en envasado',
      tags: ['sellado', 'envasado', 'mordaza'],
      summary: 'Cómo comprobar el sellado de las bolsas en cada turno.',
      structure: ['Preparación', 'Comprobación', 'Registro'],
      key_ideas: ['Comprobar la presión antes de cada turno.'],
      vocabulary: [{ term: 'Mordaza', definition: 'Pieza que sella la bolsa por calor.' }],
      importance: ['Evita fugas en el cliente.'],
      retrieve_when: 'El usuario habla de bolsas mal selladas.',
      unfilled: [],
      ...fields,
    },
  }
}
