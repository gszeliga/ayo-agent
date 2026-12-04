import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { ApiError, describeError } from '@/api/errors'
import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { useConnection } from '@/connection/context'
import { useLanguage } from '@/layout/languageContext'

import { useRemoveCard } from './cardQueries'

/** Remove the card, after a plain confirmation: the document stays, and the ficha can be
 * uploaded again. */
export function RemoveCardDialog({
  docId,
  name,
  onGone,
}: {
  docId: string
  name: string
  onGone: () => void
}) {
  const { t } = useTranslation('card')
  const { language } = useLanguage()
  const baseUrl = useConnection().connection?.baseUrl ?? ''
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const remove = useRemoveCard(docId)
  const busy = remove.isPending

  function confirm() {
    remove.mutate(undefined, {
      onSuccess: ({ alreadyGone }) => {
        toast.success(t(alreadyGone ? 'remove.alreadyGone' : 'remove.done', { name }))
        setOpen(false)
      },
      onError: (failure) => {
        if (failure instanceof ApiError && failure.type === 'document_not_found') {
          setOpen(false)
          onGone()
          return
        }
        setError(failure)
      },
    })
  }

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (busy) return
        setOpen(next)
        setError(null)
      }}
    >
      <AlertDialogTrigger asChild>
        <Button variant="outline" size="sm" className="text-destructive">
          <Trash2 aria-hidden="true" />
          {t('remove.button')}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t('remove.title', { name })}</AlertDialogTitle>
          <AlertDialogDescription>{t('remove.warning')}</AlertDialogDescription>
        </AlertDialogHeader>
        {error && (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{describeError(error, baseUrl, language)}</AlertDescription>
          </Alert>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={busy}>{t('remove.cancel')}</AlertDialogCancel>
          {/* Not AlertDialogAction: that closes at once; this waits for the answer. */}
          <Button variant="destructive" disabled={busy} onClick={confirm}>
            {busy ? t('remove.busy') : t('remove.button')}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
