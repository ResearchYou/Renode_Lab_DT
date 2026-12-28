<script setup lang="ts">
import type { Report } from '../report'
defineProps<{ report: Report; voidReason?: string }>()
</script>

<template>
  <header>
    <div class="soft">{{ report.title }}</div>
    <h1 :class="report.end">{{ report.headline }}</h1>
    <div class="soft">{{ report.about }}</div>
    <p v-if="report.end === 'void'" class="reason">
      The platform could not judge this run. It is neither passed nor failed. {{ voidReason }} Run it again.
    </p>
  </header>
</template>

<style scoped>
.reason { margin-top: 14px; }
</style>
