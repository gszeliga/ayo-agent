import { ChevronRight } from 'lucide-react'
import type { TFunction } from 'i18next'
import { useEffect, useRef } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { components } from '@/api/schema'
import { CopyButton } from '@/components/CopyButton'
import { Badge } from '@/components/ui/badge'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { chunkLink, type FromChat } from '@/document/params'
import { useLanguage } from '@/layout/languageContext'
import { formatDecimal, formatUtc } from '@/lib/format'
import type { Language } from '@/lib/language'
import { cn } from '@/lib/utils'
import { chatCasePath } from '@/paths'

import { formatCost, formatDuration, formatTokens } from './format'
import { timeSplit, traceFlags, type TimeSplit } from './trace'

type CaseTurn = components['schemas']['CaseTurn']
type CaseModelCall = components['schemas']['CaseModelCall']
type CaseToolCall = components['schemas']['CaseToolCall']
type CaseRetrievedChunk = components['schemas']['CaseRetrievedChunk']

interface Props {
  caseId: string
  turn: CaseTurn
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Opened from the turn's chip: outlined, and scrolled to on each new `focusNonce`. */
  focused: boolean
  focusNonce?: number
}

/** One turn's trace: a summary line that expands to its tool calls, retrieval and metrics. */
export function TraceEntry({ caseId, turn, open, onOpenChange, focused, focusNonce }: Props) {
  const { t } = useTranslation('chat')
  const { language } = useLanguage()
  const ref = useRef<HTMLLIElement>(null)
  const { trace } = turn
  const flags = traceFlags(trace)
  const phase =
    turn.phase_before === turn.phase_after
      ? t(`phase.${turn.phase_after}`)
      : t('phaseChange', {
          from: t(`phase.${turn.phase_before}`),
          to: t(`phase.${turn.phase_after}`),
        })

  useEffect(() => {
    if (focused) ref.current?.scrollIntoView({ block: 'nearest' })
  }, [focused, focusNonce])

  return (
    <li
      ref={ref}
      aria-label={t('trace.entry', { n: turn.turn })}
      data-focused={focused || undefined}
      className={cn('rounded-md border text-sm', focused && 'border-primary ring-primary ring-1')}
    >
      <Collapsible open={open} onOpenChange={onOpenChange}>
        <CollapsibleTrigger className="hover:bg-accent/50 focus-visible:ring-ring/50 flex w-full items-start gap-2 rounded-md px-3 py-2 text-left outline-none focus-visible:ring-[3px]">
          <ChevronRight
            aria-hidden="true"
            className={cn('mt-0.5 size-4 flex-none transition-transform', open && 'rotate-90')}
          />
          <span className="min-w-0 flex-1 space-y-1">
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-semibold">{t('turn.label', { n: turn.turn })}</span>
              <span className="text-muted-foreground">{phase}</span>
            </span>
            <span className="text-muted-foreground block text-xs">
              {[
                t('usage.calls', { count: trace.usage.llm_calls }),
                ...(trace.usage.cost !== null ? [formatCost(trace.usage.cost, language)] : []),
                formatDuration(trace.duration_ms, language),
              ].join(' · ')}
            </span>
            {(flags.capped || flags.retrievalFailed || flags.refused > 0 || flags.cutOff > 0) && (
              <span className="flex flex-wrap gap-1.5">
                {flags.capped && <Badge variant="warning">{t('trace.capped')}</Badge>}
                {flags.cutOff > 0 && (
                  <Badge variant="warning">{t('trace.cutOff', { count: flags.cutOff })}</Badge>
                )}
                {flags.retrievalFailed && (
                  <Badge variant="warning">{t('trace.retrievalFailed')}</Badge>
                )}
                {flags.refused > 0 && (
                  <Badge variant="outline">{t('trace.refused', { count: flags.refused })}</Badge>
                )}
              </span>
            )}
          </span>
        </CollapsibleTrigger>
        <CollapsibleContent className="space-y-3 border-t px-3 py-3">
          <div role="group" aria-label={t('trace.toolCalls')} className="space-y-1.5">
            <h3 className="text-xs font-semibold">{t('trace.toolCalls')}</h3>
            {trace.tool_calls.length === 0 ? (
              <p className="text-muted-foreground text-xs italic">{t('trace.noCalls')}</p>
            ) : (
              <ul className="space-y-1">
                {trace.tool_calls.map((call, i) => (
                  <ToolCallRow
                    key={i}
                    call={call}
                    caseId={caseId}
                    known={knownDocuments(trace.retrieved)}
                    t={t}
                  />
                ))}
              </ul>
            )}
          </div>
          <div role="group" aria-label={t('trace.retrieved')} className="space-y-1.5">
            <h3 className="text-xs font-semibold">{t('trace.retrieved')}</h3>
            {trace.retrieval_error !== null && (
              <p className="text-warning text-xs">
                <Trans
                  t={t}
                  i18nKey="trace.searchFailed"
                  components={{ error: <code className="font-mono">{trace.retrieval_error}</code> }}
                />
              </p>
            )}
            {trace.retrieved.length === 0 ? (
              trace.retrieval_error === null && (
                <p className="text-muted-foreground text-xs italic">{t('trace.nothing')}</p>
              )
            ) : (
              <ul className="space-y-1">
                {trace.retrieved.map((chunk, i) => (
                  <RetrievedRow key={i} caseId={caseId} chunk={chunk} t={t} language={language} />
                ))}
              </ul>
            )}
          </div>
          <div role="group" aria-label={t('trace.modelCalls')} className="space-y-1.5">
            <h3 className="text-xs font-semibold">{t('trace.modelCalls')}</h3>
            {trace.calls.length === 0 ? (
              <p className="text-muted-foreground text-xs italic">{t('trace.callsNotRecorded')}</p>
            ) : (
              <ol className="space-y-2">
                {trace.calls.map((call, i) => (
                  <ModelCallRow key={i} n={i + 1} call={call} t={t} language={language} />
                ))}
              </ol>
            )}
          </div>
          <TimeBar split={timeSplit(trace)} t={t} language={language} />
          <dl className="text-muted-foreground grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
            <dt>{t('trace.detail.model')}</dt>
            <dd className="text-foreground font-mono break-all">
              {trace.model ?? t('trace.notReported')}
            </dd>
            <dt>{t('trace.detail.prompts')}</dt>
            <dd className="text-foreground font-mono break-all">{trace.prompts_version}</dd>
            <dt>{t('trace.detail.calls')}</dt>
            <dd className="text-foreground">{trace.usage.llm_calls}</dd>
            <dt>{t('trace.detail.tokens')}</dt>
            <dd className="text-foreground">{tokensLine(trace.usage, t, language)}</dd>
            <dt>{t('trace.detail.cost')}</dt>
            <dd className="text-foreground">
              {trace.usage.cost !== null
                ? formatCost(trace.usage.cost, language)
                : t('trace.notReported')}
            </dd>
            <dt>{t('trace.detail.duration')}</dt>
            <dd className="text-foreground">{formatDuration(trace.duration_ms, language)}</dd>
            <dt>{t('trace.detail.time')}</dt>
            <dd className="text-foreground">
              <time dateTime={turn.created_at}>{formatUtc(turn.created_at)}</time>
            </dd>
          </dl>
        </CollapsibleContent>
      </Collapsible>
    </li>
  )
}

type ChatT = TFunction<'chat'>

function tokensLine(
  usage: components['schemas']['LLMUsage'],
  t: ChatT,
  language: Language,
): string {
  if (usage.total_tokens === null) return t('trace.notReported')
  const total = formatTokens(usage.total_tokens, language)
  if (usage.prompt_tokens === null || usage.completion_tokens === null) return total
  return t('trace.tokensInOut', {
    total,
    in: String(usage.prompt_tokens),
    out: String(usage.completion_tokens),
  })
}

function ModelCallRow({
  n,
  call,
  t,
  language,
}: {
  n: number
  call: CaseModelCall
  t: ChatT
  language: Language
}) {
  const head = [
    t(`phase.${call.phase}`),
    ...[call.model, call.provider].filter((value) => value !== null),
    formatDuration(call.latency_ms, language),
    ...(call.attempts > 1 ? [t('trace.call.attempts', { count: call.attempts })] : []),
  ]
  const tokens = [
    ...(call.prompt_tokens !== null
      ? [
          t('trace.call.tokensIn', { n: String(call.prompt_tokens) }) +
            (call.cached_tokens !== null
              ? ` (${t('trace.call.cached', { n: String(call.cached_tokens) })})`
              : ''),
        ]
      : []),
    ...(call.completion_tokens !== null
      ? [
          t('trace.call.tokensOut', { n: String(call.completion_tokens) }) +
            (call.reasoning_tokens !== null
              ? ` (${t('trace.call.reasoning', { n: String(call.reasoning_tokens) })})`
              : ''),
        ]
      : []),
    ...(call.cost !== null ? [formatCost(call.cost, language)] : []),
    t('trace.call.toolCalls', { count: call.tool_calls }),
  ]
  return (
    <li aria-label={t('trace.call.label', { n })} className="space-y-0.5 text-xs">
      <div className="flex flex-wrap items-baseline gap-x-1.5">
        <span className="font-semibold">{n}.</span>
        <span className="min-w-0 break-all">{head.join(' · ')}</span>
        {call.finish_reason === 'length' && (
          <Badge variant="warning">{t('trace.call.cutOff')}</Badge>
        )}
      </div>
      <div className="text-muted-foreground">
        {tokens.join(' · ')}
        {call.finish_reason !== null && (
          <>
            {' · '}
            <Trans
              t={t}
              i18nKey="trace.call.finish"
              components={{ reason: <code className="font-mono">{call.finish_reason}</code> }}
            />
          </>
        )}
      </div>
      {call.generation_id !== null && (
        <div className="text-muted-foreground flex items-center gap-1">
          <span className="sr-only">{t('trace.call.generation')}</span>
          <code className="min-w-0 truncate font-mono" title={call.generation_id}>
            {call.generation_id}
          </code>
          <CopyButton
            value={call.generation_id}
            label={t('trace.call.copyGeneration')}
            className="size-6"
          />
        </div>
      )}
    </li>
  )
}

const TIME_PARTS = [
  { key: 'model', swatch: 'bg-primary' },
  { key: 'embed', swatch: 'bg-warning' },
  { key: 'search', swatch: 'bg-success' },
  { key: 'other', swatch: 'bg-muted-foreground/40' },
] as const

/** The turn's duration split in a bar, with the figures beside it (the bar alone is hidden). */
function TimeBar({
  split,
  t,
  language,
}: {
  split: TimeSplit | null
  t: ChatT
  language: Language
}) {
  if (split === null) return null
  const total = split.model + split.embed + split.search + split.other
  return (
    <div role="group" aria-label={t('trace.time.title')} className="space-y-1.5">
      <h3 className="text-xs font-semibold">{t('trace.time.title')}</h3>
      {total > 0 && (
        <div aria-hidden="true" className="bg-muted flex h-2 overflow-hidden rounded-full">
          {TIME_PARTS.map(({ key, swatch }) =>
            split[key] > 0 ? (
              <div
                key={key}
                data-part={key}
                className={swatch}
                style={{ width: `${String((split[key] / total) * 100)}%` }}
              />
            ) : null,
          )}
        </div>
      )}
      <ul className="text-muted-foreground flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
        {TIME_PARTS.map(({ key, swatch }) => (
          <li key={key} className="flex items-center gap-1">
            <span aria-hidden="true" className={cn('size-2 rounded-full', swatch)} />
            {t(`trace.time.${key}`)}{' '}
            <span className="text-foreground tabular-nums">
              {formatDuration(split[key], language)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** What the turn's retrieved chunks say about each document: its current title (null when
 * it has none) and whether it was deleted. A search's `documents` are ids only (R7). */
type KnownDocument = { title: string | null; deleted: boolean }

function knownDocuments(retrieved: CaseRetrievedChunk[]): Map<string, KnownDocument> {
  return new Map(
    retrieved.map((chunk) => [
      chunk.doc_id,
      { title: chunk.document_title, deleted: chunk.document_deleted },
    ]),
  )
}

function ToolCallRow({
  call,
  caseId,
  known,
  t,
}: {
  call: CaseToolCall
  caseId: string
  known: Map<string, KnownDocument>
  t: ChatT
}) {
  return (
    <li className="text-xs">
      <code className="font-mono">{call.name}</code>
      {call.target !== null && <span> → {t(`phase.${call.target}`)}</span>}
      {call.query !== null && (
        <span className="text-muted-foreground">
          {' '}
          · {t('trace.query')} “{call.query}”
        </span>
      )}
      {call.documents.length > 0 && (
        <span className="text-muted-foreground">
          {' '}
          · {t('trace.within')}{' '}
          {call.documents.map((docId, i) => (
            <span key={docId}>
              {i > 0 && ', '}
              <SearchDocument docId={docId} caseId={caseId} known={known.get(docId)} />
            </span>
          ))}
        </span>
      )}{' '}
      {call.ok ? (
        <span className="text-success">{t('trace.accepted')}</span>
      ) : (
        <span className="text-warning">
          {t('trace.refusedCall')}
          {call.error_code !== null && (
            <>
              {' '}
              (<code className="font-mono">{call.error_code}</code>)
            </>
          )}
        </span>
      )}
      {call.missing.length > 0 && (
        <span className="text-muted-foreground">
          {' '}
          · {t('trace.missing')}{' '}
          {call.missing.map((code, i) => (
            <span key={code}>
              {i > 0 && ', '}
              <code className="font-mono">{code}</code>
            </span>
          ))}
        </span>
      )}
      {call.argument_errors.length > 0 && (
        <span className="text-muted-foreground">
          {' '}
          · {t('trace.argumentErrors')}{' '}
          {call.argument_errors.map((code, i) => (
            <span key={code}>
              {i > 0 && ', '}
              <code className="font-mono">{code}</code>
            </span>
          ))}
        </span>
      )}
    </li>
  )
}

/** A document a search was narrowed to: its title when the turn retrieved it (the id
 * otherwise), linked to its page unless it was deleted. */
function SearchDocument({
  docId,
  caseId,
  known,
}: {
  docId: string
  caseId: string
  known: KnownDocument | undefined
}) {
  const label = known?.title != null ? known.title : <code className="font-mono">{docId}</code>
  if (known?.deleted) return label
  const state: FromChat = { chatFrom: chatCasePath(caseId) }
  return (
    <Link to={`/documents/${docId}`} state={state} className="text-foreground hover:underline">
      {label}
    </Link>
  )
}

function RetrievedRow({
  caseId,
  chunk,
  t,
  language,
}: {
  caseId: string
  chunk: CaseRetrievedChunk
  t: ChatT
  language: Language
}) {
  const similarity = (
    <span className="text-muted-foreground font-mono tabular-nums">
      <span className="sr-only">{t('trace.similarity')}</span>
      {formatDecimal(chunk.similarity, language, { min: 2 })}
    </span>
  )
  if (chunk.document_deleted) {
    return (
      <li className="flex items-baseline gap-2 text-xs">
        {similarity}
        <span className="text-muted-foreground italic">{t('trace.deletedDocument')}</span>
      </li>
    )
  }
  const title = chunk.document_title ?? t('trace.untitledDocument')
  const from = chatCasePath(caseId)
  const changed = chunk.chunk_index === null
  const state: FromChat = changed
    ? { chatFrom: from }
    : { chatFrom: from, chunkIndex: chunk.chunk_index ?? 0 }
  return (
    <li className="flex items-baseline gap-2 text-xs">
      {similarity}
      <span className="min-w-0 break-words">
        <Link
          to={
            changed ? `/documents/${chunk.doc_id}` : chunkLink(chunk.doc_id, chunk.chunk_index ?? 0)
          }
          state={state}
          className={cn('hover:underline', chunk.document_title === null && 'italic')}
        >
          {title}
        </Link>{' '}
        {changed ? (
          <Badge variant="outline" title={t('trace.changedSinceTitle')}>
            {t('trace.changedSince')}
          </Badge>
        ) : (
          <span className="text-muted-foreground">
            {t('trace.chunk', { n: chunk.chunk_index })}
          </span>
        )}
      </span>
    </li>
  )
}
