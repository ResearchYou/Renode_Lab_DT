// What the report says, apart from how it looks: tested in tests/report.test.mjs.
import type { RawCheck, ReportData } from './types'

export type End = 'pass' | 'fail' | 'build' | 'void'

export interface Report {
  end: End
  headline: string
  title: string
  about: string
  failed: RawCheck[] // required ones first: they decide
  passed: RawCheck[]
}

export function readReport(data: ReportData): Report {
  const checks = data.checks ?? []
  const required = (c: RawCheck) => c.required !== false
  const failed = checks.filter((c) => c.passed === false)
  const end: End = data.verdict === 'void' ? 'void' : data.build?.ok === false ? 'build' : data.all_pass ? 'pass' : 'fail'
  const all = checks.length
  const passed = checks.filter((c) => c.passed === true)
  return {
    end,
    headline: {
      pass: passed.length === all ? `All ${all} checks passed` : `Passed, ${passed.length} of ${all} checks`,
      fail: `${failed.length} of ${all} checks failed`,
      build: 'The build failed',
      void: 'This run does not count',
    }[end],
    title: data.title ?? 'Test report',
    about: [data.platform, `run at ${when(data.generated_at)}`].filter(Boolean).join(', '),
    failed: [...failed.filter(required), ...failed.filter((c) => !required(c))],
    passed,
  }
}

/** The reader's own time zone if the report says which one it means, else the text as it is. */
export function when(stamp: string): string {
  const date = new Date(stamp)
  if (!/(Z|[+-]\d\d:?\d\d)$/.test(stamp ?? '') || Number.isNaN(date.getTime())) return stamp
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export const ms = (us: number | null) => (us === null ? 'none' : `${(us / 1000).toFixed(1)} ms`)
