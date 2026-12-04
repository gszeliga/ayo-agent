import { AlertTriangle, Download, FileDown, FileUp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { describeError } from '@/api/errors'
import { LoadError } from '@/components/LoadError'
import { EmptyState } from '@/components/StateMessage'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useConnection } from '@/connection/context'
import { useLanguage } from '@/layout/languageContext'
import { downloadFile, MARKDOWN_TYPE, markdownFileName } from '@/lib/download'
import { formatUtc, relativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'

import { CardUploadDialog } from './CardUploadDialog'
import { useCard, useDownloadTemplate } from './cardQueries'
import {
  CARD_SECTIONS,
  unfilledFields,
  type CardField,
  type CardFields,
  type DocumentCard,
} from './cardSections'
import { isNotFound } from './errors'
import { LazyMarkdown } from './LazyMarkdown'
import type { CardView } from './params'
import { RemoveCardDialog } from './RemoveCardDialog'

const VIEWS: readonly CardView[] = ['fields', 'ficha']

export function CardTab({
  docId,
  name,
  onGone,
  view,
  onView,
}: {
  docId: string
  /** The document's title (or file name), for the dialogs and toasts. */
  name: string
  /** The document was deleted meanwhile (a 404 that is not "no card"). */
  onGone: () => void
  view: CardView
  onView: (view: CardView) => void
}) {
  const { t } = useTranslation('card')
  const card = useCard(docId)
  const [uploading, setUploading] = useState(false)
  const gone = isNotFound(card.error)
  useEffect(() => {
    if (gone) onGone()
  }, [gone, onGone])

  const dialog = (
    <CardUploadDialog
      docId={docId}
      name={name}
      replacing={Boolean(card.data)}
      open={uploading}
      onOpenChange={setUploading}
      onGone={onGone}
    />
  )
  const upload = () => {
    setUploading(true)
  }

  if (card.isError) {
    return <LoadError error={card.error} onRetry={() => void card.refetch()} />
  }
  if (card.data === undefined) {
    return (
      <div aria-busy="true" aria-label={t('loading')} className="space-y-2">
        <Skeleton className="h-5 w-1/2" />
        <Skeleton className="h-3 w-full" />
        <Skeleton className="h-3 w-5/6" />
      </div>
    )
  }
  if (card.data === null) {
    return (
      <>
        <EmptyState
          title={t('empty.title')}
          description={
            <>
              {t('empty.description')}
              <span className="mt-1.5 block text-[13px]">{t('upload.word')}</span>
            </>
          }
          action={
            <>
              <Button onClick={upload}>
                <FileUp aria-hidden="true" />
                {t('empty.upload')}
              </Button>
              <TemplateButton />
            </>
          }
        />
        {dialog}
      </>
    )
  }
  return (
    <>
      <CardDetail
        card={card.data}
        docId={docId}
        name={name}
        view={view}
        onView={onView}
        onReplace={upload}
        onGone={onGone}
      />
      {dialog}
    </>
  )
}

function CardDetail({
  card,
  docId,
  name,
  view,
  onView,
  onReplace,
  onGone,
}: {
  card: DocumentCard
  docId: string
  name: string
  view: CardView
  onView: (view: CardView) => void
  onReplace: () => void
  onGone: () => void
}) {
  const { t } = useTranslation('card')
  const { language } = useLanguage()
  const unfilled = unfilledFields(card)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardViewToggle view={view} onView={onView} />
        <div className="flex flex-wrap items-center gap-1">
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              // The ficha's own name: storing the file again (Replace) replaces this card.
              downloadFile(markdownFileName(card.source_key), card.markdown, MARKDOWN_TYPE)
            }}
          >
            <Download aria-hidden="true" />
            {t('download')}
          </Button>
          <Button variant="outline" size="sm" onClick={onReplace}>
            <FileUp aria-hidden="true" />
            {t('replace')}
          </Button>
          <TemplateButton size="sm" />
          <RemoveCardDialog docId={docId} name={name} onGone={onGone} />
        </div>
      </div>
      <p className="text-muted-foreground text-[13px]">
        <span title={formatUtc(card.updated_at)}>
          {t('meta', {
            file: card.source_key,
            when: relativeTime(card.updated_at, language),
            version: card.parser_version,
          })}
        </span>
      </p>
      {unfilled.length > 0 && (
        <Alert role="note" className="bg-warning-muted text-warning border-transparent">
          <AlertTriangle aria-hidden="true" />
          <AlertDescription className="text-warning">
            {t('unfilled', {
              count: unfilled.length,
              fields: unfilled.map((field) => t(`fields.${field}`)).join(', '),
            })}
          </AlertDescription>
        </Alert>
      )}
      {view === 'ficha' ? (
        <LazyMarkdown source={card.markdown} />
      ) : (
        <FieldsView fields={card.fields} unfilled={new Set(unfilled)} />
      )}
    </div>
  )
}

function FieldsView({ fields, unfilled }: { fields: CardFields; unfilled: Set<CardField> }) {
  const { t } = useTranslation('card')
  return (
    <div aria-label={t('sectionsLabel')} role="group" className="space-y-5">
      {CARD_SECTIONS.map((section) => (
        <section key={section.id} className="space-y-2">
          <h2 className="text-sm font-semibold">{t(`sections.${section.id}`)}</h2>
          <dl className="grid gap-x-4 gap-y-2 rounded-lg border px-4 py-3 text-[13.5px] sm:grid-cols-[minmax(10rem,16rem)_1fr]">
            {section.fields.map((field) => (
              <div key={field} className="contents">
                <dt className="text-muted-foreground">{t(`fields.${field}`)}</dt>
                <dd className="min-w-0 break-words">
                  <FieldValue fields={fields} field={field} unfilled={unfilled.has(field)} />
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  )
}

function FieldValue({
  fields,
  field,
  unfilled,
}: {
  fields: CardFields
  field: CardField
  unfilled: boolean
}) {
  const { t } = useTranslation('card')
  if (unfilled) {
    return (
      <span className="bg-warning-muted text-warning rounded-sm px-1.5 py-0.5 text-xs font-medium">
        {t('notFilled')}
      </span>
    )
  }
  const none = <span className="text-muted-foreground">{t('none')}</span>
  if (field === 'vocabulary') {
    const terms = fields.vocabulary ?? []
    if (terms.length === 0) return none
    return (
      <ul className="space-y-1">
        {terms.map((term, index) => (
          <li key={`${String(index)}-${term.term}`}>
            <span className="font-medium">{term.term}</span>
            {term.definition && <span className="text-muted-foreground">: {term.definition}</span>}
          </li>
        ))}
      </ul>
    )
  }
  const value = fields[field]
  if (Array.isArray(value)) {
    if (value.length === 0) return none
    if (field === 'tags') {
      return (
        <span className="flex flex-wrap gap-1">
          {value.map((tag) => (
            <span
              key={tag}
              className="bg-secondary text-muted-foreground rounded-sm px-2 py-0.5 text-xs font-medium"
            >
              {tag}
            </span>
          ))}
        </span>
      )
    }
    return (
      <ul className="list-disc space-y-1 pl-5">
        {value.map((item, index) => (
          <li key={`${String(index)}-${item}`}>{item}</li>
        ))}
      </ul>
    )
  }
  return value ? <span className="whitespace-pre-wrap">{value}</span> : none
}

function CardViewToggle({ view, onView }: { view: CardView; onView: (view: CardView) => void }) {
  const { t } = useTranslation('card')
  return (
    <div
      role="group"
      aria-label={t('viewLabel')}
      className="bg-secondary inline-flex rounded-md p-0.5"
    >
      {VIEWS.map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={view === option}
          // The same look as ViewToggle (Content and Chunks).
          className={cn(
            'text-muted-foreground min-h-7 rounded-sm px-2.5 text-[13px] font-medium',
            view === option && 'bg-card text-foreground shadow-xs',
          )}
          onClick={() => {
            onView(option)
          }}
        >
          {t(`view.${option}`)}
        </button>
      ))}
    </div>
  )
}

/** Downloads the blank template; a failure is a toast (nothing else on the page changes). */
function TemplateButton({ size }: { size?: 'sm' }) {
  const { t } = useTranslation('card')
  const { language } = useLanguage()
  const baseUrl = useConnection().connection?.baseUrl ?? ''
  const template = useDownloadTemplate()
  return (
    <Button
      variant="outline"
      size={size}
      disabled={template.isPending}
      onClick={() => {
        template.mutate(undefined, {
          onError: (error) => {
            toast.error(t('templateFailed', { error: describeError(error, baseUrl, language) }))
          },
        })
      }}
    >
      <FileDown aria-hidden="true" />
      {t('template')}
    </Button>
  )
}
