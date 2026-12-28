export interface RawCheck {
  name: string
  passed: boolean | null
  // Since the harness gives reasons (docker/scripts/checks.py); absent in older reports.
  id?: string
  required?: boolean
  detail?: string
  expected?: string
  hint?: string
}

export interface XRefRow {
  index: number
  uart_time_us: number | null
  uart_state: string
  gpio_time_us: number | null
  gpio_state: string
  gpio_reg: string
  match: boolean
}

export interface UartEvent {
  time_us: number
  state: string
  cycle: number
}

/** What generate_report.py puts into the page. Everything optional is missing in older reports. */
export interface ReportData {
  generated_at: string
  all_pass: boolean
  checks: RawCheck[]
  waveform_b64?: string
  gpio_log_found?: boolean
  xref_rows?: XRefRow[]
  uart_events?: UartEvent[]
  raw_uart?: string
  title?: string
  platform?: string
  verdict?: 'pass' | 'fail' | 'void'
  void_reason?: string
  build?: { ok: boolean; errors: string[]; log_tail: string[] }
}

declare global {
  interface Window {
    __REPORT_DATA__?: ReportData
  }
}
