<script setup lang="ts">
defineProps<{ title: string; text: string }>()
</script>

<template>
  <section>
    <h2>{{ title }}</h2>
    <pre>{{ text }}</pre>
  </section>
</template>
