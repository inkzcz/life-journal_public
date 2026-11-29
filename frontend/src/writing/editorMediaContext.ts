import type {InjectionKey} from 'vue'
import type {Entry} from './entries'

// One article session owns the draft and mutation lock for all media menus.
export type EditorMediaContext = {
  recordIdentity: () => string | undefined
  captureDraft: () => string
  blocked: () => boolean
  occurrences: (id: string, replacement?: Entry) => number
  setPending: (owner: symbol, pending: boolean) => void
  saveArticle?: () => Promise<boolean>
}
export const editorMediaContextKey: InjectionKey<EditorMediaContext> = Symbol('editor-media-context')
