import {marked} from 'marked'
import {bodyMedia} from './body'
import {entryLocations, type Entry} from './entries'

// Count actual body references, including an unconfirmed replacement card. This
// is a local preview only: the server always performs the final protected check.
export function draftMediaOccurrences(source: string, format: number, id: string, replacement?: Entry): number {
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id)) return 0
  let count = bodyMedia(source, format).filter(item => item.id === id).length
  const cards = entryLocations(source)
  for (const card of cards) count += card.entry.media_ids.filter(value => value === id).length
  const tokens = marked.lexer(source)
  marked.walkTokens(tokens, token => {
    if (token.type !== 'image') return
    const path = token.href.split(/[?#]/, 1)[0] || ''
    if (new RegExp('^(?:/api)?/(?:library-media|media)/' + id + '(?:/(?:preview|thumbnail))?$').test(path)) count++
  })
  if (replacement) {
    const previous = cards.find(card => card.entry.id === replacement.id)?.entry
    count += replacement.media_ids.filter(value => value === id).length
      - (previous?.media_ids.filter(value => value === id).length || 0)
  }
  return Math.max(0, count)
}
