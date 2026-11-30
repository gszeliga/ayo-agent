import { Download } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'

import { Skeleton } from '@/components/ui/skeleton'
import { CopyButton } from '@/components/CopyButton'
import { LoadError } from '@/components/LoadError'
import { downloadFile, MARKDOWN_TYPE, markdownFileName } from '@/lib/download'

import { isNotFound } from './errors'
import { LazyMarkdown } from './LazyMarkdown'
import type { View } from './params'
import { useContent } from './queries'
import { ViewToggle } from './ViewToggle'

export function ContentTab({
  docId,
  sourceKey,
  onGone,
  view,
  onView,
}: {
  docId: string
  /** Names the downloaded file. */
  sourceKey: string
  /** The document was deleted meanwhile (a 404). */
  onGone: () => void
  view: View
  onView: (view: View) => void
}) {
  const { t } = useTranslation('document')
  const content = useContent(docId, true)
  const gone = isNotFound(content.error)
  useEffect(() => {
    if (gone) onGone()
  }, [gone, onGone])
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <ViewToggle view={view} onView={onView} label={t('content.viewLabel')} />
        {content.data !== undefined && (
          <div className="flex items-center gap-1">
            {view === 'raw' && <CopyButton value={content.data} label={t('content.copy')} />}
            <DownloadButton
              label={t('content.download')}
              onClick={() => {
                // The source key: uploading the file again (Replace) replaces this document.
                downloadFile(markdownFileName(sourceKey), content.data, MARKDOWN_TYPE)
              }}
            />
          </div>
        )}
      </div>
      {content.isError ? (
        <LoadError error={content.error} onRetry={() => void content.refetch()} />
      ) : content.data === undefined ? (
        <div aria-busy="true" aria-label={t('content.loading')} className="space-y-2">
          <Skeleton className="h-5 w-1/2" />
          <Skeleton className="h-3 w-full" />
          <Skeleton className="h-3 w-5/6" />
        </div>
      ) : view === 'raw' ? (
        <pre className="bg-secondary max-h-[560px] overflow-auto rounded-lg p-4 font-mono text-[12.5px] break-words whitespace-pre-wrap">
          {content.data}
        </pre>
      ) : (
        <LazyMarkdown source={content.data} />
      )}
    </div>
  )
}

/** Saves the stored Markdown, to edit offline and upload again with Replace. */
function DownloadButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      className="text-muted-foreground hover:bg-accent hover:text-foreground inline-flex size-7 flex-none items-center justify-center rounded-sm"
      onClick={onClick}
    >
      <Download aria-hidden="true" className="size-4" />
    </button>
  )
}
