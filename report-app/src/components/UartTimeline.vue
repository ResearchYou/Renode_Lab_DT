<script setup lang="ts">
import type { UartEvent } from '../types'
import { ms } from '../report'
defineProps<{ events: UartEvent[] }>()
</script>

<template>
  <section>
    <h2>LED changes the firmware logged</h2>
    <table>
      <thead><tr><th>Time</th><th>State</th><th>Cycle</th></tr></thead>
      <tbody>
        <tr v-for="(e, i) in events" :key="i"><td>{{ ms(e.time_us) }}</td><td>{{ e.state }}</td><td>{{ e.cycle }}</td></tr>
      </tbody>
    </table>
  </section>
</template>
