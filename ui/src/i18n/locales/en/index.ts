import { card } from './card'
import { chat } from './chat'
import { common } from './common'
import { connect } from './connect'
import { document } from './document'
import { documents } from './documents'
import { search } from './search'
import { settings } from './settings'
import { upload } from './upload'

/** The source catalog: every other language is typed against it (`Catalog`). */
export const en = { card, chat, common, connect, document, documents, search, settings, upload }
