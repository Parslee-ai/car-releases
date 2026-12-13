import type { On } from 'claude-code'

// The mod runtime supplies timers but its TypeScript library omits DOM globals.
declare function setTimeout(callback: () => void, ms: number): unknown
declare function clearTimeout(timer: unknown): void

const CACHE_MS = 10_000
const CAR_TIMEOUT_MS = 3_000

export function appendSegment(text: string | null | undefined, segment: string): string {
  const base = text ?? ''
  if (segment === '') return base
  if (base === '') return segment
  return `${base} · ${segment}`
}

async function refresh(run: () => Promise<{ exitCode: number; stdout: string }>): Promise<string> {
  // Bound the render even if the process bridge never reports its timeout.
  let timer: unknown
  try {
    const deadline = new Promise<null>(resolve => {
      timer = setTimeout(() => resolve(null), CAR_TIMEOUT_MS)
    })
    const result = await Promise.race([run(), deadline])
    return result?.exitCode === 0 ? result.stdout.trim() : ''
  } catch {
    return ''
  } finally {
    if (timer !== undefined) clearTimeout(timer)
  }
}

export function register(on: On): void {
  let startedAt = 0
  let cached: Promise<string> | undefined
  let running = false

  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    const now = Date.now()
    // Cache the attempt before awaiting it, including empty and failed results.
    if (!cached || (!running && (now - startedAt >= CACHE_MS || now < startedAt))) {
      startedAt = now
      cached = refresh(async () => {
        // The render deadline can win before the bridge reports termination.
        running = true
        try {
          return await $.process.run(['car', 'statusline'], { timeoutMs: CAR_TIMEOUT_MS })
        } finally {
          running = false
        }
      })
    }

    const segment = await cached
    if (!segment) return next(e)
    return next({
      ...e,
      props: { ...e.props, text: appendSegment(e.props?.text, segment) },
    })
  })
}
