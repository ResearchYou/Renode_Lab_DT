<script setup lang="ts">
import type { XRefRow } from '../types'
import { ms } from '../report'
defineProps<{ gpioLogFound: boolean; xrefRows: XRefRow[] }>()
</script>

<template>
  <section>
    <h2>What the firmware logged and what the pin did</h2>
    <p v-if="!gpioLogFound" class="soft">
      The simulator left no log (<code>renode.log</code>), so the pin could not be compared with the firmware's own lines.
      The <code>.resc</code> script needs <code>logFile</code> and <code>LogPeripheralAccess sysbus.sio</code>.
    </p>
    <div v-else class="wide" tabindex="0" role="region" aria-label="Logged and observed LED changes">
      <table>
        <thead>
          <tr><th>Change</th><th>Logged at</th><th>Logged</th><th>Pin changed at</th><th>Pin</th><th>Register</th><th>Agree</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in xrefRows" :key="row.index">
            <td>{{ row.index + 1 }}</td>
            <td>{{ ms(row.uart_time_us) }}</td><td>{{ row.uart_state }}</td>
            <td>{{ ms(row.gpio_time_us) }}</td><td>{{ row.gpio_state }}</td>
            <td><code>{{ row.gpio_reg }}</code></td>
            <td :class="row.match ? 'pass' : 'fail'">{{ row.match ? 'yes' : 'no' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
