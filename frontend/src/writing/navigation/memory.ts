export type EditAnchor = { key?: string; offset: number; ratio: number; sourceAt?: number; mode: 'source' | 'visual'; caret?: number; at: number }
type LocationRow = { article: string; anchor: EditAnchor }
export type PanelPreference = { outline: boolean; minimap: boolean }
export const NAVIGATION_RECORD_LIMIT = 40
const AGE = 90 * 24 * 3600 * 1000
// Namespace obfuscation, not encryption: local metadata contains no authored text.
export function navigationHash(value: string) {
 let a = 2166136261, b = 5381
 for (const char of value) { const cp = char.codePointAt(0)!; a = Math.imul(a ^ cp, 16777619); b = Math.imul(b, 33) ^ cp }
 return (a >>> 0).toString(36) + (b >>> 0).toString(36)
}
export function namespace(origin: string, user: string) { return user ? 'lj-editor-navigation-v1:' + navigationHash(origin + '\u0000' + user) : '' }
function validAnchor(value: any, now: number): value is EditAnchor {
 return !!value && ['source', 'visual'].includes(value.mode) && Number.isFinite(value.offset) && Number.isFinite(value.ratio) && value.ratio >= 0 && value.ratio <= 1 && Number.isFinite(value.at) && now - value.at < AGE && value.at <= now + 60000 && (value.key === undefined || typeof value.key === 'string' && value.key.length <= 160) && (value.sourceAt === undefined || Number.isSafeInteger(value.sourceAt) && value.sourceAt >= 0)
}
function readRows(storage: Storage, key: string, now: number): LocationRow[] {
 try { const rows = JSON.parse(storage.getItem(key + ':positions') || '[]'); return Array.isArray(rows) ? rows.filter(r => r && typeof r.article === 'string' && r.article.length < 100 && validAnchor(r.anchor, now)).slice(0, NAVIGATION_RECORD_LIMIT) : [] } catch { return [] }
}
export function readLocation(storage: Storage, key: string, article: string, now = Date.now()): EditAnchor | undefined {
 if (!key || !article) return
 return readRows(storage, key, now).find(r => r.article === navigationHash(article))?.anchor
}
export function writeLocation(storage: Storage, key: string, article: string, anchor: EditAnchor, now = Date.now()) {
 if (!key || !article || !validAnchor(anchor, now)) return
 try { const id = navigationHash(article); storage.setItem(key + ':positions', JSON.stringify([{ article: id, anchor }, ...readRows(storage, key, now).filter(r => r.article !== id)].slice(0, NAVIGATION_RECORD_LIMIT))) } catch { /* denied/quota storage must not affect writing */ }
}
export function migrateLocation(storage: Storage, key: string, before: string, after: string, now = Date.now()) {
 if (!key || !before || !after || before === after) return
 const anchor = readLocation(storage, key, before, now)
 if (!anchor) return
 writeLocation(storage, key, after, anchor, now)
 try { storage.setItem(key + ':positions', JSON.stringify(readRows(storage, key, now).filter(r => r.article !== navigationHash(before)))) } catch { /* best effort */ }
}
export function readPanels(storage: Storage, key: string, defaults: PanelPreference): PanelPreference {
 if (!key) return defaults
 try { const x = JSON.parse(storage.getItem(key + ':panels') || 'null'); return x && typeof x.outline === 'boolean' && typeof x.minimap === 'boolean' ? { outline: x.outline, minimap: x.minimap } : defaults } catch { return defaults }
}
export function writePanels(storage: Storage, key: string, value: PanelPreference) {
 if (!key) return
 try { storage.setItem(key + ':panels', JSON.stringify(value)) } catch { /* writing still works */ }
}
