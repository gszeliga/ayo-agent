import type { paths } from '@/api/schema'

type ListQuery = NonNullable<paths['/admin/documents']['get']['parameters']['query']>
export type DocumentSort = NonNullable<ListQuery['sort']>
export type StatusFilter = NonNullable<ListQuery['status']>

/** The status filter's options, "all" being no filter; labels in the `documents` catalog. */
export const STATUS_OPTIONS: readonly StatusFilter[] = ['indexed', 'outdated']

/** With or without a card (`?card=`, the API's `has_card`); "all" is no filter. */
export type CardFilter = 'with' | 'without'
export const CARD_OPTIONS: readonly CardFilter[] = ['with', 'without']

/** The prototype's sort options, in its order; labels in the `documents` catalog. */
export const SORT_OPTIONS: readonly DocumentSort[] = [
  '-updated_at',
  'updated_at',
  '-created_at',
  'created_at',
  'title',
  '-title',
  '-chunk_count',
  'chunk_count',
]

export const PAGE_SIZE = 25
// The API's own limits (docs/openapi.json; listParams.test.ts checks they still match), so a
// hand-edited URL never turns into a 422.
export const TENANT_PATTERN = /^[a-z0-9][a-z0-9-]{1,62}$/
export const Q_MAX_LENGTH = 200

export interface ListParams {
  tenant: string | null
  q: string
  status: StatusFilter | null
  card: CardFilter | null
  sort: DocumentSort
  /** 1-based. */
  page: number
}

export const DEFAULT_PARAMS: ListParams = {
  tenant: null,
  q: '',
  status: null,
  card: null,
  sort: '-updated_at',
  page: 1,
}

function isStatus(value: string): value is StatusFilter {
  return (STATUS_OPTIONS as readonly string[]).includes(value)
}

function isCardFilter(value: string): value is CardFilter {
  return (CARD_OPTIONS as readonly string[]).includes(value)
}

function isSort(value: string): value is DocumentSort {
  return (SORT_OPTIONS as readonly string[]).includes(value)
}

/** The list's state from the URL; invalid values fall back to their defaults. */
export function parseListParams(search: URLSearchParams): ListParams {
  const tenant = search.get('tenant')
  const q = search.get('q')?.trim() ?? ''
  const status = search.get('status') ?? ''
  const card = search.get('card') ?? ''
  const sort = search.get('sort') ?? ''
  const page = search.get('page') ?? ''
  return {
    tenant: tenant !== null && TENANT_PATTERN.test(tenant) ? tenant : null,
    q: q.length <= Q_MAX_LENGTH ? q : '',
    status: isStatus(status) ? status : DEFAULT_PARAMS.status,
    card: isCardFilter(card) ? card : DEFAULT_PARAMS.card,
    sort: isSort(sort) ? sort : DEFAULT_PARAMS.sort,
    page: /^[1-9][0-9]{0,6}$/.test(page) ? Number(page) : DEFAULT_PARAMS.page,
  }
}

/** The URL for a state: defaults left out, keys in a fixed order. */
export function toSearchParams(params: ListParams): URLSearchParams {
  const search = new URLSearchParams()
  if (params.tenant !== null) search.set('tenant', params.tenant)
  if (params.q) search.set('q', params.q)
  if (params.status !== null) search.set('status', params.status)
  if (params.card !== null) search.set('card', params.card)
  if (params.sort !== DEFAULT_PARAMS.sort) search.set('sort', params.sort)
  if (params.page !== DEFAULT_PARAMS.page) search.set('page', String(params.page))
  return search
}

export function hasFilters(params: ListParams): boolean {
  return params.tenant !== null || params.q !== '' || params.status !== null || params.card !== null
}

/** No tenant, search, status or card: what "Clear filters" goes back to (sort and page aside). */
export const NO_FILTERS = {
  tenant: DEFAULT_PARAMS.tenant,
  q: DEFAULT_PARAMS.q,
  status: DEFAULT_PARAMS.status,
  card: DEFAULT_PARAMS.card,
} satisfies Partial<ListParams>

/** The API query for a state. */
export function toQuery(params: ListParams) {
  return {
    ...(params.tenant === null ? {} : { tenant: params.tenant }),
    ...(params.q ? { q: params.q } : {}),
    ...(params.status === null ? {} : { status: params.status }),
    ...(params.card === null ? {} : { has_card: params.card === 'with' }),
    sort: params.sort,
    limit: PAGE_SIZE,
    offset: (params.page - 1) * PAGE_SIZE,
  }
}

/** The last page that has documents; 1 when there are none. */
export function lastPage(total: number): number {
  return Math.max(1, Math.ceil(total / PAGE_SIZE))
}
