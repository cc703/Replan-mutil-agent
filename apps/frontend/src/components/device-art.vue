<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ kind?: string }>()
// Only explicit equipment types have a photographic illustration. Other equipment
// uses the same abstract resource symbol, never a guessed make or model.
const mapping = new Map([
  ['centrifuge', 0], ['离心机', 0], ['高速离心机', 0],
  ['microscope', 1], ['显微镜', 1], ['光学显微镜', 1],
  ['pcr', 2], ['pcr 扩增仪', 2], ['thermal_cycler', 2],
  ['incubator', 3], ['恒温培养箱', 3], ['培养箱', 3],
  ['spectrophotometer', 4], ['分光光度计', 4],
])
const art = computed(() => mapping.get(props.kind?.trim().toLowerCase() ?? ''))
</script>
<template>
  <span v-if="art !== undefined" aria-hidden="true" class="device-art instrument" :class="'art-' + art"></span>
  <svg v-else class="device-art" viewBox="0 0 80 80" fill="none" aria-hidden="true">
    <path d="m4 57 36-18 36 18-36 19Z" fill="#dbe7ff"/>
    <path d="m6 49 34-17 34 17v5L40 72 6 54Z" fill="#99b5ff"/>
    <path d="m6 49 34-17 34 17-34 18Z" fill="#edf4ff" stroke="#a4bfff"/>
    <path d="m13 20 27 14v26L13 46Z" fill="#588bff"/>
    <path d="M67 20 40 34v26l27-14Z" fill="#3059ee"/>
    <path d="m13 20 27-14 27 14-27 14Z" fill="#c7dbff"/>
    <path d="m23 20 17-9 17 9-17 9Z" fill="#edf5ff"/>
    <path d="M13 32 40 46l27-14M21 41l10 5m-10-17 10 5" stroke="#c6eeff" stroke-width="2" stroke-linecap="round"/>
    <path d="M57 31v4m4-6v3m-4 11v4m4-6v4" stroke="white" stroke-width="2" stroke-linecap="round"/>
  </svg>
</template>
