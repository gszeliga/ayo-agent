// @vitest-environment happy-dom
// @vitest-environment-options {"url": "http://api.test/"}
// happy-dom, as in UploadDialog.test.tsx: jsdom cannot send a file through fetch (its typed
// arrays come from another realm). The page shares the mocked API's origin: no preflights.

import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'

import type { components } from '@/api/schema'
import { downloadFile } from '@/lib/download'
import { FICHA_MD, makeCard } from '@/test/fixtures/cards'
import { makeDocument } from '@/test/fixtures/documents'
import { API, renderApp } from '@/test/render'
import { server } from '@/test/server'

// Only the browser save is faked; the file name and type helpers stay real.
vi.mock('@/lib/download', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/download')>()),
  downloadFile: vi.fn(),
}))

beforeEach(() => {
  vi.mocked(downloadFile).mockClear()
})

type DocumentCard = components['schemas']['DocumentCard']

const TEMPLATE = '## Ficha de documento para la base de conocimiento del copiloto\n\n[…]\n'

const errorBody = (status: number, type: string, msg: string) =>
  HttpResponse.json({ detail: [{ type, loc: ['body', 'file'], msg }] }, { status })

/** One document and its card endpoints; `card` null: it has none. Records the writes. */
function serve(
  card: DocumentCard | null,
  overrides: { put?: () => Response; remove?: () => Response; template?: () => Response } = {},
) {
  const doc = makeDocument({ title: 'PRO-014 Control de sellado', has_card: card !== null })
  let stored = card === null ? null : { ...card, doc_id: doc.doc_id }
  const calls = { puts: [] as File[], removes: 0, documentReads: 0 }
  const base = `${API}/admin/documents/${doc.doc_id}`
  server.use(
    http.get(base, () => {
      calls.documentReads += 1
      return HttpResponse.json({ ...doc, has_card: stored !== null })
    }),
    http.get(`${base}/card`, () =>
      stored
        ? HttpResponse.json(stored)
        : errorBody(404, 'card_not_found', 'the document has no card'),
    ),
    http.put(`${base}/card`, async ({ request }) => {
      const file = (await request.formData()).get('file') as File
      calls.puts.push(file)
      if (overrides.put) return overrides.put()
      const created = stored === null
      stored = makeCard(doc.doc_id, { source_key: file.name })
      return HttpResponse.json(stored, { status: created ? 201 : 200 })
    }),
    http.delete(`${base}/card`, () => {
      calls.removes += 1
      if (overrides.remove) return overrides.remove()
      stored = null
      return new HttpResponse(null, { status: 204 })
    }),
    http.get(`${API}/admin/cards/template`, () =>
      overrides.template
        ? overrides.template()
        : new HttpResponse(TEMPLATE, { headers: { 'Content-Type': 'text/markdown' } }),
    ),
  )
  return { doc, calls }
}

const location = () => screen.getByTestId('location').textContent
const fichaFile = (name = 'Ficha - PRO-014.md') =>
  new File([FICHA_MD], name, { type: 'text/markdown' })

test('the card shows its fields by the template sections, with the gaps', async () => {
  const { doc } = serve(
    makeCard('upload-000000000000', {
      fields: { unfilled: ['author', 'review_date'], author: null },
    }),
  )
  renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })

  expect(await screen.findByRole('heading', { name: '1. Basic data' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Card' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('heading', { name: '7. Review' })).toBeInTheDocument()
  expect(screen.getByText('Sellado de bolsas en envasado')).toBeInTheDocument()
  for (const tag of ['sellado', 'envasado', 'mordaza']) {
    expect(screen.getByText(tag)).toBeInTheDocument()
  }
  expect(screen.getByText('Mordaza')).toBeInTheDocument()
  expect(screen.getByText('Comprobación')).toBeInTheDocument()
  expect(
    screen.getByText('2 fields are not filled in yet: Author / organization, Review date'),
  ).toBeInTheDocument()
  expect(screen.getAllByText('not filled in')).toHaveLength(2)
  expect(screen.getByText(/From Ficha - PRO-014\.md · updated .* · parser v1/)).toBeInTheDocument()
})

test('the ficha view renders the stored Markdown and is kept in the URL', async () => {
  const { doc } = serve(makeCard('upload-000000000000'))
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await screen.findByRole('heading', { name: '1. Basic data' })

  await user.click(screen.getByRole('button', { name: 'Ficha' }))

  expect(location()).toBe(`/documents/${doc.doc_id}?tab=card&cardview=ficha`)
  expect(
    await screen.findByRole('heading', {
      name: 'Ficha de documento para la base de conocimiento del copiloto',
    }),
  ).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: '1. Basic data' })).not.toBeInTheDocument()
})

test('download saves the stored ficha under its own name', async () => {
  const { doc } = serve(makeCard('upload-000000000000'))
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await screen.findByRole('heading', { name: '1. Basic data' })

  await user.click(screen.getByRole('button', { name: 'Download' }))

  expect(downloadFile).toHaveBeenCalledWith(
    'Ficha - PRO-014.md',
    FICHA_MD,
    'text/markdown;charset=utf-8',
  )
})

test('without a card: upload a ficha, then the card shows and the document knows', async () => {
  const { doc, calls } = serve(null)
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })

  expect(await screen.findByRole('heading', { name: 'No card yet' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Upload ficha' }))
  const dialog = await screen.findByRole('dialog', { name: 'Upload ficha' })
  await user.upload(within(dialog).getByLabelText('Markdown file'), fichaFile())
  await user.click(within(dialog).getByRole('button', { name: 'Upload' }))

  expect(await screen.findByText('Card stored for PRO-014 Control de sellado')).toBeInTheDocument()
  expect(calls.puts.map((file) => file.name)).toEqual(['Ficha - PRO-014.md'])
  expect(await screen.findByRole('heading', { name: '1. Basic data' })).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('replace says so, and a ficha off the template shows the API message', async () => {
  let refuse = true
  const { doc, calls } = serve(makeCard('upload-000000000000'), {
    put: () =>
      refuse
        ? errorBody(422, 'invalid_card', "missing section '7. Revisión'")
        : HttpResponse.json(makeCard('upload-000000000000'), { status: 200 }),
  })
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await screen.findByRole('heading', { name: '1. Basic data' })

  await user.click(screen.getByRole('button', { name: 'Replace ficha' }))
  const dialog = await screen.findByRole('dialog', { name: 'Replace the card' })
  await user.upload(within(dialog).getByLabelText('Markdown file'), fichaFile())
  await user.click(within(dialog).getByRole('button', { name: 'Replace ficha' }))

  expect(await within(dialog).findByText("missing section '7. Revisión'")).toBeInTheDocument()
  expect(dialog).toBeInTheDocument()

  refuse = false
  await user.click(within(dialog).getByRole('button', { name: 'Replace ficha' }))
  expect(
    await screen.findByText('Card replaced for PRO-014 Control de sellado'),
  ).toBeInTheDocument()
  expect(calls.puts).toHaveLength(2)
})

test('a file that is not Markdown is refused before sending', async () => {
  const { doc, calls } = serve(null)
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await user.click(await screen.findByRole('button', { name: 'Upload ficha' }))
  const dialog = await screen.findByRole('dialog', { name: 'Upload ficha' })

  await user.click(within(dialog).getByRole('button', { name: 'Upload' }))
  expect(await within(dialog).findByText('Choose a Markdown file.')).toBeInTheDocument()
  // Typed text/markdown, so the picker's `accept` lets it through: the name is checked too.
  await user.upload(within(dialog).getByLabelText('Markdown file'), fichaFile('Ficha.docx'))
  await user.click(within(dialog).getByRole('button', { name: 'Upload' }))

  expect(await within(dialog).findByText('Choose a Markdown file (.md).')).toBeInTheDocument()
  expect(calls.puts).toEqual([])
})

test('remove asks first, then shows the empty card', async () => {
  const { doc, calls } = serve(makeCard('upload-000000000000'))
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await screen.findByRole('heading', { name: '1. Basic data' })

  await user.click(screen.getByRole('button', { name: 'Remove' }))
  const confirm = await screen.findByRole('alertdialog', {
    name: 'Remove the card of PRO-014 Control de sellado?',
  })
  expect(calls.removes).toBe(0)
  await user.click(within(confirm).getByRole('button', { name: 'Remove' }))

  expect(
    await screen.findByText('Card removed from PRO-014 Control de sellado'),
  ).toBeInTheDocument()
  expect(await screen.findByRole('heading', { name: 'No card yet' })).toBeInTheDocument()
  expect(calls.removes).toBe(1)
})

test('a card removed meanwhile counts as removed', async () => {
  const { doc } = serve(makeCard('upload-000000000000'), {
    remove: () => errorBody(404, 'card_not_found', 'the document has no card'),
  })
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })
  await screen.findByRole('heading', { name: '1. Basic data' })

  await user.click(screen.getByRole('button', { name: 'Remove' }))
  await user.click(
    within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Remove' }),
  )

  expect(
    await screen.findByText('The card of PRO-014 Control de sellado was already removed'),
  ).toBeInTheDocument()
  expect(await screen.findByRole('heading', { name: 'No card yet' })).toBeInTheDocument()
})

test('the template downloads as Markdown; a failure is a toast', async () => {
  let fail = false
  const { doc } = serve(null, {
    template: () =>
      fail
        ? HttpResponse.json(
            { detail: [{ type: 'invalid_api_key', loc: ['header'], msg: 'no' }] },
            { status: 500 },
          )
        : new HttpResponse(TEMPLATE, { headers: { 'Content-Type': 'text/markdown' } }),
  })
  const { user } = renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })

  await user.click(await screen.findByRole('button', { name: 'Download template' }))
  await waitFor(() => {
    expect(downloadFile).toHaveBeenCalledWith(
      'Plantilla_Ficha_Documento.md',
      TEMPLATE,
      'text/markdown;charset=utf-8',
    )
  })

  fail = true
  await user.click(screen.getByRole('button', { name: 'Download template' }))
  expect(await screen.findByText(/The template could not be downloaded/)).toBeInTheDocument()
})

test('a document deleted meanwhile shows as not found', async () => {
  const doc = makeDocument()
  server.use(
    http.get(`${API}/admin/documents/${doc.doc_id}`, () => HttpResponse.json(doc)),
    http.get(`${API}/admin/documents/${doc.doc_id}/card`, () =>
      errorBody(404, 'document_not_found', 'document not found'),
    ),
  )
  renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true })

  expect(
    await screen.findByRole('heading', { name: 'This document no longer exists' }),
  ).toBeInTheDocument()
})

describe('in Spanish', () => {
  test('the labels are the template’s', async () => {
    const { doc } = serve(makeCard('upload-000000000000'))
    renderApp(`/documents/${doc.doc_id}?tab=card`, { connected: true, language: 'es' })

    expect(await screen.findByRole('heading', { name: '1. Datos básicos' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Ficha' })).toBeInTheDocument()
    expect(screen.getByText('Título del documento')).toBeInTheDocument()
    expect(
      screen.getByText('¿En qué situaciones debe recuperar este documento?'),
    ).toBeInTheDocument()
  })
})
