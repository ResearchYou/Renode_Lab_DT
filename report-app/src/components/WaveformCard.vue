<script setup lang="ts">
defineProps<{ waveformB64: string }>()
</script>

<template>
  <section>
    <h2>LED pin over time</h2>
    <img :src="'data:image/png;base64,' + waveformB64"
         alt="State of the LED pin, as logged by the firmware and as seen by the simulator. The numbers are in the table below.">
  </section>
</template>
