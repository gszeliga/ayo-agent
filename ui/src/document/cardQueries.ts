import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { unwrap } from '@/api/client'
import { ApiError } from '@/api/errors'
import type { components } from '@/api/schema'
import { useApiClient } from '@/connection/context'
import { downloadFile, MARKDOWN_TYPE } from '@/lib/download'

import type { DocumentCard } from './cardSections'

type Document = components['schemas']['Document']

const path = (docId: string) => ({ params: { path: { doc_id: docId } } })

/** Under the document's key: a reprocess or a delete of the document refreshes it too. */
export const cardKey = (docId: string) => ['document', docId, 'card'] as const

/** Named as the API names it (`Content-Disposition`), so it is the same file either way. */
export const TEMPLATE_FILE_NAME = 'Plantilla_Ficha_Documento.md'

/** The API's "this document has no card" (a 404 that is not the document's). */
function isNoCard(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404 && error.type === 'card_not_found'
}

/** The document's card; null when it has none. A missing document stays an error (404). */
export function useCard(docId: string) {
  const client = useApiClient()
  return useQuery<DocumentCard | null>({
    queryKey: cardKey(docId),
    queryFn: async ({ signal }) => {
      try {
        return await unwrap(
          client.GET('/admin/documents/{doc_id}/card', { ...path(docId), signal }),
        )
      } catch (error) {
        if (isNoCard(error)) return null
        throw error
      }
    },
  })
}

/** What a card change makes stale: the document's `has_card` and the lists that show it. */
function refreshAfterCardChange(queryClient: QueryClient, docId: string, hasCard: boolean) {
  queryClient.setQueryData<Document>(['document', docId], (doc) =>
    doc ? { ...doc, has_card: hasCard } : doc,
  )
  return queryClient.invalidateQueries({ queryKey: ['documents'] })
}

/** `PUT /admin/documents/{doc_id}/card`: stores the ficha (multipart). */
export function usePutCard(docId: string) {
  const client = useApiClient()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (file: File) => {
      const response = await client.PUT('/admin/documents/{doc_id}/card', {
        ...path(docId),
        // The schema types the file as a string; the serializer sends the File itself.
        body: { file: file as unknown as string },
        bodySerializer: () => {
          const form = new FormData()
          form.append('file', file, file.name)
          return form
        },
      })
      const card = await unwrap(Promise.resolve(response))
      return { card, created: response.response.status === 201 }
    },
    onSuccess: async ({ card }) => {
      queryClient.setQueryData<DocumentCard | null>(cardKey(docId), card)
      await refreshAfterCardChange(queryClient, docId, true)
    },
  })
}

/** `DELETE /admin/documents/{doc_id}/card`: the document stays. A card already removed
 * (meanwhile, elsewhere) is the end wanted too: `alreadyGone`. */
export function useRemoveCard(docId: string) {
  const client = useApiClient()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      try {
        await unwrap(client.DELETE('/admin/documents/{doc_id}/card', path(docId)))
        return { alreadyGone: false }
      } catch (error) {
        if (isNoCard(error)) return { alreadyGone: true }
        throw error
      }
    },
    onSuccess: async () => {
      queryClient.setQueryData<DocumentCard | null>(cardKey(docId), null)
      await refreshAfterCardChange(queryClient, docId, false)
    },
  })
}

/** Fetches the blank template and saves it (nothing is cached: it is a download). */
export function useDownloadTemplate() {
  const client = useApiClient()
  return useMutation({
    mutationFn: async () => {
      const template = await unwrap(client.GET('/admin/cards/template', { parseAs: 'text' }))
      downloadFile(TEMPLATE_FILE_NAME, template, MARKDOWN_TYPE)
    },
  })
}
