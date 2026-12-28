import test from 'node:test'
import assert from 'node:assert/strict'
import { readReport, when, ms } from '../src/report.ts'

const check = (name, passed, more = {}) => ({ name, passed, ...more })

test('required failures come before the ones that do not decide', () => {
  const r = readReport({ generated_at: '', all_pass: false, checks: [
    check('a', true), check('b', false, { required: false }), check('c', false, { required: true })] })
  assert.equal(r.headline, '2 of 3 checks failed')
  assert.deepEqual(r.failed.map((c) => c.name), ['c', 'b'])
})

test('a pass with an open optional check does not claim that all passed', () => {
  const r = readReport({ generated_at: '', all_pass: true, verdict: 'pass', checks: [check('a', true), check('b', false, { required: false })] })
  assert.deepEqual([r.end, r.headline], ['pass', 'Passed, 1 of 2 checks'])
})

test('a failed build and a run that does not count are neither passed nor "checks failed"', () => {
  const build = { ok: false, errors: [], log_tail: [] }
  assert.equal(readReport({ generated_at: '', all_pass: false, verdict: 'fail', build, checks: [check('b', false)] }).headline, 'The build failed')
  assert.equal(readReport({ generated_at: '', all_pass: false, verdict: 'void', checks: [] }).headline, 'This run does not count')
})

test('data of the first version still shows', () => {
  const r = readReport({ generated_at: '2026-03-01 10:00:00', all_pass: true, checks: [check('Boot message received', true)],
    waveform_b64: '', gpio_log_found: false, xref_rows: [], uart_events: [], raw_uart: '' })
  assert.deepEqual([r.end, r.title, r.about], ['pass', 'Test report', 'run at 2026-03-01 10:00:00'])
})

test('times', () => {
  assert.match(when('2026-12-28T06:46:14Z'), /2026/)
  assert.equal(when('soon'), 'soon')
  assert.equal(ms(1234), '1.2 ms')
  assert.equal(ms(null), 'none')
})
