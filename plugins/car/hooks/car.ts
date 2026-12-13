import type { On, SessionRateLimit } from 'claude-code'
import { register as registerStatusLine } from './statusline'
import { register as registerFleetJob } from './fleet-job-pane'

export function register(on: On): void {
  registerStatusLine(on)
  registerFleetJob(on)
  on('session.measure', { changed: 'rateLimits' }, async ($, event, next) => {
    try {
      await $.process.run(['car', 'statusline', '--claude-windows-stdin'], {
        stdin: nativeWindows(event.rateLimits, Date.now()),
        timeoutMs: 2000,
      })
    } catch {
      // Measurement is optional on clients without the CAR bridge.
    }
    return next(event)
  })
}

export function nativeWindows(limits: readonly SessionRateLimit[], observedMs: number): string {
  const windows: { name: string; used_percent: number; resets_at: number | null }[] = []
  for (const { kind, percentUsed, resetsAt } of limits) {
    if (kind !== 'five_hour' && kind !== 'seven_day') continue
    const reset = resetsAt === undefined ? null : Date.parse(resetsAt)
    if (!Number.isFinite(percentUsed) || percentUsed < 0 || percentUsed > 100 ||
        (reset !== null && (!Number.isFinite(reset) || reset <= observedMs)) ||
        windows.some(entry => entry.name === kind)) {
      return JSON.stringify({ observed_ms: observedMs, windows: [] })
    }
    windows.push({ name: kind, used_percent: percentUsed, resets_at: reset === null ? null : Math.floor(reset / 1000) })
  }
  return JSON.stringify({ observed_ms: observedMs, windows })
}
