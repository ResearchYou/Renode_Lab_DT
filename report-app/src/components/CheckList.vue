<script setup lang="ts">
import type { Report } from '../report'
defineProps<{ report: Report }>()
</script>

<template>
  <section v-if="report.failed.length">
    <h2>{{ report.end === 'pass' ? 'Not needed to pass, but worth a look' : 'What failed' }}</h2>
    <ol>
      <li v-for="c in report.failed" :key="c.id ?? c.name">
        <strong><span class="fail">Failed:</span> {{ c.name }}</strong>
        <span v-if="c.required === false && report.end !== 'pass'" class="soft"> (not needed to pass)</span>
        <p v-if="c.detail">{{ c.detail }}</p>
        <p v-if="c.expected"><span class="soft">Expected:</span> {{ c.expected }}</p>
        <p v-if="c.hint">{{ c.hint }}</p>
      </li>
    </ol>
  </section>
  <section v-if="report.passed.length">
    <h2>What passed</h2>
    <ul>
      <li v-for="c in report.passed" :key="c.id ?? c.name"><span class="pass">Passed:</span> {{ c.name }}</li>
    </ul>
  </section>
</template>

<style scoped>
ol, ul { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--line); }
li { padding: 10px 0; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
ul li { padding: 5px 0; }
li p { margin: 4px 0 0; white-space: pre-wrap; } /* reasons quote text in which spaces count */
</style>
