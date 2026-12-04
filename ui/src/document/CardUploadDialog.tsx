import { useState, type SubmitEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { ApiError, describeError } from '@/api/errors'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useConnection } from '@/connection/context'
import { useLanguage } from '@/layout/languageContext'
import { useIndexingSettings } from '@/settings/queries'
import { FileDrop } from '@/upload/FileDrop'
import { describeProblem, fileProblem, type Problem } from '@/upload/validation'

import { usePutCard } from './cardQueries'

/** Upload a ficha (`.md`) as the document's card, or replace the card it has. */
export function CardUploadDialog({
  docId,
  name,
  replacing,
  open,
  onOpenChange,
  onGone,
}: {
  docId: string
  name: string
  replacing: boolean
  open: boolean
  onOpenChange: (open: boolean) => void
  onGone: () => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open && (
        <CardUploadForm
          docId={docId}
          name={name}
          replacing={replacing}
          onClose={() => {
            onOpenChange(false)
          }}
          onGone={onGone}
        />
      )}
    </Dialog>
  )
}

function CardUploadForm({
  docId,
  name,
  replacing,
  onClose,
  onGone,
}: {
  docId: string
  name: string
  replacing: boolean
  onClose: () => void
  onGone: () => void
}) {
  const { t } = useTranslation('card')
  const { language } = useLanguage()
  const baseUrl = useConnection().connection?.baseUrl ?? ''
  const maxBytes = useIndexingSettings().data?.uploads.max_upload_bytes
  const put = usePutCard(docId)
  const [file, setFile] = useState<File | null>(null)
  // Kept as codes or errors, worded when shown: a language switch rewords them.
  const [fileError, setFileError] = useState<Problem | null>(null)
  const [formError, setFormError] = useState<Error | null>(null)
  const busy = put.isPending

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const problem = file ? fileProblem(file, maxBytes) : { code: 'fileMissing' as const }
    setFileError(problem)
    if (!file || problem) return
    put.mutate(file, {
      onSuccess: ({ created }) => {
        toast.success(t(created ? 'upload.created' : 'upload.replaced', { name }))
        onClose()
      },
      onError: (error) => {
        if (error instanceof ApiError && error.type === 'document_not_found') {
          onClose()
          onGone()
        } else if (error instanceof ApiError && error.status === 413) {
          setFileError({ code: 'tooLarge', maxBytes })
        } else if (error instanceof ApiError && error.status === 422) {
          // The API's own words: which section or label the ficha lacks (never its content).
          setFileError({ code: 'api', message: error.message })
        } else {
          setFormError(error)
        }
      },
    })
  }

  return (
    <DialogContent
      showCloseButton={!busy}
      onEscapeKeyDown={(event) => {
        if (busy) event.preventDefault()
      }}
      onInteractOutside={(event) => {
        if (busy) event.preventDefault()
      }}
      className="sm:max-w-lg"
    >
      <DialogHeader>
        <DialogTitle>{replacing ? t('upload.replaceTitle') : t('upload.title')}</DialogTitle>
        <DialogDescription>{t('upload.description')}</DialogDescription>
      </DialogHeader>
      <form noValidate className="space-y-4" onSubmit={submit}>
        <FileDrop
          file={file}
          onFile={(next) => {
            setFile(next)
            setFileError(null)
          }}
          error={fileError ? describeProblem(fileError, language) : undefined}
          disabled={busy}
        />
        <p className="text-muted-foreground text-[13px]">{t('upload.word')}</p>
        {formError && (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{describeError(formError, baseUrl, language)}</AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" disabled={busy} onClick={onClose}>
            {t('upload.cancel')}
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? t('upload.busy') : replacing ? t('replace') : t('upload.submit')}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  )
}
