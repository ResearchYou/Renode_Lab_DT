<script setup lang="ts">
import { readReport } from './report'
import ReportHeader from './components/ReportHeader.vue'
import CheckList from './components/CheckList.vue'
import WaveformCard from './components/WaveformCard.vue'
import CrossReference from './components/CrossReference.vue'
import UartTimeline from './components/UartTimeline.vue'
import RawOutput from './components/RawOutput.vue'

const data = window.__REPORT_DATA__
const report = data && readReport(data)
if (report) document.title = `${report.headline}: ${report.title}`
const simulated = report && report.end !== 'build' && report.end !== 'void'
</script>

<template>
  <!-- Order: verdict, what to mend, then the evidence for it (docs/ui/design.md, D12). -->
  <main v-if="data && report">
    <ReportHeader :report="report" :void-reason="data.void_reason" />
    <CheckList :report="report" />
    <RawOutput v-if="data.build && !data.build.ok" title="End of the compiler output" :text="data.build.log_tail.join('\n')" />
    <template v-if="simulated">
      <WaveformCard v-if="data.waveform_b64" :waveform-b64="data.waveform_b64" />
      <CrossReference v-if="data.xref_rows?.length || !data.gpio_log_found" :gpio-log-found="!!data.gpio_log_found" :xref-rows="data.xref_rows ?? []" />
      <UartTimeline v-if="!data.gpio_log_found && data.uart_events?.length" :events="data.uart_events" />
      <RawOutput title="UART output" :text="data.raw_uart || 'The firmware printed nothing.'" />
    </template>
  </main>
  <main v-else><p>This page holds no report data. Run the lab again.</p></main>
</template>

<style>
/* The colours are those of the panel beside the editor (ide/panel/panel.css). */
:root {
  color-scheme: light;
  --bg: #f3f6f6; --raised: #ffffff; --line: #c5d1d3; --text: #13282e; --soft: #46606a;
  --pass: #35690e; --fail: #ab2015; --void: #735000;
}
@media screen and (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --bg: #00212b; --raised: #06303c; --line: #1d4b58; --text: #dde6e6; --soft: #a3b8bb;
    --pass: #9bcf5e; --fail: #ff9a86; --void: #ecc25a;
  }
}
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.55 system-ui, -apple-system, 'Segoe UI', sans-serif; background: var(--bg); color: var(--text); }
main { max-width: 860px; margin: 0 auto; padding: 32px 20px 64px; }
section { margin-top: 32px; }
h1 { margin: 4px 0 6px; font-size: 28px; line-height: 1.2; }
h2 { margin: 0 0 10px; font-size: 18px; line-height: 1.3; }
p { margin: 0 0 10px; }
.soft { color: var(--soft); }
.pass { color: var(--pass); } .fail, .build { color: var(--fail); } .void { color: var(--void); }
.wide { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 14px; font-variant-numeric: tabular-nums; }
th, td { padding: 6px 12px 6px 0; border-bottom: 1px solid var(--line); text-align: left; white-space: nowrap; }
th { color: var(--soft); font-weight: 600; }
pre { margin: 0; padding: 12px 14px; background: var(--raised); border: 1px solid var(--line); border-radius: 5px;
  font: 13px/1.5 ui-monospace, 'DejaVu Sans Mono', monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
code { font: .92em ui-monospace, 'DejaVu Sans Mono', monospace; }
img { display: block; width: 100%; height: auto; border: 1px solid var(--line); border-radius: 5px; }
@media print {
  :root { --bg: #ffffff; }
  body { font-size: 11pt; }
  main { max-width: none; padding: 0; }
  li, tr, img { break-inside: avoid; }
  h2 { break-after: avoid; }
}
</style>
