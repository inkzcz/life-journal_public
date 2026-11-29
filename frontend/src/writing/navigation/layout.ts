import type { Editor } from '@tiptap/core'
import type { NavigationBlock } from './model'

export type LayoutBlock = NavigationBlock & { top: number; height: number; imageSrc?: string; pmAt?: number; pmTo?: number }
export type Viewport = { top: number; visible: number; total: number }
const clamp = (n: number, low: number, high: number) => Math.min(high, Math.max(low, Number.isFinite(n) ? n : low))
export function viewportRange(top: number, visible: number, total: number): Viewport {
 total = Math.max(1, total); visible = clamp(visible, 1, total)
 return { top: clamp(top, 0, Math.max(0, total - visible)), visible, total }
}
export function minimapWindow(view: Viewport, height: number, minimum = 22) {
 const size = Math.min(height, Math.max(minimum, view.visible / view.total * height))
 const travel = Math.max(0, height - size), scroll = Math.max(0, view.total - view.visible)
 return { top: scroll ? view.top / scroll * travel : 0, height: size }
}
export function minimapScroll(y: number, height: number, view: Viewport, grab = 0.5) {
 const frame = minimapWindow(view, height)
 return clamp((y - frame.height * grab) / Math.max(1, height - frame.height), 0, 1) * Math.max(0, view.total - view.visible)
}
function parentScroller(el: HTMLElement): HTMLElement | null {
 for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
  if (/(auto|scroll)/.test(getComputedStyle(p).overflowY) && p.scrollHeight > p.clientHeight + 2) return p
 }
 return null
}
function safePreview(el: HTMLElement): string | undefined {
 const img = el.querySelector<HTMLImageElement>('img')
 const src = img?.currentSrc || img?.src
 // Reuse a preview the editor already fetched; never fetch external/original media for navigation.
 if (src?.startsWith('blob:')) return src
 if (src) { try { const u = new URL(src, location.href); if (u.origin === location.origin && /\/(thumbnail|preview)(?:[?#]|$)/.test(u.pathname)) return u.href } catch { /* inert placeholder */ } }
 return undefined
}

/** A measurement adapter: no selection changes, editor transactions, or body writes. */
export class NavigationLayout {
 private mirror?: HTMLDivElement
 private source?: HTMLTextAreaElement
 private visual?: HTMLElement
 private scrollParent: HTMLElement | null = null
 private sourceBlocks: LayoutBlock[] = []
 constructor(private host: HTMLElement, private editor?: Editor | null) {}
 setEditor(editor?: Editor | null) { this.editor = editor }
 measure(blocks: NavigationBlock[], mode: 'source' | 'visual'): LayoutBlock[] {
  this.source = mode === 'source' ? this.host.querySelector<HTMLTextAreaElement>('textarea') || undefined : undefined
  this.visual = mode === 'visual' ? this.host.querySelector<HTMLElement>('.ProseMirror') || undefined : undefined
  if (this.source) return this.measureSource(blocks, this.source)
  this.clearMirror()
  if (!this.visual || !this.editor || this.editor.isDestroyed) return []
  const root = this.visual, rootRect = root.getBoundingClientRect()
  this.scrollParent = parentScroller(root)
  const candidates: { at: number; to: number; text: string; type: string; id?: string; el: HTMLElement }[] = []
  this.editor.state.doc.descendants((node, at) => {
   if (!node.isBlock || ['doc', 'bulletList', 'orderedList', 'listItem', 'blockquote'].includes(node.type.name)) return
   const dom = this.editor!.view.nodeDOM(at)
   const el = dom instanceof HTMLElement ? dom : dom?.parentElement
   if (el) candidates.push({ at, to: at + node.nodeSize, text: node.textContent, type: node.type.name, id: node.attrs.value?.id || node.attrs.id, el })
   if (['lifeEntry', 'privateMedia', 'codeBlock'].includes(node.type.name)) return false
  })
  let cursor = 0, lastBottom = 0
  const result: LayoutBlock[] = []
  for (const block of blocks) {
   if (block.kind === 'space') continue
   const entry = block.entry, media = block.media
   let index = -1
   if (entry) index = candidates.findIndex((n, i) => i >= cursor && n.type === 'lifeEntry' && n.id === entry.id)
   else if (media) index = candidates.findIndex((n, i) => i >= cursor && n.type === 'privateMedia' && n.id === media.id)
   else if (block.kind === 'heading') index = candidates.findIndex((n, i) => i >= cursor && n.type === 'heading' && n.text.trim() === block.text.trim())
   else index = candidates.findIndex((n, i) => i >= cursor && !['heading', 'lifeEntry', 'privateMedia'].includes(n.type) && n.text.replace(/\s+/g,'').trim() === block.text.replace(/\s+/g,'').trim())
   const candidate = index < 0 ? undefined : candidates[index]
   if (!candidate) continue
   // parseNavigation already flattens list/quote children. One source paragraph
   // maps to one rendered paragraph; consuming identical neighbours loses targets.
   const end = index
   const rect = candidate.el.getBoundingClientRect(), bottom = candidates[end]!.el.getBoundingClientRect().bottom
   const top = Math.max(lastBottom, rect.top - rootRect.top)
   const hidden = entry?.fields.image_display === 'hidden'
   result.push({ ...block, top, height: Math.max(1, bottom - rootRect.top - top), pmAt: candidate.at, pmTo: candidates[end]!.to, imageSrc: hidden ? undefined : safePreview(candidate.el) })
   lastBottom = top; cursor = end + 1
  }
  this.sourceBlocks = result
  return result
 }
 private measureSource(blocks: NavigationBlock[], source: HTMLTextAreaElement): LayoutBlock[] {
  this.clearMirror()
  const style = getComputedStyle(source), mirror = document.createElement('div')
  this.mirror = mirror
  mirror.className = 'navigation-source-measurement'
  Object.assign(mirror.style, { position: 'absolute', visibility: 'hidden', pointerEvents: 'none', left: '0', top: '0', height: 'auto', overflow: 'visible', whiteSpace: 'pre-wrap', overflowWrap: 'break-word', wordBreak: style.wordBreak, boxSizing: 'border-box', width: source.clientWidth + 'px' })
  for (const k of ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'lineHeight', 'letterSpacing', 'textIndent', 'textTransform', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'tabSize'] as const) mirror.style[k] = style[k]
  const fragments = document.createDocumentFragment(), spans: HTMLSpanElement[] = []
  let offset = 0
  for (const b of blocks) {
   if (b.at > offset) fragments.append(document.createTextNode(source.value.slice(offset, b.at)))
   const span = document.createElement('span'); span.textContent = source.value.slice(b.at, b.to); fragments.append(span); spans.push(span); offset = b.to
  }
  fragments.append(document.createTextNode(source.value.slice(offset) + '\u200b')); mirror.append(fragments)
  this.host.append(mirror)
  const rect = mirror.getBoundingClientRect(), line = parseFloat(style.lineHeight) || parseFloat(style.fontSize) * 1.65 || 24
  let fallbackLines=0, fallbackAt=0
  const result = blocks.map((b, i) => {
   const span = spans[i]!, range = document.createRange(); range.selectNodeContents(span)
   const rects = (typeof range.getClientRects==='function'?Array.from(range.getClientRects()):[]), first = rects[0], last = rects.at(-1)
   // No Range rects in DOM-only runtimes (e.g. jsdom): line-based, deliberately
   // approximate fallback. Real browsers use measured wrapped Range rectangles.
   for(let p=fallbackAt;p<b.at;p++)if(source.value[p]==='\n')fallbackLines++
   fallbackAt=b.at
   const fallback = fallbackLines
   return { ...b, top: Math.max(0, first ? first.top - rect.top : fallback * line), height: Math.max(line, first && last ? last.bottom - first.top : Math.max(1, source.value.slice(b.at, b.to).split('\n').length - 1) * line) }
  })
  this.sourceBlocks = result
  return result
 }
 viewport(): Viewport {
  if (this.source) return viewportRange(this.source.scrollTop, this.source.clientHeight, this.source.scrollHeight)
  if (!this.visual) return viewportRange(0, 1, 1)
  const rect = this.visual.getBoundingClientRect(), parent = this.scrollParent
  const parentRect = parent?.getBoundingClientRect()
  const toolbar = this.host.closest('.body-editor')?.querySelector<HTMLElement>('.writing-toolbar')
  const stickyBottom = Math.max(0, toolbar?.getBoundingClientRect().bottom || 0)
  const visibleTop = Math.max(stickyBottom, parentRect ? Math.max(0, parentRect.top) : 0)
  const visibleBottom = parentRect ? Math.min(innerHeight, parentRect.bottom) : innerHeight
  // Sticky editor chrome remains outside the measured body and is accounted for at scroll time.
  return viewportRange(Math.max(0, visibleTop - rect.top), Math.max(1, visibleBottom - Math.max(visibleTop, rect.top)), Math.max(rect.height, this.visual.scrollHeight))
 }
 scroll(top: number) {
  const view = this.viewport(), target = clamp(top, 0, Math.max(0, view.total - view.visible))
  if (this.source) { this.source.scrollTop = target; return }
  if (!this.visual) return
  const rect = this.visual.getBoundingClientRect()
  const toolbar = this.host.closest('.body-editor')?.querySelector<HTMLElement>('.writing-toolbar')
  const sticky = Math.max(0, toolbar?.getBoundingClientRect().bottom || 0)
  if (this.scrollParent) this.scrollParent.scrollTop += rect.top + target - Math.max(this.scrollParent.getBoundingClientRect().top, sticky)
  else window.scrollTo({ top: window.scrollY + rect.top + target - sticky, behavior: 'instant' })
 }
 scrollBlock(key: string) { const block = this.sourceBlocks.find(b => b.key === key); if (block) this.scroll(block.top) }
 clearMirror() { this.mirror?.remove(); this.mirror = undefined }
 destroy() { this.clearMirror(); this.sourceBlocks = []; this.source = undefined; this.visual = undefined; this.scrollParent = null }
}
